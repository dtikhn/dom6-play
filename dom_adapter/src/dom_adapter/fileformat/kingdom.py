"""Nation ("kingdom") records: TerminatedVec<i32 key, Kingdom, -1>.

Layout ported from blitzserver/serde_dom5 kingdom.rs (Dominions 6 struct)
and checked on version 638 files; semantics from controlled GUI diffs
(docs/RE_LOG.md E12). Offsets are relative to the start sentinel:

  +0     i16        sentinel 0x3102
  +2     i32        gold treasury
  +6     6 x i16    unk (nation id at +8, capital province at +14)
  +18    i16        controller (1 human, 2 AI, 3 special, -1/-2 defeated)
  +20    i16        unk
  +22    i32 n, n x i16   lab items (n = 252 observed; -1 = empty slot)
  then   9 x i16, 16 x i16, i32, i16
  then   20 x i16   mercenary bids: bid[10] then province[10], slot = company index in the turn file's
                    list, bid 0 = none, the province stays after a cancel (GUI E30)
  then   xstr       pretender name
  then   10 x i8, 162 x i8, i16
  then   i32 n, then three arrays of n x i16 (n = 500 observed)
  then   i32        turn unfinished flag (1 while open, 0 after End Turn)
  then   10 x i8
  then   10 x i32   gem treasury F A W E S D N G B, then one more i32
  then   3 x (u8 field_size, i8 len [i16 escape], len*field_size bytes)
  then   i16        end sentinel 0x2286
"""
from __future__ import annotations

from ..binio.cursor import Reader
from ..binio.fields import F, parse_table
from ..binio.tree import Blob, Field, Record, STATUS_CONFIRMED, STATUS_HYPOTHESIS, STATUS_UNKNOWN

KINGDOM_START = 0x3102
KINGDOM_END = 0x2286
U = STATUS_UNKNOWN
H = STATUS_HYPOTHESIS
C = STATUS_CONFIRMED
GEM_PATHS = ("fire", "air", "water", "earth", "astral", "death", "nature", "glamour", "blood")
PATH_NAMES = GEM_PATHS + ("holy",)                 # path index 0..9 as the data tables use it
PATH_LETTERS = dict(zip("FAWESDNGBH", PATH_NAMES))  # single-letter path columns (items, units)
MERC_SLOTS = 10

HEAD = [
    F("sentinel", "i16"),
    F("gold", "i32", C, "+2 gold treasury"),
    F("unk_6", "i16", U), F("nation_id", "i16", H), F("unk_10", "i16", U),
    F("unk_12", "i16", U), F("capital", "i16", H, "+14 capital province"), F("unk_16", "i16", U, "equals nation id"),
    F("controller", "i16", H, "1 human, 2 AI, 3 special, -1/-2 defeated"),
    F("unk_20", "i16", U),
]
# unk_a8: throne points the nation has claimed; only the file's own nation is filled (E42: ulm60 0 > 1 > 2 > 3, each one
# turn after a claim_throne order that held)
AFTER_LAB = [F(f"unk_a{i}", "i16", U) for i in range(9)] + [F(f"unk_b{i}", "i16", U) for i in range(16)] + [
    F("unk_c", "i32", U, "0x1377d-like; next squad id?"), F("unk_d", "i16", U)]
AFTER_NAME = [F("god_paths", "bytes", H, "own pretender's path levels F A W E S D N G B H as designed; zeros for other nations (E45)", size=10), F("unk_f", "bytes", U, size=162), F("unk_g", "i16", U)]
AFTER_ARRAYS = [F("unfinished", "i32", C, "1 until End Turn"), F("unk_h", "bytes", U, size=10)]


class KingdomFormatError(Exception):
    pass


def _i16_list(r: Reader, kind: str, n: int, status: str) -> Record:
    rec = Record(offset=r.pos, kind=kind)
    for i in range(n):
        rec.children.append(Field(offset=r.pos, name=str(i), codec="i16", value=r.i16(), status=status))
    return rec


def _wtf(r: Reader, kind: str) -> Record:
    rec = Record(offset=r.pos, kind=kind)
    rec.children.append(Field(offset=r.pos, name="field_size", codec="u8", value=r.u8()))
    loff = r.pos
    n = r.i8()
    if n < 0:
        rec.children.append(Field(offset=loff, name="len_escape", codec="i8", value=n))
        rec.children.append(Field(offset=r.pos, name="len", codec="i16", value=r.i16()))
        n = rec.get("len")
    else:
        rec.children.append(Field(offset=loff, name="len", codec="i8", value=n))
    size = n * rec.get("field_size")
    if size < 0 or r.pos + size > len(r.buf):
        raise KingdomFormatError(f"{kind} at {rec.offset:#x}: bad length {n}")
    if size:
        rec.children.append(Blob(offset=r.pos, data=bytes(r.buf[r.pos:r.pos + size]), name="data"))
        r.pos += size
    return rec


def parse_kingdom(r: Reader, key: int) -> Record:
    off = r.pos
    if r.peek("i16") != KINGDOM_START:
        raise KingdomFormatError(f"kingdom {key} at {off:#x}: bad start sentinel")
    ch = parse_table(r, HEAD)
    coff = r.pos
    n = r.i32()
    if not 0 <= n <= 1000:
        raise KingdomFormatError(f"kingdom {key}: implausible lab item count {n}")
    lab = _i16_list(r, "lab_items", n, C)
    lab.children.insert(0, Field(offset=coff, name="count", codec="i32", value=n))
    lab.offset = coff
    ch.append(lab)
    ch += parse_table(r, AFTER_LAB)
    merc = Record(offset=r.pos, kind="mercenaries")
    merc.children.append(_i16_list(r, "bids", MERC_SLOTS, C))
    merc.children.append(_i16_list(r, "provinces", MERC_SLOTS, C))
    ch.append(merc)
    ch.append(Field(offset=r.pos, name="pretender_name", codec="xstr", value=r.xstr(), status=C))
    ch += parse_table(r, AFTER_NAME)
    coff = r.pos
    m = r.i32()
    if not 0 <= m <= 2000:
        raise KingdomFormatError(f"kingdom {key}: implausible array count {m}")
    for name in ("arr0", "arr1", "arr2"):
        a = _i16_list(r, name, m, U)
        ch.append(a)
    ch.insert(len(ch) - 3, Field(offset=coff, name="array_count", codec="i32", value=m))
    ch += parse_table(r, AFTER_ARRAYS)
    gems = Record(offset=r.pos, kind="gems")
    for p in GEM_PATHS:
        gems.children.append(Field(offset=r.pos, name=p, codec="i32", value=r.i32(), status=C))
    ch.append(gems)
    ch.append(Field(offset=r.pos, name="unk_i", codec="i32", value=r.i32(), status=U))
    for name in ("list0", "list1", "list2"):
        ch.append(_wtf(r, name))
    ch.append(Field(offset=r.pos, name="end_sentinel", codec="i16", value=r.i16()))
    rec = Record(offset=off, kind="kingdom", key=key, children=ch)
    if rec.get("end_sentinel") != KINGDOM_END:
        raise KingdomFormatError(f"kingdom {key}: bad end sentinel at {r.pos - 2:#x}")
    return rec


def parse_kingdoms(r: Reader) -> Record:
    rec = Record(offset=r.pos, kind="kingdoms")
    while True:
        koff = r.pos
        k = r.i32()
        if k == -1:
            rec.children.append(Field(offset=koff, name="end", codec="i32", value=-1))
            return rec
        kd = parse_kingdom(r, k)
        kd.children.insert(0, Field(offset=koff, name="key", codec="i32", value=k))
        kd.offset = koff
        rec.children.append(kd)


def parse_own_kingdom(r: Reader) -> Record:
    """The single, unterminated kingdom record of a .2h file."""
    koff = r.pos
    k = r.i32()
    kd = parse_kingdom(r, k)
    kd.children.insert(0, Field(offset=koff, name="key", codec="i32", value=k))
    kd.offset = koff
    return Record(offset=koff, kind="kingdoms", children=[kd])
