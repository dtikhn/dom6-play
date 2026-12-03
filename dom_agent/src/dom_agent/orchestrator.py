"""`domplay run`: the service that plays every LLM seat whenever a turn is open,
and (mode 2) hosts the next turn itself.

It acts only on what is missing, so stopping and restarting it is safe: a seat
whose .2h is fresh and ended for the current turn is skipped; an interrupted
turn is replayed from scratch (`force`), because a half-played ledger is worth
nothing.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from . import gameover, mods
from .backend import UsageLimitReached
from .config import GameConfig, Seat
from .domtool import run_dom
from .operator_inbox import OperatorInbox
from .player import AlreadyPlayed, play_turn
from .review import snapshot_dir, snapshot_turn


@dataclass
class RunOptions:
    host: str = "gui"            # gui: wait for the turn to advance | headless: run `dom game host` ourselves
    turns: int | None = None     # stop after this many hosted turns (headless)
    until_turn: int | None = None  # stop (without hosting) once the game is at this turn and every seat has played it
    wait_on_limit: bool = False  # on a provider usage limit, sleep until the window resets instead of stopping
    host_busy_retries: int = 40  # Dominions6.exe already running (GUI, another host, another tool's --verify): retry
    host_busy_seconds: float = 15.0
    poll_seconds: float = 5.0
    max_failures: int = 3        # consecutive failed agent turns per seat before the seat is ended without orders
    once: bool = False           # one pass, no waiting
    verify_first: bool = False
    directive: str = ""          # `run --say`: posted once to every LLM seat's operator inbox at the start
    accept_mod_change: bool = False  # host although a mod file changed after the seats wrote this turn's orders


@dataclass
class RunState:
    turn: int | None = None
    hosted: int = 0
    failures: dict[str, int] = field(default_factory=dict)
    stopped: str | None = None
    resets_at: float | None = None   # usage limit: when the provider window resets (Unix time)


def _dom(cfg: GameConfig, *argv: str) -> dict:
    code, out, err, _ = run_dom(list(argv), cfg.save_dir)
    try:
        return json.loads(out.strip().splitlines()[-1])
    except Exception:  # noqa: BLE001
        return {"ok": False, "error": {"code": "CLI_ERROR", "message": (err or out)[-1000:]}, "exit_code": code}


def game_status(cfg: GameConfig) -> dict:
    env = _dom(cfg, "game", "status", cfg.name, "--save-dir", str(cfg.save_dir))
    if not env.get("ok"):
        raise RuntimeError(f"dom game status failed: {env.get('error')}")
    return env["data"]


class Orchestrator:
    def __init__(self, cfg: GameConfig, opts: RunOptions, log: Callable[[str], None] | None = None,
                 backend_for: Callable[[Seat], object] | None = None, host_fn: Callable[[], dict] | None = None,
                 fingerprint_fn: Callable[[], dict] | None = None):
        self.cfg = cfg
        self.opts = opts
        self.state = RunState()
        self.backend_for = backend_for
        self.host_fn = host_fn or self._host
        self.fingerprint_fn = fingerprint_fn or (lambda: mods.fingerprint(cfg.mods))
        self._log = log or (lambda s: None)
        self._sleep = time.sleep
        self.events_path = cfg.runs_dir / "events.log"
        self.status_path = cfg.runs_dir / "status.json"

    # ---- logging -----------------------------------------------------------
    def log(self, msg: str) -> None:
        line = f"{datetime.now(timezone.utc).isoformat(timespec='seconds')}  {msg}"
        self.events_path.parent.mkdir(parents=True, exist_ok=True)
        with self.events_path.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
        self._log(line)

    def write_status(self, st: dict, note: str) -> None:
        self.status_path.parent.mkdir(parents=True, exist_ok=True)
        self.status_path.write_text(json.dumps({"game": self.cfg.name, "turn": st.get("turn"), "note": note,
                                                "hosted_by_service": self.state.hosted,
                                                "seats": [{k: n[k] for k in ("file", "turn", "fresh", "ended")} for n in st["nations"]],
                                                "updated": datetime.now(timezone.utc).isoformat(timespec="seconds")},
                                               indent=2), encoding="utf-8")

    # ---- mod files -----------------------------------------------------------
    def check_mods(self, turn: int) -> bool:
        """False (the service stops) when a mod file changed after the seats started writing this turn's orders: the
        host would read their spell and unit ids with the new numbering (hellenika2 T23: three rituals refused as
        other spells and a cheat warning). runs/<game>/mods_seen.json keeps the files' sha256 per turn."""
        if not self.cfg.mods:
            return True
        now = self.fingerprint_fn()
        path = self.cfg.runs_dir / "mods_seen.json"
        try:
            rec = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            rec = None
        changed = sorted(m for m in now if rec and (rec.get("mods") or {}).get(m) != now[m])
        if rec and rec.get("turn") == turn and changed:
            if not self.opts.accept_mod_change:
                self.log(f"MOD CHANGED during turn {turn}: {', '.join(changed)} differs from the file the seats read "
                         f"when they wrote this turn's orders; their spell and unit ids may now name other entries. "
                         f"Replay the seats (`domplay turn --game {self.cfg.name} --force`) or restart with "
                         f"`--accept-mod-change` to host anyway")
                self.state.stopped = "mod_changed"
                return False
            self.log(f"mod change during turn {turn} accepted by the operator: {', '.join(changed)}")
            self.opts.accept_mod_change = False
        elif rec and changed:
            self.log(f"mod file changed since turn {rec.get('turn')}: {', '.join(changed)}; the seats read the new data")
        if rec is None or rec.get("turn") != turn or changed:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"turn": turn, "mods": now, "updated": datetime.now(timezone.utc).isoformat(
                timespec="seconds")}, indent=2), encoding="utf-8")
        return True

    # ---- one pass ------------------------------------------------------------
    def seats_to_play(self, st: dict) -> list[Seat]:
        by_file = {n["file"]: n for n in st["nations"]}
        defeated = gameover.defeated_files(st)
        out = []
        for seat in self.cfg.llm_seats():
            n = by_file.get(seat.nation_file)
            if n is None:
                self.log(f"seat {seat.nation_file}: no turn file in the game folder; skipped")
                continue
            if seat.nation_file in defeated:
                continue
            if n["fresh"] and n["ended"]:
                continue
            out.append(seat)
        return out

    def play_seat(self, seat: Seat, turn: int) -> bool:
        key = seat.nation_file
        if self.state.failures.get(key, 0) >= self.opts.max_failures:
            self.log(f"seat {key}: {self.opts.max_failures} failures in a row; ending its turn without orders")
            env = _dom(self.cfg, "init", "--game", self.cfg.name, "--nation-file", key, "--force", "--end-turn")
            self.state.failures[key] = 0
            return env.get("ok", False)
        try:
            kw = {"backend": self.backend_for(seat)} if self.backend_for else {}
            rep = play_turn(self.cfg, seat, directive=self.opts.directive, force=True, **kw)
        except AlreadyPlayed:
            return True
        except UsageLimitReached as e:   # not the seat's fault: stop (or wait) without counting a failure
            self.log(f"seat {key} turn {turn}: USAGE LIMIT {e}")
            self.state.stopped = "usage_limit"
            self.state.resets_at = e.resets_at
            return False
        except Exception as e:  # noqa: BLE001 - the service survives a failed turn
            self.state.failures[key] = self.state.failures.get(key, 0) + 1
            self.log(f"seat {key} turn {turn}: ERROR {e!r} (failure {self.state.failures[key]})")
            return False
        cost = f" ${rep.cost:.3f}" if rep.cost else ""
        if rep.credits is not None:
            left = ", ".join(f"{k} {v}" for k, v in (rep.credits_left or {}).items())
            cost += f" {rep.credits:.0f} credits" + (f" (left: {left})" if left else "")
        self.log(f"seat {key} turn {turn}: {rep.outcome}, {rep.tool_calls} calls, {rep.seconds}s{cost}, ended={rep.ended}")
        if rep.ended:
            self.state.failures[key] = 0
            return True
        self.state.failures[key] = self.state.failures.get(key, 0) + 1
        return False

    def _host(self) -> dict:
        argv = ["game", "host", self.cfg.name, "--save-dir", str(self.cfg.save_dir),
                "--log", str(self.cfg.runs_dir / f"host_t{self.state.turn}.log")]
        if self.opts.verify_first:
            argv.append("--verify-first")
        return _dom(self.cfg, *argv)

    def host(self, st: dict) -> bool:
        self.log(f"hosting turn {st['turn']}")
        env = self.host_fn()
        for attempt in range(1, self.opts.host_busy_retries + 1):
            if (env.get("error") or {}).get("code") != "GAME_RUNNING":
                break
            self.log(f"Dominions6.exe is busy (another process); retry {attempt}/{self.opts.host_busy_retries} "
                     f"in {self.opts.host_busy_seconds:.0f}s")
            self._sleep(self.opts.host_busy_seconds)
            env = self.host_fn()
        data = env.get("data") or {}
        if not env.get("ok") or not data.get("ok"):
            self.log(f"HOST FAILED: {env.get('error') or data}")
            self.state.stopped = "host_failed"
            return False
        self.state.hosted += 1
        # only what concerns the LLM seats is listed; the AI nations' rejections are counted (host.json keeps all)
        ours = {s.nation_file for s in self.cfg.llm_seats()}
        rej = data.get("rejected_orders") or []
        rej_ours = [r for r in rej if any(c.get("file") in ours for c in r.get("candidates") or [])]
        recs = data.get("illegal_recruits") or []
        recs_ours = [d for d in recs if d.get("file") in ours]
        cheats = data.get("cheat_warnings") or []
        self.log(f"hosted: turn {data.get('turn_before')} -> {data.get('turn_after')}, rejected orders: {len(rej_ours)} ours, "
                 f"{len(rej) - len(rej_ours)} others; dropped recruits: {len(recs_ours)} ours, {len(recs) - len(recs_ours)} "
                 f"others; stale {data.get('stale_names')}, cheat warnings {len(cheats)}")
        for r in rej_ours:
            cands = "; ".join(f"{c.get('file')} cnr {c.get('cnr')} wrote {c.get('written')}"
                              for c in r.get("candidates") or [] if c.get("file") in ours)
            self.log(f"  rejected: {r.get('who')} order {r.get('order')} ({r.get('kind')}) in province {r.get('lnr')}: {cands}")
        for d in recs_ours:
            self.log(f"  recruit dropped: {d.get('file')} {d.get('name')} in province {d.get('province')} (wrote {d.get('written')})")
        for c in cheats:
            self.log(f"  CHEAT WARNING (writer accounting differs from the host): {c.get('who')} gold {c.get('gold')} "
                     f"gems {c.get('gems')} items {c.get('items')}")
        if data.get("turn_before") is not None:
            d = snapshot_dir(self.cfg, data["turn_before"])
            d.mkdir(parents=True, exist_ok=True)
            (d / "host.json").write_text(json.dumps({k: v for k, v in data.items() if k != "log"}, indent=2, default=str), encoding="utf-8")
        over = gameover.from_host_result(data) or gameover.victory_in_host_log(
            self.cfg.runs_dir / f"host_t{self.state.turn}.log")
        if over:
            self.stop_game_over(over, data.get("turn_after"))
        return True

    # ---- the end of the game ---------------------------------------------------
    def stop_game_over(self, over: dict, turn: int | None) -> None:
        """The game is won: note it (marker, events.log, status.json) and stop. No seat plays the turn after it."""
        rec = gameover.write_marker(self.cfg.runs_dir, over, turn)
        self.log(f"GAME OVER: {gameover.describe(rec)}; seen in {rec.get('source')}; the game stands at turn {turn}. "
                 "No further turn is played or hosted")
        self.state.stopped = "game_over"
        self.status_path.parent.mkdir(parents=True, exist_ok=True)
        self.status_path.write_text(json.dumps({"game": self.cfg.name, "turn": turn, "note": "game over",
                                                "winner": rec.get("winner"), "winner_name": rec.get("name"),
                                                "hosted_by_service": self.state.hosted,
                                                "updated": datetime.now(timezone.utc).isoformat(timespec="seconds")},
                                               indent=2), encoding="utf-8")
        # one last look: each seat reads the victory turn and writes its final notes (no orders, once per seat)
        gameover.play_final_turns(self.cfg, self.cfg.llm_seats(), rec, turn, self.log, backend_for=self.backend_for)

    def check_game_end(self, st: dict) -> bool:
        over = gameover.detect(self.cfg.runs_dir, st)
        if over:
            self.stop_game_over(over, st.get("turn"))
            return True
        seats = self.cfg.llm_seats()
        if seats and all(s.nation_file in gameover.defeated_files(st) for s in seats):
            self.log(f"every LLM seat is defeated ({[s.nation_file for s in seats]}); nothing left to play")
            self.state.stopped = "seats_defeated"
            self.write_status(st, "every LLM seat is defeated")
            return True
        return False

    def step(self) -> str:
        """One pass. Returns 'played', 'hosted', 'waiting', 'idle' or 'stopped'."""
        st = game_status(self.cfg)
        turn = st["turn"]
        if self.state.turn is not None and turn != self.state.turn:
            self.log(f"turn advanced {self.state.turn} -> {turn}")
        self.state.turn = turn
        if self.check_game_end(st):
            return "stopped"
        todo = self.seats_to_play(st)
        if todo:
            if not self.check_mods(turn):
                return "stopped"
            for seat in todo:
                self.play_seat(seat, turn)
                if self.state.stopped:
                    return "stopped"
                # a human may have pressed End Turn meanwhile; re-read before the next seat
                st2 = game_status(self.cfg)
                if st2["turn"] != turn:
                    self.log("turn advanced while playing; the remaining seats play the new turn")
                    return "played"
            st = game_status(self.cfg)
            done = not self.seats_to_play(st)
            if done:
                snapshot_turn(self.cfg, turn, note="all agent seats ended; orders written")
            self.write_status(st, "agent seats done" if done else "some agent seats failed")
            return "played"
        if self.opts.host == "headless":
            if self.opts.turns is not None and self.state.hosted >= self.opts.turns:
                self.state.stopped = "turn_limit"
                return "stopped"
            if self.opts.until_turn is not None and turn >= self.opts.until_turn:
                self.state.stopped = "turn_limit"
                return "stopped"
            humans_open = [n["file"] for n in st["nations"]
                           if n.get("controller") in (None, "human") and not n["ended"]
                           and n["file"] not in {s.nation_file for s in self.cfg.llm_seats()}]
            if humans_open:
                self.write_status(st, f"waiting for {humans_open} to end turn")
                return "waiting"
            if not self.check_mods(turn):
                return "stopped"
            ok = self.host(st)
            return "hosted" if ok else "stopped"
        self.write_status(st, f"turn {turn}: all agent seats done, your move")
        return "idle"

    def wait_for_reset(self, sleep: Callable[[float], None] = time.sleep) -> None:
        now = time.time()
        until = (self.state.resets_at or now + 1800) + 120   # a little after the reset, or 30 min when unknown
        when = datetime.fromtimestamp(until).strftime("%Y-%m-%d %H:%M")
        self.log(f"usage limit: waiting until {when} ({(until - now) / 60:.0f} min), then resuming")
        if self.status_path.parent.exists():
            self.status_path.write_text(json.dumps({"game": self.cfg.name, "turn": self.state.turn,
                                                    "note": f"usage limit; resuming at {when}"}, indent=2), encoding="utf-8")
        sleep(max(0.0, until - now))
        self.state.stopped = None
        self.state.resets_at = None

    def post_directive(self) -> None:
        """`run --say`: the text goes once into every LLM seat's operator inbox (delivered with its next turn), not into
        every turn message of the run. Later messages: `domplay say`, read at each turn without a restart."""
        if not self.opts.directive.strip():
            return
        for seat in self.cfg.llm_seats():
            OperatorInbox(self.cfg.runs_dir / seat.nation_file).add(self.opts.directive, turn=self.state.turn)
        self.log(f"operator message posted to {[s.nation_file for s in self.cfg.llm_seats()]}: {self.opts.directive[:80]!r}")
        self.opts.directive = ""

    def run(self) -> RunState:
        self.log(f"service start: game {self.cfg.name}, host={self.opts.host}, seats {[s.nation_file for s in self.cfg.llm_seats()]}")
        self.post_directive()
        while True:
            outcome = self.step()
            if self.state.stopped == "usage_limit" and self.opts.wait_on_limit:
                self.wait_for_reset()
                continue
            if outcome == "stopped" or self.state.stopped:
                self.log(f"service stop: {self.state.stopped}")
                return self.state
            if self.opts.once and outcome in ("idle", "waiting"):
                return self.state
            if outcome in ("idle", "waiting"):
                time.sleep(self.opts.poll_seconds)
