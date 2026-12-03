"""Movement orders: this month's stop, the special borders on the way to it, and the way beyond.

A move to a province that is not next door is a multi-turn move: the file stores this month's stop as the order
parameter and the destination as param2, and the host picks every later stop itself (RE_LOG E40). `via` is that
first stop; the CLI fills it with a neighbour when the order does not name one (`knowledge/routes.py`).
"""
from __future__ import annotations

from ..evidence import CONFIRMED, HYPOTHESIS
from ..finding import err, warn
from ...staticdata import terrain as T
from ..knowledge import sea
from ..knowledge.borders import crossing
from ..knowledge.routes import plan
from ..registry import rule


def route(order: dict, loc: int | None) -> list[int]:
    """[start, this month's stop]: the leg the order file itself decides."""
    return [loc, order["via"] if order.get("via") is not None else order["province"]]


@rule(("move", "sneak"), "IMMOBILE", evidence=CONFIRMED, tags=("move",),
      sources=("unit data: immobile (monoliths, statues, Hellenika's megaliths)",
               "E72 host: Donnabhan the Wise Figure (immobile) ordered to move: 'invalid host_order 1', stayed home"))
def immobile(order: dict, ctx):
    """An immobile commander cannot walk; only rituals that carry the caster (teleport, gateway) move it, where the
    spell allows immobile casters."""
    row = ctx.unit_row(order["cnr"])
    if row.get("immobile") not in (None, "", "0"):
        return err("IMMOBILE", f"commander {order['cnr']} ({row.get('name') or 'unit'}) is immobile: the host rejects "
                   f"{order['kind']} orders", "only a ritual that moves its caster can move it (`dom show castable "
                   f"{order['cnr']}`)")
    return None


@rule(("move", "sneak"), "NOT_ADJACENT", severity="warning",
      sources=("RE_LOG E11", "E20: cc20 --via route rejected by the host", "E26: cave entrances are in the turn file's neighbour lists",
               "E40: a plain move two provinces away was executed for a lone commander, one three away was rejected"),
      tags=("move",))
def adjacent(order: dict, ctx):
    """This month's stop (the destination, or `--via X`) should be a neighbouring province; a cave entrance between
    planes counts as one (`dom show connections`). A stop further off is legal only when the army's map move covers
    the way this month: the host drops the whole order when it does not. A warning, not an error, for that reason
    and because sailing crosses the sea."""
    m = ctx.map
    loc = ctx.location(order["cnr"])
    if m is None or loc is None:
        return None
    a, b = route(order, loc)
    if b in m.adjacent(a) or b == a:
        return None
    return warn("NOT_ADJACENT", f"province {b} is not next to {a}: the game accepts it as this month's stop only when the "
                "army's map move covers the way, and drops the whole order when it does not",
                f"neighbours of {a}: {m.adjacent(a)} (cave entrances included). Without --direct and --via the CLI "
                "stops next door this month and the game continues by itself",
                data={"route": [a, b], "from": a, "to": b, "neighbours": m.adjacent(a)})


@rule(("move", "sneak"), ("MOVE_MULTI_TURN", "NO_ROUTE"), severity="warning", tags=("move",),
      sources=("E40: ea_diff_game t24/t25 (GUI multi-turn moves) and tools/oracle/exp_e40.py: the host wrote every "
               "later stop itself, also after a first stop that led away from the destination",
               "E40 F: with no way to the destination the host left parameter 0 and the scout waited"))
def multi_turn(order: dict, ctx):
    """A move with a destination beyond this month's stop continues by itself: after each month the game picks the
    next stop towards the destination (as far as the army's map move reaches) until it arrives. Nothing has to be
    ordered again; a new order for the commander replaces it. When the game finds no way it keeps the order and
    the army waits."""
    via, end = order.get("via"), order["province"]
    loc = ctx.location(order["cnr"])
    if via is None or via == end or ctx.map is None or loc is None:
        return None
    r = plan(ctx, order["cnr"], via, end)
    if not r.path:
        return warn("NO_ROUTE", f"no way from {via} on to {end} over borders open this month: " + "; ".join(r.blocked),
                    "the game keeps the order and the army waits in the stop until a way opens",
                    evidence=HYPOTHESIS, data={"stop": via, "destination": end})
    way = [via] + r.path[1:]
    foreign = []
    for pid in way:
        p = ctx.province(pid)
        if p is not None and p["owner"]["id"] != ctx.nation:
            foreign.append(f"{pid} {'independent' if p['owner']['id'] == 0 else p['owner']['name']}")
    hint = ""
    if foreign and order["kind"] == "move":
        alt = _own_way(ctx, order["cnr"], loc, end)
        if alt and alt[1] != via:
            hint = (f"to keep to your own provinces: --via {alt[1]} ({' > '.join(map(str, alt[1:]))}, "
                    f"{len(alt) - 1} provinces against {len(way)})")
    return warn("MOVE_MULTI_TURN", f"{order['kind']} to {end}: this month to {via}, then the game walks on by itself via "
                f"{' > '.join(map(str, r.path[1:]))}" + (f"; not ours on the way: {', '.join(foreign)} (entering is an attack)"
                                                        if foreign and order["kind"] == "move" else ""), hint,
                data={"stop": via, "destination": end, "rest": r.path[1:], "foreign": foreign})


def _own_way(ctx, cnr, start: int, end: int) -> list[int] | None:
    """The shortest way from start to end through own provinces only (the destination may be anyone's), over borders
    open this month; None when there is none (hellenika2 T12: the default way to 59 went through independent 77 while
    one through 64 and 61 stayed at home)."""
    from collections import deque
    own, m = ctx.own_provinces, ctx.map
    prev = {start: start}
    queue = deque([start])
    while queue and end not in prev:
        a = queue.popleft()
        for b in sorted(m.adjacent(a)):
            if b in prev or (b != end and b not in own) or T.is_sea(ctx.terrain_mask(b)):
                continue
            if crossing(ctx, cnr, a, b).verdict != "open":
                continue
            prev[b] = a
            queue.append(b)
    if end not in prev:
        return None
    path = [end]
    while path[-1] != start:
        path.append(prev[path[-1]])
    return path[::-1]


@rule(("move", "sneak"), ("BORDER_IMPASSABLE", "BORDER_RIVER", "BORDER_PASS"), tags=("move",),
      sources=("manual 6.1 (rivers freeze at Cold +1, passes open at Heat +1 on both sides; whole-army exemptions)",
               "manual 9.4.1.2 (seasons shift temperature by one; caves not)", "user 2026-11-08",
               "E29: the month of a turn from the turn number; stored scales leave the season out",
               "E20: cc20, 32 host rejections at river and impassable borders, 11 frozen-river crossings accepted"))
def borders(order: dict, ctx):
    """Rivers can be crossed only while frozen, mountain passes only while open, impassable borders never;
    an army that can all fly, float or swim (rivers) or has mountain survival (passes) crosses anyway. The
    temperature is the province's stored scale plus this month's season (winter +1 cold, summer +1 heat; caves
    none), so the verdict for this turn is definite."""
    loc = ctx.location(order["cnr"])
    if ctx.map is None or loc is None:
        return None
    path = route(order, loc)       # the later legs are the game's to plan, month by month
    out = []
    for a, b in zip(path, path[1:]):
        if b not in ctx.map.adjacent(a):
            continue
        x = crossing(ctx, order["cnr"], a, b)
        if x.verdict == "open":
            continue
        code = {"impassable": "BORDER_IMPASSABLE", "river": "BORDER_RIVER", "mountain pass": "BORDER_PASS"}[x.border]
        data = {"from": a, "to": b, "border": x.border, "verdict": x.verdict}
        ev = CONFIRMED if x.border in ("impassable", "river") else HYPOTHESIS
        hint = "the host drops the move; route around it (`dom show province` lists each border)"
        if len(path) == 2:               # a neighbour behind a closed border: name the way round
            r = plan(ctx, order["cnr"], a, b)
            if r.first is not None:
                hint = (f"the host drops the move; a way round takes {r.provinces} provinces: "
                        f"`dom order {order['kind']} {order['cnr']} {b} --via {r.first}`")
                data["via"] = r.first
        out.append(err(code, x.reason, hint, evidence=ev, data=data))
    return out


def _is_sea(ctx, pid) -> bool:
    return pid is not None and T.is_sea(ctx.terrain_mask(pid))


@rule(("move", "sneak"), ("MOVE_INTO_SEA", "MOVE_ONTO_LAND"), tags=("move", "sea"),
      sources=("manual 3: underwater provinces cannot be entered by units without a special ability that allows it",
               "ulm60 T34: the host rejected three moves of land commanders into a sea",
               "E87 host probe: over the gift the whole move is refused ('invalid host_order 1'); two Pills (75 + 75) "
               "do not carry 120 size points, one Manual (150) does: gifts do not add up (foxgame Ulm T90-T91)",
               "unit data amphibian / pooramphibian / aquatic / waterbreathing; item data waterbreathing / giftofwater / airbr"))
def sea_entry_rule(order: dict, ctx):
    """A land commander enters a sea only with water breathing (its own, or an item it carries), and takes land
    units along only within its Gift of Water Breathing, counted in size points: the largest single gift, a mounted
    unit at its mount's size. Over that the host refuses the whole move. Aquatic units do not go on land.
    Amphibians go both ways."""
    loc = ctx.location(order["cnr"])
    if loc is None:
        return None
    stop, end = route(order, loc)[1], order["province"]
    here = _is_sea(ctx, loc)
    out = []
    seas = [p for p in dict.fromkeys((stop, end)) if _is_sea(ctx, p)]
    if seas and not here:
        e = sea.sea_entry(ctx, order["cnr"])
        if e is not None and not e.commander_ok:
            out.append(err("MOVE_INTO_SEA", f"{seas[0]} is a sea and the commander cannot enter it: {e.why}",
                           "the host drops the move. Give it a water breathing item (`dom static items --gives "
                           "waterbreathing`), or send an amphibian", evidence=CONFIRMED,
                           data={"sea": seas[0], "commander": False}))
        elif e is not None and not e.units_ok:
            who = ", ".join(f"{n} {name}" for name, n in e.stay.items())
            out.append(err("MOVE_INTO_SEA", f"{seas[0]} is a sea: {who} cannot breathe water; {e.gift_text()}",
                           "the host refuses the whole move, nobody goes (E87). Gifts do not add up: the largest one "
                           "counts. Carry a larger Gift of Water Breathing item (`dom static items --gives giftofwater`) "
                           "or transfer units away", evidence=CONFIRMED,
                           data={"sea": seas[0], "needed": e.needed, "capacity": e.capacity, "stay": e.stay}))
    lands = [p for p in dict.fromkeys((stop, end)) if not _is_sea(ctx, p)]
    if lands and here:
        ok, stay = sea.land_entry(ctx, order["cnr"]) or (True, {})
        if not ok:
            out.append(err("MOVE_ONTO_LAND", f"{lands[0]} is land and the commander is aquatic: it cannot leave the sea",
                           "an air breathing item lets it (`dom static items --gives airbr`)", evidence=HYPOTHESIS,
                           data={"land": lands[0], "commander": False}))
        elif stay:
            who = ", ".join(f"{n} {name}" for name, n in stay.items())
            out.append(warn("MOVE_ONTO_LAND", f"{lands[0]} is land: {who} are aquatic and stay in the sea",
                            evidence=HYPOTHESIS, data={"land": lands[0], "stay": stay}))
    return out


@rule(("move", "sneak"), "UNDERWATER_BATTLE", severity="warning", tags=("move", "sea", "battle"),
      sources=("effects_spells modifiers: 'May Use Underwater', 'Use Underwater Only' (manual: NUW, UW)",
               "ulm60 T66-T71: a force with crossbows on fire orders and Magma Bolts scripts was lost in sea 31"))
def underwater_battle(order: dict, ctx):
    """A battle in a sea is fought underwater: missile weapons without the underwater mark do not work, and spells without the
    underwater mark cannot be cast (fire and most air evocations among them); slashing and blunt weapons get an
    attack penalty of their length. Spells marked 'underwater only' do not work on land."""
    loc = ctx.location(order["cnr"])
    if loc is None:
        return None
    stop, end = route(order, loc)[1], order["province"]
    target = stop if _is_sea(ctx, stop) != _is_sea(ctx, loc) else end
    wet = _is_sea(ctx, target)
    if wet == _is_sea(ctx, loc):
        return None
    notes = sea.battle_notes(ctx, order["cnr"], wet)
    if not notes:
        return None
    return warn("UNDERWATER_BATTLE", f"{target} is {'a sea: a battle there is underwater' if wet else 'land'}; " + "; ".join(notes),
                "change the script and the squad orders before the army arrives", evidence=CONFIRMED,
                data={"province": target, "underwater": wet, "notes": notes})
