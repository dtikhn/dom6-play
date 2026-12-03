"""Recruit gold cost derived from game data (the inspector's formula).

Units with a fixed `basecost` (< 5000) cost that much; the rest are
auto-calculated by the game. The formula is the one dom6inspector
reverse-engineered (scripts/DMI/MUnit.js `monsterGoldCost`): base + the
largest of leadership / magic / priest / spy costs in full and the others at
half, special healers, then +10 mounted, +5 stealthy commander, x1.3 sacred
or priest, x0.9 slow to recruit, x1.4 commander. Magic is counted in half
levels; a random pick with chance c adds (c + 25) // 50 half levels to one
of its paths (the game prices the pick on its lowest path, see tests against
the prices the GUI wrote into recruitment queues, docs/RE_LOG.md E17).

Building and fort prices live in `constraints.knowledge.prices`, which layers
measured values, nation attributes and the manual's defaults with evidence.
"""
from __future__ import annotations

from .loader import STATIC

PATH_COLS = ["F", "A", "W", "E", "S", "D", "N", "G", "B", "H"]
PATH_MASK = [128, 256, 512, 1024, 2048, 4096, 8192, 16384, 32768, 65536]
LEADER_COST = {0: 10, 10: 15, 50: 30, 100: 60, 150: 100, 200: 150}
PATH1 = [0, 15, 30, 60, 90, 120, 150, 180, 210, 240, 270, 300]
PATH2 = [0, 10, 20, 40, 60, 80, 100, 120, 140, 160, 180, 200]
PRIEST = [0, 10, 20, 30, 40, 60, 100, 100, 140, 160]


def _i(row: dict, key: str, default: int = 0) -> int:
    try:
        return int(float(row.get(key) or default))
    except (TypeError, ValueError):
        return default


def magic_half_levels(row: dict, random_case: str = "worst") -> list[int]:
    levels = [2 * _i(row, c) for c in PATH_COLS]
    for i in range(1, 7):
        chance, picks, mask = _i(row, f"rand{i}"), _i(row, f"nbr{i}"), _i(row, f"mask{i}")
        if chance == 100:
            chance = 100  # a 2-level pick would be stored as chance 200
        if chance <= 24 or picks <= 0 or mask <= 0:
            continue
        add = (chance + 25) // 50
        paths = [k for k, bit in enumerate(PATH_MASK) if mask & bit and k < 9]
        if not paths:
            continue
        for _ in range(picks):
            if random_case == "best":
                target = max(paths, key=lambda k: (levels[k], -k))
            else:
                target = min(paths, key=lambda k: (levels[k], k))
            levels[target] += add
    return levels


def unit_gold_cost(unit: int, nation: int | None = None, random_case: str = "worst", commander: bool | None = None) -> int | None:
    """None when the unit is unknown to the data tables."""
    row = STATIC.units.get(unit)
    if row is None:
        return None
    # shapechange to a lower monster number: that shape's cost is used
    seen = set()
    while 0 < _i(row, "shapechange") < _i(row, "id") and _i(row, "shapechange") in STATIC.units and _i(row, "shapechange") not in seen:
        seen.add(_i(row, "shapechange"))
        row = STATIC.units[_i(row, "shapechange")]
    base = _i(row, "basecost")
    if base < 5000:
        return base
    # `commander`: the caller knows the queue (independent commanders are not marked in the data tables, E33)
    is_cmdr = STATIC.is_commander(unit, nation) if commander is None else commander
    cost = base - 10000
    priest_cost = 0
    if is_cmdr:
        leaderclass = _i(row, "leader")
        ldr = 10
        if leaderclass > 0:
            ldr = LEADER_COST.get(leaderclass, 30)
            ldr += max(_i(row, "inspirational"), -2) * 10
        if _i(row, "sailingshipsize") > 0:
            ldr += ldr // 2
        levels = magic_half_levels(row, random_case)
        highest = -1
        for k in range(9):
            if levels[k] > 0 and (highest == -1 or levels[k] > levels[highest]):
                highest = k
        paths_cost = 0
        if highest != -1:
            for k in range(9):
                lvl = min(levels[k], 11)
                paths_cost += PATH1[lvl] if k == highest else PATH2[lvl]
            if _i(row, "forgebonus") > 0:
                paths_cost += paths_cost * _i(row, "forgebonus") // 100
            if paths_cost > 0:
                paths_cost += max(_i(row, "researchbonus"), -1) * 5
        priest_cost = PRIEST[min(levels[9], 9)]
        spy_cost = (40 if _i(row, "assassin") > 0 else 0) + (40 if _i(row, "spy") > 0 else 0) + (60 if _i(row, "seduce") > 0 else 0)
        parts = sorted([ldr, paths_cost, priest_cost, spy_cost], reverse=True)
        cost += parts[0] + parts[1] // 2 + parts[2] // 2 + parts[3] // 2
        if _i(row, "autohealer") > 0:
            cost += min((_i(row, "autohealer") + 2) * 10, 60)
        if _i(row, "autodishealer") > 0:
            cost += min((_i(row, "autodishealer") + 3) * 5, 30)
        if _i(row, "stealthy") >= 40:
            cost += 5
    if _i(row, "mounted") > 0:
        cost += 10
    if _i(row, "holy") > 0 or priest_cost > 0:
        cost = cost * 130 // 100
    if _i(row, "rt") == 2 or 4 <= _i(row, "rpcost") <= 6:
        cost = cost * 90 // 100
    if is_cmdr:
        cost = cost * 140 // 100
        cost -= cost % 5   # hypothesis (E17): commander prices the GUI wrote are multiples of 5 (150, 160, 470)
    return max(cost, 0)
