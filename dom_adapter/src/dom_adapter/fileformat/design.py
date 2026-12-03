"""Pretender "design" record: i16 0x3102, six i8 dominion scales, xstr,
seven i32, three xstr, i16 0x0bac. Appears once in a pretender file, and as a
500-entry TerminatedVec<i32 slot, Design, -1> after the commanders in .trn
files (docs/RE_LOG.md E9).
"""
from __future__ import annotations

from ..binio.cursor import Reader
from ..binio.fields import F, parse_table
from ..binio.tree import Field, Record, STATUS_HYPOTHESIS, STATUS_UNKNOWN

DESIGN_START = 0x3102
DESIGN_END = 0x0BAC
U = STATUS_UNKNOWN
H = STATUS_HYPOTHESIS

HEAD = [
    F("sentinel", "i16"),
    F("scale_order", "i8", H), F("scale_prod", "i8", H), F("scale_heat", "i8", H),
    F("scale_growth", "i8", H), F("scale_luck", "i8", H), F("scale_magic", "i8", H),
    F("title", "xstr", H, "god epithets in trn; empty in pretender files"),
    F("awake", "i32", H, "the god now: 0 awake, 1 dormant, 2 imprisoned, -1 dead or gone; follows the game (E45)"),
    F("unk_b", "i32", U),
    F("chassis_ext", "i32", U, "non-zero (1016, 1003) only for the mod nation; adds three ints"),
]
TAIL = [
    F("god_name", "xstr", H), F("str_2", "xstr", U), F("str_3", "xstr", U),
    F("end_sentinel", "i16"),
]


class DesignFormatError(Exception):
    pass


def parse_design(r: Reader, key=None) -> Record:
    off = r.pos
    ch = parse_table(r, HEAD)
    rec = Record(offset=off, kind="design", key=key, children=ch)
    if rec.get("chassis_ext") != 0:
        # groups of three ints; a last int of 1000 or more chains another group (E29: R'lyeh's Father of Monsters
        # reads 1000, (1, 0, 1005), (2, 0, 0); reading one group put 24 bytes into the god's name). Hypothesis.
        i = 0
        while True:
            grp = parse_table(r, [F(f"ext_{i}", "i32", U), F(f"ext_{i + 1}", "i32", U), F(f"ext_{i + 2}", "i32", U)])
            ch += grp
            i += 3
            if grp[-1].value < 1000 or i >= 30:
                break
    coff = r.pos
    n = r.i32()
    lst = Record(offset=coff, kind="values", children=[Field(offset=coff, name="count", codec="i32", value=n)])
    lst.children.append(Field(offset=r.pos, name="zero", codec="i32", value=r.i32(), status=U))
    if n < 0 or n > 64:
        raise DesignFormatError(f"design record at {off:#x}: implausible count {n}")
    for i in range(n):
        # chosen bless effect ids (staticdata bless.tsv), one entry per pick: a repeat is a stacked pick (E45)
        lst.children.append(Field(offset=r.pos, name=str(i), codec="i32", value=r.i32(), status=H))
    ch.append(lst)
    ch += parse_table(r, TAIL)
    if rec.get("sentinel") != DESIGN_START or rec.get("end_sentinel") != DESIGN_END:
        raise DesignFormatError(f"design record at {off:#x}: bad sentinels {rec.get('sentinel'):#x}/{rec.get('end_sentinel') & 0xffff:#x}")
    return rec


def bless_ids(design: Record) -> list[int]:
    """The bless effect ids of a design record, repeats kept."""
    lst = next(c for c in design.children if isinstance(c, Record) and c.kind == "values")
    return [c.value for c in lst.children if c.name not in ("count", "zero")]


def parse_designs(r: Reader) -> Record:
    rec = Record(offset=r.pos, kind="designs")
    while True:
        koff = r.pos
        k = r.i32()
        if k == -1:
            rec.children.append(Field(offset=koff, name="end", codec="i32", value=-1))
            return rec
        d = parse_design(r, k)
        d.children.insert(0, Field(offset=koff, name="slot", codec="i32", value=k))
        d.offset = koff
        rec.children.append(d)
