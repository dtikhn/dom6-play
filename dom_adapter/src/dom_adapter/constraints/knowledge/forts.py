"""Fort types, the tier table and each nation's ladder (data/forts.json).

A nation builds along one ladder: the standard forts (Palisades, Fortress,
Castle, Citadel, Grand Citadel), Fortified Cities, Giant forts or Ice forts
(manual chapter 17 "Buildings:" line; attribute 354 `#buildfort` names the
first rung). How far it climbs is attribute 351 `#fortera` when present
(0 palisades only, 1 fortress, 2 castle, 3 citadel, 4 better), else the era
default (manual 3.4.3.1: early fortress, middle castle, late citadel) shifted
by the manual's Primitive / Very Primitive / Advanced; the two agree on every
nation that has both (E18). A commander with the mason trait builds one tier
higher; the Grand Citadel needs a citadel nation and a mason. Each fort is
built on the previous one. The tier table (gold, months, admin, commander
points, recruitment bonus, supply, wall) is the manual's for the standard
ladder; the other ladders are placed on it by rung (hypothesis), except the
walls, which are measured per fort type and differ (`wall_max`, E70: Giant
Fortress 1000, Walled City 400, Wooden Fort 300).
"""
from __future__ import annotations

from functools import lru_cache

from ...staticdata.loader import STATIC
from ..evidence import CONFIRMED, HYPOTHESIS, UNKNOWN, Fact
from . import manual, measured, nation_attrs


@lru_cache(maxsize=None)
def _data() -> dict:
    return measured.load_json("forts.json")


def name(fort_type: int | None) -> str | None:
    if not fort_type:
        return None
    return _data()["types"].get(str(fort_type), f"fort type {fort_type}")


def ladder_of(fort_type: int) -> tuple[str, int] | None:
    """(ladder name, tier index) of a fort type, None for one-off forts."""
    for lname, types in _data()["ladders"].items():
        if fort_type in types:
            return lname, types.index(fort_type)
    return None


def tier_index(fort_type: int) -> int | None:
    pos = ladder_of(fort_type)
    return pos[1] if pos else None


def tier(fort_type: int) -> dict | None:
    i = tier_index(fort_type)
    tiers = _data()["tiers"]
    return tiers[i] if i is not None and i < len(tiers) else None


def com_points(fort_type: int | None) -> tuple[int, bool] | None:
    """(commander point bonus, measured?) of a fort: the tier table's for a ladder fort, the measured value for a
    one-off fort that has one (Bramble Fort: +1, asph1), None when nothing is known."""
    if not fort_type:
        return None
    one_off = _data().get("type_com_points", {}).get(str(fort_type))
    if one_off is not None:
        return int(one_off), True
    t = tier(fort_type)
    return (t.get("com_points") or 0, t.get("name") in ("palisades", "citadel")) if t else None


def wall_max(fort_type: int | None) -> int | None:
    """Full wall points of a fort type: measured per type (forts.json `type_wall`, E70: Giant Fortress 1000, Walled
    City 400 ...), else the guess for an unseen type, else the tier's (standard ladder)."""
    if not fort_type:
        return None
    d = _data()
    for key in ("type_wall", "type_wall_guess"):
        v = d.get(key, {}).get(str(fort_type))
        if v is not None:
            return int(v)
    t = tier(fort_type)
    return t["wall"] if t else None


def walls(p: dict) -> dict | None:
    """Wall points of a province's fort now and at full strength (`wall_max`: palisades 200 ... citadel 1500, other
    families their own).
    A siege wears them down each month (ai40 province 11: 1000, 939, ..., 9, 0); walls at 0 can be stormed (the
    game: "We can storm the fort any time now"); they are repaired once the siege lifts (E29)."""
    if not p.get("fort_type"):
        return None
    now = p.get("wall_integrity")
    return {"now": now, "max": wall_max(p["fort_type"]), "down": now == 0}


def era_of(nation: int | None) -> int | None:
    try:
        return int((STATIC.nations.get(nation or -1) or {}).get("era") or 0) or None
    except ValueError:
        return None


def family(nation: int | None) -> str:
    fam = manual.buildings(nation).get("fort_family")
    if fam:
        return fam
    first = nation_attrs.first(nation, nation_attrs.BUILD_FORT)
    pos = ladder_of(first) if first else None
    return pos[0] if pos else "standard"


def ladder(nation: int | None) -> list[int | None]:
    """The nation's ladder: the one its first fort (#buildfort) belongs to, else its manual family."""
    first = nation_attrs.first(nation, nation_attrs.BUILD_FORT)
    if first:
        pos = ladder_of(first)
        return list(_data()["ladders"][pos[0]]) if pos else [first]
    return list(_data()["ladders"].get(family(nation), _data()["ladders"]["standard"]))


def max_tier(nation: int | None, era: int | None = None) -> Fact:
    fe = nation_attrs.fort_era(nation)
    if fe == 0:     # the modding manual: "0 = palisades only" (Hellenika's Karanaac)
        return Fact(0, CONFIRMED, "nation attribute 351 (#fortera 0): the modding manual says palisades only")
    if fe is not None:
        return Fact(_data()["fortera_max_tier"].get(str(fe), 3), HYPOTHESIS, f"nation attribute 351 (#fortera {fe})")
    era = era or era_of(nation)
    base = _data()["era_max_tier"].get(str(era), 2) if era else 2
    lvl = manual.buildings(nation).get("fort_level", 0)
    return Fact(max(0, min(4, base + lvl)), HYPOTHESIS,
                f"era {era} standard" + (f" {lvl:+d} ({manual.source(nation)})" if lvl else ""))


def surcharge_pct(nation: int | None) -> int:
    """Percent added to (or taken off) the nation's fort prices: the manual's entry, or a mod's #fortcost (Hellenika:
    U -50, Nephelococcygia +100)."""
    pct = manual.buildings(nation).get("fort_surcharge_pct")
    if pct is not None:
        return pct
    from .prices import mod_nation_extras
    v = mod_nation_extras(nation).get("fortcost")
    return v if isinstance(v, int) else 0


def first_fort(nation: int | None) -> Fact:
    return nation_attrs.first_fort(nation)


def next_fort(nation: int | None, current_type: int, era: int | None = None, mason: bool = False) -> Fact:
    """The fort type the nation would build in a province with `current_type` (0 = none);
    value None when nothing more can be built there."""
    if not current_type:
        return first_fort(nation)
    idx = tier_index(current_type)
    if idx is None:
        return Fact(None, UNKNOWN, f"{name(current_type)} is not on a known ladder")
    cap = max_tier(nation, era)
    limit = cap.value + (1 if mason else 0)
    lad = ladder(nation)
    if idx >= limit or idx + 1 >= len(lad) or lad[idx + 1] is None:
        why = f"{name(current_type)} is the highest fort this nation builds ({cap.source}" + (", with a mason" if mason else "") + ")"
        return Fact(None, HYPOTHESIS, why)
    return Fact(lad[idx + 1], HYPOTHESIS, f"next rung of the {family(nation)} ladder ({cap.source})")


def is_mason(unit_row: dict | None) -> bool:
    try:
        return int((unit_row or {}).get("mason") or 0) > 0
    except ValueError:
        return False


def describe(fort_type: int | None) -> dict:
    t = tier(fort_type) if fort_type else None
    return {"type": fort_type, "name": name(fort_type), **({k: v for k, v in t.items() if k != "name"} if t else {})}
