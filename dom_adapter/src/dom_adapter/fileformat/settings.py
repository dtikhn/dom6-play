"""Game settings, calendar, password list and planes: the first records of every
.trn / ftherlnd body (docs/RE_LOG.md E4).

Layout (verified on versions 621-624 and 638):
  settings: 13 x u8, 4 x i8, u8, i16, 3 x u16 (gold/res/supply multipliers),
            i16 era, i32, i32, u32,
            mods: u16 count (0xffff = none, else count+1 entries of
                  i16 major, i16 minor, xstr name, xstr folder, u32, u32),
            xstr extra_image, xstr map_file, 4 x f32 map colour, i16 turn_limit,
            dominion colours: (i16 key, 4 bytes) until key == -1,
            i16 recpoints, u16, u16, u16 yearning, 3 bytes,
            [version >= 638] xstr version_string,
            [version >= 641] i16 values until a 0 (6.40, E79; meaning unknown),
            i16 sentinel 0x1501
  calendar: (i32 key, i32, i32) until key == -1, then i32 sentinel 0x205b
  passwords: i32 count, then count secret strings (500 in ftherlnd); ftherlnd only: a .trn goes
             straight to the planes (its 4 zero bytes there are plane 0's key, E26)
  planes:   (i32 key, xstr name, xstr map, xstr image, i8, i32 first_prov,
             i32 last_prov, i32, i16 sentinel 0x159a) until key == -1
  then u16, u16.
"""
from __future__ import annotations

from ..binio.cursor import Reader
from ..binio.fields import F, parse_table
from ..binio.tree import Field, Record, STATUS_HYPOTHESIS, STATUS_UNKNOWN

SETTINGS_SENTINEL = 0x1501
CALENDAR_SENTINEL = 0x205B
PLANE_SENTINEL = 0x159A

U = STATUS_UNKNOWN
H = STATUS_HYPOTHESIS

SETTINGS_HEAD = [
    F("mode", "u8", H), F("unk0", "u8", U), F("autoplay", "u8", H), F("indepstr", "u8"),
    F("magicfreq", "u8"), F("eventrarity", "u8", H), F("hofcount", "u8", H), F("researchdiff", "u8", H),
    F("winnerid", "u8", H), F("startprov", "u8", H), F("unk_indepstr2", "u8", U), F("hofsize", "u8", H),
    F("counter_2", "u8", U), F("merc_slots", "i8", H), F("unk2_1", "i8", U), F("unk2_2", "i8", U),
    F("unk2_3", "i8", U), F("unk3", "u8", U),
    F("unk4", "i16", H, "throne points needed to win (E42: 7 of 9, 13 of 18, 11 of 25, and all of them in games with 6 or 7 points)"),
    F("goldmul", "u16"), F("resmul", "u16"), F("supmul", "u16"), F("era", "i16"),
    F("unk5", "i32", U), F("unk6", "i32", U), F("unk7", "u32", U),
]
MOD_TABLE = [F("major", "i16"), F("minor", "i16"), F("name", "xstr"), F("folder", "xstr"),
             F("unk1", "u32", U), F("unk2", "u32", U)]
SETTINGS_MID = [F("extra_image", "xstr"), F("map_file", "xstr"), F("map_red", "f32"), F("map_green", "f32"),
                F("map_blue", "f32"), F("map_alpha", "f32"), F("turn_limit", "i16")]
SETTINGS_TAIL = [F("recpoints", "i16", H), F("unk8_1", "u16", U), F("unk8_2", "u16", U),
                 F("yearning_artefact", "u16", H), F("unk_last", "bytes", U, size=3)]
PLANE_TABLE = [F("name", "xstr"), F("map_file", "xstr"), F("image_file", "xstr"), F("unk1", "i8", U),
               F("first_prov", "i32"), F("last_prov", "i32"), F("unk4", "i32", U), F("sentinel", "i16")]


class FormatError(Exception):
    pass


def _expect(rec: Record, name: str, value: int) -> None:
    if rec.get(name) != value:
        raise FormatError(f"{rec.kind}: expected {name}={value:#x}, got {rec.get(name):#x} at {rec.offset:#x}")


def parse_settings(r: Reader, version: int) -> Record:
    off = r.pos
    ch = parse_table(r, SETTINGS_HEAD)
    mods = Record(offset=r.pos, kind="mods")
    cnt_off = r.pos
    cnt = r.u16()
    mods.children.append(Field(offset=cnt_off, name="count_raw", codec="u16", value=cnt,
                               note="0xffff = no mods, else number of mods minus one"))
    if cnt != 0xFFFF:
        for i in range(cnt + 1):
            mods.children.append(Record(offset=r.pos, kind="mod", key=i, children=parse_table(r, MOD_TABLE)))
    ch.append(mods)
    ch += parse_table(r, SETTINGS_MID)
    cols = Record(offset=r.pos, kind="domcols")
    while True:
        koff = r.pos
        k = r.i16()
        if k == -1:
            cols.children.append(Field(offset=koff, name="end", codec="i16", value=-1))
            break
        cols.children.append(Record(offset=koff, kind="col", key=k, children=[
            Field(offset=koff, name="key", codec="i16", value=k),
            Field(offset=r.pos, name="rgba", codec="bytes", value=r.bytes(4))]))
    ch.append(cols)
    ch += parse_table(r, SETTINGS_TAIL)
    if version >= 638:
        ch += parse_table(r, [F("version_string", "xstr")])
    if version >= 641:
        # 6.40 (E79): i16 values until a 0 (hellenika2 1392 1391 1376 1363 1360; ulm60 1377 1399 1398 1396 1345
        # 1338 1334 1333); meaning unknown
        lst = Record(offset=r.pos, kind="list_641")
        while True:
            koff = r.pos
            k = r.i16()
            if k == 0:
                lst.children.append(Field(offset=koff, name="end", codec="i16", value=0))
            else:
                lst.children.append(Field(offset=koff, name="value", codec="i16", value=k, status=U))
            if k == 0:
                break
            if len(lst.children) > 1000:
                raise FormatError(f"settings: no end to the 6.40 list at {lst.offset:#x}")
        ch.append(lst)
    ch += parse_table(r, [F("sentinel", "i16")])
    rec = Record(offset=off, kind="settings", children=ch)
    _expect(rec, "sentinel", SETTINGS_SENTINEL)
    return rec


def parse_calendar(r: Reader) -> Record:
    rec = Record(offset=r.pos, kind="calendar")
    while True:
        koff = r.pos
        k = r.i32()
        if k == -1:
            rec.children.append(Field(offset=koff, name="end", codec="i32", value=-1))
            break
        rec.children.append(Record(offset=koff, kind="entry", key=k, children=[
            Field(offset=koff, name="key", codec="i32", value=k, status=U),
            Field(offset=r.pos, name="a", codec="i32", value=r.i32(), status=U),
            Field(offset=r.pos, name="b", codec="i32", value=r.i32(), status=U)]))
    rec.children.append(Field(offset=r.pos, name="sentinel", codec="i32", value=r.i32()))
    _expect(rec, "sentinel", CALENDAR_SENTINEL)
    return rec


def parse_passwords(r: Reader) -> Record:
    rec = Record(offset=r.pos, kind="passwords")
    coff = r.pos
    n = r.i32()
    rec.children.append(Field(offset=coff, name="count", codec="i32", value=n))
    if n < 0 or n > 10000:
        raise FormatError(f"implausible password count {n} at {coff:#x}")
    for i in range(n):
        rec.children.append(Field(offset=r.pos, name=f"pw{i}", codec="secret", value=r.secret()))
    return rec


def parse_planes(r: Reader) -> Record:
    rec = Record(offset=r.pos, kind="planes")
    while True:
        koff = r.pos
        k = r.i32()
        if k == -1:
            rec.children.append(Field(offset=koff, name="end", codec="i32", value=-1))
            break
        p = Record(offset=koff, kind="plane", key=k,
                   children=[Field(offset=koff, name="key", codec="i32", value=k)] + parse_table(r, PLANE_TABLE))
        _expect(p, "sentinel", PLANE_SENTINEL)
        rec.children.append(p)
    return rec


def parse_preamble(r: Reader, version: int, with_passwords: bool = True) -> list:
    """settings + calendar + passwords (ftherlnd only) + planes + two u16 (shared by trn and ftherlnd)."""
    out = [parse_settings(r, version), parse_calendar(r)]
    if with_passwords:
        out.append(parse_passwords(r))
    out.append(parse_planes(r))
    out += parse_table(r, [F("unk_a", "u16", U, note="0xffff in LADEr trn, 1 elsewhere"), F("unk_b", "u16", U, note="2 in all files")])
    return out
