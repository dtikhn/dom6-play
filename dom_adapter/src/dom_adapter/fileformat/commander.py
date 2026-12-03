"""Commander records: TerminatedVec<i32 cnr, (xstr name, 205-byte block), -1>.

The 205-byte block is the commander's order/army-setup block, shared by .trn
and .2h files (docs/RE_LOG.md E8). Offsets are from the end of the name.
Semantics were established by controlled GUI diffs on vanilla 6.37
(docs/RE_LOG.md E12, corpus/snaps/van3 turns 7 and 21):

  +0    i32      unit number of the commander's own unit record
  +4    5 x i32  squad ids (-1 empty); units reference them at unit+28
  +24   i16 x 4  hand item slots (+24, +26, +28?, +30?)
  +40   i16      extra item slot (seen: Just Man's Cross)
  +48   i16 x ?  head item slot(s)
  +54   i16      body item slot
  +56   i16      feet item slot
  +58   i16 x 3  misc item slots (+58, +60, +62)
  +116  i32      parameter: move destination / ritual spell / forge item / fort type
  +120  i32      ritual gem cost; the destination of a multi-turn move (parameter = this month's stop, E40)
  +124  i32      ritual target province; move: 1 when the way is stop then destination, province by province
  +128  i32 x 2  -1 while a ritual is set (extra ritual targets)
  +136  5 x i16  battle script slots (spell id or negative action, -1 empty)
  +146  i16, i16 unknown (per-commander, stable)
  +150  i16      nonce rewritten by the GUI whenever the orders change
  +154  10 x u8  magic path levels F A W E S D N G B H (hypothesis, E18; the
                 'unknown 2 for most commanders' at +163 is the priest level)
  +164  u8       order code
  +165  9 x u8   carried gems F A W E S D N G B
  +176  5 x i8   squad placement x        +181  5 x i8  squad placement y
  +186  5 x u8   squad battle order       +191  5 x u8  squad target
  +196  i8, i8   commander's own placement x, y
  +198  u8       commander's own battle order (default after the script)
  +199  u8       commander's own target
  +200  5 x u8   squad formation (0 box, 1 line, 2 sparse, 3 skirmish, 4 double line)
"""
from __future__ import annotations

from ..binio.cursor import Reader
from ..binio.fields import F, parse_table
from ..binio.tree import Field, Record, STATUS_CONFIRMED, STATUS_HYPOTHESIS, STATUS_UNKNOWN

COMMANDER_BLOCK_SIZE = 205
MAX_SQUADS = 5
U = STATUS_UNKNOWN
H = STATUS_HYPOTHESIS
C = STATUS_CONFIRMED

# item slots: name -> block offset (i16 each). Hypothesis from observed items.
ITEM_SLOTS = {"hand1": 24, "hand2": 26, "hand3": 28, "hand4": 30, "misc0": 40,
              "head1": 48, "head2": 50, "body": 54, "feet": 56, "misc1": 58, "misc2": 60, "misc3": 62}

BLOCK = [
    F("unit_id", "i32", C, "+0 link to the unit record"),
] + [F(f"squad{i}", "i32", C, "+4 squad id (-1 empty)") for i in range(MAX_SQUADS)] + [
    F("item_hand1", "i16", H, "+24"), F("item_hand2", "i16", H, "+26"),
    F("item_hand3", "i16", H, "+28"), F("item_hand4", "i16", H, "+30"),
    F("unk_32", "bytes", U, size=8),
    F("item_misc0", "i16", H, "+40"),
    F("unk_42", "bytes", U, size=6),
    F("item_head1", "i16", H, "+48"), F("item_head2", "i16", H, "+50"),
    F("unk_52", "i16", U),
    F("item_body", "i16", H, "+54"), F("item_feet", "i16", H, "+56"),
    F("item_misc1", "i16", C, "+58"), F("item_misc2", "i16", H, "+60"), F("item_misc3", "i16", H, "+62"),
    F("unk_64", "bytes", U, size=52),
    F("parameter", "i32", C, "+116 destination / spell / item / fort type"),
    F("param2", "i32", C, "+120 ritual gem cost; move: the destination beyond this month's stop (E40)"),
    F("param3", "i32", C, "+124 ritual province; move: 1 = the destination is the province after the stop"),
    F("param4", "i32", H, "+128 -1 while a ritual is set"),
    F("param5", "i32", H, "+132 -1 while a ritual is set"),
] + [F(f"script{i}", "i16", C, "+136 battle script slot (-1 empty)") for i in range(5)] + [
    F("unk_146", "i16", U), F("unk_148", "i16", U),
    F("nonce", "i16", H, "+150 rewritten by the GUI on any change"),
    F("unk_152", "i16", U),
] + [F(f"path_{p}", "u8", H, "+154 magic path level (E18: never below the unit's fixed paths; random picks show)") for p in "FAWESDNGB"] + [
    F("path_H", "u8", H, "+163 holy (priest) level"),
    F("order", "u8", C, "+164 order code"),
] + [F(f"gem{i}", "u8", C, "+165 carried gems") for i in range(9)] + [
    F("unk_174", "bytes", U, size=2),
] + [F(f"place_x{i}", "i8", C, "+176") for i in range(5)] + [
    F(f"place_y{i}", "i8", C, "+181") for i in range(5)] + [
    F(f"stance{i}", "u8", C, "+186 squad battle order") for i in range(5)] + [
    F(f"target{i}", "u8", C, "+191 squad target") for i in range(5)] + [
    F("own_x", "i8", C, "+196"), F("own_y", "i8", C, "+197"),
    F("own_stance", "u8", C, "+198 own battle order"),
    F("own_target", "u8", C, "+199"),
] + [F(f"formation{i}", "u8", C, "+200") for i in range(5)]

assert sum(1 if f.codec in ("u8", "i8") else 2 if f.codec in ("i16", "u16") else 4 if f.codec in ("i32", "u32") else f.size for f in BLOCK) == COMMANDER_BLOCK_SIZE


class CommanderFormatError(Exception):
    pass


def parse_commander(r: Reader, key: int) -> Record:
    off = r.pos
    name = Field(offset=off, name="name", codec="xstr", value=r.xstr())
    if r.pos + COMMANDER_BLOCK_SIZE > len(r.buf):
        raise CommanderFormatError(f"commander {key} at {off:#x}: truncated")
    ch = [name] + parse_table(r, BLOCK)
    return Record(offset=off, kind="commander", key=key, children=ch)


def parse_commanders(r: Reader) -> Record:
    rec = Record(offset=r.pos, kind="commanders")
    seen = set()
    while True:
        koff = r.pos
        k = r.i32()
        if k == -1:
            rec.children.append(Field(offset=koff, name="end", codec="i32", value=-1))
            return rec
        if k < 0 or k > 100000 or k in seen:
            raise CommanderFormatError(f"commander list broken at {koff:#x}: key {k}")
        seen.add(k)
        c = parse_commander(r, k)
        c.children.insert(0, Field(offset=koff, name="cnr", codec="i32", value=k))
        c.offset = koff
        rec.children.append(c)
