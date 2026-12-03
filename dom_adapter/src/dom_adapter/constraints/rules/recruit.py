"""Recruitment and province defence: province actions, no commander needed."""
from __future__ import annotations

from ...model import commander_info as CI
from ...staticdata.datasets import current as _dataset
from ...staticdata.loader import STATIC
from ..evidence import CONFIRMED, HYPOTHESIS, POLICY, UNKNOWN, weakest
from ..finding import err, warn
from ..knowledge import forts, nation_attrs, recruitment
from ..knowledge.prices import pd_cost, recruit_price
from ..registry import GROUP_ADVISORY, GROUP_OWNERSHIP, rule

PROVINCE_ORDERS = ("recruit", "unrecruit", "pd")


def describe_province(f: dict) -> str:
    parts = ["the capital" if f["capital"] else ("a fort" + (f" ({forts.name(f['fort_type'])})" if f["fort_type"] else "")
                                                 if f["fort"] else "a province without a fort")]
    if f["underwater"]:
        parts.append("underwater")
    elif f["coastal"]:
        parts.append("coastal")
    parts.append("/".join(f["terrain"]) or "plains")
    return ", ".join(parts)


@rule(PROVINCE_ORDERS, "NOT_OWN_PROVINCE", group=GROUP_OWNERSHIP, tags=("recruit",))
def own_province(order: dict, ctx):
    """Recruiting and buying defence happen in provinces you own."""
    if order["province"] not in ctx.own_provinces:
        f = ctx.facts(order["province"])
        if f and f["besieged"]:
            return err("NOT_OWN_PROVINCE", f"your fort in province {order['province']} {f['name']} is besieged: nothing "
                       "can be recruited there until the siege is broken",
                       "mages inside still research, cast rituals and forge; `dom order break_siege <cnrs>` fights out")
        return err("NOT_OWN_PROVINCE", f"you do not own province {order['province']}")
    return None


@rule("recruit", "FORT_ENEMY_HELD", evidence=CONFIRMED, tags=("recruit", "siege"),
      sources=("ulm60 T23-T30: recruits queued in province 11 (ours, fort held by C'tis) never arrived",))
def enemy_fort_recruit(order: dict, ctx):
    """A province whose fort another nation holds recruits nothing for you until the fort falls."""
    f = ctx.facts(order["province"])
    if f and f["besieging"]:
        return err("FORT_ENEMY_HELD", f"the fort of province {order['province']} {f['name']} is held by another nation: "
                   "nothing can be recruited there until you take it", "storm the fort once its walls are down",
                   evidence=CONFIRMED)
    return None


@rule("recruit", "NO_SUCH_UNIT", tags=("recruit",))
def unit_exists(order: dict, ctx):
    """The unit id is in the data tables."""
    if STATIC.units.get(order["unit"]) is None:
        return err("NO_SUCH_UNIT", f"unit {order['unit']} unknown")
    return None


@rule("recruit", ("RECRUIT_NOT_HERE", "RECRUIT_CAPITAL_ONLY", "NOT_NATIONAL"), evidence=CONFIRMED, tags=("recruit",),
      sources=("manual chapter 17 nation entries (where each recruit can be recruited)", "dom6inspector recruit lists",
               "start-site home recruits (capital only)",
               "host: measured/recruit.json, the phrases it was seen enforcing (E19); each finding carries its phrase's evidence"))
def location(order: dict, ctx):
    """The unit can be recruited in this province: in a fort, in a province without one, only in the capital, in a
    terrain, on the coast or underwater, as the manual's nation entry (or the data tables) say; a magic site in the
    province may offer it too. Units that are not the nation's are independents and are not checked."""
    uid = order["unit"]
    f = ctx.facts(order["province"])
    if STATIC.units.get(uid) is None or f is None:
        return None
    ok, rc, why = recruitment.check(ctx.nation, uid, f)
    data = {"unit": uid, "province": f["id"], "where": rc.describe(), "province_is": describe_province(f), "source": rc.source}
    if ok is None and not rc.places:
        if recruitment.independent(f.get("poptype"), uid) is not None:
            return None             # an independent this province's population offers (E29: 67 needless warnings in ai40)
        pt = (f.get("poptype") or {}).get("name") or "unknown"
        ptid = (f.get("poptype") or {}).get("id")
        if recruitment.poptype_complete(ptid):
            offers = ", ".join(f"{STATIC.unit_name(u)} ({u})" for u, _ in recruitment.poptype_recruits(ptid)) or "nothing"
            return err("RECRUIT_NOT_HERE", f"unit {uid} ({STATIC.unit_name(uid)}) is not one of "
                       f"{STATIC.nation_name(ctx.nation)}'s recruits and province {f['id']}'s population ({pt}) does not "
                       f"offer it: the host throws it out of the queue. The population offers: {offers}",
                       f"`dom show recruitable {f['id']}` lists what this province can recruit; units with the same "
                       "name have different ids in different population types",
                       evidence=CONFIRMED if recruitment.poptype_host_checked(ptid) else HYPOTHESIS,
                       data={**data, "poptype": ptid, "offers": [u for u, _ in recruitment.poptype_recruits(ptid)]})
        return warn("NOT_NATIONAL", f"unit {uid} ({STATIC.unit_name(uid)}) is not one of {STATIC.nation_name(ctx.nation)}'s "
                    f"recruits, and the province's population ({pt}) is not known to offer it",
                    "independents depend on the province's population; the host drops one it does not offer. "
                    f"`dom show recruitable {f['id']} --all` lists the nation's units and the independents seen there",
                    evidence=UNKNOWN, data=data)
    if ok is False:
        code = "RECRUIT_CAPITAL_ONLY" if rc.places == (recruitment.CAPITAL,) else "RECRUIT_NOT_HERE"
        return err(code, f"{why}; province {f['id']} is {describe_province(f)}",
                   f"`dom show recruitable {f['id']}` lists what this province can recruit", evidence=rc.evidence, data=data)
    return None


COMMANDER_QUEUE_MAX = 10      # E33: the host reads the 11th commander of a province's queue and after as "unknown monster"
TROOP_QUEUE_MAX = 200         # E33: 200 queued troops were processed; 300 abort the hosting ("bad unitque")


@rule("recruit", "RECRUIT_QUEUE_FULL", evidence=CONFIRMED, tags=("recruit",),
      sources=("RE_LOG E33: a province's commander queue holds 10 entries (the host called everything after the tenth "
               "'unknown monster' and threw it out); a troop queue of 200 was processed, one of 300 aborted the hosting "
               "with 'bad unitque'",))
def queue_room(order: dict, ctx):
    """A province's queue has room for 10 commanders and 200 troops; more is lost, or stops the hosting."""
    uid, pid, n = order["unit"], order["province"], int(order.get("count", 1))
    if STATIC.units.get(uid) is None:
        return None
    is_cmdr = recruitment.is_commander(ctx.nation, uid)
    land = ctx.st.province_record(pid)
    if land is None:
        return None
    q = ctx.st.recruit_queue(land)
    have = len(q["commanders"] if is_cmdr else q["units"])
    cap = COMMANDER_QUEUE_MAX if is_cmdr else TROOP_QUEUE_MAX
    if have + n > cap:
        return err("RECRUIT_QUEUE_FULL", f"province {pid} already has {have} {'commanders' if is_cmdr else 'troops'} "
                   f"queued; with {n} more it passes {cap}, the most the host handles",
                   "queue fewer, or in another province", evidence=CONFIRMED, data={"queued": have, "max": cap})
    return None


def _types_named(ref: int) -> set[int]:
    """A mod's unit reference: a unit id, or a negative monster tag (#montag) standing for every unit carrying it."""
    from ...staticdata import datasets
    if ref >= 0:
        return {ref}
    return {u for u, tags in datasets.montags().items() if -ref in tags}


@rule("recruit", "RECRUIT_NEEDS_UNIT", severity="warning", evidence=HYPOTHESIS, tags=("recruit",),
      sources=("modding manual: #ownsmonrec (the nation must own one of these units), #monpresentrec (one must be "
               "in the province)", "Hellenika: Makedonian Nobles need a hero-cult champion (#ownsmonrec)"))
def needs_unit(order: dict, ctx):
    """A mod unit can require another unit before it can be recruited: owned anywhere (#ownsmonrec) or present in
    the recruiting province (#monpresentrec). Only mod data sets carry these requirements."""
    from ...staticdata import datasets
    ds = datasets.current()
    if ds.is_vanilla:
        return None
    ex = ds.extras("unit", order["unit"])
    out = []
    for cmd, here in (("ownsmonrec", False), ("monpresentrec", True)):
        refs = ex.get(cmd)
        if refs is None:
            continue
        refs = refs if isinstance(refs, list) else [refs]
        need = set().union(*(_types_named(int(r)) for r in refs if isinstance(r, (int, float))))
        if not need:
            continue
        have = set()
        for c in ctx.commanders.values():
            if c.get("unit") and (not here or c["unit"].get("location") == order["province"]):
                have.add(c["unit"]["type"]["id"])
        for u in ctx.own_units.values():
            if not here or u.get("location") == order["province"]:
                have.add(u["type"]["id"])
        if not have & need:
            names = ", ".join(sorted({STATIC.unit_name(n) or str(n) for n in need})[:6])
            out.append(warn("RECRUIT_NEEDS_UNIT", f"{STATIC.unit_name(order['unit'])} can only be recruited while "
                            + ("one of these is in the province: " if here else "the nation owns one of these: ") + names,
                            "the host probably drops the recruit otherwise (not measured)",
                            data={"needs": sorted(need), "where": "province" if here else "anywhere"}))
    return out


@rule("recruit", "RECRUIT_UNREST", evidence=CONFIRMED, tags=("recruit",), sources=("user 2026-11-07: recruiting needs unrest below 100",))
def unrest(order: dict, ctx):
    """No recruitment in a province with unrest 100 or more."""
    f = ctx.facts(order["province"])
    if f is None or f["unrest"] is None:
        return None
    if f["unrest"] >= 100:
        return err("RECRUIT_UNREST", f"province {f['id']} has unrest {f['unrest']}; nothing is recruited at 100 or more",
                   "lower unrest first (patrol, a priest preaching does not help; time does)", evidence=HYPOTHESIS,
                   data={"unrest": f["unrest"]})
    return None


@rule("recruit", "RECRUIT_RESOURCES", severity="warning", evidence=HYPOTHESIS, group=GROUP_ADVISORY, tags=("recruit",),
      sources=("E73 host: Karanaac's capital (116 resources, Palisades) took 9 of 10 queued Marverni Noble Warriors (17 "
               "resources each) in one month; the tenth stayed queued and came the month after, nothing refunded",
               "hellenika_test T2-T3: the same capital (120, Palisades, the Armaerix Oppidum +80) recruited 187 of 196",
               "hellenika_test T8-T10: Lama (80, no fort, unrest 36-13) recruited one Heavy Cavalry (16) a month",
               "manual 3.x Resources: no fort, half the production; unrest divides by 1 + unrest/100; Recruitment "
               "Points from population are a third budget"))
def resources(order: dict, ctx):
    """Troops cost resources; the host recruits the queue in order while the month's resources last and keeps the
    rest queued for later months. The budget is an estimate: with a fort 1.5 x the province's figure (a fort draws
    on its neighbours, a site such as the Armaerix Oppidum adds its own: 116 shown, 168-184 used; 120 shown, 187-189
    used), without one half of it (manual; Lama: one Heavy Cavalry a month from 80 at unrest 36), both divided by
    1 + unrest/100. Recruitment points (from population) are a third budget the CLI does not compute."""
    from ...staticdata.decode import resource_cost
    uid = order["unit"]
    row = STATIC.units.get(uid)
    f = ctx.facts(order["province"])
    if row is None or f is None or not f.get("resources") or recruitment.is_commander(ctx.nation, uid):
        return None
    p = ctx.st.province_record(f["id"]) if ctx.st else None
    queued = sum(resource_cost(STATIC.units.get(e["unit"]["id"]) or {}) for e in (ctx.st.recruit_queue(p)["units"] if p is not None else []))
    need = queued + resource_cost(row) * int(order.get("count", 1))
    unrest = max(0, f.get("unrest") or 0)
    shown = f["resources"]
    budget = (shown * 3 // 2 if f["fort"] else shown // 2) * 100 // (100 + unrest)
    if need <= budget:
        return None
    site_res = sum(CI._int((STATIC.sites.get(sid) or {}).get("res")) for sid in f.get("site_ids") or [])
    how = ("a fort draws some from its neighbours" + (f" and its sites add {site_res}" if site_res else "")
           if f["fort"] else "without a fort the province gives half of it")
    return warn("RECRUIT_RESOURCES", f"the troops queued in province {f['id']} need {need} resources, the province "
                f"shows {shown} ({how}{f', unrest {unrest} takes a share' if unrest else ''}): about {budget} a month. "
                "The host recruits in queue order while the month's resources last and keeps the rest queued for "
                "later months; the province's recruitment points (from its population) can hold the queue as well",
                "queue the troops you need first, or spread them over forts" if f["fort"] else
                "recruit in a fort province, or queue fewer here", evidence=HYPOTHESIS,
                data={"resources_needed": need, "province_resources": shown, "month_estimate": budget,
                      "fort": bool(f["fort"]), "unrest": unrest, **({"site_resources": site_res} if site_res else {})})


@rule("recruit", ("NOT_ENOUGH_GOLD", "LOW_GOLD"), sources=("RE_LOG E17", "snapshots t21_43..45: the GUI deducts the price on queueing and refuses beyond the treasury"),
      tags=("recruit",))
def gold(order: dict, ctx):
    """This turn's recruits must fit the treasury after the orders already given (the GUI refuses the rest).
    Without the order file state only a warning is possible."""
    uid = order["unit"]
    if STATIC.units.get(uid) is None:
        return None
    q = recruit_price(uid, ctx.nation, (ctx.od, ctx.gs))
    if not q.known:
        return None
    count = int(order.get("count", 1))
    total = q.amount * count
    gold = ctx.gold
    name = STATIC.unit_name(uid)
    data = {"unit": uid, "count": count, "price": q.as_dict(), "total": total, "gold": gold}
    if total <= gold:
        return None
    if ctx.od is None:
        return warn("LOW_GOLD", f"{count} x {name} costs {total} gold; the treasury shows {gold} (pending orders not counted)",
                    "the game refuses recruits its preview cannot pay", data=data)
    # how sure the price is, judged without the queue entries this turn's own orders wrote: otherwise the first order
    # for a unit type is a warning (hypothesis price) and the second an error, the CLI's own entry having "confirmed"
    # the price (srvtest T22: `--count 2` recorded with a warning, `--count 1` after it refused)
    sure = recruit_price(uid, ctx.nation, (ctx.gs,)).evidence
    return err("NOT_ENOUGH_GOLD", f"{count} x {name} costs {total} gold; {gold} left after this turn's orders",
               "the game refuses recruits beyond the treasury; queue fewer or remove other orders", evidence=sure, data=data)


@rule("pd", ("BAD_PD", "NOT_ENOUGH_GOLD", "LOW_GOLD"), sources=("GUI snapshots t07_10, t21_43: each new level costs its number, debited at once",),
      tags=("recruit",))
def pd_gold(order: dict, ctx):
    """Defence is bought level by level (each level costs its number, up to 125) and paid from the treasury left
    after this turn's orders."""
    pid = order["province"]
    rec = next((p for p in ctx.st.provinces() if p["id"] == pid), None) or ctx.province(pid)
    if rec is None or rec.get("defence") is None:
        return None
    old, levels = rec["defence"], int(order.get("levels", 0))
    new = old + levels
    if levels <= 0 or new > 125:
        return err("BAD_PD", f"province {pid} defence {old} -> {new}: only raising, up to 125, is possible")
    q = pd_cost(old, new)
    data = {"province": pid, "from": old, "to": new, "price": q.as_dict(), "gold": ctx.gold}
    if q.amount <= ctx.gold:
        return None
    if ctx.od is None:
        return warn("LOW_GOLD", f"defence {old} -> {new} costs {q.amount} gold; the treasury shows {ctx.gold} "
                    "(pending orders not counted)", data=data)
    return err("NOT_ENOUGH_GOLD", f"defence {old} -> {new} in province {pid} costs {q.amount} gold; {ctx.gold} left after "
               "this turn's orders", "buy fewer levels", evidence=q.evidence, data=data)


def _sacred(uid: int) -> bool:
    """Sacred: the sacred flag or a holy level; every priest is sacred (user 2026-11-09)."""
    return CI.is_sacred_type(uid)


E27_DROPS = ("host (RE_LOG E27, cc35, van3): a mage that the province's commander points cannot pay this month is "
             "dropped when the province has no laboratory (Spirit Master in 42 twice, Ktonian Alchemist in 12, Attendant "
             "of the Dead in 12 and 8 twice, Cannibal Shaman Chief in 53), and waits where there is one; a commander "
             "without magic waits either way (Gate Lord in 12)")


@rule("recruit", "RECRUIT_MAGE_NEEDS_LAB", evidence=POLICY, tags=("recruit",),
      sources=("CLI policy (user 2026-11-09): mages are recruited only where there is a laboratory", E27_DROPS))
def mage_needs_lab(order: dict, ctx):
    """CLI policy: a mage (a unit with a non-holy magic path, fixed or random) is recruited only in a province with a
    laboratory. This rule is the CLI's choice and blocks whatever the game would allow."""
    uid = order["unit"]
    f = ctx.facts(order["province"])
    if f is None or STATIC.units.get(uid) is None or not CI.is_mage_type(uid):
        return None
    if _dataset().extras("unit", uid).get("noreqlab"):     # mod #noreqlab: never needs a lab (modding manual)
        return None
    if f["lab"].value:
        return None
    return err("RECRUIT_MAGE_NEEDS_LAB", f"{STATIC.unit_name(uid)} is a mage and province {f['id']} has no laboratory: "
               "this CLI recruits mages only where there is a laboratory",
               "build a laboratory there first (`dom show buildable <cnr>`), or recruit the mage where there is one. "
               "Observed: " + E27_DROPS, evidence=POLICY, data={"unit": uid, "province": f["id"], "lab": False})


@rule("recruit", "RECRUIT_SACRED_NEEDS_TEMPLE", evidence=POLICY, tags=("recruit",),
      sources=("CLI policy (user 2026-11-09): sacred units, priests included, are recruited only where there is a temple",))
def sacred_needs_temple(order: dict, ctx):
    """CLI policy: a sacred unit (the sacred flag or a holy level: every priest) is recruited only in a province with a
    temple. This rule is the CLI's choice and blocks whatever the game would allow."""
    uid = order["unit"]
    f = ctx.facts(order["province"])
    if f is None or STATIC.units.get(uid) is None or not _sacred(uid):
        return None
    if _dataset().extras("unit", uid).get("noreqtemple"):  # mod #noreqtemple: never needs a temple (Dolmen)
        return None
    if f["temple"]:
        return None
    return err("RECRUIT_SACRED_NEEDS_TEMPLE", f"{STATIC.unit_name(uid)} is sacred and province {f['id']} has no temple: "
               "this CLI recruits sacred units only where there is a temple",
               "build a temple there first with a priest (`dom show buildable <cnr>`), or recruit where there is one",
               evidence=POLICY, data={"unit": uid, "province": f["id"], "temple": False})


@rule("recruit", "RECRUIT_HOLY_LIMIT", severity="warning", evidence=HYPOTHESIS, group=GROUP_ADVISORY, tags=("recruit",),
      sources=("manual 5.1.1.1 Holy: sacred units are recruited up to the Holy limit, the current maximum dominion; "
               "more can be queued", "player knowledge: every five temples add one to the Holy limit",
               "manual 17.53 Ind, 17.97 Piconye: every temple adds one (nation attribute 427)",
               "host (E22 holy): 20 sacred Archer Priests queued in Ind's capital (dominion 7, 3 temples): 10 arrived, "
               "10 stayed queued", "no temple is needed in the recruiting province (manual)",
               "hellenika2 T20-T21 (Makedon, dominion strength 6): 6 sacred arrived at the capital of 9 queued while "
               "two other forts recruited 6 more the same month: the limit is per province",
               "the user: the limit is the god's dominion strength (the temple screen), not a province's dominion"))
def holy_limit(order: dict, ctx):
    """Sacred units are recruited each month only up to the Holy limit in each province: the god's dominion strength
    (its candles, the temple screen's "Dominion strength"; the manual's 'current maximum dominion') plus one per five
    temples, or one per temple for Ind and Piconye; more can be queued and wait."""
    uid = order["unit"]
    if not _sacred(uid):
        return None
    strength = ctx.gs.god_dominion() if ctx.gs is not None else None
    source = "the god's dominion strength"
    if not strength:
        home = ctx.facts(ctx.capital) if ctx.capital is not None else None
        if home is None or not home.get("dominion"):
            return None
        strength, source = home["dominion"], "the capital's dominion (no living god on the map)"
    queued = 0
    p = ctx.st.province_record(order["province"]) if ctx.st is not None else None
    if p is not None:
        q = ctx.st.recruit_queue(p)
        queued = sum(1 for e in q["units"] + q["commanders"] if _sacred(e["unit"]["id"]))
    temples = sum(1 for pid in ctx.own_provinces if (ctx.facts(pid) or {}).get("temple"))
    per = nation_attrs.temples_per_holy(ctx.nation)
    bonus = temples // per
    total = queued + int(order.get("count", 1))
    limit_ = strength + bonus
    if total > limit_:
        how = f"{source} {strength}"
        if bonus:
            how += f" + {bonus} for {temples} temples" + (" (one per temple)" if per == 1 else f" (one per {per})")
        return warn("RECRUIT_HOLY_LIMIT", f"{total} sacred units would be queued in province {order['province']}; the Holy "
                    f"limit ({how} = {limit_}) caps how many each province recruits a month, the rest wait in the queue",
                    "queued sacred units are not lost; they arrive in later months; other provinces have their own limit",
                    data={"sacred_queued": total, "holy_limit": limit_, "dominion": strength, "temples": temples,
                          "temples_per_holy": per})
    return None


@rule("recruit", "RECRUIT_LIMIT", severity="warning", evidence=HYPOTHESIS, group=GROUP_ADVISORY, tags=("recruit",),
      sources=("manual 5.1.1.1 Limited", "manual chapter 17 (max N/month)", "BaseU reclimit"))
def limit(order: dict, ctx):
    """Some units are recruited at most N per month; more can be queued but wait."""
    uid = order["unit"]
    if STATIC.units.get(uid) is None:
        return None
    rc = recruitment.for_unit(ctx.nation, uid)
    mx = rc.max_per_month
    if not mx:
        return None
    queued = 0
    p = ctx.st.province_record(order["province"]) if ctx.st else None
    if p is not None:
        q = ctx.st.recruit_queue(p)
        queued = sum(1 for e in q["units"] + q["commanders"] if e["unit"]["id"] == uid)
    total = queued + int(order.get("count", 1))
    if total > mx:
        return warn("RECRUIT_LIMIT", f"{STATIC.unit_name(uid)}: at most {mx} per month are recruited; {total} would be queued in "
                    f"province {order['province']}, the rest wait for later months", data={"max_per_month": mx, "queued": total})
    return None


def points_per_month(f: dict) -> tuple[int, str, str]:
    """Commander points a province gives a month: 1, plus the fort's bonus (manual 3.4.3.4 table). Confirmed for no
    fort (E19), a Palisades (1), a Citadel-tier capital (3) (E27) and a Bramble Fort (2, asph1); other tiers follow
    the manual (hypothesis)."""
    if not f["fort"]:
        return 1, CONFIRMED, "no fort: 1 a month"
    bonus, measured = forts.com_points(f["fort_type"]) or (0, False)
    ev = CONFIRMED if measured else HYPOTHESIS
    return 1 + bonus, ev, f"{forts.name(f['fort_type'])}: {1 + bonus} a month"


def commander_rec(nation: int, uid: int) -> tuple[int, str]:
    """A commander's cost in commander points: the manual's Rec; else 2 for a mage and 1 otherwise, doubled when
    slow to recruit (a slow mage 4; user 2026-11-09: typical, rare exceptions)."""
    row = STATIC.units.get(uid) or {}
    from ...staticdata import datasets
    if not datasets.current().pristine("unit", uid, "cost"):
        # a mod's #rpcost is the commander's point cost (Hellenika: Sage of the Wilds and Lord of Heroes 4, Elder
        # Stone 3; with these every arrival of the hellenika run fits, with the mage default 2 none did: plan 21)
        try:
            rp = int(row.get("rpcost") or 0)
        except ValueError:
            rp = 0
        if 0 < rp < 1000:
            return rp, CONFIRMED
    rc = recruitment.for_unit(nation, uid)
    if rc.rec:
        return rc.rec, CONFIRMED
    base = 2 if CI.is_mage_type(uid) else 1
    return base * (2 if str(row.get("rt") or "") == "2" else 1), HYPOTHESIS


def _carried(ctx, pid: int) -> int:
    """Stored commander points that count next month: only while the province is marked waiting (E73: Makedon's
    capital with 1 stored and waiting off spent only the month's 2 on a Rec-2 Seer and kept nothing)."""
    cp = (ctx.province(pid) or {}).get("commander_points") or {}
    return (cp.get("stored") or 0) if cp.get("waiting", True) else 0


def _queued(ctx, pid: int) -> list[tuple[int, bool]]:
    """The province's commander queue as after the pending orders: (unit id, queued this turn). Entries beyond the
    turn file's own queue are this turn's."""
    p = ctx.st.province_record(pid) if ctx.st else None
    if p is None:
        return []
    now = [e["unit"]["id"] for e in ctx.st.recruit_queue(p)["commanders"]]
    g = ctx.gs.province_record(pid) if ctx.gs is not None and ctx.gs is not ctx.st else None
    old = len(ctx.gs.recruit_queue(g)["commanders"]) if g is not None else len(now)
    old = min(old, len(now))
    return [(u, i >= old) for i, u in enumerate(now)]


def simulate_commanders(entries: list[tuple[int, bool]], recs: list[int], per_month: int, carried: int,
                        horizon: int = 24) -> list[int]:
    """The month each queued commander arrives. Host rule fitted on E73 (Makedon's and Arcoscephale's capitals,
    fresh queues of three) and the hellenika run's turns 2-7 (ten arrivals, every one fitted):
    - each month the province's points plus the carried ones are spent on the queue in order, several commanders a
      month when the points cover them (Captain and Scout together);
    - of the commanders queued this turn only the first can arrive this month (Philosopher, then Scout and Engineer
      the month after although 5 points were there);
    - points carry over only from a month in which nobody arrived (the province's `waiting` flag)."""
    out = [0] * len(entries)
    left = list(range(len(entries)))
    carry = carried
    for month in range(1, horizon + 1):
        avail, arrived, new_taken = carry + per_month, False, False
        while left:
            i = left[0]
            if month == 1 and entries[i][1] and new_taken:
                break
            if avail < recs[i]:
                break
            avail -= recs[i]
            out[i], arrived = month, True
            if month == 1 and entries[i][1]:
                new_taken = True
            left.pop(0)
        if not left:
            break
        carry = 0 if arrived else avail
    for i in left:
        out[i] = horizon
    return out


def commander_eta(ctx, pid: int, uid: int, count: int = 1) -> dict | None:
    """When a commander queued now in province `pid` arrives (`simulate_commanders`): the points stored in the
    province count when it is marked waiting (land com_points_stored, E27, E73)."""
    f = ctx.facts(pid)
    if f is None:
        return None
    per_month, ev, where = points_per_month(f)
    stored = _carried(ctx, pid)
    queue = _queued(ctx, pid) + [(uid, True)] * count
    recs = [commander_rec(ctx.nation, u)[0] for u, _ in queue]
    rec, rec_ev = commander_rec(ctx.nation, uid)
    months = simulate_commanders(queue, recs, per_month, stored)[-1]
    ahead = sum(recs[:-count]) if count else sum(recs)
    return {"points_needed": rec, "points_evidence": rec_ev, "points_queued_ahead": ahead, "points_stored": stored,
            "points_per_month": per_month, "per_month_evidence": ev, "where": where, "months": months,
            "lab": bool(f["lab"].value)}


@rule("recruit", "RECRUIT_COMMANDER_POINTS", severity="warning", evidence=CONFIRMED, group=GROUP_ADVISORY, tags=("recruit",),
      sources=("manual 5.1.1.1: commanders cost commander points, Rec in the manual's nation entries",
               "E19: no fort = 1 a month, queued commanders accumulate",
               "E27 (cc35): Palisades 1 a month, Citadel capitals 3; the province stores the points carried over "
               "(land com_points_stored); a waiting commander stays in the queue",
               E27_DROPS))
def commander_points(order: dict, ctx):
    """Commanders cost commander points (Rec in the manual). A province gives 1 a month plus its fort's bonus and
    keeps what is left over while a commander waits; the queue is served in order. Says when the commander arrives
    (a mage that would wait in a province without a laboratory is dropped by the host, E27; RECRUIT_MAGE_NEEDS_LAB
    refuses it first)."""
    uid = order["unit"]
    f = ctx.facts(order["province"])
    if f is None or STATIC.units.get(uid) is None:
        return None
    rc = recruitment.for_unit(ctx.nation, uid)
    if not recruitment.is_commander(ctx.nation, uid):
        return None
    eta = commander_eta(ctx, f["id"], uid, int(order.get("count", 1)))
    name = STATIC.unit_name(uid)
    if eta["months"] > 1:
        return warn("RECRUIT_COMMANDER_POINTS", f"{name} costs {eta['points_needed']} commander points; province {f['id']} "
                    f"({eta['where']}, {eta['points_stored']} stored, {eta['points_queued_ahead']} queued ahead): it waits "
                    f"in the queue and arrives in about {eta['months']} months (points carry over)",
                    "leave it queued: removing it loses the points gathered so far; commanders queued behind it wait too",
                    evidence=weakest(eta["per_month_evidence"], eta["points_evidence"]), data=eta)
    return None


def queue_etas(ctx, pid: int) -> list[dict]:
    """The commanders already queued in a province, in queue order, each with its Rec and the month it arrives."""
    f = ctx.facts(pid)
    if f is None:
        return []
    queue = _queued(ctx, pid)
    if not queue:
        return []
    per_month, _, _ = points_per_month(f)
    recs = [commander_rec(ctx.nation, u)[0] for u, _ in queue]
    months = simulate_commanders(queue, recs, per_month, _carried(ctx, pid))
    return [{"unit": {"id": u, "name": STATIC.unit_name(u)}, "rec": r, "months": m,
             "drop_risk": m > 1 and not f["lab"].value and CI.is_mage_type(u)}
            for (u, _), r, m in zip(queue, recs, months)]
