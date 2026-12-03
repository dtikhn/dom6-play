"""Nation-level block: known spells and research state.

Appears in the .2h right after the own kingdom record and in the .trn right
after the pretender designs (there preceded by an i32 nation id).
Established by controlled GUI diffs (docs/RE_LOG.md E12):

  i16 list, -1 terminated   known spells (spell ids)
  8 x i16                   research levels: conj, alt, evo, const, ench, thau, blood, an eighth (always 0)
  8 x i32                   research progress per school, same order (RE_LOG E27: the points gathered toward
                            the next level; the cost is the executable's table, RE_LOG E81; the overflow goes to the
                            next queued school)
  20 x i16                  research queue: school ids in order, -1 terminated; an entry of 10 or more is a
                            spell id, a legendary (level 9) spell researched on its own (RE_LOG E81);
                            entries past the terminator are stale (memmove on remove)
  u8 2, u8 n                legendary header (E81: n = 1 with no legendary spell, 2 after the first)
  i16 list, -1 terminated   legendary spells researched (E81: [748] after Flames from the Sky)
  4 x 0xff                  trailer
"""
from __future__ import annotations

from ..binio.cursor import Reader
from ..binio.fields import F, parse_table
from ..binio.tree import Field, Record, STATUS_CONFIRMED, STATUS_HYPOTHESIS, STATUS_UNKNOWN

U = STATUS_UNKNOWN
H = STATUS_HYPOTHESIS
C = STATUS_CONFIRMED
SCHOOLS = ("conjuration", "alteration", "evocation", "construction", "enchantment", "thaumaturgy", "blood")
QUEUE_SLOTS = 20
BLOCK_SIZE = 96      # the research block with no legendary spell researched


class NationFormatError(Exception):
    pass


def parse_nation_block(r: Reader, with_nation_id: bool) -> Record:
    rec = Record(offset=r.pos, kind="nation")
    if with_nation_id:
        rec.children.append(Field(offset=r.pos, name="nation_id", codec="i32", value=r.i32(), status=C))
    spells = Record(offset=r.pos, kind="known_spells")
    i = 0
    while True:
        off = r.pos
        v = r.i16()
        if v == -1:
            spells.children.append(Field(offset=off, name="end", codec="i16", value=-1))
            break
        if v < 0 or i > 3000:
            raise NationFormatError(f"known spell list broken at {off:#x}")
        spells.children.append(Field(offset=off, name=str(i), codec="i16", value=v, status=C))
        i += 1
    rec.children.append(spells)
    if r.pos + BLOCK_SIZE > len(r.buf):
        raise NationFormatError("research block truncated")
    research = Record(offset=r.pos, kind="research")
    for s in SCHOOLS:
        research.children.append(Field(offset=r.pos, name=s, codec="i16", value=r.i16(), status=C))
    research.children += parse_table(r, [F("unk_level7", "i16", U, "eighth level slot, 0 so far")])
    research.children += parse_table(r, [F(f"progress_{s}", "i32", H, "points toward the next level (E27)") for s in SCHOOLS]
                                     + [F("progress_7", "i32", U, "eighth progress slot, 0 so far")])
    q = Record(offset=r.pos, kind="queue")
    for i in range(QUEUE_SLOTS):
        q.children.append(Field(offset=r.pos, name=str(i), codec="i16", value=r.i16(), status=H))
    research.children.append(q)
    # E81: 6.40 host, ulm60 T76 -> T77: researching Flames from the Sky (748) turned `02 01 ff ff | ff ff ff ff` into
    # `02 02 ec 02 ff ff | ff ff ff ff`; reading a fixed 8 bytes misaligned everything after it
    research.children += parse_table(r, [F("legendary_mark", "u8", U, "2 so far"),
                                         F("legendary_n", "u8", H, "1 + legendary spells researched (E81, one case)")])
    leg = Record(offset=r.pos, kind="legendary")
    while True:
        off = r.pos
        v = r.i16()
        if v == -1:
            leg.children.append(Field(offset=off, name="end", codec="i16", value=-1))
            break
        if v < 0 or len(leg.children) > 200:
            raise NationFormatError(f"legendary spell list broken at {off:#x}")
        leg.children.append(Field(offset=off, name=str(len(leg.children)), codec="i16", value=v, status=H))
    research.children.append(leg)
    research.children += parse_table(r, [F("trailer", "bytes", U, size=4)])
    rec.children.append(research)
    return rec
