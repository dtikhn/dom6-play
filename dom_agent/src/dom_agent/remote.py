"""`domplay remote`: the service for a game hosted somewhere else (a game server).

Kept apart from `domplay run` (orchestrator.py), which plays local games and is not changed by this module. Here
there is no host on this machine: no host log, no `ftherlnd`, nothing to host. Only our own turn file comes in
and our order file goes out, through a `Transport`:

- `FolderTransport`: the game client moves the files. The service watches the game folder, plays when a new
  turn file is there, and leaves the ended order file for the client to upload (open the game, connect, the
  client sends it).
- `TcpTransport`: the service talks to the server itself with dom_adapter's client (`dom net`, RE_LOG E57):
  it asks for the status, downloads the turn file when the turn or its key changed, uploads the ended order
  file and reads from the status that the server counts it. The nation's password comes from
  `secrets/pretenders.json` and goes nowhere else.

Each seat's turn goes through states kept in `runs/<game>/remote_state.json`, keyed by the turn and its turnkey:

    fetched -> playing -> played -> submitted -> acknowledged

A turn that reached `played` is never played again, whatever happens to the order file on disk: the service
rewrites the file from the order ledger and submits again. A failed turn is retried with growing pauses and the
operator is alerted; an empty turn is never submitted. Close to the host deadline (when the transport knows it)
whatever valid orders the ledger holds are written and submitted.
"""
from __future__ import annotations

import json
import os
import signal
import subprocess
import time
import traceback
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from dom_adapter.binio import checksum as cks

from . import gameover
from .backend import UsageLimitReached
from .config import GameConfig, Seat
from .domtool import DomTool
from .gamefiles import header, seat_status
from .orchestrator import game_status
from .player import play_turn

STATES = ("fetched", "playing", "played", "submitted", "acknowledged", "game_over")
TRANSPORTS = ("folder", "tcp")
LOCK_STALE_SECONDS = 3 * 3600
REPEAT_LOG_SECONDS = 3600            # the same error from the same seat is logged again at most this often
SAVE_RETRIES = (0.1, 0.3, 1.0, 2.0)  # pauses before each new try of the state file's rename


class PasswordRefused(PermissionError):
    """The server refused a seat's password. Only this one points the operator at secrets/pretenders.json: any other
    PermissionError is a file another process holds (foxgame 2026-11-27 12:23: `WinError 5` renaming
    remote_state.tmp was alerted with "Check its entry in secrets/pretenders.json")."""


def replace_retrying(src: Path, dst: Path, pauses=SAVE_RETRIES, sleep=time.sleep) -> None:
    """os.replace, tried again after short pauses while Windows refuses it: a reader (an editor, a virus scanner, a
    backup) holding the target makes the rename fail with `WinError 5` for a moment."""
    for pause in (*pauses, None):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if pause is None:
                raise
            sleep(pause)


def _where(e: BaseException) -> str:
    """The exception with the place it was raised (file:line of the innermost frame): a bare `PermissionError(13,
    'Permission denied')` (foxgame T10, T16) does not say which file."""
    tb = traceback.extract_tb(e.__traceback__)
    if not tb:
        return repr(e)
    f = tb[-1]
    return f"{e!r} at {Path(f.filename).name}:{f.lineno}"


@dataclass
class RemoteOptions:
    transport: str = "folder"
    server: str = ""                    # host:port, for the TCP transport (optional with lobby_game)
    lobby_game: str = ""                # tcp: the game's name on Illwinter's lobby server, in place of server
    lobby_password: str = ""            # tcp: the game's lobby password (else $DOM6_LOBBY_PASSWORD)
    follow_nation: str = ""             # lobby: a nation played from the game client on this machine (mid_ulm).
                                        # The seats wait for its ended turn and write with its computer number
    follow_password: str = ""           # lobby: that nation's password, when it has one
    poll_seconds: float = 300.0         # between looks at the server or the folder
    max_backoff_seconds: float = 3600.0
    submit_margin_minutes: float = 60.0  # this close to the host deadline, submit what the ledger holds
    alert_cmd: str = ""                 # a shell command run on trouble; the text is in $DOMPLAY_ALERT
    serial: int = 0                     # tcp: this installation's serial (0: $DOM6_SERIAL, else the pretender files
                                        # the game wrote on this machine)
    timeout_seconds: float = 60.0       # tcp: how long to wait for the server
    once: bool = False                  # one pass (tests)

    @classmethod
    def from_table(cls, t: dict) -> "RemoteOptions":
        known = set(cls.__dataclass_fields__) - {"once"}
        unknown = set(t) - known
        if unknown:
            raise ValueError(f"unknown [remote] keys {sorted(unknown)}; known: {sorted(known)}")
        o = cls(**t)
        if o.transport not in TRANSPORTS:
            raise ValueError(f"unknown [remote] transport {o.transport!r}; available: {TRANSPORTS}")
        if o.transport == "tcp" and not (o.lobby_game and not o.server):
            host, sep, port = o.server.rpartition(":")
            if not sep or not host or not port.isdigit():
                raise ValueError(f'[remote] transport = "tcp" needs server = "host:port", got {o.server!r}')
        return o


class FolderTransport:
    """The game client downloads the turn file into the game folder and uploads the order file it finds there."""

    def __init__(self, cfg: GameConfig):
        self.cfg = cfg

    def status(self, seat: Seat) -> dict:
        """What is known about the server's side. A folder knows nothing of deadlines or of what was received."""
        return {"time_to_host": None, "received": None}

    def fetch(self, seat: Seat) -> dict:
        """The turn file as it stands in the folder: its turn and turnkey, and whether it is whole."""
        trn = self.cfg.game_dir / f"{seat.nation_file}.trn"
        if not trn.exists():
            return {"exists": False, "complete": False}
        data = trn.read_bytes()
        h = header(trn)
        return {"exists": True, "complete": bool(h) and cks.verify(data), "turn": h.get("turn") if h else None,
                "turnkey": h.get("turnkey") if h else None}

    def submit(self, seat: Seat) -> dict:
        return {"accepted": True, "detail": "the ended order file is in the game folder; the game client uploads it "
                                            "the next time it connects to the server"}


class TcpTransport:
    """The service is the game client: status, turn download and order upload over the server's own protocol.

    One connection per call, closed at once. Nothing is written unless it is whole: a downloaded turn file is
    checked (checksum, nation) before it replaces the one in the game folder."""

    def __init__(self, cfg: GameConfig, opts: RemoteOptions, password_for: Callable[[Seat], str] | None = None):
        from dom_adapter.net import protocol
        self.np = protocol
        self.cfg, self.opts = cfg, opts
        if opts.server:
            host, _, port = opts.server.rpartition(":")
            self.addr = (host, int(port))
        else:
            from dom_adapter.net import lobby
            self.addr = (lobby.HOST, lobby.PORT)
        self.password_for = password_for or self._stored_password
        self.last: dict[str, dict] = {}        # seat -> what the server said last
        self.maps_done = False
        self.waiting_for_human = False
        if opts.lobby_game:
            # a lobby game's order files carry the installation's serial, and the CLI that writes them reads it
            # from $DOM6_SERIAL when the save folder is not the game's own
            serial = self._lobby_serial()
            if serial:
                os.environ.setdefault("DOM6_SERIAL", str(serial))

    def _lobby_serial(self) -> int | None:
        if self.opts.serial:
            return self.opts.serial
        from dom_adapter.fileformat.header import install_serial
        for folder in (self.cfg.save_dir, Path(os.environ.get("APPDATA", "."), "Dominions6", "savedgames")):
            serial, _ = install_serial(folder)
            if serial:
                return serial
        return None

    def _followed_file_is_current(self, v: dict) -> bool:
        f = self.cfg.game_dir / f"{self.opts.follow_nation}.2h"
        h = header(f) if f.exists() else None
        return bool(h) and (h.get("turn"), h.get("turnkey")) == (v["turn"], v["turnkey"])

    def _follow(self, c, st_turn: int, st_key: int) -> bool:
        """The order file the server holds for the nation the human plays in the game client on this machine, put
        into the game folder. The CLI then writes the seats' files with that file's computer number, so the host
        sees one installation (dom_adapter RE_LOG E58, E68). False until the human has ended this turn."""
        from dom_adapter.pretender import find_nation
        nid, _ = find_nation(self.opts.follow_nation)
        if nid is None:
            raise RuntimeError(f"[remote] follow_nation: no nation {self.opts.follow_nation!r}")
        if c.first_status.submitted.get(nid, 0) != 2:
            self.waiting_for_human = True
            return False
        data = c.held_orders(nid, self.opts.follow_password)
        if not data or not cks.verify(data):
            return False
        path = self.cfg.game_dir / f"{self.opts.follow_nation}.2h"
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_bytes(data)
        h = header(tmp)
        if not h or (h.get("turn"), h.get("turnkey")) != (st_turn, st_key) or h.get("nation") != nid:
            tmp.unlink()
            return False
        os.replace(tmp, path)
        self.waiting_for_human = False
        return True

    def _fetch_maps(self, c) -> None:
        """The lobby game's .map files, once: the CLI needs them, the images it does not."""
        if self.maps_done or not self.opts.lobby_game:
            return
        for name, size in c.map_files():
            path = self.cfg.game_dir / name
            if name.lower().endswith(".map") and Path(name).name == name and not (path.exists() and path.stat().st_size == size):
                data = c.download(name)
                path.parent.mkdir(parents=True, exist_ok=True)
                tmp = path.with_name(path.name + ".tmp")
                tmp.write_bytes(data)
                os.replace(tmp, path)
        self.maps_done = True

    def _stored_password(self, seat: Seat) -> str:
        from .design import seat_password
        return seat_password(seat)

    def _client(self):
        if self.opts.lobby_game:
            from dom_adapter.net import lobby
            serial = self._lobby_serial()
            if not serial:
                raise RuntimeError("this installation's serial is not known; set serial = N in [remote] "
                                   "(the lobby wants it; use this installation's own number)")
            return lobby.LobbyClient(self.opts.lobby_game, self.opts.lobby_password or os.environ.get("DOM6_LOBBY_PASSWORD", ""),
                                     serial, host=self.addr[0], port=self.addr[1], timeout=self.opts.timeout_seconds)
        return self.np.Client(self.addr[0], self.addr[1], timeout=self.opts.timeout_seconds)

    def _nation(self, seat: Seat) -> int:
        from dom_adapter.pretender import find_nation
        nid, _ = find_nation(seat.nation_file)
        if nid is None:
            raise RuntimeError(f"no nation for the file name {seat.nation_file!r}")
        return nid

    def _serial(self, fallback: int | None = None, needed: bool = True) -> int | None:
        if self.opts.serial:
            return self.opts.serial
        if fallback:
            return fallback
        from dom_adapter.fileformat.header import install_serial
        serial, why = install_serial(self.cfg.save_dir)
        if serial is None and not needed:
            return None
        if serial is None:
            raise RuntimeError(f"this installation's serial is not known ({why}); set serial = N in [remote]")
        return serial

    def _view(self, seat: Seat, st) -> dict:
        n = self._nation(seat)
        v = {"running": st.running, "over": bool(getattr(st, "over", False)), "turn": st.turn, "turnkey": st.turnkey,
             "in_game": n in st.slots,
             "time_to_host": st.timer_ms / 1000 if st.timer_ms > 0 else None,
             "received": st.submitted.get(n, 0) == 2}
        self.last[seat.nation_file] = v
        return v

    def status(self, seat: Seat) -> dict:
        """The server's side as of the last fetch of this pass (no second connection)."""
        v = self.last.get(seat.nation_file)
        if v is None:
            with self._client() as c:
                v = self._view(seat, c.first_status)
        return {"time_to_host": v["time_to_host"], "received": v["received"]}

    def _local(self, trn: Path) -> dict:
        if not trn.exists():
            return {"exists": False, "complete": False}
        h = header(trn)
        return {"exists": True, "complete": bool(h) and cks.verify(trn.read_bytes()),
                "turn": h.get("turn") if h else None, "turnkey": h.get("turnkey") if h else None}

    def fetch(self, seat: Seat) -> dict:
        """Ask the server which turn it is on; download our turn file when the folder does not hold that turn."""
        trn = self.cfg.game_dir / f"{seat.nation_file}.trn"
        nation = self._nation(seat)
        with self._client() as c:
            v = self._view(seat, c.first_status)
            if not v["in_game"]:
                return {"exists": False, "complete": False, "why": "the server does not list this nation"}
            if not (v["running"] or v["over"]):
                return {"exists": False, "complete": False,
                        "why": f"the server is {self.np.STATE.get(c.first_status.state, 'in state %d' % c.first_status.state)}"}
            self._fetch_maps(c)
            have = self._local(trn)
            if v["over"]:
                # the game has ended (lobby state 4, dom_adapter RE_LOG E82): the victory turn is still handed out.
                # Fetch it like any other so the files tell the winner; nothing is followed or submitted any more
                have = self._download(c, seat, trn, nation, v, have)
                return {**have, "server_over": True}
            if self.opts.follow_nation and not (have["complete"] and (have["turn"], have["turnkey"]) == (v["turn"], v["turnkey"])
                                                and self._followed_file_is_current(v)):
                if not self._follow(c, st_turn=v["turn"], st_key=v["turnkey"]):
                    return {"exists": False, "complete": False}     # the human has not ended this turn yet: wait
            return self._download(c, seat, trn, nation, v, have)

    def _download(self, c, seat: Seat, trn: Path, nation: int, v: dict, have: dict) -> dict:
        """The seat's turn file of the server's turn, unless the folder already holds it."""
        if have["complete"] and (have["turn"], have["turnkey"]) == (v["turn"], v["turnkey"]):
            return have
        serial = self._serial(needed=False)      # a turn file is handed out without the registration
        if serial is not None:
            c.join([nation], serial)
        data = c.fetch(nation, self.password_for(seat))
        if data is None:
            raise PasswordRefused(f"the server refused the turn file of {seat.nation_file}: wrong or missing password")
        if len(data) < 16 or not cks.verify(data):
            raise RuntimeError(f"the downloaded turn file fails its checksum ({len(data)} bytes); the old file is kept")
        trn.parent.mkdir(parents=True, exist_ok=True)
        tmp = trn.with_name(trn.name + ".tmp")
        tmp.write_bytes(data)
        h = header(tmp)
        if not h or h.get("nation") != nation:
            tmp.unlink()
            raise RuntimeError(f"the server sent a file that is not {seat.nation_file}'s turn")
        os.replace(tmp, trn)
        return self._local(trn)

    def submit(self, seat: Seat) -> dict:
        h2 = self.cfg.game_dir / f"{seat.nation_file}.2h"
        data = h2.read_bytes()
        h = header(h2)
        if not h or not cks.verify(data):
            return {"accepted": False, "detail": "the order file is not whole"}
        nation = self._nation(seat)
        with self._client() as c:
            st = c.first_status
            if (st.turn, st.turnkey) != (h.get("turn"), h.get("turnkey")):
                self._view(seat, st)
                return {"accepted": False, "detail": f"the order file is for turn {h.get('turn')}; the server is on "
                                                     f"turn {st.turn}. Nothing was sent"}
            serial = self._serial(needed=False)      # never the order file's own serial (dom_adapter RE_LOG E59)
            if serial is not None:
                c.join([nation], serial)
            taken = c.submit(nation, self.password_for(seat), data)
            after = c.status() if taken else st
        if not taken:
            raise PasswordRefused(f"the server refused the orders of {seat.nation_file}: wrong or missing password")
        hosted = (after.turn, after.turnkey) != (st.turn, st.turnkey)
        v = self._view(seat, after)
        if hosted:
            return {"accepted": True, "detail": f"uploaded; the server hosted at once and is on turn {after.turn}"}
        if not v["received"]:
            return {"accepted": False, "detail": "uploaded, but the server's status does not show the turn as ended"}
        return {"accepted": True, "detail": f"uploaded {len(data)} bytes; the server shows the turn as ended"}


@dataclass
class SeatState:
    turn: int | None = None
    turnkey: int | None = None
    state: str = ""
    failures: int = 0
    last_error: str = ""
    retry_at: float = 0.0
    alerted: bool = False
    updated: str = ""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class LockHeld(RuntimeError):
    pass


@dataclass
class RemoteService:
    cfg: GameConfig
    opts: RemoteOptions
    transport: object = None
    backend_for: Callable[[Seat], object] | None = None
    log_fn: Callable[[str], None] | None = None
    sleep: Callable[[float], None] = time.sleep
    clock: Callable[[], float] = time.time
    stopped: str | None = None
    seats: dict[str, SeatState] = field(default_factory=dict)
    refused: set = field(default_factory=set)       # seats whose password the server refused (alerted once)
    waiting_why: dict = field(default_factory=dict)  # seat -> why the last fetch found no turn (logged on change)
    over: dict | None = None                        # the end of the game, once seen (gameover.detect or the server)
    errors: dict = field(default_factory=dict)      # seat -> [error text, first seen, last logged, times] while it repeats
    previous_end: str = ""                          # how the previous service ended, when it left no stop line

    def __post_init__(self) -> None:
        if self.transport is None:
            self.transport = (TcpTransport(self.cfg, self.opts) if self.opts.transport == "tcp"
                              else FolderTransport(self.cfg))
        d = self.cfg.runs_dir
        self.state_path, self.lock_path = d / "remote_state.json", d / "remote.lock"
        self.events_path, self.status_path = d / "events.log", d / "status.json"
        self._load()

    # ---- files -------------------------------------------------------------------
    def log(self, msg: str) -> None:
        line = f"{_now()}  remote: {msg}"
        self.events_path.parent.mkdir(parents=True, exist_ok=True)
        with self.events_path.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
        if self.log_fn:
            self.log_fn(line)

    def _load(self) -> None:
        try:
            raw = json.loads(self.state_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raw = {}
        self.seats = {k: SeatState(**v) for k, v in raw.items()}

    def _save(self) -> None:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.state_path.with_suffix(".tmp")
        tmp.write_text(json.dumps({k: v.__dict__ for k, v in self.seats.items()}, indent=1), encoding="utf-8")
        replace_retrying(tmp, self.state_path, sleep=self.sleep)
        self.status_path.write_text(json.dumps(
            {"game": self.cfg.name, "mode": "remote", "transport": self.opts.transport, "stopped": self.stopped,
             "seats": [{"file": k, **v.__dict__} for k, v in self.seats.items()], "updated": _now()}, indent=2),
            encoding="utf-8")

    def set(self, key: str, state: str, **changes) -> None:
        s = self.seats[key]
        if s.state != state:
            self.log(f"seat {key} turn {s.turn}: {s.state or 'new'} -> {state}")
        s.state, s.updated = state, _now()
        for k, v in changes.items():
            setattr(s, k, v)
        self._save()

    def alert(self, text: str) -> None:
        self.log(f"ALERT {text}")
        if not self.opts.alert_cmd:
            return
        try:
            subprocess.run(self.opts.alert_cmd, shell=True, timeout=60, check=False,
                           env={**os.environ, "DOMPLAY_ALERT": f"{self.cfg.name}: {text}"})
        except Exception as e:  # noqa: BLE001 - an alert that fails must not stop the service
            self.log(f"alert command failed: {e!r}")

    # ---- one instance ---------------------------------------------------------------
    def acquire_lock(self, force: bool = False) -> None:
        if self.lock_path.exists():
            try:
                held = json.loads(self.lock_path.read_text(encoding="utf-8"))
                age = self.clock() - float(held["beat"])
            except (OSError, ValueError, KeyError, TypeError):
                held, age = {}, LOCK_STALE_SECONDS + 1
            if age < LOCK_STALE_SECONDS and not force:
                raise LockHeld(f"{self.lock_path} is held by another `domplay remote` (last sign of life "
                               f"{age / 60:.0f} min ago). If none is running, start with --break-lock")
            # a clean stop removes the lock: one left behind is a service that was killed, crashed, or lost its
            # machine (foxgame 2026-12-02: Ulm's turn 90 stopped at 03:32 and the next line was a start at 05:11)
            beat = held.get("beat")
            when = datetime.fromtimestamp(float(beat), timezone.utc).isoformat(timespec="seconds") if beat else "unknown"
            busy = [f"{k} turn {v.turn} ({v.state})" for k, v in self.seats.items() if v.state in ("playing", "played")]
            self.previous_end = (f"the previous service (pid {held.get('pid', '?')}) ended without a stop line: it was "
                                 f"killed, crashed or its machine went down; last sign of life {when}"
                                 + (f"; in progress then: {', '.join(busy)}" if busy else ""))
        self.beat()

    def beat(self) -> None:
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        self.lock_path.write_text(json.dumps({"pid": os.getpid(), "beat": self.clock()}), encoding="utf-8")

    def release_lock(self) -> None:
        try:
            self.lock_path.unlink()
        except OSError:
            pass

    # ---- one seat ----------------------------------------------------------------------
    def _tool(self, seat: Seat) -> DomTool:
        return DomTool(self.cfg.name, seat.nation_file, self.cfg.save_dir, allow_unconfirmed=seat.allow_unconfirmed)

    def _ledger_orders(self, seat: Seat) -> int:
        r = self._tool(seat).run_harness("orders", "list")
        if not r.ok or not isinstance(r.data, dict) or r.data.get("stale"):
            return 0
        return len([o for o in r.data.get("orders") or [] if o.get("kind") != "end_turn"])

    def _write_ended(self, seat: Seat) -> bool:
        """The order file rebuilt from the ledger and ended. True when the file on disk is this turn's and ended."""
        tool = self._tool(seat)
        if not seat_status(self.cfg.game_dir, seat.nation_file)["fresh"]:
            tool.run_harness("init", "--force")
        led = tool.run_harness("orders", "list")
        has_end = led.ok and isinstance(led.data, dict) and not led.data.get("stale") and any(
            o.get("kind") == "end_turn" for o in led.data.get("orders") or [])
        if not has_end:
            tool.run_harness("order", "end_turn")
        w = tool.run_harness("write")
        if not w.ok:
            self.log(f"seat {seat.nation_file}: write failed: {(w.error or {}).get('code')} {(w.error or {}).get('message')}")
        return bool(seat_status(self.cfg.game_dir, seat.nation_file)["ended"])

    def step_seat(self, seat: Seat) -> str:
        """Move one seat as far as it goes now. Returns what happened: waiting | played | submitted | idle | failed."""
        key = seat.nation_file
        f = self.transport.fetch(seat)
        why = f.get("why") or ""
        if why != self.waiting_why.get(key, ""):
            # a wait that is never logged looks like a hung service (foxgame T101: the server said "over" for hours)
            self.log(f"seat {key}: waiting: {why}" if why else f"seat {key}: the server has a turn again")
            self.waiting_why[key] = why
        if not f.get("exists"):
            return "waiting"
        if not f.get("complete"):
            self.log(f"seat {key}: the turn file is not whole yet; waiting")
            return "waiting"
        s = self.seats.setdefault(key, SeatState())
        if (s.turn, s.turnkey) != (f["turn"], f["turnkey"]):
            if s.state == "playing":
                self.log(f"seat {key}: turn {f['turn']} arrived while turn {s.turn} was unfinished; turn {s.turn} is dropped")
            self.seats[key] = s = SeatState(turn=f["turn"], turnkey=f["turnkey"])
            self.set(key, "fetched")
            # a server sends the victory turn like any other: look before a seat is started on a finished game
            if self.check_game_end():
                self.set(key, "game_over")
                return "stopped"
            if not f.get("server_over"):
                self._check_refused_orders(seat)
        if f.get("server_over"):
            return self._server_over(seat)
        srv = self.transport.status(seat)
        left = srv.get("time_to_host")
        if s.state in ("fetched", "playing"):
            late = left is not None and left < self.opts.submit_margin_minutes * 60
            # a seat waiting for its provider's window has no failure counted, but the host does not wait for it
            limited = s.last_error.startswith(("usage limit", "deadline")) and self.clock() < s.retry_at
            if late and (s.failures or limited):
                return self._deadline(seat, left)
            if self.clock() < s.retry_at:
                return "waiting"
            return self._play(seat)
        if s.state == "played":
            return self._submit(seat)
        if s.state == "submitted":
            if srv.get("received") in (True, None):       # None: this transport cannot ask
                self.set(key, "acknowledged")
                return "submitted"
            return self._submit(seat)
        return "idle"

    def _server_over(self, seat: Seat) -> str:
        """The server says the game has ended and the seat's last turn file is in the folder. The files name the
        winner (`check_game_end`); when they do not, the server's word stops the service all the same."""
        key = seat.nation_file
        if not self.stopped and not self.check_game_end():
            self.stopped = "game_over"
            self.over = gameover.write_marker(self.cfg.runs_dir, {"winner": None, "name": None, "source": "server"},
                                              self.seats[key].turn)
            self.alert(f"GAME OVER: the server says the game has ended (turn {self.seats[key].turn}); "
                       "the turn files name no winner")
        self.set(key, "game_over")
        return "stopped"

    def _last_turns(self, seats: list[Seat]) -> None:
        """The game has ended: the other seats' last turn files are downloaded too (the review wants every seat's
        victory turn); nothing is played or submitted."""
        for seat in seats:
            key = seat.nation_file
            try:
                f = self.transport.fetch(seat)
            except Exception as e:  # noqa: BLE001 - the game is over; a missing last turn is only logged
                self.log(f"seat {key}: the last turn was not fetched: {e!r}")
                continue
            if not (f.get("exists") and f.get("complete")):
                continue
            s = self.seats.setdefault(key, SeatState())
            if (s.turn, s.turnkey) != (f["turn"], f["turnkey"]):
                self.seats[key] = SeatState(turn=f["turn"], turnkey=f["turnkey"])
                self.set(key, "fetched")
            self.set(key, "game_over")

    def _finish(self, seats: list[Seat]) -> None:
        """The game is won: every seat's last turn file is fetched, then each seat reads it and writes its final
        notes (no orders; once per seat, a restart skips the seats that have)."""
        self._last_turns(seats)
        over = self.over or gameover.read_marker(self.cfg.runs_dir) or {"winner": None, "name": None}
        turns = {self.seats[s.nation_file].turn for s in self.cfg.llm_seats() if s.nation_file in self.seats}
        turn = over.get("turn") if over.get("turn") is not None else (max(t for t in turns if t is not None)
                                                                       if any(t is not None for t in turns) else None)
        gameover.play_final_turns(self.cfg, self.cfg.llm_seats(), over, turn, self.log, backend_for=self.backend_for)

    def _check_refused_orders(self, seat: Seat) -> None:
        """The host's word that last turn's orders were thrown away. A server gives no other sign: the upload is
        taken and shown as ended (dom_adapter RE_LOG E58)."""
        r = self._tool(seat).run_harness("show", "messages")
        if not r.ok or not isinstance(r.data, dict):
            return
        for m in r.data.get("messages") or []:
            text = str(m.get("text") or "")
            if m.get("kind") == "proclamation" and "CD key violation" in text:
                self.alert(f"seat {seat.nation_file}: the host did not carry out last turn's orders: {text[:300]} "
                           "Another seat of this game is written with the same serial from another folder or "
                           "machine: give this service its own serial (DOM6_SERIAL)")

    def _play(self, seat: Seat) -> str:
        key = seat.nation_file
        s = self.seats[key]
        self.set(key, "playing")
        self.beat()
        try:
            kw = {"backend": self.backend_for(seat)} if self.backend_for else {}
            rep = play_turn(self.cfg, seat, force=True, **kw)
        except UsageLimitReached as e:      # not the seat's fault: wait for the window, no failure counted
            wait = max(60.0, (e.resets_at or self.clock() + 900) - self.clock())
            self.set(key, "playing", retry_at=self.clock() + wait, last_error=f"usage limit: {e}")
            self.log(f"seat {key} turn {s.turn}: usage limit; next try in {wait / 60:.0f} min")
            return "failed"
        except Exception as e:  # noqa: BLE001 - the service survives a failed turn
            return self._failed(seat, _where(e) if isinstance(e, OSError) else repr(e))
        if rep.outcome == "game_over":      # the CLI refused the turn: the game ended; not a failed turn
            self.set(key, "game_over", failures=0, last_error="", retry_at=0.0)
            if not self.check_game_end():
                self.stopped = "game_over"
                self.alert("GAME OVER: the CLI refuses orders for this turn (GAME_OVER)")
            return "stopped"
        if not (rep.wrote and rep.ended):
            return self._failed(seat, f"the turn ended as {rep.outcome} without an ended order file")
        self.set(key, "played", failures=0, last_error="", retry_at=0.0, alerted=False)
        return self._submit(seat)

    def _failed(self, seat: Seat, error: str) -> str:
        key = seat.nation_file
        s = self.seats[key]
        n = s.failures + 1
        wait = min(self.opts.max_backoff_seconds, 60.0 * 2 ** (n - 1))
        self.set(key, "playing", failures=n, last_error=error, retry_at=self.clock() + wait)
        self.log(f"seat {key} turn {s.turn}: FAILED ({n} in a row) {error}; next try in {wait / 60:.0f} min. "
                 "Nothing was submitted")
        if not s.alerted:
            self.alert(f"seat {key} turn {s.turn} failed: {error}. The service keeps trying and submits nothing "
                       "until a turn is played")
            self.set(key, "playing", alerted=True)
        return "failed"

    def _deadline(self, seat: Seat, left: float) -> str:
        """The host runs soon and the turn is not played: submit what the ledger holds, or say so."""
        key = seat.nation_file
        s = self.seats[key]
        n = self._ledger_orders(seat)
        if n == 0:
            if not s.last_error.startswith("deadline"):
                self.alert(f"seat {key} turn {s.turn}: {left / 60:.0f} min to the host and no orders recorded; "
                           "nothing is submitted (the turn goes stale unless it is played in time)")
                self.set(key, s.state, last_error="deadline: no orders to submit")
            return "failed"
        if not self._write_ended(seat):
            self.alert(f"seat {key} turn {s.turn}: {left / 60:.0f} min to the host; the {n} recorded orders could not be written")
            return "failed"
        self.alert(f"seat {key} turn {s.turn}: {left / 60:.0f} min to the host; submitting the {n} orders recorded "
                   "before the failure (a partial turn)")
        self.set(key, "played")
        return self._submit(seat)

    def _submit(self, seat: Seat) -> str:
        key = seat.nation_file
        s = self.seats[key]
        if not seat_status(self.cfg.game_dir, key)["ended"]:
            # something replaced the order file (the game client opening the turn does): the turn is not replayed
            self.log(f"seat {key} turn {s.turn}: the order file on disk is not the ended one; rewriting it from the ledger")
            if not self._write_ended(seat):
                self.alert(f"seat {key} turn {s.turn}: the played turn's order file could not be restored")
                return "failed"
        r = self.transport.submit(seat)
        if not r.get("accepted"):
            self.log(f"seat {key} turn {s.turn}: submit not accepted: {r.get('detail')}")
            return "failed"
        self.set(key, "submitted")
        self.log(f"seat {key} turn {s.turn}: {r.get('detail') or 'submitted'}")
        return "submitted"

    # ---- the loop -------------------------------------------------------------------------
    def check_game_end(self) -> bool:
        try:
            st = game_status(self.cfg)
        except Exception as e:  # noqa: BLE001 - a turn file being replaced; look again next pass
            self.log(f"game status not readable now: {e!r}")
            return False
        over = gameover.detect(self.cfg.runs_dir, st)
        if over:
            rec = gameover.write_marker(self.cfg.runs_dir, over, st.get("turn"))
            self.stopped, self.over = "game_over", rec
            self.alert(f"GAME OVER: {gameover.describe(rec)}")
            return True
        seats = self.cfg.llm_seats()
        if seats and all(s.nation_file in gameover.defeated_files(st) for s in seats):
            self.stopped = "seats_defeated"
            self.alert("every seat of this service is defeated; nothing left to play")
            return True
        return False

    def step(self) -> list[str]:
        self.beat()
        if any(header(self.cfg.game_dir / f"{s.nation_file}.trn") for s in self.cfg.llm_seats()) and self.check_game_end():
            self._finish(self.cfg.llm_seats())
            self._save()
            return ["stopped"]
        out = []
        seats = self.cfg.llm_seats()
        for i, seat in enumerate(seats):
            try:
                out.append(self.step_seat(seat))
                self.refused.discard(seat.nation_file)
                if self.stopped:
                    if self.stopped == "game_over":
                        self._finish(seats[i + 1:])
                    self._save()
                    return ["stopped"]
            except PasswordRefused as e:     # the password: no retry will fix it, the operator must
                self.log(f"seat {seat.nation_file}: {e}")
                if seat.nation_file not in self.refused:
                    self.refused.add(seat.nation_file)
                    self.alert(f"seat {seat.nation_file}: {e}. Check its entry in secrets/pretenders.json")
                out.append("failed")
                continue
            except Exception as e:  # noqa: BLE001 - transport and file errors: log, look again next pass
                self._repeat_error(seat.nation_file, _where(e) if isinstance(e, OSError) else repr(e))
                out.append("failed")
                continue
            self._error_cleared(seat.nation_file)
        return out

    def _repeat_error(self, key: str, text: str) -> None:
        """An error of a pass: logged the first time, then at most hourly while the same one repeats (foxgame
        2026-11-27: "the lobby lists no game named 'foxgame'" every 2 minutes for 70 minutes, twice a pass)."""
        now = self.clock()
        e = self.errors.get(key)
        if e is None or e[0] != text:
            if e is not None:
                self._error_cleared(key)
            self.errors[key] = [text, now, now, 1]
            self.log(f"seat {key}: {text}")
            return
        e[3] += 1
        if now - e[2] >= REPEAT_LOG_SECONDS:
            e[2] = now
            self.log(f"seat {key}: still {text} ({e[3]} passes since "
                     f"{datetime.fromtimestamp(e[1], timezone.utc).isoformat(timespec='minutes')})")

    def _error_cleared(self, key: str) -> None:
        e = self.errors.pop(key, None)
        if e is not None and e[3] > 1:
            self.log(f"seat {key}: cleared after {e[3]} passes ({(self.clock() - e[1]) / 60:.0f} min): {e[0]}")

    def run(self) -> str | None:
        """The loop. Every start and every stop is a line in events.log, with the reason; a stop the process cannot
        log (killed, power lost) is named by the next start (acquire_lock)."""
        self.log(f"service start: game {self.cfg.name}, transport {self.opts.transport}, "
                 f"poll {self.opts.poll_seconds:.0f}s, seats {[s.nation_file for s in self.cfg.llm_seats()]}, "
                 f"pid {os.getpid()}")
        if self.previous_end:
            self.log(self.previous_end)
            self.previous_end = ""
        why = "crashed"
        try:
            while self.stopped is None:
                results = self.step()
                if self.opts.once:
                    break
                if "played" in results or "submitted" in results:
                    continue                      # look again at once: another seat or the next state may be ready
                self.sleep(self.opts.poll_seconds)
            why = self.stopped or "one pass done (--once)"
        except KeyboardInterrupt:
            why = "Ctrl-C (a turn in progress is replayed on the next start; a played turn is not)"
            raise
        except SystemExit as e:
            why = f"exit {e.code}"
            raise
        except BaseException as e:
            why = f"crashed: {_where(e)}"
            raise
        finally:
            self.log(f"service stop: {why}")
            self.release_lock()

    def log_hard_stops(self) -> None:
        """Log the stops that skip `finally`: the console window closed, Ctrl-Break, logoff or shutdown (Windows
        ends the process a few seconds after these), SIGTERM / SIGHUP elsewhere. Ctrl-C stays with Python's
        KeyboardInterrupt (run() logs it). Called by `domplay remote`, never by tests."""
        if os.name == "nt":
            try:
                import ctypes
                from ctypes import wintypes
                names = {1: "Ctrl-Break", 2: "the console window was closed", 5: "logoff", 6: "system shutdown"}

                def handler(ctrl: int) -> bool:
                    if ctrl in names:
                        try:
                            self.log(f"service stop: {names[ctrl]} (a turn in progress is replayed on the next start)")
                        except Exception:  # noqa: BLE001
                            pass
                    return False             # the next handler (Python's, the default) does what it always did

                self._ctrl_handler = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.DWORD)(handler)
                ctypes.windll.kernel32.SetConsoleCtrlHandler(self._ctrl_handler, True)
            except Exception as e:  # noqa: BLE001 - without it a closed window is named by the next start
                self.log(f"console stop handler not installed: {e!r}")
            return
        for sig in (getattr(signal, "SIGTERM", None), getattr(signal, "SIGHUP", None)):
            if sig is None:
                continue

            def stop(signum, frame):  # noqa: ARG001
                raise SystemExit(f"signal {signal.Signals(signum).name}")
            signal.signal(sig, stop)
        return self.stopped
