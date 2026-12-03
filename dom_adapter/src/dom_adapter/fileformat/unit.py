"""Unit records: TerminatedVec<i32 unit number, 169-byte payload, -1>.

Record size 173 bytes including the key (matches dom6-ai-assistant and
Strafespey's "173-byte combatant records"). Verified structurally on all 638
turn files: keys strictly increase and the list ends with -1
(docs/RE_LOG.md E7). Payload fields are carved out progressively.

Payload layout so far (offsets relative to the key):
   4  u64         afflictions: bit mask, the bits of staticdata/vanilla/afflictions.csv (hypothesis, E27)
  12  bytes[3]    unknown (0 so far)
  15  u8          status: 0x02 prophet (hypothesis, E18)
  21  u8          status: 0x04 pretender (hypothesis, E18)
  23  u8          flags: 0x80 conservative gem usage (E12)
  28  i32         squad id, -1 when not in a squad (E12)
  32  u16         unit type id (monster number)
  34  i16         hp
  36  i16         location (province)
  38  i16         home province
  40  ...         unknown
  62  i16         age
  64  i16         owner nation
  66  i32         -1 (commander link? see 2h "warband")
  81  i32         mount link: -1 a unit on its own, -2 a rider (it has a mount or co-rider), else the unit number
                  of the rider this record is the mount or co-rider of (plan 21: 8223 linked records in 474 turn
                  files, every one pointing at a -2 record)
"""
from __future__ import annotations

from ..binio.cursor import Reader
from ..binio.fields import F, parse_table
from ..binio.tree import Blob, Field, Record, STATUS_CONFIRMED, STATUS_HYPOTHESIS, STATUS_UNKNOWN

UNIT_RECORD_SIZE = 173
U = STATUS_UNKNOWN
H = STATUS_HYPOTHESIS
C = STATUS_CONFIRMED
FLAG_CONSERVATIVE_GEMS = 0x80
STATUS15_PROPHET = 0x02
STATUS21_PRETENDER = 0x04

PAYLOAD = [
    F("afflictions", "u64", H, "+4 affliction bit mask (E27: feeble minded 0x2000000 appears with the astral-cord message)"),
    F("unk_12", "bytes", U, size=3),
    F("status15", "u8", H, "+15 bit 0x02 prophet (E18: only the prophet Aviklava has it; buffs_1 'Prophet')"),
    F("unk_16", "bytes", U, size=5),
    F("status21", "u8", H, "+21 bit 0x04 pretender (E18: every pretender has it; buffs_2 'Pretender')"),
    F("unk_22", "u8", U),
    F("flags", "u8", H, "+23 bit 0x80 = conservative gem usage"),
    F("unk_24", "bytes", U, size=4),
    F("squad", "i32", C, "+28 squad id (see commander squad slots); -1 = none"),
    F("type", "u16", H, "monster number"),
    F("hp", "i16", H, "+34"),
    F("location", "i16", H, "+36 province; negative when not on the map"),
    F("home", "i16", H, "+38 home province"),
    F("unk_40", "bytes", U, size=22),
    F("age", "i16", H, "+62"),
    F("nation", "i16", H, "+64 owner nation"),
    F("unk_66", "i32", U, "-1 so far"),
    F("unk_70", "bytes", U, size=11),
    F("mount_link", "i32", H, "+81 -1 alone, -2 rider, else the rider's unit number (a mount or co-rider)"),
]


class UnitFormatError(Exception):
    pass


def parse_unit(r: Reader, key: int) -> Record:
    off = r.pos
    end = off + UNIT_RECORD_SIZE - 4
    ch = parse_table(r, PAYLOAD)
    if r.pos > end:
        raise UnitFormatError(f"unit {key}: payload table exceeds record size")
    ch.append(Blob(offset=r.pos, data=bytes(r.buf[r.pos:end]), name="unparsed"))
    r.pos = end
    return Record(offset=off, kind="unit", key=key, children=ch)


def parse_units(r: Reader) -> Record:
    rec = Record(offset=r.pos, kind="units")
    last = -1
    while True:
        koff = r.pos
        k = r.i32()
        if k == -1:
            rec.children.append(Field(offset=koff, name="end", codec="i32", value=-1))
            return rec
        if k <= last or koff + UNIT_RECORD_SIZE > len(r.buf):
            raise UnitFormatError(f"unit list broken at {koff:#x}: key {k} after {last}")
        u = parse_unit(r, k)
        u.children.insert(0, Field(offset=koff, name="id", codec="i32", value=k))
        u.offset = koff
        rec.children.append(u)
        last = k
