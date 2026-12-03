"""Spell lists for `dom show spells`: the known spells (or the ones research would add) as compact rows, filtered
the way the game's spell screen filters them: by path, school, battle or ritual, and by what a caster can cast."""
from __future__ import annotations

import re

from ..constraints.knowledge import spells as K
from ..staticdata.decode import SCHOOLS, _scaled
from ..staticdata.loader import STATIC

LETTERS = {"fire": "F", "air": "A", "water": "W", "earth": "E", "astral": "S", "death": "D", "nature": "N",
           "glamour": "G", "blood": "B", "holy": "H"}
BY_LETTER = {v: k for k, v in LETTERS.items()}
ABBR = {"conjuration": "Conj", "alteration": "Alt", "evocation": "Evo", "construction": "Const", "enchantment": "Ench",
        "thaumaturgy": "Thaum", "blood": "Blood", "divine": "Divine", "none": "-"}
COLUMNS = ["id", "name", "school", "paths", "kind", "fatigue", "gems", "effect"]

# effects_spells.effect_number -> the kind the `--kind` filter uses (names: effects_info.csv)
SUMMON = {1, 21, 37, 38, 43, 50, 68, 89, 93, 100, 126}
BUFF = {10, 23, 13, 8, 17}
ENCHANT = {81, 82, 84}
KINDS = ("summon", "damage", "buff", "boost", "enchantment", "other")

# Battle spells that raise the caster's magic paths for the battle: the usual first slots of a battle mage's script.
# Keyed by (effect number, value): effect 23 = a buffs_2_types.csv bit, 10 = a buffs_1_types.csv bit, 81 = an
# enchantments.csv number. Texts follow the game's spell descriptions; the amounts are not in the data: +1 for the
# power spells is the user's (2026-11-12), the communion steps are the game's description. See RE_LOG E36.
PATH_BOOSTS = {
    (23, 262144): "+1 fire for the battle (caster)",
    (23, 4096): "+1 earth for the battle (caster), Reinvigoration 4, earth spells cost less fatigue",
    (23, 8192): "+1 air for the battle (caster), only while a Storm is on the battlefield",
    (23, 524288): "+1 water for the battle (caster), only underwater",
    (23, 1048576): "+1 nature for the battle (caster), regeneration, strength, tougher skin",
    (23, 128): "+1 in the elemental and sorcery paths for the battle (caster; F A W E S D N G)",
    (23, 131072): "more physical and magic power for the battle (caster; amount not known); horrors may come for the caster",
    (81, 40): "+1 astral for every mage on the battlefield, both sides",
    (23, 144115188075855872): "communion master: uses the slaves' power; all paths +1 with 2 slaves, +2 with 4, +3 with 8; "
                              "fatigue is shared, own-only spells also affect the slaves",
    (23, 288230376151711744): "communion slave: gives its power to the communion masters; takes their fatigue, which can kill",
}
BIT_TABLES = {10: "buffs_1_types", 23: "buffs_2_types", 11: "special_damage_types"}
_BITS: dict[str, list[tuple[int, str]]] = {}
# buffs_1_types.csv names two bits after the communion spells, which use buffs_2 (Communion Master 1263 and Slave
# 1264: effect 23, 2^57 and 2^58). The spells that set the buffs_1 bits are Proud Steed, Immaculate Mounts and Army
# of Immaculate Mounts (2^29) and Invisibility, Infernal Invisibility (2^30) (plan 21: Proud Steed read as a
# communion master and a path boost).
BIT_NAME_FIX = {("buffs_1_types", 536870912): "Mount Enhancement (Proud Steed, Immaculate Mounts)",
                ("buffs_1_types", 1073741824): "Invisible"}


def _bit_names(table: str, value: int) -> list[str]:
    """The named bits of a buff or affliction mask (unnamed and AI-flag bits are left out)."""
    if table not in _BITS:
        import csv
        from ..staticdata.loader import VANILLA
        with (VANILLA / f"{table}.csv").open(encoding="utf-8", newline="") as f:
            _BITS[table] = [(int(r["bit_value"]), BIT_NAME_FIX.get((table, int(r["bit_value"])), r["bit_name"]))
                            for r in csv.DictReader(f, delimiter="\t")]
    return [n for b, n in _BITS[table] if value & b and not n.startswith(("<", "?"))]


def path_boost(row: dict) -> str | None:
    """What a spell adds to the caster's (or everyone's) magic paths for the battle, None for other spells."""
    return PATH_BOOSTS.get((_effect_number(row), _int(row.get("damage"))))


def _int(v, default=0) -> int:
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return default


def parse_paths(text: str | None) -> set[str] | None:
    """`F`, `fire`, `F,A` or `FA` -> path names."""
    if not text:
        return None
    out = set()
    for part in re.split(r"[,\s]+", text.strip()):
        if part.lower() in LETTERS:
            out.add(part.lower())
        elif part and all(ch.upper() in BY_LETTER for ch in part):
            out.update(BY_LETTER[ch.upper()] for ch in part)
        elif part:
            raise ValueError(part)
    return out


def parse_school(text: str | None) -> str | None:
    if not text:
        return None
    t = text.lower()
    hits = [s for s in SCHOOLS.values() if s != "none" and s.startswith(t)]
    if len(hits) != 1:
        raise ValueError(text)
    return hits[0]


def parse_levels(text: str | None) -> tuple[int, int] | None:
    """`3` -> (3, 3); `3-5` -> (3, 5); `-4` -> (0, 4)."""
    if not text:
        return None
    lo, sep, hi = text.partition("-")
    return (int(lo or 0), int(hi)) if sep else (int(lo), int(lo))


def _effect_number(row: dict) -> int:
    e = STATIC.spell_effects.get(_int(row.get("effect_record_id"), -1)) or {}
    return _int(e.get("effect_number"), -1)


def effect_kind(row: dict) -> str:
    num = _effect_number(row)
    name = STATIC.effect_names.get(num, "")
    if path_boost(row):
        return "boost"
    if num in SUMMON or "Summon" in name:
        return "summon"
    if num in BUFF:
        return "buff"
    if num in ENCHANT:
        return "enchantment"
    if "{Wpn" in name or "Damage" in name:
        return "damage"
    return "other"


def _num(v, level: int) -> str:
    """`15+1/lvl`: 15 at the spell's own path level, 1 more for each level above it (the manual's "15+")."""
    s = _scaled(v, level)
    if isinstance(s, dict):
        return f"{s['at_minimum_level']}+{s['per_path_level']}/lvl" if "per_path_level" in s else f"{s['base']}+"
    return str(s)


def _step(base, per, level: int) -> str:
    b, p = _int(base), _int(per)
    return f"{b + p * level}+{p}/lvl" if p else str(b)


# effect 82 values that only show the target province to the caster's nation, by the game's own spell texts:
# 36 Scrying Pool, Astral Window, Eyes of the Condors, Whispers of the Wild; 37 Astral Projection; 138 Tapestry of Dreams
SCRY = (36, 37, 138)


def effect_text(row: dict) -> str:
    """One short phrase: what is summoned, or the effect's name with its number, then a battle spell's range and
    area. Numbers are at the spell's own path level; `+N/lvl` is what each level above it adds."""
    e = STATIC.spell_effects.get(_int(row.get("effect_record_id"), -1)) or {}
    num = _int(e.get("effect_number"), -1)
    dmg = _int(row.get("damage"))
    lvl = _int(row.get("pathlevel1"))
    kind = effect_kind(row)
    n = _num(row.get("effects_count"), lvl)
    if path_boost(row):
        text = ("path boost: " if path_boost(row)[0] in "+cm" else "caster boost: ") + path_boost(row)
    elif num == 68:                                 # Summon Animals, Animal Horde: the data names one unit only
        text = f"summon {n} mixed animals"
    elif num in BIT_TABLES and _bit_names(BIT_TABLES[num], dmg):
        text = ("affliction: " if num == 11 else "buff: ") + ", ".join(_bit_names(BIT_TABLES[num], dmg))
    elif kind == "summon" and dmg in STATIC.units:
        who = "commander " if num in (21, 89) else ""
        text = f"summon {who}{'' if n == '1' else n + ' '}{STATIC.unit_name(dmg)} ({dmg})"
    elif kind == "summon":
        text = "summon (varies)"
    else:
        name = re.sub(r"\s*(\{.*?\}|\(Type I+\)|\(\?\))", "", STATIC.effect_names.get(num, "") or f"effect {num}").strip()
        text = name.lower() if name else f"effect {num}"
        if num in ENCHANT:
            text = "global enchantment" if e.get("ritual") == "1" and num == 81 else (
                "battlefield enchantment" if num == 81 else
                "scry a province (shows what is in it)" if num == 82 and dmg in SCRY else "province enchantment")
        elif 500 <= num < 700 or text == "unknown":
            text = "special effect"
        if kind == "damage":
            text += f" {_num(row.get('damage'), lvl)}" + (f" x{n}" if n != "1" else "")
    if e.get("ritual") == "0":
        if _int(e.get("range_base")):
            text += f", range {_step(e.get('range_base'), e.get('range_per_level'), lvl)}"
        if _int(e.get("area_base")) or _int(e.get("area_per_level")):
            text += f", area {_step(e.get('area_base'), e.get('area_per_level'), lvl)}"
        if _int(e.get("area_battlefield_pct")):
            text += f", {_int(e['area_battlefield_pct'])}% of the battlefield"
    else:
        rng = K.provrange(_int(row.get("id")))
        if rng:
            text += f", range {rng} prov"
    if _int(row.get("next_spell")):
        text += f"; then {STATIC.spell_name(_int(row['next_spell'])) or row['next_spell']}"
    return text


def spell_row(sid: int) -> dict | None:
    row = STATIC.spells.get(sid)
    if row is None:
        return None
    req = K.path_requirements(sid)
    ritual = K.is_ritual(sid)
    school = SCHOOLS.get(_int(row.get("school"), -1), "none")
    return {"id": sid, "name": row.get("name"), "school": school, "level": _int(row.get("researchlevel")),
            "req": req, "ritual": ritual, "fatigue": _int(row.get("fatiguecost")), "gems": _int(row.get("gemcost")),
            "gem_path": K.primary_gem_path(sid), "kind": effect_kind(row), "row": row}


def as_list_row(s: dict) -> list:
    gems = f"{s['gems']}{LETTERS.get(s['gem_path'] or '', '')}" if s["gems"] else None
    return [s["id"], s["name"], f"{ABBR.get(s['school'], s['school'])} {s['level']}",
            "".join(f"{LETTERS.get(p, p)}{n}" for p, n in s["req"]),
            "ritual" if s["ritual"] else ("battle" if s["ritual"] is False else "?"),
            s["fatigue"] or None, gems, effect_text(s["row"])]


def can_cast(s: dict, levels: dict) -> bool:
    return bool(s["req"]) and all(levels.get(p, 0) >= n for p, n in s["req"])


def boosted(levels: dict) -> dict:
    """The caster's paths one higher. Only paths it already has: a boost does nothing for a path at 0 (manual,
    Empowerment: "Magic items which increase magic skill only work if the user's skill in that path is at least 1.
    This is also true of battlefield spells which confer a path bonus")."""
    return {p: v + 1 for p, v in levels.items() if v}


def researchable(ctx, levels: tuple[int, int] | None = None) -> list[int]:
    """Spells not known yet that research would add: by default the next level of each school. Spells restricted
    to other nations are left out (spell attribute 278). Hypothesis: the same rule reproduces 273 of the 277 spells
    MA Ulm knew at ai40 turn 40."""
    from ..cli.static import _spell_nations, spell_barred
    r = ctx.research
    have = r.get("levels", {})
    restricted = _spell_nations()
    known = ctx.known_spells
    out = []
    for sid, row in STATIC.spells.items():
        school = SCHOOLS.get(_int(row.get("school"), -1), "none")
        if school not in have or sid in known:
            continue
        lv = _int(row.get("researchlevel"))
        lo, hi = levels if levels else ((have[school] or 0) + 1,) * 2
        if not lo <= lv <= hi or lv <= (have[school] or 0):
            continue
        if restricted.get(sid) and ctx.nation not in restricted[sid] or spell_barred(sid, ctx.nation):
            continue
        out.append(sid)
    return out


def summary(spells: list[dict]) -> dict:
    """Counts instead of the list: per school and per path, `battle/ritual`."""
    def count(key) -> dict:
        out: dict = {}
        for s in spells:
            for k in key(s):
                c = out.setdefault(k, [0, 0])
                c[1 if s["ritual"] else 0] += 1
        return {k: f"{b} battle, {r} ritual" for k, (b, r) in out.items()}
    def ordered(d: dict, order: list) -> dict:
        return {k: d[k] for k in sorted(d, key=lambda k: order.index(k) if k in order else 99)}
    return {"known": len(spells),
            "by_school": ordered(count(lambda s: [s["school"]]), list(SCHOOLS.values())),
            "by_path": ordered(count(lambda s: [p for p, _ in s["req"]] or ["none"]), list(LETTERS))}


def select(spells: list[dict], *, paths: set[str] | None = None, school: str | None = None,
           levels: tuple[int, int] | None = None, ritual: bool | None = None, kind: str | None = None,
           words: list[str] | None = None, caster_levels: dict | None = None) -> list[dict]:
    out = []
    for s in spells:
        if paths and not paths & {p for p, _ in s["req"]}:
            continue
        if school and s["school"] != school:
            continue
        if levels and not levels[0] <= s["level"] <= levels[1]:
            continue
        if ritual is not None and bool(s["ritual"]) != ritual:
            continue
        if kind and s["kind"] != kind:
            continue
        if words and not all(w in (s["name"] or "").lower() for w in words):
            continue
        if caster_levels is not None and not can_cast(s, boosted(caster_levels)):
            continue
        out.append(s)
    order = list(SCHOOLS.values())
    out.sort(key=lambda s: (bool(s["ritual"]), order.index(s["school"]) if s["school"] in order else 99, s["level"], s["name"] or ""))
    return out
