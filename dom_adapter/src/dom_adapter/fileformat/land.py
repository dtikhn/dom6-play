"""Province ("land") record of .trn / ftherlnd files, Dominions 6 layout.

Derived from the Dom5 layout in blitzserver/serde_dom5 (land.rs) plus Dom6
offsets published by dom6-ai-assistant, then fitted against every record of
the local corpus with the record-boundary oracle (tools/probe_land.py):
each record must end exactly on the i16 sentinel 0x21a and be followed by
the next province id or the u32 terminator 0xffffffff.

Status legend: fields marked hypothesis/unknown are structural placeholders
that make the record parse; their meaning is established in docs/RE_LOG.md.
"""
from __future__ import annotations

from ..binio.cursor import Reader
from ..binio.fields import F, parse_table
from ..binio.tree import Field, Record, STATUS_CONFIRMED, STATUS_HYPOTHESIS, STATUS_UNKNOWN

LAND_SENTINEL = 0x21A
LAND_LIST_END = 0xFFFFFFFF
U = STATUS_UNKNOWN
H = STATUS_HYPOTHESIS
C = STATUS_CONFIRMED


class LandFormatError(Exception):
    def __init__(self, msg: str, partial: Record | None = None):
        super().__init__(msg)
        self.partial = partial


def _search_levels(r: Reader) -> Record:
    """TerminatedVec<i16 nation, (u8 path, u8 level)> ending with nation == -1: the highest level in each
    magic path (0 fire .. 8 blood, 9 holy) at which a commander of that nation has searched the province
    for sites (RE_LOG E25: 12 of 12 search messages left exactly the searcher's paths; several searches
    keep the maximum per path). A site-revealing spell raises the path(s) it reveals to 9, the maximum.
    Other nations' searches are in the player's file too."""
    rec = Record(offset=r.pos, kind="search_levels")
    while True:
        koff = r.pos
        k = r.i16()
        if k == -1:
            rec.children.append(Field(offset=koff, name="end", codec="i16", value=-1))
            return rec
        rec.children.append(Record(offset=koff, kind="entry", key=k, children=[
            Field(offset=koff, name="nation", codec="i16", value=k, status=C),
            Field(offset=r.pos, name="path", codec="u8", value=r.u8(), status=C),
            Field(offset=r.pos, name="level", codec="u8", value=r.u8(), status=C)]))


def _site_knowledge(r: Reader) -> Record:
    """TerminatedVec<i16 nation, (i8 site slot, i8 flag)> ending with nation == -1. Hypothesis (E25): which
    nations know the site in each of the province's 12 site slots (Agenor's site 465 in slot 7 -> (67, 7, 1));
    nation 0 entries also name slots whose site the player's file hides."""
    rec = Record(offset=r.pos, kind="site_knowledge")
    while True:
        koff = r.pos
        k = r.i16()
        if k == -1:
            rec.children.append(Field(offset=koff, name="end", codec="i16", value=-1))
            return rec
        rec.children.append(Record(offset=koff, kind="entry", key=k, children=[
            Field(offset=koff, name="nation", codec="i16", value=k, status=H),
            Field(offset=r.pos, name="slot", codec="i8", value=r.i8(), status=H),
            Field(offset=r.pos, name="flag", codec="i8", value=r.i8(), status=U)]))


def _tv_pint_u8(r: Reader, kind: str) -> Record:
    """TerminatedVec<packed int key, u8 value> ending with key byte 0xff."""
    rec = Record(offset=r.pos, kind=kind)
    while True:
        koff = r.pos
        k = r.pint()
        if k == -1:
            rec.children.append(Field(offset=koff, name="end", codec="pint", value=-1))
            return rec
        rec.children.append(Record(offset=koff, kind="entry", key=k, children=[
            Field(offset=koff, name="key", codec="pint", value=k, status=H),
            Field(offset=r.pos, name="v", codec="u8", value=r.u8(), status=U)]))


def _u16_list(r: Reader, kind: str, n: int, codec: str = "u16", status: str = H) -> Record:
    rec = Record(offset=r.pos, kind=kind)
    for i in range(n):
        rec.children.append(Field(offset=r.pos, name=str(i), codec=codec, value=r.int(codec), status=status))
    return rec


def _i16_array(r: Reader, kind: str, n: int, status: str = U) -> Record:
    return _u16_list(r, kind, n, "i16", status)


NEIGHBOUR_SLOTS = 44


def _neighbours(r: Reader) -> Record:
    """The province's neighbours, 44 i16 slots, the non-zero ids first (RE_LOG E26). Within a plane they equal the
    map files' `#neighbour` lines (238 turn files, 26,171 provinces, no difference); the only extra entries are the
    links between planes (cave entrances, a hand-made map's `#gate`s), listed on both ends. At most 11 are used."""
    return _i16_array(r, "neighbours", NEIGHBOUR_SLOTS, C)


HEAD = [
    F("name", "xstr"), F("name2", "xstr", H, "original name when renamed"),
]
AFTER_SITES = [
    F("unrest", "u16", H), F("comrec_count", "u16", H), F("unitrec_count", "u16", H),
    F("unk_30", "u16", U), F("resources", "u8", H), F("unk_33", "u8", U),
    F("owner", "u16", H), F("fortowner", "u16", H), F("dominion_nation", "u16", H, "+38 the nation whose dominion covers the province (cc35 seats, E27)"),
    F("buildings", "u32", H, "bit 16 temple (E13); bit 8 laboratory (hypothesis E18: every capital and AI fort, absent in province 40 where the host logged lab 0); byte 3 fort type (1 palisades, 13 in the capital)"), F("defense", "u8", H),
    F("scale_order", "i8", H), F("scale_prod", "i8", H), F("scale_heat", "i8", H),
    F("scale_growth", "i8", H), F("scale_luck", "i8", H), F("scale_magic", "i8", H),
    F("poptype", "u16", H, "population type, modding manual p62 numbers (E27: 26 Horse Tribe, 84 Cavemen, 88 Ko-Oni, 94 Lava-born match the defenders met); 0 = not seen"), F("dominion", "u8", H),
    F("const_54", "u16", U, "always 0x163"),
]
AFTER_LISTS = [
    F("unk_a0", "i16", U), F("unk_a1", "i16", U), F("com_points_stored", "i16", C, "commander points carried over while a commander waits in the queue (E27)"), F("unk_a3", "i16", U),
    F("com_waiting", "i16", H, "1 while a commander waits in the queue (E27)"), F("unk_a5", "i16", U),
    F("population", "i16", H), F("wall_integrity", "i16", H),
    F("throne_level", "i16", H, "low 3 bits: level of the Throne of Ascension in the province, 0 = none (cc35 seats, E27); 8, 128 and 256 are other flags, in provinces with and without a throne (E42)"), F("corpses", "i16", C, "corpses that are not from battles (a dominion or disease killing population); with `corpses_battle` the number the game shows (E50: 67 test_asph 21, 86 ulm60 t75 capital, 15 + 48 = 63 test_asph 13); shrinks about a fifth a month"), F("corpses_battle", "i16", C, "the dead of battles fought here; the game shows corpses + corpses_battle (E50)"),
    F("under_construction", "u8", H), F("siege_defense", "i8", H),
    F("terrain_cur", "u64", C, "the terrain the game plays with and shows, forest / swamp / waste / farm / highlands included; in a province the player has not seen it is blanked to bit 32 (plus the sea bit) (E42, E54); bits 35, 37, 40, 59, 61, 62 not decoded"),
    F("terrain", "u64", C, "the map file's `#terrain` mask; on a random map it has no land type, the game deals those out at creation (E54)"),
    F("map_x", "i16", H), F("map_y", "i16", H),
]
AFTER_STRINGS = [F(f"unk_c{i}", "i16", U) for i in range(9)] + [
    F("unk_d0", "i32", U), F("unk_d1", "i8", U), F("unk_d2", "i8", U), F("unk_d3", "i8", U),
    F("supply_usage", "i32", H), F("unk_e0", "i32", U)]
AFTER_U40 = [F("unk_f0", "i16", H, "the nation that has claimed the throne here, 0 = nobody (E42: ulm60 33 at T56, 19 at T60, 83 at T62, each the turn after Ulm's claim order; R'lyeh 89 on 2 and 7)")]
AFTER_U42 = [F("unk_g0", "i16", U), F("event_log", "xstr", H), F("unk_h0", "i32", U),
             F("gate", "i16", H, "the map's #gate number, the same on both ends of a link between planes (LADEr 14/14); 0 on random maps")]
TAIL = [F("unk_k0", "i8", U), F("unk_k1", "i16", U), F("sentinel", "i16")]


def parse_land(r: Reader, land_id: int) -> Record:
    off = r.pos
    rec = Record(offset=off, kind="land", key=land_id)
    try:
        return _parse_land(r, land_id, rec)
    except LandFormatError:
        raise
    except Exception as e:  # noqa: BLE001 - keep the partial tree for RE tools
        raise LandFormatError(f"land {land_id} at {off:#x}: {type(e).__name__}: {e} at {r.pos:#x}", rec) from e


def _parse_land(r: Reader, land_id: int, rec: Record) -> Record:
    off = rec.offset
    ch = rec.children
    ch += parse_table(r, HEAD)
    ch.append(_u16_list(r, "sites", 12))
    ch += parse_table(r, AFTER_SITES)
    ch.append(_search_levels(r))
    n_com = rec.get("comrec_count")
    n_unit = rec.get("unitrec_count")
    ch.append(_u16_list(r, "commanders_recruiting", n_com))
    ch.append(_u16_list(r, "units_recruiting", n_unit))
    ch.append(_u16_list(r, "commander_goldcosts", n_com))
    ch.append(_u16_list(r, "troop_goldcosts", n_unit))
    ch += parse_table(r, AFTER_LISTS)
    ch.append(_neighbours(r))
    ch += parse_table(r, [F("unk_s0", "xstr", U), F("unk_s1", "xstr", U)])
    ch += parse_table(r, AFTER_STRINGS)
    ch.append(_i16_array(r, "unk_block20", 20))
    ch += parse_table(r, AFTER_U40)
    ch.append(_tv_pint_u8(r, "pint_list"))
    ch += parse_table(r, AFTER_U42)
    qoff = r.pos
    n_qc = r.u16()
    n_qu = r.u16()
    queue = Record(offset=qoff, kind="recruit_queue", children=[
        Field(offset=qoff, name="count_commanders", codec="u16", value=n_qc, status=H),
        Field(offset=qoff + 2, name="count_units", codec="u16", value=n_qu, status=H)])
    queue.children.append(_u16_list(r, "unit_ids", n_qc + n_qu))
    queue.children += parse_table(r, [F("unk_q0", "i32", U), F("unk_q1", "i16", U), F("unk_q2", "i16", U),
                                      F("unk_q3", "i16", U), F("unk_q4", "i16", U)])
    queue.children.append(_u16_list(r, "gold_costs", n_qc + n_qu))
    ch.append(queue)
    ch.append(_site_knowledge(r))
    coff = r.pos
    c = r.u16()
    lst = Record(offset=coff, kind="unk_i32_list", children=[Field(offset=coff, name="count", codec="u16", value=c)])
    for i in range(0 if c == 0xFFFF else c):
        lst.children.append(Field(offset=r.pos, name=str(i), codec="i32", value=r.i32(), status=U))
    ch.append(lst)
    ch += parse_table(r, TAIL)
    if rec.get("sentinel") != LAND_SENTINEL:
        raise LandFormatError(f"land {land_id} at {off:#x}: bad sentinel {rec.get('sentinel') & 0xffff:#x} at {r.pos - 2:#x}", rec)
    return rec


def parse_lands(r: Reader) -> Record:
    rec = Record(offset=r.pos, kind="lands")
    while True:
        koff = r.pos
        k = r.u32()
        if k == LAND_LIST_END:
            rec.children.append(Field(offset=koff, name="end", codec="u32", value=k))
            return rec
        land = parse_land(r, k)
        land.children.insert(0, Field(offset=koff, name="id", codec="u32", value=k))
        land.offset = koff
        rec.children.append(land)
