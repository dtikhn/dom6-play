"""Diplomatic actions queued in a .2h, after the commander list.

TerminatedVec<i32 index, (i16 nation, u8 kind, i32 value, secret text), -1>.
Kinds (docs/RE_LOG.md E12): 0 message (text), 1 gold gift (value), 2 item
gift (value = item id), 4 non-aggression proposal (text), 10 + path gem gift
(value = amount; path 0 fire .. 8 blood). The file then ends with 5 constant
bytes before the checksum.
"""
from __future__ import annotations

from ..binio.cursor import Reader
from ..binio.tree import Field, Record, STATUS_CONFIRMED, STATUS_HYPOTHESIS

C = STATUS_CONFIRMED
H = STATUS_HYPOTHESIS
KIND_MESSAGE = 0
KIND_GOLD = 1
KIND_ITEM = 2
KIND_WAR = 3          # dom6-ai-assistant's 6.35 table; host-executed in foxgame T32/T85 (countdown -3..-1, E86)
KIND_NAP = 4
KIND_NAP_ACCEPT = 5   # same source; executed by the host (E22)
KIND_NAP_DECLINE = 6  # same source; executed by the host (E22)
KIND_GEMS_BASE = 10


class DiplomacyFormatError(Exception):
    pass


def parse_diplomacy(r: Reader) -> Record:
    rec = Record(offset=r.pos, kind="diplomacy")
    n = 0
    while True:
        koff = r.pos
        k = r.i32()
        if k == -1:
            rec.children.append(Field(offset=koff, name="end", codec="i32", value=-1))
            return rec
        if k != n or k > 1000:
            raise DiplomacyFormatError(f"diplomacy list broken at {koff:#x}: index {k}")
        n += 1
        act = Record(offset=koff, kind="action", key=k)
        act.children.append(Field(offset=koff, name="index", codec="i32", value=k))
        act.children.append(Field(offset=r.pos, name="nation", codec="i16", value=r.i16(), status=C))
        act.children.append(Field(offset=r.pos, name="kind", codec="u8", value=r.u8(), status=C))
        act.children.append(Field(offset=r.pos, name="value", codec="i32", value=r.i32(), status=C))
        act.children.append(Field(offset=r.pos, name="text", codec="secret", value=r.secret(), status=C))
        rec.children.append(act)
