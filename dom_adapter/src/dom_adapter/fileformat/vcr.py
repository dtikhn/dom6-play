"""The battle's replay data: the state before the battle, read as a view (RE_LOG E28).

A battle in the turn file is not a recording: it is the state the battle starts from plus a seed, and the
game re-plays it (plans/7. 2026-11-09. Battle replay research.md). The state uses the game's own record
formats. From the end of the blob backwards:

  checksums     N x i32: the setup checksum, then one per 1000 ticks of battle
  count         u16 N
  constants     2 x i32 (225546, 88288 in every battle seen)
  per commander i32 -1, i32 0|1, then (i32 commander number, bytes, 0xff) until i32 -1: empty in most battles,
                one entry for each commander in some (meaning not known)
  enchantments  the enchantment list of fileformat/turnlog.py, usually empty (cc35 t24: Astral Projection)
  commanders    the commander list of fileformat/commander.py (name, items, gems, script, battle orders)
  units         the unit list of fileformat/unit.py: every unit and commander of both armies
  ...           the province's land record, game info, kingdom records, "Spellbooks": not mapped

Province defence is not here: the host creates it when the battle starts (the battle summary lists it).

The unit list is found by scanning: the first offset where a unit list parses, a commander list follows it
directly, every commander's unit is in the unit list, and the rest is exactly the tail above, to the last
byte. `fileformat/turnlog.py` keeps the blob as it is, so reading it here cannot disturb the byte-exact
round trip.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass

from ..binio.cursor import Reader
from ..binio.tree import Record
from .commander import CommanderFormatError, parse_commanders
from .turnlog import parse_enchantments
from .unit import UNIT_RECORD_SIZE, UnitFormatError, parse_units

TAIL_CONST = 8          # two i32, the same in every battle seen (225546, 88288)
MAX_EXTRA = 10_000
END_BYTE = bytes([0xFF])
MAX_KEY = 1_000_000
MAX_NAME = 80


@dataclass
class Setup:
    units: Record
    commanders: Record
    enchantments: Record
    commander_extra: dict[int, bytes]
    checksums: list[int]
    units_offset: int
    commanders_offset: int
    tail_offset: int

    @property
    def ticks(self) -> int:
        """Length of the battle in ticks, to the last thousand."""
        return max(0, len(self.checksums) - 1) * 1000


def _tail(blob: bytes, pos: int) -> tuple[Record, dict[int, bytes], list[int]] | None:
    """(enchantments, per-commander bytes, checksums) when `pos` starts the tail described in the module text and
    the tail runs exactly to the end of the blob."""
    r = Reader(blob)
    r.pos = pos
    try:
        ench = parse_enchantments(r)
        if r.i32() != -1:
            return None
        r.i32()                                  # 0, or 1 when the list below has entries
        extra: dict[int, bytes] = {}
        for _ in range(MAX_EXTRA):
            k = r.i32()
            if k == -1:
                break
            end = blob.index(END_BYTE, r.pos)
            extra[k] = blob[r.pos:end]
            r.pos = end + 1
        else:
            return None
    except Exception:  # noqa: BLE001 - TurnLogError or any reader error: not the tail
        return None
    at = r.pos + TAIL_CONST
    if at + 2 > len(blob):
        return None
    n = struct.unpack_from("<H", blob, at)[0]
    if at + 2 + 4 * n != len(blob):
        return None
    return ench, extra, list(struct.unpack_from(f"<{n}i", blob, at + 2))


def decode_setup(blob: bytes) -> Setup | None:
    """The armies before the battle, or None when the blob does not have the expected shape."""
    blob = bytes(blob)
    last = len(blob) - UNIT_RECORD_SIZE - 4
    for off in range(0, max(0, last)):
        k = struct.unpack_from("<i", blob, off)[0]
        if not 0 <= k < MAX_KEY:
            continue
        k2 = struct.unpack_from("<i", blob, off + UNIT_RECORD_SIZE)[0]
        if not (k2 > k or k2 == -1):
            continue
        r = Reader(blob)
        r.pos = off
        try:
            units = parse_units(r)
            com_off = r.pos
            commanders = parse_commanders(r)
        except (UnitFormatError, CommanderFormatError, struct.error, IndexError, ValueError, EOFError):
            continue
        except Exception:  # noqa: BLE001 - any reader error means "not here"
            continue
        tail = _tail(blob, r.pos)
        if tail is None:
            continue
        # a chance fit a few records early is ruled out by the links: every commander is one of the units
        keys = {u.key for u in units.records("unit")}
        coms = commanders.records("commander")
        if not coms or any(c.get("unit_id") not in keys or len(c.get("name") or "") > MAX_NAME for c in coms):
            continue
        return Setup(units=units, commanders=commanders, enchantments=tail[0], commander_extra=tail[1], checksums=tail[2], units_offset=off,
                     commanders_offset=com_off, tail_offset=r.pos)
    return None
