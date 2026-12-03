"""Temples, laboratories and forts (manual 3.4.3-3.4.5, 6.3.0.24)."""
from __future__ import annotations

from ..evidence import CONFIRMED, HYPOTHESIS, weakest
from ..finding import err, warn
from ..knowledge import forts
from ..knowledge.prices import building_price, fort_price
from ..knowledge.measured import rule_evidence
from ..registry import GROUP_ADVISORY, GROUP_OWNERSHIP, rule

BUILD_ORDERS = ("build_temple", "build_lab", "build_fort")
BUILD_CODES = {"build_lab": 18, "build_temple": 19, "build_fort": 20}


@rule(BUILD_ORDERS, "NOT_OWN_PROVINCE", group=GROUP_OWNERSHIP, tags=("build",), sources=("manual 6.3.0.24",))
def own_province(order: dict, ctx):
    """Buildings go up in provinces you own; the commander must stand there."""
    loc = ctx.location(order["cnr"])
    if loc not in ctx.own_provinces:
        return err("NOT_OWN_PROVINCE", f"commander is in province {loc}, which you do not own")
    return None


@rule("build_temple", ("BUILD_NEEDS_SACRED", "TEMPLE_EXISTS"), evidence=CONFIRMED, tags=("build",),
      sources=("manual 6.3.0.24: a sacred commander is required to build a temple", "manual 3.4.4: one temple per province",
               "RE_LOG E13: temple bit"))
def temple(order: dict, ctx):
    """A temple needs a sacred commander (a priest) and a province without one."""
    out = []
    pr = ctx.is_priest(order["cnr"])
    if not pr.value:
        out.append(err("BUILD_NEEDS_SACRED", f"commander {order['cnr']} is not a priest; a temple needs a sacred commander",
                       evidence=weakest(HYPOTHESIS, pr.evidence)))
    f = ctx.facts(ctx.location(order["cnr"]))
    if f and f["temple"]:
        out.append(err("TEMPLE_EXISTS", f"province {f['id']} already has a temple", evidence=CONFIRMED))
    return out


@rule("build_lab", ("BUILD_NEEDS_MAGE", "LAB_EXISTS"), evidence=CONFIRMED, tags=("build",),
      sources=("manual 6.3.0.24: a mage is required to build a laboratory",))
def lab(order: dict, ctx):
    """A laboratory needs a mage and a province without one."""
    out = []
    m = ctx.is_mage(order["cnr"])
    if not m.value:
        out.append(err("BUILD_NEEDS_MAGE", f"commander {order['cnr']} has no magic path; a laboratory needs a mage",
                       evidence=weakest(HYPOTHESIS, m.evidence)))
    loc = ctx.location(order["cnr"])
    f = ctx.facts(loc)
    if f and f["lab"].value:
        out.append(err("LAB_EXISTS", f"province {loc} already has a laboratory", evidence=f["lab"].evidence))
    return out


@rule("build_fort", ("FORT_MAXED", "FORT_TYPE", "FORT_IN_PROGRESS", "FORT_MAYBE_PAID"), evidence=HYPOTHESIS, tags=("build",),
      sources=("manual 3.4.3.1: each fort is built on the previous one; era and nation decide how far",
               "modding manual p48-49 (#fortera, #buildfort)", "manual chapter 17 Buildings", "E14: the host wrote the target type"))
def fort(order: dict, ctx):
    """The fort to build is the next rung of the nation's ladder in this province; nothing past the nation's cap
    (a mason commander builds one tier higher). A fort already under construction continues with the order it has."""
    loc = ctx.location(order["cnr"])
    f = ctx.facts(loc)
    if f is None:
        return None
    mason = ctx.is_mason(order["cnr"])
    nxt = forts.next_fort(ctx.nation, f["fort_type"], ctx.era, mason)
    want = order.get("fort_type")
    out = []
    data = {"province": loc, "current": forts.describe(f["fort_type"]), "next": forts.describe(nxt.value) if nxt.value else None}
    if nxt.value is None:
        out.append(err("FORT_MAXED", f"no further fort can be built in province {loc}: {nxt.source}", evidence=nxt.evidence, data=data))
    elif want is not None and want != nxt.value:
        out.append(err("FORT_TYPE", f"province {loc} would get {forts.name(nxt.value)} (type {nxt.value}), not type {want} "
                       f"({forts.name(want)})", f"omit --type or pass --type {nxt.value}", evidence=nxt.evidence, data=data))
    if f["under_construction"]:
        out.append(warn("FORT_IN_PROGRESS", f"a fort (type {f['under_construction']}, {forts.name(f['under_construction'])}) is already "
                        f"under construction in province {loc}; a commander's build order persists from turn to turn, and "
                        "ordering it again is charged again by the writer", evidence=HYPOTHESIS, data=data))
    elif _captured_this_month(ctx, loc):
        out.append(warn("FORT_MAYBE_PAID", f"the fort in province {loc} was captured last month: if its old owner had "
                        "paid for an upgrade, the game finishes it for free and the gold the writer deducts reads to the "
                        "host as missing (foxgame T59-T60: 'unexplainable increase of wealth (gold -600)', proclaimed "
                        "to every player)", "wait a month and look at under_construction, or build elsewhere",
                        evidence=HYPOTHESIS, data=data))
    return out


def _captured_this_month(ctx, pid: int) -> bool:
    """The turn's news says we captured the fortress there (E88: the T59 file kept no trace of the old owner's paid
    upgrade, only this message)."""
    try:
        msgs = ctx.gs.messages()
    except Exception:  # noqa: BLE001 - no message block
        return False
    return any((m.get("province") or {}).get("id") == pid and "We captured the fortress" in (m.get("text") or "")
               for m in msgs)


@rule(BUILD_ORDERS, ("NOT_ENOUGH_GOLD", "BUILD_DUPLICATE"), tags=("build",),
      sources=("RE_LOG E17: the GUI deducts building gold when the order is given", "manual chapter 17 / nation attributes 133, 134"))
def gold(order: dict, ctx):
    """The building's price (this nation's, see `dom show buildable`) must be in the treasury after the orders already
    given; the writer cannot mirror a deduction the treasury does not cover. Two commanders building the same thing in
    one province pay twice for one building."""
    cnr = order["cnr"]
    loc = ctx.location(cnr)
    f = ctx.facts(loc)
    kind = order["kind"]
    if kind == "build_fort":
        q = fort_price(ctx.nation, f["fort_type"] if f else 0, None, ctx.era, ctx.is_mason(cnr))
    else:
        q = building_price(ctx.nation, "temple" if kind == "build_temple" else "lab", f)
    out = []
    # an order this commander already has is refunded when the new one replaces it (apply._release)
    cur = ctx.order_code(cnr)
    refund = 0
    base = ctx.gs.commander_record(cnr)
    carried = base is not None and base.get("order") == cur      # begun in an earlier month: paid then (E31)
    if cur == BUILD_CODES[kind] and carried:
        return None                                                 # the same build again: nothing is charged
    if carried:
        pass
    elif cur in (18, 19):
        refund = building_price(ctx.nation, "lab" if cur == 18 else "temple", f).amount or 0
    elif cur == 20:
        refund = fort_price(ctx.nation, f["fort_type"] if f else 0, None, ctx.era, ctx.is_mason(cnr)).amount or 0
    if q.known and q.amount > ctx.gold + refund:
        out.append(err("NOT_ENOUGH_GOLD", f"{kind} costs {q.amount} gold ({q.source}); {ctx.gold} left after this turn's orders",
                       "the GUI deducts building gold when the order is given", data={"price": q.as_dict(), "gold": ctx.gold}))
    others = [c for c, cmd in ctx.commanders.items() if c != cnr and cmd["unit"] and cmd["unit"]["location"] == loc
              and cmd["order"]["code"] == BUILD_CODES[kind]]
    if others:
        out.append(warn("BUILD_DUPLICATE", f"commander(s) {others} already build the same in province {loc} this turn",
                        "one builder is enough; each order is charged", evidence=HYPOTHESIS))
    return out


DEMOLISH_ORDERS = ("demolish_fort", "demolish_lab")


@rule(DEMOLISH_ORDERS, ("NOT_OWN_PROVINCE", "NO_FORT", "NO_LAB", "DEMOLISH_UNDER_SIEGE"), evidence=CONFIRMED, tags=("demolish",),
      sources=("manual Demolish Building: anyone can, one month for a fort or a lab; temples cannot be demolished; a fort "
               "cannot be demolished if it is under siege",
               "user 2026-11-12: demolish fort is impossible under siege; the order is scheduled, not instant",
               "ea t23: Elohar (44) and Rhesos (45) in own fort province 38 (RE_LOG E31)"))
def demolish(order: dict, ctx):
    """Demolishing needs the building, in a province and fort you hold; a besieged fort cannot be demolished."""
    cnr, kind = order["cnr"], order["kind"]
    loc = ctx.location(cnr)
    f = ctx.facts(loc) if loc is not None else None
    if f is None:
        return None
    out = []
    if kind == "demolish_fort" and f["besieged"]:
        return err("DEMOLISH_UNDER_SIEGE", f"the fort in province {loc} {f['name']} is under siege and cannot be demolished",
                   "`dom order break_siege` sorties; the fort can go once the siege is lifted", evidence=CONFIRMED)
    if not f["own"] and not f["besieged"]:
        return err("NOT_OWN_PROVINCE", f"commander {cnr} is in province {loc}, which you do not own",
                   evidence=rule_evidence("DEMOLISH_NOT_OWN", HYPOTHESIS))
    if kind == "demolish_fort" and (not f["fort"] or f["fort_owner"] != ctx.nation):
        out.append(err("NO_FORT", f"province {loc} {f['name']} has no fort of yours to demolish",
                       evidence=rule_evidence("DEMOLISH_NO_FORT", HYPOTHESIS)))
    if kind == "demolish_lab":
        if f["lab"].value is False:
            out.append(err("NO_LAB", f"province {loc} {f['name']} has no laboratory to demolish",
                           evidence=weakest(rule_evidence("DEMOLISH_NO_LAB", HYPOTHESIS), f["lab"].evidence)))
        if f["besieged"]:
            out.append(warn("DEMOLISH_UNDER_SIEGE", f"province {loc} is under siege: a besieged fort cannot be demolished, "
                            "and nothing is known about its laboratory", evidence=HYPOTHESIS))
    return out


@rule(DEMOLISH_ORDERS, "DEMOLISH_SCHEDULED", severity="warning", evidence=CONFIRMED, group=GROUP_ADVISORY, tags=("demolish",),
      sources=("user 2026-11-12: demolish orders are scheduled, not instant", "manual Demolish Building: one month"))
def demolish_scheduled(order: dict, ctx):
    """Says what is lost. The building goes when the turn is hosted; until then any other order withdraws it."""
    cnr, kind = order["cnr"], order["kind"]
    loc = ctx.location(cnr)
    f = ctx.facts(loc) if loc is not None else None
    if f is None:
        return None
    if kind == "demolish_fort":
        what = f"the {forts.name(f['fort_type'])}" if f["fort_type"] else "the fort"
        lost = "its walls, recruitment and commander points, supply and administration go with it"
    else:
        what, lost = "the laboratory", ("it goes before this month's research, rituals and forging, so those orders "
                                        "in the province are rejected and mages queued there are dropped (E31)")
    cap = " THIS IS YOUR CAPITAL." if f["capital"] else ""
    return warn("DEMOLISH_SCHEDULED", f"{what} of province {loc} {f['name']} is destroyed when the turn is hosted; {lost}; "
                f"nothing is refunded.{cap}", f"`dom order defend {cnr}` (or any other order) withdraws it before then",
                data={"province": loc, "capital": f["capital"]})
