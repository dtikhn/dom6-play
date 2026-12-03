"""The turn file after the research block: what the player learns this turn.

Measured on the 6.37 turn files (RE_LOG E23), in file order:

  mercenaries   TerminatedVec<i32 index, xstr name, 50-byte body (u16 0x68bc at +48)>
  enchantments  TerminatedVec<i32 index, 42-byte record (u16 0x3102, ..., spell, nation, province, months)>
  hall of fame  10 x i32 (commander numbers, hypothesis)
  messages      records (i32 id, 8 x i32 selectors, i16 recipient, i16 source, u8 type, secret text) until i32 -1
  item states   2000 x i8, one per item id (-99 never made, 0 gone, >0 exists; hypothesis)
  relations     u32 0x1e1f, (i16, i16, i8) until i16 -1, u32 0x1e47, a second (i16, i16, i8) list until i16 -1
  statistics    u16 0x1e51, ..., i32 turn, i32 500, i32 count, 22-byte rows (u16 turn, u16 nation,
                9 x u16) until i16 -1, u16 flag (1 after a victory: then turns x provinces 8-byte
                map history records follow), then u32 0x3102
  battles       each: "_vcr_VCR", 8 x i32 (version, province, nation A = defender, nation B = attacker,
                sides, seed, 2 x unknown), the replay data (one blob), the summary
                (10-byte magic, rows of u8 group, pint unit type, u8 troops, u8 commanders, u16 lost
                mounts, u8 kills by troops, u8 kills by commanders, 0xff), i32 0x22c

The battle replay is bounded by the next "_vcr_VCR" (or the end of the file) and its summary
is found by its magic: the replay stays one blob per battle here, and fileformat/vcr.py reads the
armies out of it as a view (E28).
"""
from __future__ import annotations

from ..binio.cursor import Reader
from ..binio.fields import F, parse_table
from ..binio.tree import Blob, Field, Record, STATUS_CONFIRMED, STATUS_HYPOTHESIS, STATUS_UNKNOWN

U = STATUS_UNKNOWN
H = STATUS_HYPOTHESIS
C = STATUS_CONFIRMED

MERC_MARKER = 0x68BC
ENCH_SENTINEL = 0x3102
REL_START = 0x1E1F
REL_END = 0x1E47
STATS_MARKER = 0x1E51
BATTLES_MARKER = 0x3102
BATTLE_MAGIC = b"_vcr_VCR"
SUMMARY_MAGIC = bytes.fromhex("1ee30100424344171964")
BATTLE_END = 0x22C
HOF_SLOTS = 10
ITEM_SLOTS = 2000

MESSAGE_TYPES = {0: "proclamation", 1: "event", 2: "commander", 4: "battle", 5: "scouting", 7: "research",
                 9: "ritual", 10: "retreat", 13: "site", 15: "unknown_15"}
SUMMARY_GROUPS = {0: "attacker_start", 1: "attacker_end", 2: "defender_start", 3: "defender_end",
                  4: "pd_start", 5: "pd_end"}     # 4/5: the defender's province defence (E28)


class TurnLogError(Exception):
    pass


MERC_BODY = [
    F("boss", "u32", C, "commander number of the company's leader (van3 t16: 139 The Lost One)"),
    F("employer", "u16", C, "nation that hired the company, 0xffff none"),
    F("price", "u16", C, "gold a month: the minimal bid while unhired (t21: 146, as the GUI showed)"),
    F("unk_8", "bytes", U, size=30),
    F("months", "u16", C, "contract months left: 3 on the turn after the hire, then 2 (van3 t16-t17)"),
    F("minmen", "u16", C, "Mercenary.csv minmen"),
    F("unit", "u16", C, "unit type of the troops (Mercenary.csv unit)"),
    F("count", "u16", C, "number of troops (Mercenary.csv nrunits)"),
    F("recrate", "u16", C, "Mercenary.csv recrate"),
    F("marker", "u16", C, "0x68bc"),
]


def parse_mercenaries(r: Reader) -> Record:
    rec = Record(offset=r.pos, kind="mercenaries")
    for i in range(500):
        off = r.pos
        k = r.i32()
        if k == -1:
            rec.children.append(Field(offset=off, name="end", codec="i32", value=-1))
            return rec
        if not 0 <= k < 1000:
            raise TurnLogError(f"mercenary index {k} at {off:#x}")
        m = Record(offset=off, kind="mercenary", key=k,
                   children=[Field(offset=off, name="index", codec="i32", value=k),
                             Field(offset=r.pos, name="name", codec="xstr", value=r.xstr())])
        m.children += parse_table(r, MERC_BODY)
        if m.get("marker") != MERC_MARKER:
            raise TurnLogError(f"mercenary {k}: no marker at {r.pos - 2:#x}")
        rec.children.append(m)
    raise TurnLogError("mercenary list not terminated")


ENCH_BODY = [
    F("sentinel", "u16", C, "0x3102"),
    F("unk_2", "u16", U), F("unk_4", "u16", U),
    F("argument", "u16", H, "the spell's `damage` value = enchantment number (643 -> 37, 937 -> 138, 846 -> 46; E51)"),
    F("spell", "u16", H, "spell id (Astral Projection 643 after E13)"),
    F("nation", "u16", H, "caster"),
    F("province", "u16", C, "target province; for a global enchantment the province it is tied to (Mother Oak: where it was cast) or 65535 (The Eyes of God) (E51)"),
    F("months", "u16", H, "months left; 999 for a global enchantment (E51)"),
    F("unk_16", "bytes", U, size=26),
]


def parse_enchantments(r: Reader) -> Record:
    rec = Record(offset=r.pos, kind="enchantments")
    for _ in range(1000):
        off = r.pos
        k = r.i32()
        if k == -1:
            rec.children.append(Field(offset=off, name="end", codec="i32", value=-1))
            return rec
        e = Record(offset=off, kind="enchantment", key=k, children=[Field(offset=off, name="index", codec="i32", value=k)])
        e.children += parse_table(r, ENCH_BODY)
        if e.get("sentinel") != ENCH_SENTINEL:
            raise TurnLogError(f"enchantment {k}: bad sentinel at {off + 4:#x}")
        rec.children.append(e)
    raise TurnLogError("enchantment list not terminated")


def parse_hall_of_fame(r: Reader) -> Record:
    rec = Record(offset=r.pos, kind="hall_of_fame")
    for i in range(HOF_SLOTS):
        rec.children.append(Field(offset=r.pos, name=str(i), codec="i32", value=r.i32(), status=H,
                                  note="commander number (hypothesis)"))
    return rec


def parse_messages(r: Reader) -> Record:
    rec = Record(offset=r.pos, kind="messages")
    for _ in range(100000):
        off = r.pos
        mid = r.i32()
        if mid == -1:
            rec.children.append(Field(offset=off, name="end", codec="i32", value=-1))
            return rec
        if mid < 0:
            raise TurnLogError(f"message id {mid} at {off:#x}")
        m = Record(offset=off, kind="message", key=mid, children=[Field(offset=off, name="id", codec="i32", value=mid)])
        sel = Record(offset=r.pos, kind="selectors")
        for i in range(8):
            sel.children.append(Field(offset=r.pos, name=str(i), codec="i32", value=r.i32(), status=H))
        m.children.append(sel)
        m.children += parse_table(r, [F("recipient", "i16", C, "nation; -2 everyone; nation + 1000 seen too"),
                                      F("source", "i16", C, "-1 the world, else the sending nation"),
                                      F("type", "u8", H, "see MESSAGE_TYPES"),
                                      F("text", "secret", C)])
        rec.children.append(m)
    raise TurnLogError("message list not terminated")


def parse_item_states(r: Reader) -> Record:
    off = r.pos
    data = r.bytes(ITEM_SLOTS)
    return Record(offset=off, kind="item_states", children=[Field(offset=off, name="states", codec="bytes", value=data, status=H,
                                                                  note="i8 per item id: -99 never made, 0 gone, >0 exists")])


def parse_relations(r: Reader) -> Record:
    rec = Record(offset=r.pos, kind="relations")
    off = r.pos
    if r.u32() != REL_START:
        raise TurnLogError(f"no relation marker at {off:#x}")
    rec.children.append(Field(offset=off, name="marker", codec="u32", value=REL_START))
    for _ in range(250000):
        off = r.pos
        a = r.i16()
        if a == -1:
            rec.children.append(Field(offset=off, name="end", codec="i16", value=-1))
            break
        b, code = r.i16(), r.i8()
        rec.children.append(Record(offset=off, kind="relation", key=(a, b), children=[
            Field(offset=off, name="a", codec="i16", value=a), Field(offset=off + 2, name="b", codec="i16", value=b),
            Field(offset=off + 4, name="code", codec="i8", value=code, status=H, note="-99 self; others unknown")]))
    else:
        raise TurnLogError("relation list not terminated")
    off = r.pos
    if r.u32() != REL_END:
        raise TurnLogError(f"no relation end marker at {off:#x}")
    rec.children.append(Field(offset=off, name="marker_end", codec="u32", value=REL_END))
    # a second list of the same shape, usually empty (seen with entries only in a late-era game)
    second = Record(offset=r.pos, kind="second")
    for _ in range(250000):
        off = r.pos
        a = r.i16()
        if a == -1:
            second.children.append(Field(offset=off, name="end", codec="i16", value=-1))
            break
        second.children.append(Record(offset=off, kind="entry", children=[
            Field(offset=off, name="a", codec="i16", value=a, status=U), Field(offset=off + 2, name="b", codec="i16", value=r.i16(), status=U),
            Field(offset=off + 4, name="c", codec="i8", value=r.i8(), status=U)]))
    else:
        raise TurnLogError("second relation list not terminated")
    rec.children.append(second)
    return rec


# score-graph values per nation and turn (RE_LOG E24): the row of turn T is in the turn T+1 file and
# describes the hosting of turn T; v4..v8 are not decoded (v7 tracks army size)
STAT_FIELDS = ("provinces", "forts", "income", "gem_income")
STAT_ROW = [F("turn", "u16", C), F("nation", "u16", C),
            F("provinces", "u16", C, "provinces owned after the hosting (E24: 38/38)"),
            F("forts", "u16", H, "forts owned (E24, spot checks)"),
            F("income", "u16", H, "gross gold income, before upkeep (E24)"),
            F("gem_income", "u16", C, "gems gained in the hosting (E24: 38/38)")] + [
    F(f"v{i}", "u16", U) for i in range(4, 9)]


def parse_statistics(r: Reader) -> Record:
    rec = Record(offset=r.pos, kind="statistics")
    rec.children += parse_table(r, [F("marker", "u16", C), F("unk_2", "u16", U)])
    if rec.get("marker") != STATS_MARKER:
        raise TurnLogError(f"no statistics marker at {rec.offset:#x}")
    # (i16 nation, i16 nation, i8 months) until i16 -1 (E29): ai40 had (57 Man, 60 Ulm, 8 -> 1) on turns 24-31,
    # from Man's declaration of war; empty otherwise. A countdown between two nations; meaning a hypothesis.
    timers = Record(offset=r.pos, kind="timers")
    for _ in range(10000):
        off = r.pos
        a = r.i16()
        if a == -1:
            timers.children.append(Field(offset=off, name="end", codec="i16", value=-1))
            break
        timers.children.append(Record(offset=off, kind="timer", children=[
            Field(offset=off, name="a", codec="i16", value=a, status=H),
            Field(offset=off + 2, name="b", codec="i16", value=r.i16(), status=H),
            Field(offset=off + 4, name="months", codec="i8", value=r.i8(), status=H)]))
    else:
        raise TurnLogError("statistics timer list not terminated")
    rec.children.append(timers)
    rec.children += parse_table(r, [F("unk_2b", "i32", U), F("turn", "i32", H), F("slots", "i32", H), F("count", "i32", H)])
    for _ in range(100000):
        if r.peek("i16") == -1:
            break
        off = r.pos
        rec.children.append(Record(offset=off, kind="row", children=parse_table(r, STAT_ROW)))
    else:
        raise TurnLogError("statistics not terminated")
    rec.children += parse_table(r, [F("end", "i16", C), F("history_flag", "u16", H,
                                                           "1 on the turn file written after a victory (asph1 T53)")])
    if rec.get("history_flag"):
        # The file of a finished game carries the map history for the end-of-game replay: one 8-byte record per
        # province per turn (asph1 T53: 53 turns x 132 provinces = 55968 bytes, u16 owner at +2, 0xffff = nobody).
        # Kept as one blob. Its size comes from the header fields; if that does not land on the battle list
        # marker, the marker is searched for instead.
        size = HISTORY_ROW * (rec.get("turn") or 0) * (rec.get("count") or 0)
        if size <= 0 or r.pos + size + 4 > len(r.buf) or _u32(r.buf, r.pos + size) != BATTLES_MARKER:
            size = _find_battles_marker(r.buf, r.pos) - r.pos
        rec.children.append(Blob(offset=r.pos, data=r.bytes(size), name="map_history"))
    rec.children += parse_table(r, [F("battles_marker", "u32", H)])
    if rec.get("battles_marker") != BATTLES_MARKER:
        raise TurnLogError(f"no battle list marker at {r.pos - 4:#x}")
    return rec


HISTORY_ROW = 8


def _u32(buf, pos: int) -> int:
    return int.from_bytes(bytes(buf[pos:pos + 4]), "little")


def _find_battles_marker(buf, start: int) -> int:
    """Position of the u32 battle list marker that is followed by a battle or by the end of the file."""
    data = bytes(buf)
    mark = BATTLES_MARKER.to_bytes(4, "little")
    pos = data.find(mark, start)
    while pos >= 0:
        if pos + 4 == len(data) or data[pos + 4:pos + 12] == BATTLE_MAGIC:
            return pos
        pos = data.find(mark, pos + 1)
    raise TurnLogError(f"no battle list marker after the map history at {start:#x}")


BATTLE_HEAD = [F("magic", "bytes", C, size=8), F("version", "i32", H), F("province", "i32", C),
               F("defender", "i32", C, "nation A; 0 independents"), F("attacker", "i32", C, "nation B"),
               F("sides", "i32", H), F("seed", "i32", C, "equals selector 0 of the battle message"),
               F("unk_24", "i32", U), F("unk_28", "i32", U)]


def parse_battle(r: Reader) -> Record:
    start = r.pos
    if bytes(r.buf[start:start + 8]) != BATTLE_MAGIC:
        raise TurnLogError(f"no battle at {start:#x}")
    nxt = bytes(r.buf).find(BATTLE_MAGIC, start + 8)
    end = nxt if nxt >= 0 else len(r.buf)
    summ = bytes(r.buf[:end]).rfind(SUMMARY_MAGIC, start + 40)
    if summ < 0:
        raise TurnLogError(f"battle at {start:#x}: no summary")
    rec = Record(offset=start, kind="battle", children=parse_table(r, BATTLE_HEAD))
    rec.children.append(Blob(offset=r.pos, data=r.bytes(summ - r.pos), name="replay"))
    rec.children.append(Field(offset=r.pos, name="summary_magic", codec="bytes", value=r.bytes(len(SUMMARY_MAGIC))))
    rows = Record(offset=r.pos, kind="summary")
    for _ in range(10000):
        off = r.pos
        g = r.u8()
        if g == 0xFF:
            rows.children.append(Field(offset=off, name="end", codec="u8", value=0xFF))
            break
        rows.children.append(Record(offset=off, kind="row", children=[
            Field(offset=off, name="group", codec="u8", value=g, status=H, note=str(SUMMARY_GROUPS.get(g))),
            Field(offset=r.pos, name="unit", codec="pint", value=r.pint()),
            Field(offset=r.pos, name="troops", codec="pint", value=r.pint(), status=H),
            Field(offset=r.pos, name="commanders", codec="pint", value=r.pint(), status=H),
            Field(offset=r.pos, name="lost_mounts", codec="pint", value=r.pint(), status=C,
                  note="end rows: troops that lost their mount while the rider lived (user, GUI battle summary)"),
            Field(offset=r.pos, name="lost_mounts_commanders", codec="pint", value=r.pint(), status=H,
                  note="end rows: the same for commanders (E40 notes: 26 rows in ai40/cc35, set only on rows with "
                       "commanders, e.g. 5 Black Lords 3; read as one u16 it gave 256 per commander)"),
            Field(offset=r.pos, name="kills_troops", codec="pint", value=r.pint(), status=H,
                  note="end rows: kills by the troops of this type (E28)"),
            Field(offset=r.pos, name="kills_commanders", codec="pint", value=r.pint(), status=H,
                  note="end rows: kills by the commanders of this type (E28)")]))
    else:
        raise TurnLogError("battle summary not terminated")
    rec.children.append(rows)
    rec.children += parse_table(r, [F("end", "i32", H)])
    if rec.get("end") != BATTLE_END or r.pos != end:
        raise TurnLogError(f"battle at {start:#x} does not end at the next battle ({r.pos:#x} vs {end:#x})")
    return rec


def parse_battles(r: Reader) -> Record:
    rec = Record(offset=r.pos, kind="battles")
    while r.pos < len(r.buf) and bytes(r.buf[r.pos:r.pos + 8]) == BATTLE_MAGIC:
        rec.children.append(parse_battle(r))
    return rec
