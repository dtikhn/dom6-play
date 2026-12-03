"""Who fights for a province defence (PD) number, and who mans the walls at a storm.

The PD number is not a head count, and the defenders differ by nation, by the province's population type and by
whether a fort stands there. The rule below is the modding manual's (#defcom1 ... #defmult2b for nations, the
poptype commands for populations), with the details fixed by eleven PD battles of the srvtest game (RE_LOG E65)
and refit on the PD battles of foxgame (E89):

- every land province with PD has the nation's defence commander (#defcom1);
- a province WITH a fort (the capital included) fields national units only: #defunit1/1b/1c at `mult/10` per point,
  and from PD 20 the bonus units #defunit2/2b at `mult/10` per point above 19, plus #defcom2;
- a province WITHOUT a fort fields its population's units at `mult/10` per point; from PD 20 the population's
  commander joins and the national #defunit1/1b/1c come at `mult/10` per point above 19;
- under water (E89) the nation's #uwdef* set (attributes 171-180) takes the place of the land set (not measured).
  A nation without one (Ulm, Marignon) fields no national unit there, fort or not: the population's units at
  `mult/10` per point, its commander from PD 1 and a second one from PD 20 (Tritons and Mermen, measured);
- global enchantments add defenders in the caster's provinces (E89): Mechanical Militia 2 x PD + 1 Mechanical Men
  and, from PD 20, PD - 18 Iron Flies (four battles, exact; the manual says "+1" per point); Fata Morgana by the
  manual only (a range from its words to the same doubling);
- a STORM does not meet the PD: the walls are manned by the fort owner's #wallunit/#wallmult (attributes 345/346
  and 348/349) at `mult x level` (palisades 1, fortress 2, castle 3, citadel 4) and its #wallcom (347, 350),
  whatever the PD (E89: Ulm 12/36/48 Pikeneers and as many Crossbowmen at palisades/castle/citadel at PD 15-35,
  Marignon 32 Crossbowmen + 30 Halberdiers at a fortress, 48 + 45 at a castle).

Counts round down. A PD raised in the orders of a turn fights at its new value in that turn's battles (foxgame:
1 -> 20, 30 -> 50, 1 -> 60): the estimate is for the PD the turn file shows.

Nation attributes (attributes_by_nation.csv; the inspector calls them unknown, matched by unit names):
74 defcom1, 75 defcom2, 76/77 defunit1/1b, 78/79 defunit2/2b, 80-83 defmult1/1b/2/2b, 84/85 defunit1c/defmult1c;
171/172 uwdefcom1/2, 173/174 uwdefunit1/1b, 175/176 uwdefunit2/2b, 177-180 their multipliers (Atlantis, R'lyeh by
unit names); 345/346 and 348/349 wallunit/wallmult, 347 and 350 wallcom (Ulm, Marignon by the storms).
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from ...staticdata.loader import STATIC
from . import nation_attrs as NA

DEFCOM1, DEFCOM2 = 74, 75
UNITS1 = ((76, 80, 20), (77, 81, 10), (84, 85, 10))      # (unit attribute, multiplier attribute, default multiplier)
UNITS2 = ((78, 82, 10), (79, 83, 10))
UW_DEFCOM1, UW_DEFCOM2 = 171, 172
UW_UNITS1 = ((173, 177, 20), (174, 178, 10))
UW_UNITS2 = ((175, 179, 10), (176, 180, 10))
WALL_UNITS = ((345, 346), (348, 349))
WALL_COMS = (347, 350)
BONUS_FROM = 20
POP_MAX_PER_10 = 30         # the most units any population type gives per 10 points (Atavi Apes; Militia, Longbow, Knight)
SPREAD = 0.2                # the text gives a range when the high end exceeds the low by more than this
EVIDENCE = ("measured on 11 province-defence battles of srvtest (E65) and 230 of foxgame (E89); other nations by "
            "the same rule")
WALL_EVIDENCE = "measured on 11 storms of foxgame, Ulm and Marignon at palisades, fortress, castle and citadel (E89)"
# Global enchantments that add PD units in the caster's provinces: (unit, per point, plus, from PD, minus) gives
# per * (pd - minus) + plus for pd >= from. `manual` marks those not measured: their range is literal .. 2 x n + 1.
ENCHANTMENTS = {
    "Mechanical Militia": {"units": ((532, 2, 1, 1, 0), (3232, 1, 0, 20, 18)), "manual": False,
                           "evidence": "measured on 4 foxgame battles (PD 20, 50, 50, 60), exact; the manual says +1 "
                                       "per point"},
    "Fata Morgana": {"units": ((297, 2, 0, 1, 0), (3233, 1, 0, 1, 0), (696, 1, 0, 20, 19)), "manual": True,
                     "evidence": "the manual only; range from its words to the doubling measured on Mechanical Militia"},
}
NOT_COUNTED = {"Guardians of the Deep": "sea monsters by terrain under water, not counted"}


@lru_cache(maxsize=1)
def _poptypes() -> dict:
    p = Path(__file__).resolve().parents[1] / "data" / "poptype_recruits.json"
    return json.loads(p.read_text(encoding="utf-8")).get("types") or {}


def poptype_pd(poptype: int | None) -> tuple[int | None, list[tuple[int, int]]]:
    """(commander, [(unit, multiplier)]) of a population type's defence, from its `pd` string "45:18x10,25x10,19x3"."""
    s = (_poptypes().get(str(poptype)) or {}).get("pd") if poptype else None
    if not s:
        return None, []
    com, _, rest = s.partition(":")
    units = []
    for part in rest.split(","):
        u, _, m = part.partition("x")
        if u.strip().isdigit():
            units.append((int(u), int(m) if m.strip().isdigit() else 10))
    return (int(com) if com.strip().isdigit() else None), units


def _national(nation: int | None, table) -> list[tuple[int, int]]:
    out = []
    for unit_attr, mult_attr, default in table:
        u = NA.first(nation, unit_attr)
        if u:
            out.append((u, NA.first(nation, mult_attr) or default))
    return out


def _rows(units: dict[int, int]) -> list[dict]:
    return [{"unit": u, "name": STATIC.unit_name(u), "count": n} for u, n in sorted(units.items(), key=lambda x: -x[1])]


def _wall_level(fort_type: int) -> tuple[int, int, int] | None:
    """(level, low, high) of a fort for its wall defenders: palisades 1 ... citadel 4 (grand citadel 5, not seen);
    other ladders by rung; a one-off fort from its full walls, a level of slack either way."""
    from . import forts
    i = forts.tier_index(fort_type)
    if i is not None:
        return i + 1, i + 1, i + 1
    wall = forts.wall_max(fort_type)
    if not wall:
        return None
    lv = 1 if wall <= 300 else 2 if wall <= 500 else 3 if wall <= 1000 else 4
    return lv, max(1, lv - 1), min(4, lv + 1)


def walls(nation: int | None, fort_type: int | None) -> dict | None:
    """The wall defenders a storm meets, or None: the fort owner's wall units at `mult x level` and its wall
    commanders, the same at any PD (E89)."""
    if not nation or not fort_type:
        return None
    lv = _wall_level(fort_type)
    if not lv:
        return None
    level, lo, hi = lv
    units: dict[int, int] = {}
    per_level = 0
    for unit_attr, mult_attr in WALL_UNITS:
        for u, m in zip(NA.values(nation, unit_attr), NA.values(nation, mult_attr)):
            if u > 0:
                units[u] = units.get(u, 0) + m * level
                per_level += m
    coms = [c for a in WALL_COMS for c in NA.values(nation, a) if c > 0]
    if not units and not coms:
        return None
    return {"defenders": sum(units.values()) + len(coms), "range": [per_level * lo + len(coms), per_level * hi + len(coms)],
            "units": _rows(units), "commanders": [{"unit": u, "name": STATIC.unit_name(u)} for u in coms],
            "evidence": WALL_EVIDENCE if lo == hi else WALL_EVIDENCE + "; this fort's level is a guess from its walls"}


def _enchantment_units(nation: int, pd: int, enchantments) -> tuple[dict[int, int], int, list[str]]:
    """(units at the estimate, extra units at the high end, notes) that `nation`'s global enchantments add to a PD.
    `enchantments`: `GameState.enchantments()` rows, or spell names taken as the nation's own."""
    est: dict[int, int] = {}
    extra = 0
    notes = []
    for e in enchantments or ():
        if isinstance(e, dict):
            name, caster = (e.get("spell") or {}).get("name"), (e.get("nation") or {}).get("id")
        else:
            name, caster = e, nation
        if caster != nation:
            continue
        if name in NOT_COUNTED:
            notes.append(f"{name}: {NOT_COUNTED[name]}")
        spec = ENCHANTMENTS.get(name)
        if not spec:
            continue
        for u, per, plus, start, minus in spec["units"]:
            if pd >= start:
                n = per * (pd - minus) + plus
                est[u] = est.get(u, 0) + n
                extra += n + 1 if spec["manual"] else 0
        notes.append(f"{name}: {spec['evidence']}")
    return est, extra, notes


def lineup(nation: int | None, pd: int | None, *, fort: bool, poptype: int | None = None, underwater: bool = False,
           enchantments=(), fort_type: int | None = None, fort_owner: int | None = None) -> dict | None:
    """The defenders a PD of `pd` puts in the field for `nation`, or None when nothing can be said (no PD and no
    walls, or a nation without defence attributes). `defenders` is the estimate and `range` [low, high] its spread
    where a factor is not measured (an unknown population, a manual-only enchantment). With `fort_type`, `storm`
    holds the wall defenders of the fort's owner."""
    if not nation:
        return None
    storm = walls(fort_owner or nation, fort_type) if fort_type and not underwater else None
    pd = pd if pd and pd > 0 else 0
    if not pd or not NA.first(nation, DEFCOM1):
        return None if not storm else {"pd": pd, "defenders": 0, "range": [0, 0], "units": [], "commanders": [],
                                       "population_known": True, "evidence": EVIDENCE, "storm": storm}
    uw_com = NA.first(nation, UW_DEFCOM1) if underwater else None
    units: dict[int, int] = {}
    commanders = [uw_com] if underwater else [NA.first(nation, DEFCOM1)]
    commanders = [c for c in commanders if c]

    def add(pairs, points):
        for u, m in pairs:
            n = points * m // 10
            if n > 0:
                units[u] = units.get(u, 0) + n

    above = pd - (BONUS_FROM - 1)
    t1, t2, c2 = (UW_UNITS1, UW_UNITS2, UW_DEFCOM2) if underwater else (UNITS1, UNITS2, DEFCOM2)
    national = not underwater or bool(uw_com)
    pop_com, pop_units = poptype_pd(poptype)
    if fort and national:
        add(_national(nation, t1), pd)
        if pd >= BONUS_FROM:
            add(_national(nation, t2), above)
            if NA.first(nation, c2):
                commanders.append(NA.first(nation, c2))
    else:
        add(pop_units, pd)
        if not national and pop_com:
            commanders.append(pop_com)        # no national commander under water: the population's leads (E89)
        if pd >= BONUS_FROM:
            if pop_com:
                commanders.append(pop_com)
            if national:
                add(_national(nation, t1), above)
    pop_known = (fort and national) or bool(pop_units)
    ench, extra, notes = _enchantment_units(nation, pd, enchantments)
    for u, n in ench.items():
        units[u] = units.get(u, 0) + n
    total = sum(units.values()) + len(commanders)
    high = total + extra
    if not pop_known:       # the local population is not known: up to the richest population type's share
        high += pd * POP_MAX_PER_10 // 10 + (1 if pd >= BONUS_FROM else 0)
    ev = EVIDENCE + ("; under water by the #uwdef attributes, not measured" if underwater and uw_com else "")
    out = {"pd": pd, "defenders": total, "range": [total, high], "units": _rows(units),
           "commanders": [{"unit": u, "name": STATIC.unit_name(u)} for u in commanders],
           "population_known": pop_known, "evidence": ev}
    if ench:
        out["enchantment_units"] = _rows(ench)
    if notes:
        out["notes"] = notes
    if storm:
        out["storm"] = storm
    return out


def _count(n: int, rng) -> str:
    lo, hi = rng if rng else (n, n)
    return f"~{lo}-{hi}" if hi > lo * (1 + SPREAD) else f"~{n}"


def short(d: dict | None, *, field: bool = True, storm: bool = True) -> str:
    """"~49 defenders", "~90-160 defenders", "~45 defenders, ~98 on the walls at a storm"; `field` / `storm` False
    leave out the PD's or the walls' part."""
    if not d:
        return ""
    parts = []
    if field and d["defenders"]:
        parts.append(f"{_count(d['defenders'], d.get('range'))} defenders")
    s = d.get("storm") if storm else None
    if s:
        parts.append(f"{_count(s['defenders'], s.get('range'))} on the walls at a storm")
    return ", ".join(parts)


def text(d: dict | None) -> str:
    """"~49 defenders: 20 Militia, 20 Light Cavalry, 6 Heavy Cavalry, 1 Crossbowman + 2 commanders", then the wall
    defenders of a fort."""
    if not d:
        return ""
    def listing(x: dict) -> str:
        n = len(x["commanders"])
        coms = f"{n} commander{'s' if n != 1 else ''}"
        units = ", ".join(f"{r['count']} {r['name']}" for r in x["units"])
        return f"{units} + {coms}" if units else coms

    out = []
    if d["defenders"]:
        t = f"{_count(d['defenders'], d.get('range'))} defenders: {listing(d)}"
        if not d["population_known"]:
            t += " (the local population's troops are not known and not counted)"
        out.append(t)
    s = d.get("storm")
    if s:
        out.append(f"a storm meets {_count(s['defenders'], s.get('range'))} on the walls: {listing(s)}")
    return "; ".join(out)


def of_province(p: dict, enchantments=()) -> dict | None:
    """The line-up for a province dict of `GameState.provinces()`; None out of sight or without PD and walls.
    `enchantments`: `GameState.enchantments()`, for the global ones that add defenders."""
    if not p.get("visible", True) or not (p.get("defence") or p.get("fort_type")):
        return None
    from ...staticdata import terrain
    owner = (p.get("owner") or {}).get("id")
    return lineup(owner, p.get("defence"), fort=bool(p.get("fort_type")),
                  poptype=(p.get("population_type") or {}).get("id"),
                  underwater=terrain.is_sea(p.get("terrain_mask") or 0), enchantments=enchantments,
                  fort_type=p.get("fort_type"), fort_owner=p.get("fort_owner"))
