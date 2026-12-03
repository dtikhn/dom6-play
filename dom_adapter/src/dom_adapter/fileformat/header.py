"""Common file header of .trn / .2h / pretender / ftherlnd files.

Layout (verified on all local fixtures, docs/RE_LOG.md E2):
  magic 01 02 04 'D' 'O' 'M'
  u32 serial       (0x186a0 in all local files except the LADEr trn: 0x67)
  u32 version      (638 for game 6.37; 621..624 for 2024 saves)
  i32 turn         (0 for pretender files)
  u32 file_type    (1 = trn/ftherlnd, 0 = 2h/pretender)
  u32 gamenbr      (0xffffffff for pretender files)
  i32 nation       (-1 for ftherlnd)
  i32 status
  u32 compnbr      (non-zero only in .2h of started games: 0x4796, 0x7209)
  xstr game_name   ('srvgame_<name>' in trn of network games, 'newlords' for pretenders)
  secret password
  secret master_password
  u32 turnkey
  u32 sentinel     = 0x3102
"""
from __future__ import annotations

from ..binio.cursor import Reader
from ..binio.fields import F, parse_table
from ..binio.tree import Record

MAGIC = b"\x01\x02\x04DOM"
SENTINEL = 0x3102

HEADER_TABLE = [
    F("magic", "bytes", size=6),
    F("serial", "u32", note="called serial by --verify; the installation's registration (the host logs serial ^ 0x64 as 'reg nbr'); 0x186a0 in all local files but the LADEr trn"),
    F("version", "u32"),
    F("turn", "i32"),
    F("file_type", "u32"),
    F("gamenbr", "u32", note="game id; 0xffffffff for pretender files"),
    F("nation", "i32"),
    F("status", "i32"),
    F("compnbr", "u32", note="reported by --verify; non-zero in .2h files of started games"),
    F("game_name", "xstr"),
    F("password", "secret"),
    F("master_password", "secret"),
    F("turnkey", "u32"),
    F("sentinel", "u32"),
]


class HeaderError(Exception):
    pass


def parse_header(r: Reader) -> Record:
    off = r.pos
    if bytes(r.buf[off:off + 6]) != MAGIC:
        raise HeaderError(f"bad magic {bytes(r.buf[off:off+6])!r}")
    rec = Record(offset=off, kind="header", children=parse_table(r, HEADER_TABLE))
    if rec.get("sentinel") != SENTINEL:
        raise HeaderError(f"bad header sentinel {rec.get('sentinel'):#x}")
    return rec


def file_kind(h: Record) -> str:
    ft, turn, nation = h.get("file_type"), h.get("turn"), h.get("nation")
    if ft == 0:
        return "pretender" if turn == 0 else "2h"
    if ft == 1:
        return "ftherlnd" if nation == -1 else "trn"
    raise HeaderError(f"unknown file_type {ft}")


def nation_serial(serial: int, nation: int) -> int:
    """A per-nation serial for order files the CLI writes (docs/RE_LOG.md E19).

    The host treats two fresh order files with the same serial as one CD key used on two
    installations ("reg nbr violation", "CD key violation ... Your orders have not been executed")
    and drops the later nation's orders. Every file from one installation carries the same serial,
    so two seats played from one machine (LLM vs LLM, or the GUI against an LLM) collide unless
    the CLI's files differ. Another value was accepted by --verify and the host.
    """
    return (serial + nation) & 0xFFFFFFFF


def serial_in_use(h2_path, nation: int) -> int | None:
    """The serial this nation's order files already carry (`<nation>.2h`, `.2h.orig`, `.2h.bak`, any turn), or None.

    The host remembers which serial a nation submitted with: a later file with another serial is "used on multiple
    installations (Arcoscephale and Arcoscephale)" and every order in it is dropped (RE_LOG E30: ea_diff_game, GUI
    files with the install serial, then CLI files with the per-nation serial). So a file the CLI writes keeps the
    serial the nation already uses; `nation_serial` is only for a nation's first file."""
    from pathlib import Path
    from ..binio.cursor import Reader
    base = Path(h2_path)
    for p in (base, base.with_suffix(".2h.orig"), base.with_suffix(".2h.bak")):
        try:
            h = parse_header(Reader(p.read_bytes()))
        except Exception:  # noqa: BLE001 - missing or unreadable: try the next
            continue
        if h.get("nation") == nation and h.get("serial"):
            return h.get("serial")
    return None


NETWORK_PREFIX = "srvgame_"


def is_network_game(trn_header: Record) -> bool:
    """A turn file handed out by a game server (`--tcpserver`, the lobby): its game name carries the prefix."""
    return str(trn_header.get("game_name") or "").startswith(NETWORK_PREFIX)


DUMMY_SERIAL = 100000
"""The header serial of the pretender templates (`pretender/templates/*.2h`) and the test fixtures: nobody's
installation. Real serials come from the CD key and the Illwinter server checks them (RE_LOG E58), so the repo
carries none. `dom pretender build` keeps the template's, so `install_serial` must not count it."""


def install_serial(save_dir) -> tuple[int | None, str]:
    """The serial of this installation for a network game's first order file, and where it was found.

    In a network game the turn file carries the server's serial (103 in the LADEr and dom6ea_ files) while the
    game's own order files carry the installation's (100000 there), so the turn file cannot supply it. Sources in
    order: $DOM6_SERIAL; the pretender files the game wrote into `<save dir>/newlords` (the most common serial).
    (None, reason) when neither gives one."""
    import os
    from collections import Counter
    from pathlib import Path
    from ..binio.cursor import Reader
    env = os.environ.get("DOM6_SERIAL", "").strip()
    if env:
        try:
            return int(env, 0), "$DOM6_SERIAL"
        except ValueError:
            return None, f"$DOM6_SERIAL is not a number: {env!r}"
    seen: Counter = Counter()
    for p in sorted(Path(save_dir, "newlords").glob("*.2h")):
        try:
            h = parse_header(Reader(p.read_bytes()))
        except Exception:  # noqa: BLE001 - not a pretender file
            continue
        if h.get("serial") and h.get("serial") != DUMMY_SERIAL:   # pretenders the CLI built carry the dummy
            seen[h.get("serial")] += 1
    if seen:
        return seen.most_common(1)[0][0], f"pretender files in {Path(save_dir, 'newlords')}"
    return None, f"no $DOM6_SERIAL and no pretender files in {Path(save_dir, 'newlords')}"


def shared_compnbr(h2_path, nation: int, serial: int, turn: int) -> int | None:
    """The compnbr of another nation's order file of this turn in the same game folder that carries the same
    serial, or None. The host takes files with one serial and different compnbrs for one CD key on several
    installations and drops the later nation's orders (RE_LOG E19, E30: same serial with the same compnbr ran,
    with different ones did not)."""
    from pathlib import Path
    from ..binio.cursor import Reader
    base = Path(h2_path)
    for p in sorted(base.parent.glob("*.2h")):
        if p.resolve() == base.resolve():
            continue
        try:
            h = parse_header(Reader(p.read_bytes()))
        except Exception:  # noqa: BLE001
            continue
        if h.get("nation") != nation and h.get("serial") == serial and h.get("turn") == turn and h.get("compnbr"):
            return h.get("compnbr")
    return None
