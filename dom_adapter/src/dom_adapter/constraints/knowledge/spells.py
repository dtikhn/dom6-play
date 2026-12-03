"""Ritual facts from spells.csv, effects_spells.csv and attributes_by_spell.csv."""
from __future__ import annotations

from ...fileformat.kingdom import GEM_PATHS, PATH_NAMES
from ...staticdata.datasets import hidden
from ...staticdata.loader import STATIC

# attributes_by_spell attribute ids (attribute_keys.csv)
ATTR_PROVRANGE = 700            # #provrange: ritual range in provinces
ATTR_NO_WATER_TRACE = 705       # range cannot trace through water provinces
ATTR_NO_LAND_TRACE = 706        # range cannot trace over land
ATTR_DURATION_EXTRA = 709       # "Duration 1 month+": extra gems extend the duration (hypothesis)
ATTR_SITE_REQUIRED = 711
ATTR_COAST_ONLY = 713
ATTR_CASTER_FLYING = 715
ATTR_ABILITY_REQUIRED = 718
ATTR_ABILITY_PREVENTS = 719
ATTR_UNIQUE_TARGET = 725
ATTR_FORT_ONLY = 730            # only castable in a forted province
ATTR_OWN_TARGET = 738           # #onlyowndst
CONDITION_ATTRS = (701, 702, 703, 704, ATTR_NO_WATER_TRACE, ATTR_NO_LAND_TRACE, ATTR_SITE_REQUIRED, ATTR_COAST_ONLY,
                   ATTR_CASTER_FLYING, ATTR_ABILITY_REQUIRED, ATTR_ABILITY_PREVENTS, ATTR_UNIQUE_TARGET, ATTR_FORT_ONLY,
                   ATTR_OWN_TARGET)


def row(spell: int) -> dict | None:
    return STATIC.spells.get(spell)


def _int(v, default=0) -> int:
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return default


def is_ritual(spell: int) -> bool | None:
    r = row(spell)
    if r is None:
        return None
    eff = STATIC.spell_effects.get(_int(r.get("effect_record_id"), -1))
    if eff is None:
        return None
    return eff.get("ritual") == "1"


def is_global(spell: int) -> bool:
    """A global enchantment: a ritual whose effect is number 81 (53 spells, Mother Oak ... Utterdark; RE_LOG E51)."""
    r = row(spell)
    eff = STATIC.spell_effects.get(_int(r.get("effect_record_id"), -1)) if r else None
    return bool(eff) and eff.get("ritual") == "1" and _int(eff.get("effect_number"), -1) == 81


# Ritual effects that act on a province: with no #provrange the province is the caster's own, and the order file
# must name it (RE_LOG E77: Hellenika's Gold of the Korrigan, effect 48, with param3 0 ran on "lnr 0" and did
# nothing; with the caster's province it paid out). 48 is host-confirmed; 63 (fort), 82 (local enchantment) and
# 84 (walls, domes) act on a province the same way (hypothesis). Summons keep param3 0, as the GUI writes.
HERE_EFFECTS = (48, 63, 82, 84)


def acts_here(spell: int) -> bool:
    """An unranged ritual whose effect lands on a province: the caster's own."""
    r = row(spell)
    eff = STATIC.spell_effects.get(_int(r.get("effect_record_id"), -1)) if r else None
    return (bool(eff) and eff.get("ritual") == "1" and _int(eff.get("effect_number"), -1) in HERE_EFFECTS
            and provrange(spell) is None)


def gem_cost(spell: int) -> int:
    """The listed cost: for rituals the minimum (extra gems may extend the duration)."""
    r = row(spell)
    return _int(r.get("gemcost")) if r else 0


def path_requirements(spell: int) -> list[tuple[str, int]]:
    """[(path name, level)] the caster needs; path index -1 (none) is skipped."""
    r = row(spell)
    out = []
    if r is None:
        return out
    for p, lv in (("path1", "pathlevel1"), ("path2", "pathlevel2")):
        pi = _int(r.get(p), -1)
        if 0 <= pi < len(PATH_NAMES) and _int(r.get(lv)) > 0:
            out.append((PATH_NAMES[pi], _int(r.get(lv))))
    return out


def primary_gem_path(spell: int) -> str | None:
    """The gem path the ritual's cost is paid in (path1), None when the spell has no path or is holy."""
    r = row(spell)
    if r is None:
        return None
    pi = _int(r.get("path1"), -1)
    return GEM_PATHS[pi] if 0 <= pi < len(GEM_PATHS) else None


def attributes(spell: int) -> list[tuple[int, str]]:
    return STATIC.spell_attributes.get(spell, [])


def attribute(spell: int, attr: int) -> str | None:
    for a, v in attributes(spell):
        if a == attr:
            return v
    return None


def provrange(spell: int) -> int | None:
    v = attribute(spell, ATTR_PROVRANGE)
    return _int(v) if v is not None else None


def extends_duration(spell: int) -> bool:
    return attribute(spell, ATTR_DURATION_EXTRA) is not None


GLOBAL_GEMS_NOTE = ("global enchantment: every gem above the minimum makes it harder to remove, +1 each against Dispel and "
                    "against a global cast to replace it (the caster's levels above the requirement count +5 each); a "
                    "ritual takes at most 100 gems per path level of the caster; it ends when the caster dies")


def extra_gems_note(spell: int) -> str:
    """What gems above a ritual's listed cost buy (manual p. 77 for globals; `--gems N` on `dom order cast`)."""
    if is_global(spell):
        return GLOBAL_GEMS_NOTE
    if extends_duration(spell):
        return "extra gems extend the duration, one per extra month"
    return "extra gems extend the duration of limited-duration rituals"


def conditions(spell: int) -> list[dict]:
    """Casting conditions the data states, with the inspector's label."""
    keys = STATIC.attribute_keys
    out = []
    for a, v in attributes(spell):
        if a in CONDITION_ATTRS:
            out.append({"attribute": a, "name": keys.get(a, {}).get("name", str(a)), "value": v})
    return out


EFFECT_SITE_SEARCH = 48         # remote site search of one path: raw_argument is the path index (Arcane Probing 665: 4)


def site_search_rituals() -> dict[str, dict]:
    """path name -> the cheapest-to-research ritual that searches a province for that path's sites from afar
    (Dark Knowledge, Arcane Probing, Haruspex ...): {"id", "name", "school" (index), "level", "path", "path_level"}."""
    out: dict[str, dict] = {}
    for sid, s in STATIC.spells.items():
        e = STATIC.spell_effects.get(_int(s.get("effect_record_id"), -1))
        if not e or _int(e.get("effect_number")) != EFFECT_SITE_SEARCH or _int(e.get("ritual")) != 1:
            continue
        if hidden("spell", sid):
            continue
        arg = _int(e.get("raw_argument"), -1)
        if not 0 <= arg < len(GEM_PATHS):
            continue
        req = path_requirements(sid)
        rec = {"id": sid, "name": s.get("name"), "school": _int(s.get("school"), -1), "level": _int(s.get("researchlevel")),
               "path": req[0][0] if req else None, "path_level": req[0][1] if req else None}
        cur = out.get(GEM_PATHS[arg])
        if cur is None or rec["level"] < cur["level"]:
            out[GEM_PATHS[arg]] = rec
    return out
