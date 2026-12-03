"""Special borders between provinces: rivers, mountain passes, impassable borders (map `#neighbourspec`).

Map manual: 1 mountain pass, 2 river, 4 impassable, 8 road (random maps also write 36 = 4 + 32 on
impassable borders). Game manual 6.1 and 9.4.1.2, and the user (2026-11-08):

- A river can be crossed only while frozen: Cold +1 or more in the provinces on both sides. Flying,
  floating, swimming, amphibious and water-breathing units cross regardless.
- A mountain pass can be crossed only while open: Heat +1 or more on both sides. Flying, floating and
  mountain-survival units cross regardless.
- The exemption needs the whole army: the commander and every unit in its squads.
- A province's temperature is its stored scale (the turn file's third province scale, Cold positive), one step
  colder in winter and one warmer in summer; caves and other planes have no seasons (manual, Heat/Cold scale
  variability).
- Impassable borders cannot be crossed.

The stored scale is the game's own value for the province (dominion lag and enchantments included) but leaves the
season out; the month of a turn comes from the turn number (`model/season.py`, RE_LOG E29), so the verdict for this
turn is definite: open or blocked. E20: in cc20 every river between two +2 provinces was crossed; E29: the ai40
42-41 river at cold [1, 0] was crossed in Winter. The scales are read from the turn file; hosting can still move
them before the armies march.
"""
from __future__ import annotations

from dataclasses import dataclass

from ...model import season
from ...model.scales import scale_label
from ...staticdata import terrain as T
from ...staticdata.loader import STATIC

PASS, RIVER, IMPASSABLE, ROAD = 1, 2, 4, 8
RIVER_EXEMPT = ("flying", "float", "swimming", "amphibian", "pooramphibian", "waterbreathing")
PASS_EXEMPT = ("flying", "float", "mountainsurvival")


def kind(flags: int) -> str | None:
    if flags & IMPASSABLE:
        return "impassable"
    if flags & RIVER:
        return "river"
    if flags & PASS:
        return "mountain pass"
    if flags & ROAD:
        return "road"
    return None


@dataclass(frozen=True)
class Crossing:
    border: str | None          # river | mountain pass | impassable | road | None
    verdict: str                # open | blocked (this turn)
    reason: str = ""
    exempt: bool = False


def _has(row: dict, col: str) -> bool:
    return (row.get(col) or "0") not in ("", "0")


def army_can(ctx, cnr, cols) -> bool:
    """True when the commander and every unit in its squads have one of these abilities, their own or their mount's
    (a rider on a flying mount flies, E77); the mounts themselves ride along."""
    from ...model.commander_info import has_ability, is_mount, mounts_by_rider
    c = ctx.commander(cnr)
    if c is None or not c["unit"]:
        return False
    units = ctx.own_units
    army = [c["unit"]] + [units[u] for s in c["squads"] for u in s["units"] if u in units and not is_mount(units[u])]
    linked = mounts_by_rider(units)
    return all(any(has_ability(u, col, linked) for col in cols) for u in army)


def _shift(ctx, pid: int, turn: int) -> int:
    """Cold the season adds in this province: surface only, not caves or other planes."""
    if T.has(ctx.terrain_mask(pid), "cave") or (ctx.gs.plane_of(pid) or 0) != 0:
        return 0
    return season.cold_shift(turn)


def cold_now(ctx, pid: int, turn: int | None = None) -> int:
    """The province's cold this turn (or in `turn`): stored scale plus the season; negative = heat."""
    turn = ctx.turn if turn is None else turn
    return _cold(ctx, pid) + _shift(ctx, pid, turn)


def crossing(ctx, cnr, a: int, b: int, turn: int | None = None) -> Crossing:
    """Can the commander's army cross the border between a and b this turn (or in `turn`)? A province out of sight
    has no temperature in the turn file (E64): its stored scale counts as neutral and the reason says so."""
    c = _crossing(ctx, cnr, a, b, turn)
    blind = [p for p in (a, b) if (ctx.province(p) or {}).get("visible") is False]
    if blind and c.reason and c.border in ("river", "mountain pass") and not c.exempt:
        from dataclasses import replace
        c = replace(c, reason=c.reason + f"; {' and '.join(map(str, blind))} not visible this turn: its temperature "
                                         "is not known and is taken as neutral")
    return c


def _crossing(ctx, cnr, a: int, b: int, turn: int | None = None) -> Crossing:
    turn = ctx.turn if turn is None else turn
    flags = ctx.map.border(a, b) if ctx.map is not None else 0
    k = kind(flags)
    if k in (None, "road"):
        return Crossing(k, "open")
    if k == "impassable":
        return Crossing(k, "blocked", f"the border between {a} and {b} is impassable")
    when = season.month_name(turn)
    stored = [_cold(ctx, p) for p in (a, b)]
    now = [cold_now(ctx, p, turn) for p in (a, b)]
    nxt = [cold_now(ctx, p, turn + 1) for p in (a, b)]
    temp = lambda cs: " and ".join(scale_label("cold", c) for c in cs)
    calc = f"{temp(stored)} stored, {temp(now)} in {when}"
    if k == "river":
        if army_can(ctx, cnr, RIVER_EXEMPT):
            return Crossing(k, "open", "the whole army can fly, float, swim or breathe water", exempt=True)
        if all(c >= 1 for c in now):
            later = "" if all(c >= 1 for c in nxt) else f"; it thaws in {season.month_name(turn + 1)}"
            return Crossing(k, "open", f"the river between {a} and {b} is frozen this turn ({calc}){later}")
        later = f"; it freezes in {season.month_name(turn + 1)}" if all(c >= 1 for c in nxt) else ""
        return Crossing(k, "blocked", f"the river between {a} and {b} is not frozen this turn: it needs Cold +1 on both "
                                      f"sides ({calc}){later}")
    # mountain pass: Heat +1 on both sides, heat = -cold
    if army_can(ctx, cnr, PASS_EXEMPT):
        return Crossing(k, "open", "the whole army can fly, float or has mountain survival", exempt=True)
    heat_now, heat_next = [-c for c in now], [-c for c in nxt]
    hcalc = calc
    if all(h >= 1 for h in heat_now):
        later = "" if all(h >= 1 for h in heat_next) else f"; it closes in {season.month_name(turn + 1)}"
        return Crossing(k, "open", f"the pass between {a} and {b} is open this turn ({hcalc}){later}")
    later = f"; it opens in {season.month_name(turn + 1)}" if all(h >= 1 for h in heat_next) else ""
    return Crossing(k, "blocked", f"the pass between {a} and {b} is closed this turn: it needs Heat +1 on both sides "
                                  f"({hcalc}){later}")


def _cold(ctx, pid) -> int:
    return (((ctx.province(pid) or {}).get("scales") or {}).get("cold")) or 0
