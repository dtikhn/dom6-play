"""`dom net ...`: talk to a Dominions server over TCP (plans/18 package A1, docs/RE_LOG.md E57).

Used only for a game that lives on a server. Nothing here touches a local game: the commands read and write
the files they are pointed at and nothing else. The password comes from an environment variable or a file,
never from the command line, and is never printed.
"""
from __future__ import annotations

import os
from pathlib import Path

from ..binio import checksum as cks
from ..binio.cursor import Reader
from ..fileformat import header as HD
from ..net import lobby as LB
from ..net import protocol as NP
from ..staticdata.loader import STATIC
from .output import CliError, emit

NET_EXIT = 7      # the server could not be reached or did not answer as expected: try again later


def _fail(e: NP.NetError) -> CliError:
    hint = {"NET_UNREACHABLE": "the server is down or the address is wrong; try again later",
            "NET_TIMEOUT": "the server may be hosting; try again later",
            "NET_LOST": "try again later",
            "NET_PROTOCOL": "the server answered in a way the 6.37 capture did not show; keep the message"}.get(e.code, "")
    code = {"BAD_PASSWORD": 2, "NO_SUCH_GAME": 3, "LOBBY_REFUSED": 5, "SERIAL_UNKNOWN": 4}.get(e.code, NET_EXIT)
    return CliError(e.code, str(e), hint=hint, exit_code=code)


def _address(args) -> tuple[str, int]:
    text = args.server
    if not text and getattr(args, "lobby", None):
        return LB.HOST, LB.PORT
    if not text:
        raise CliError("USAGE", "give --server host:port, or --lobby GAME for a game on Illwinter's lobby", exit_code=2)
    host, sep, port = text.rpartition(":")
    if not sep or not host or not port.isdigit():
        raise CliError("USAGE", f"--server is host:port, got {text!r}", exit_code=2)
    return host, int(port)


def _open(args):
    """The client for the game the arguments name: a game server (--server) or a lobby game (--lobby)."""
    host, port = _address(args)
    if not getattr(args, "lobby", None):
        return NP.Client(host, port, timeout=args.timeout)
    from ..pretender import read_password_source
    try:
        lobby_pw = read_password_source(args.lobby_password_env, args.lobby_password_file) or ""
    except (ValueError, OSError) as e:
        raise CliError("BAD_PASSWORD", str(e), exit_code=2) from e
    serial = _serial(args, needed=False)
    if serial is None:
        raise CliError("SERIAL_UNKNOWN", "the lobby wants the installation's serial and it is not known",
                       hint="--serial N, or set DOM6_SERIAL: the serial in the header of an order or pretender file "
                            "the game on this machine wrote. Use this installation's own number only", exit_code=4)
    return LB.LobbyClient(args.lobby, lobby_pw, serial, host=host, port=port, timeout=args.timeout)


def _started(st, over_ok: bool = False) -> None:
    """The game is running. A game that is over (lobby state 4, E82) passes when `over_ok`: its last turn's files
    are still handed out."""
    if st.over:
        if over_ok:
            return
        raise CliError("GAME_OVER", f"{st.name} is over: nothing more is hosted",
                       hint="`dom net fetch` still downloads the last turn; `dom game status` names the winner", exit_code=NET_EXIT)
    if st.state == 3:
        raise CliError("NET_HOSTING", f"{st.name} is hosting the next turn", hint="try again in a minute", exit_code=NET_EXIT)
    if not st.running:
        raise CliError("GAME_NOT_STARTED", f"{st.name} is still waiting for pretenders", exit_code=NET_EXIT)


def _password(args) -> str:
    from ..pretender import read_password_source
    try:
        pw = read_password_source(getattr(args, "password_env", None), getattr(args, "password_file", None))
    except (ValueError, OSError) as e:
        raise CliError("BAD_PASSWORD", str(e), hint="--password-env NAME reads it from that environment variable, "
                                                    "--password-file PATH from the file's first line", exit_code=2) from e
    return pw or ""


def _nation(text) -> int:
    from ..pretender import find_nation
    nid, cands = find_nation(text)
    if nid is None:
        raise CliError("NOT_FOUND", f"no nation {text!r}", hint="an id, a file name (mid_ulm) or 'MA Ulm'"
                       + (f"; several match: {cands}" if cands else ""), exit_code=3)
    return nid


def _file_base(nation: int) -> str:
    r = STATIC.nations.get(nation) or {}
    return r.get("file_name_base") or f"nation_{nation}"


def _status_data(st: NP.Status) -> dict:
    nations = []
    for n in sorted(st.slots):
        slot = st.slots[n]
        if slot == 3:          # the game's own slots (0-4 after the first hosting); not players
            continue
        r = STATIC.nations.get(n) or {}
        nations.append({"nation": n, "name": r.get("name"), "file": r.get("file_name_base"),
                        "controller": NP.SLOT.get(slot, f"code {slot}"),
                        "orders": NP.SUBMITTED.get(st.submitted.get(n, 0), f"code {st.submitted.get(n)}"),
                        "connected": bool(st.connected.get(n))})
    out = {"game": st.name, "state": NP.STATE.get(st.state, f"code {st.state}"),
           "turn": st.turn if st.turn >= 0 else None, "turnkey": st.turnkey if st.running or st.over else None,
           "timer_ms": st.timer_ms if st.timer_ms > 0 else None, "nations": nations}
    waiting = [x["name"] or x["nation"] for x in nations if x["controller"] == "human" and x["orders"] != "ended"]
    if st.running:
        out["waiting_for"] = waiting
    if st.over:
        out["note"] = ("the game is over; the last turn's files can still be fetched (`dom net fetch`), and "
                       "`dom game status` names the winner from them")
    return out


def _status_text(d: dict) -> str:
    head = f"{d['game']}: {d['state']}" + (f", turn {d['turn']} (key {d['turnkey']})" if d["turn"] is not None else "")
    if d.get("timer_ms"):
        head += f", timer {d['timer_ms'] / 1000:.0f} s"
    lines = [head]
    for x in d["nations"]:
        lines.append(f"  {x['nation']:>3} {x['name'] or '?':<14} {x['controller']:<8} orders {x['orders']:<10}"
                     + (" connected" if x["connected"] else ""))
    if d.get("waiting_for"):
        lines.append("waiting for: " + ", ".join(str(w) for w in d["waiting_for"]))
    return "\n".join(lines) + "\n"


def cmd_status(args) -> int:
    try:
        with _open(args) as c:
            st = c.first_status
    except NP.NetError as e:
        raise _fail(e) from e
    d = _status_data(st)
    emit("net status", d, pretty=args.pretty, pretty_text=_status_text(d))
    return 0


def _header(data: bytes):
    try:
        return HD.parse_header(Reader(data))
    except Exception as e:      # noqa: BLE001  any parse failure means the bytes are not a game file
        raise CliError("BAD_FILE", f"not a game file: {e}", exit_code=4) from e


def _write_whole(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)
    if path.read_bytes() != data:
        raise CliError("WRITE_FAILED", f"{path} does not hold what was written", exit_code=4)


def _serial(args, fallback: int | None = None, needed: bool = True) -> int | None:
    if getattr(args, "serial", None) is not None:
        return args.serial
    if fallback is not None:
        return fallback
    save_dir = Path(os.environ.get("DOM6_SAVE") or Path(os.environ.get("APPDATA", "."), "Dominions6", "savedgames"))
    serial, _ = HD.install_serial(save_dir)
    if serial is None and not needed:
        return None
    if serial is None:
        raise CliError("SERIAL_UNKNOWN", "the installation's serial is not known",
                       hint="--serial N, or set DOM6_SERIAL; it is the serial in the header of any order or "
                            "pretender file the game on this machine wrote (`dom re header <file>`)", exit_code=4)
    return serial


def cmd_fetch(args) -> int:
    """Download the nation's turn file into a folder, whole or not at all."""
    nation = _nation(args.nation)
    password = _password(args)
    out_dir = Path(args.out)
    path = out_dir / f"{_file_base(nation)}.trn"
    serial = _serial(args, needed=False)     # the server hands out a turn file without the registration (E58)
    try:
        with _open(args) as c:
            st = c.first_status
            _started(st, over_ok=True)
            if nation not in st.slots:
                raise CliError("NOT_IN_GAME", f"nation {nation} is not in {st.name}", exit_code=3)
            if args.if_newer and path.exists():
                old = _header(path.read_bytes())
                if cks.verify(path.read_bytes()) and (old.get("turn"), old.get("turnkey")) == (st.turn, st.turnkey):
                    emit("net fetch", {"game": st.name, "nation": nation, "turn": st.turn, "turnkey": st.turnkey,
                                       "file": str(path), "fetched": False, "reason": "the file is this turn's"},
                         pretty=args.pretty)
                    return 0
            if serial is not None:
                c.join([nation], serial)
            data = c.fetch(nation, password)
    except NP.NetError as e:
        raise _fail(e) from e
    if data is None:
        raise CliError("WRONG_PASSWORD", f"the server refused the turn file of nation {nation}",
                       hint="the password is wrong, or missing for a protected nation", exit_code=5)
    if len(data) < 16 or not cks.verify(data):
        raise CliError("TRN_INCOMPLETE", f"the downloaded file fails its checksum ({len(data)} bytes)",
                       hint="fetch it again", exit_code=6)
    h = _header(data)
    if h.get("nation") != nation:
        raise CliError("NET_PROTOCOL", f"asked for nation {nation}, got the file of nation {h.get('nation')}", exit_code=NET_EXIT)
    _write_whole(path, data)
    warnings = []
    if (h.get("turn"), h.get("turnkey")) != (st.turn, st.turnkey):
        warnings.append({"code": "TURN_MOVED", "message": f"the status said turn {st.turn}, the file is turn {h.get('turn')}",
                         "hint": "the server hosted in between; the file is the newer one"})
    emit("net fetch", {"game": st.name, "nation": nation, "turn": h.get("turn"), "turnkey": h.get("turnkey"),
                       "file": str(path), "bytes": len(data), "fetched": True}, warnings=warnings, pretty=args.pretty)
    return 0


def cmd_submit(args) -> int:
    """Upload an order file and confirm from the status that the server counts it."""
    path = Path(args.file)
    if not path.exists():
        raise CliError("FILE_NOT_FOUND", f"no file {path}", exit_code=4)
    data = path.read_bytes()
    if len(data) < 16 or not cks.verify(data):
        raise CliError("BAD_FILE", f"{path.name} fails its checksum", hint="write it again with `dom write`", exit_code=4)
    h = _header(data)
    if h.get("file_type") != 0 or (h.get("turn") or 0) < 1:
        raise CliError("BAD_FILE", f"{path.name} is not an order file of a started game", exit_code=4)
    nation, turn, turnkey = h.get("nation"), h.get("turn"), h.get("turnkey")
    ended = h.get("status") == 0
    password = _password(args)
    try:
        with _open(args) as c:
            st = c.first_status
            _started(st)
            if (turn, turnkey) != (st.turn, st.turnkey):
                raise CliError("STALE_ORDERS", f"{path.name} is for turn {turn} (key {turnkey}); the server is on turn "
                               f"{st.turn} (key {st.turnkey})",
                               hint="the server takes such a file and ignores it; fetch the new turn and play it", exit_code=5)
            # the registration must be the installation's own number: the server drops a connection that
            # registers with one it does not find valid (E59). The order file's header serial is not it.
            serial = _serial(args, needed=False)
            if serial is not None:
                c.join([nation], serial)
            taken = c.submit(nation, password, data)
            after = c.status() if taken else st
    except NP.NetError as e:
        raise _fail(e) from e
    if not taken:
        raise CliError("ORDERS_REFUSED", f"the server refused the orders of nation {nation}",
                       hint="the password is wrong, or the nation is not a player of this game", exit_code=5)
    seen = after.submitted.get(nation, 0)
    want = 2 if ended else 1
    out = {"game": after.name, "nation": nation, "turn": turn, "turnkey": turnkey, "bytes": len(data),
           "turn_ended": ended, "server_shows": NP.SUBMITTED.get(seen, f"code {seen}"), "acknowledged": seen == want}
    warnings = []
    if after.state == 3 or (after.turn, after.turnkey) != (turn, turnkey):
        out["acknowledged"] = ended          # every player had ended: the server hosted at once
        out["hosted"] = True
        out["server_turn"] = after.turn if after.turn >= 0 else None
    elif seen != want:
        warnings.append({"code": "NOT_ACKNOWLEDGED", "message": f"the server took the file but shows orders "
                         f"'{out['server_shows']}' for nation {nation}", "hint": "`dom net status` again, then submit again"})
    if not ended:
        warnings.append({"code": "TURN_NOT_ENDED", "message": "the file is an unfinished turn; the server will wait for the nation",
                         "hint": "`dom write` without --unfinished ends the turn"})
    emit("net submit", out, warnings=warnings, pretty=args.pretty)
    return 0


def cmd_pretender(args) -> int:
    """Upload a pretender file to a game that waits for pretenders."""
    if getattr(args, "lobby", None):
        raise CliError("NOT_SUPPORTED", "uploading a pretender to a lobby game is not built",
                       hint="put the file into savedgames/newlords and upload it from the game", exit_code=2)
    host, port = _address(args)
    path = Path(args.file)
    if not path.exists():
        raise CliError("FILE_NOT_FOUND", f"no file {path}", exit_code=4)
    data = path.read_bytes()
    if len(data) < 16 or not cks.verify(data):
        raise CliError("BAD_FILE", f"{path.name} fails its checksum", exit_code=4)
    h = _header(data)
    if h.get("file_type") != 0 or h.get("turn") != 0:
        raise CliError("BAD_FILE", f"{path.name} is not a pretender file", exit_code=4)
    nation = h.get("nation")
    try:
        with NP.Client(host, port, timeout=args.timeout) as c:
            st = c.first_status
            if st.running:
                raise CliError("GAME_STARTED", f"{st.name} has started; pretenders can no longer be uploaded", exit_code=5)
            if st.slots.get(nation) and not args.replace:
                raise CliError("SLOT_TAKEN", f"nation {nation} already has a pretender in {st.name}",
                               hint="--replace uploads over it (the game lets anyone do that before the start)", exit_code=5)
            c.send(b"\x11")
            c.expect(0x12)
            c.upload_pretender(nation, data)
            after = c.status()
    except NP.NetError as e:
        raise _fail(e) from e
    ok = bool(after.slots.get(nation))
    if not ok:
        raise CliError("PRETENDER_REFUSED", f"the server does not show nation {nation} after the upload",
                       hint="wrong era for this game, or the file is not a legal design", exit_code=5)
    emit("net pretender", {"game": after.name, "nation": nation, "bytes": len(data), "uploaded": True,
                           "password_set": bool(h.get("password"))}, pretty=args.pretty)
    return 0


def cmd_maps(args) -> int:
    """Download the map files of a lobby game into a folder (files already there with the right size are kept)."""
    if not getattr(args, "lobby", None):
        raise CliError("NOT_SUPPORTED", "`dom net maps` works for a lobby game (--lobby GAME) only",
                       hint="for a game server, copy the map files from the game client's folder", exit_code=2)
    out_dir = Path(args.out)
    done = []
    try:
        with _open(args) as c:
            for name, size in c.map_files():
                if Path(name).name != name:
                    raise CliError("NET_PROTOCOL", f"refusing the file name {name!r}", exit_code=NET_EXIT)
                path = out_dir / name
                big = not name.lower().endswith(".map")
                if path.exists() and path.stat().st_size == size:
                    done.append({"file": name, "bytes": size, "fetched": False})
                elif big and not args.images:
                    done.append({"file": name, "bytes": size, "fetched": False, "reason": "an image; --images fetches it"})
                else:
                    data = c.download(name)
                    _write_whole(path, data)
                    done.append({"file": name, "bytes": len(data), "fetched": True})
    except NP.NetError as e:
        raise _fail(e) from e
    emit("net maps", {"game": args.lobby, "folder": str(out_dir), "files": done}, pretty=args.pretty)
    return 0


def register(sub) -> None:
    p = sub.add_parser("net", help="a game on a server: status, download the turn, upload orders (TCP)")
    s = p.add_subparsers(dest="net_cmd", required=True)

    def common(q, password=True):
        q.add_argument("--server", help="host:port of a game server (with --lobby: of the lobby, default Illwinter's)")
        q.add_argument("--lobby", metavar="GAME", help="a game on Illwinter's lobby server, by its name there")
        q.add_argument("--lobby-password-env", help="environment variable that holds the game's lobby password")
        q.add_argument("--lobby-password-file", help="file whose first line is the game's lobby password")
        if not password:
            q.add_argument("--serial", type=int, help="the installation's serial (the lobby wants it)")
        q.add_argument("--timeout", type=float, default=30.0, help="seconds to wait for the server (default 30)")
        if password:
            q.add_argument("--password-env", help="environment variable that holds the nation's password")
            q.add_argument("--password-file", help="file whose first line is the nation's password")
            q.add_argument("--serial", type=int, help="the installation's serial (default: $DOM6_SERIAL, else read "
                                                      "from the game's own files on this machine)")

    q = s.add_parser("status", help="turn number, turn key, timer and who has sent orders")
    common(q, password=False)
    q.set_defaults(func=cmd_status)
    q = s.add_parser("fetch", help="download a nation's turn file")
    common(q)
    q.add_argument("--nation", required=True, help="id, file name (mid_ulm) or 'MA Ulm'")
    q.add_argument("--out", required=True, help="folder to put <nation>.trn in")
    q.add_argument("--if-newer", action="store_true", help="skip the download when the folder holds this turn's file")
    q.set_defaults(func=cmd_fetch)
    q = s.add_parser("submit", help="upload an order file (.2h) and check the server counts it")
    common(q)
    q.add_argument("--file", required=True, help="the order file")
    q.set_defaults(func=cmd_submit)
    q = s.add_parser("maps", help="download the map files of a lobby game")
    common(q, password=False)
    q.add_argument("--out", required=True, help="the game folder")
    q.add_argument("--images", action="store_true", help="also the map images (.d6m, tens of MB; the CLI does not need them)")
    q.set_defaults(func=cmd_maps)
    q = s.add_parser("pretender", help="upload a pretender file before the game starts")
    common(q, password=False)
    q.add_argument("--file", required=True, help="the pretender file")
    q.add_argument("--replace", action="store_true", help="upload even when the nation already has a pretender")
    q.set_defaults(func=cmd_pretender)
