"""Map move: how far an army gets in one month (manual 6.1, "half-steps").

Leaving a province and entering the next each cost a half-step by the province's terrain; the army pays out of the
map move of its slowest unit. A plain move to a province that is not next door is legal when the cheapest way costs
no more than the map move; otherwise the host drops it (`invalid host_order 1`).

Measured (RE_LOG E44, `tools/oracle/exp_e44_grid.py` and `exp_e44_ulm.py`), with the map move as the unit screen
shows it (`unit_points`: the data's value, +2 for a commander, minus armor encumbrance; old or afflicted commanders
left out). E44 scored the probes against the map file's terrain, which has no forest, swamp, waste, farm or
highlands on a random map; scored again with the real terrain (E53) the manual's table fits every sure mover:
- Muspelheim (ea_diff_game turn 25, 43 moves two borders away): plains and farm 3, Mountains 3 (not in the manual's
  table), forest 5, +1 in a province with Cold 1 or more (the manual's "snow"), enemy land +4. Its giants have
  `snowmove` in the unit data and pay no snow: with it they cross forests at Cold 3 as the host let them.
- Arcoscephale (ea_diff_game, 11 sure moves, all refused): its land is forest, highlands, waste and swamp; every
  refusal is one the table prices above the map move (a 14-point Commander over a forest: 16).
- Ulm (ulm60 turn 60, 26 sure moves): all fit but the mounted Black Lord (10 by the formula, made a way of 18).
Open: mounted commanders, unit types with an old-scale data value, and three kinds of unsure movers one point off
(Gygja through a mountain swamp, Muspelgygja through two forests). Waste, highlands and swamp are confirmed only
from the refusing side; caves and flying are the manual's, not measured.

NOT WIRED INTO THE ORDERS: a stop two provinces off that the host refuses loses the whole order, a stop next door
never does. This module is the reference for the probes.
"""
from __future__ import annotations

from dataclasses import dataclass

from ...staticdata import terrain as T
from ...staticdata.loader import STATIC

# half-step costs for ground units (manual p47); a province with several terrains pays the dearest
GROUND = (("swamp", 7, "swampsurvival"), ("highlands", 6, "mountainsurvival"), ("forest", 5, "forestsurvival"),
          ("waste", 5, "wastesurvival"), ("sea", 5, None), ("cave", 4, None))
PLAINS = 3                # also Mountains (E44)
SNOW = 1                  # a province with Cold 1 or more (E44; spring, no season shift)
ENEMY, ENEMY_STEALTH, ENEMY_FLYING = 4, 3, 1     # 4 fits Muspelheim (E44); the other two are the manual's
FLYING, FLYING_CAVE = 3, 5
SURVIVAL = 2


def _flag(row: dict, key: str) -> bool:
    return (row.get(key) or "0") not in ("", "0")


def _num(v) -> int:
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return 0


COMMANDER_BONUS = 2       # manual 6.1 "All commanders +2"; user, game screen: Mystic 14 in the data, 16 shown
OLD_AGE = 2               # user, game screen: an old Mystic shows 14; the penalty can grow with age


def unit_points(tid: int, commander: bool = False) -> int:
    """Map Move as the unit screen shows it for a healthy unit of this type: the data's value, +2 for a commander,
    minus the encumbrance of its armor and shield (user, game screen 2026-11-14: Commander of Ulm 14 + 2 - 6 = 10).
    Old age, limp and items change it further. Unit types whose data value is 1 to 3 (about 770, the Master Smith
    among them) carry an older scale there: their real value is not known."""
    row = STATIC.units.get(tid) or {}
    pts = _num(row.get("mapmove")) + (COMMANDER_BONUS if commander else 0)
    if not _flag(row, "noarmormapmovepenalty"):
        armors = STATIC.armors
        pts -= sum(_num((armors.get(_num(row.get(k))) or {}).get("enc")) for k in ("armor1", "armor2", "armor3", "armor4")
                   if row.get(k))
    return pts


def is_old(unit: dict) -> bool | None:
    """Past the old-age threshold (`maxage`; 50 when the data gives none for a unit of human size or less). None: not known."""
    row = STATIC.units.get((unit.get("type") or {}).get("id")) or {}
    age = unit.get("age")
    if age is None:
        return None
    limit = _num(row.get("maxage")) or (50 if _num(row.get("size")) <= 3 else 0)
    return age >= limit if limit else None


@dataclass(frozen=True)
class Mover:
    points: int                      # map move of the slowest unit
    flying: bool = False
    stealthy: bool = False
    survival: frozenset = frozenset()
    slowest: str = ""
    sure: bool = True                # False: old age, an affliction or an old-scale data value makes `points` a guess
    snowmove: bool = False           # every unit has `snowmove`: snow costs nothing (E53)


def mover(ctx, cnr) -> Mover | None:
    """The army of a commander as the movement rules see it: every unit must fly, be stealthy or have a survival
    for the army to have it; the commander's items add to its own map move."""
    d = ctx.commander(cnr)
    if d is None or not d["unit"]:
        return None
    units = ctx.own_units
    from ...model.commander_info import has_ability, is_mount, mounts_by_rider
    linked = mounts_by_rider(units)
    fly = has_ability(d["unit"], "flying", linked)      # a rider on a flying mount flies (E77)
    crow = STATIC.units.get(d["unit"]["type"]["id"]) or {}
    bonus = sum(_num((STATIC.items.get(i["id"]) or {}).get("mapmovebonus")) for i in (d.get("items") or {}).values()
                if not i.get("inactive"))
    old = is_old(d["unit"])
    sure = not old and not d["unit"].get("afflictions") and _num(crow.get("mapmove")) > 3
    rows = [(crow, unit_points(d["unit"]["type"]["id"], commander=True) + bonus - (OLD_AGE if old else 0))]
    for s in d["squads"]:
        for u in s["units"]:
            tid = (units.get(u) or {}).get("type", {}).get("id")
            if tid is None or is_mount(units[u]):
                continue
            r = STATIC.units.get(tid) or {}
            rows.append((r, unit_points(tid)))
            fly = fly and has_ability(units[u], "flying", linked)
            sure = sure and _num(r.get("mapmove")) > 3
    slow = min(rows, key=lambda x: x[1])
    surv = frozenset(k for k in ("swampsurvival", "mountainsurvival", "forestsurvival", "wastesurvival")
                     if all(_flag(r, k) for r, _ in rows))
    return Mover(slow[1], fly, all(_flag(r, "stealthy") for r, _ in rows), surv,
                 slow[0].get("name") or "", sure, all(_flag(r, "snowmove") for r, _ in rows))


def half_step(mask: int, enemy: bool, m: Mover, cold: int = 0) -> int:
    """One half-step (leaving or entering) of a province with this terrain mask and Cold scale."""
    if m.flying:
        return (FLYING_CAVE if T.has(mask, "cave") else FLYING) + (ENEMY_FLYING if enemy else 0)
    snow = SNOW if cold >= 1 and not m.snowmove else 0
    cost = PLAINS + snow
    for kind, c, surv in GROUND:
        if T.has(mask, kind):
            cost = max(cost, c - (SURVIVAL if surv in m.survival else 0) + snow)
    return cost + ((ENEMY_STEALTH if m.stealthy else ENEMY) if enemy else 0)


def path_cost(ctx, m: Mover, path: list[int]) -> int:
    """Map move points for start -> ... -> end: a half-step out of each province but the last and one into each
    but the first. A province of another nation or of independents is enemy land."""
    own = ctx.own_provinces

    def h(p: int) -> int:
        cold = ((ctx.province(p) or {}).get("scales") or {}).get("cold") or 0
        return half_step(ctx.terrain_mask(p), p not in own, m, cold)
    return sum(h(a) + h(b) for a, b in zip(path, path[1:]))


def reach(ctx, m: Mover, path: list[int]) -> int:
    """How many provinces of `path` (after the start) the army gets this month: at least one (a move next door is
    always legal), then as far as the points last."""
    n = 1
    while n + 1 < len(path) and path_cost(ctx, m, path[:n + 2]) <= m.points:
        n += 1
    return n if len(path) > 1 else 0
