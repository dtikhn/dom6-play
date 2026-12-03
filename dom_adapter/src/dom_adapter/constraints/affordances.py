"""What the player can do here, computed by running the same rules over candidate orders.

`recruitable(ctx, pid)`, `buildable(ctx, cnr)` and `castable(ctx, cnr)` build a
synthetic order per candidate and call `check_order`, so what the LLM is told
in advance is exactly what the validator will say when it gives the order.
"""
from __future__ import annotations

from ..model import commander_info as CI
from ..staticdata.decode import resource_cost
from ..staticdata.loader import STATIC
from .engine import check_order
from .knowledge import forts, recruitment, spells
from .knowledge.prices import building_price, fort_price, recruit_price, ritual_gems
from .rules.recruit import commander_eta, describe_province, points_per_month
from .rules.rituals import boosted_paths, range_bonus, reach


def _verdict(findings) -> dict:
    """status: "blocked" (an error), "suspect" (a rule that would block if its evidence were confirmed),
    or "ok" (nothing, or advisory warnings only)."""
    blocked = [f for f in findings if f.is_error]
    suspect = [f for f in findings if not f.is_error and f.declared == "error"]
    status = "blocked" if blocked else ("suspect" if suspect else "ok")
    return {"status": status, "ok": status == "ok",
            "blocked_by": [f.as_dict() for f in blocked + suspect],
            "warnings": [f.as_dict() for f in findings if not f.is_error and f.declared != "error"]}


def province_summary(ctx, pid: int) -> dict | None:
    f = ctx.facts(pid)
    if f is None:
        return None
    t = forts.tier(f["fort_type"]) if f["fort_type"] else None
    per_month, ev, _ = points_per_month(f)
    stored = ((ctx.province(pid) or {}).get("commander_points") or {}).get("stored") or 0
    return {"id": pid, "name": f["name"], "own": f["own"], "is": describe_province(f), "capital": f["capital"],
            "fort": forts.describe(f["fort_type"]) if f["fort_type"] else None,
            "commander_points_bonus": (forts.com_points(f["fort_type"]) or (0, False))[0],
            "commander_points": {"per_month": per_month, "stored": stored, "evidence": ev},
            "population_type": (ctx.province(pid) or {}).get("population_type"),
            "terrain": f["terrain"], "coastal": f["coastal"],
            "underwater": f["underwater"], "unrest": f["unrest"], "resources": f["resources"], "temple": f["temple"],
            "lab": {"value": f["lab"].value, "evidence": f["lab"].evidence}, "sites": f["site_ids"]}


def recruitable(ctx, pid: int, include_blocked: bool = False) -> dict:
    """Every national unit (and site recruit) with its price and whether this province can recruit it now."""
    f = ctx.facts(pid)
    if f is None:
        return {"province": None, "units": []}
    cands = list(recruitment.national_units(ctx.nation))
    site_of: dict[int, int] = {}
    for sid in f["site_ids"]:
        for u in recruitment.site_units(ctx.nation, sid):
            site_of.setdefault(u, sid)
        cands += recruitment.site_units(ctx.nation, sid)
    ptid = (f.get("poptype") or {}).get("id")
    if not f["capital"]:
        cands += [u for u, _ in recruitment.poptype_recruits(ptid)]                # the population's independents (E33, E29)
    rows = []
    for uid in dict.fromkeys(cands):
        ok, rc, why = recruitment.check(ctx.nation, uid, f)
        findings = check_order({"kind": "recruit", "province": pid, "unit": uid, "count": 1}, ctx, tags=("recruit",))
        v = _verdict(findings)
        # what a site of this province offers is always listed, blocked or not: an offer that needs one building
        # first was invisible (asph1: Crystal Mage 340 at The Crystal Throne, blocked for a laboratory, T16-T53)
        if not v["ok"] and not include_blocked and uid not in site_of:
            continue
        row = STATIC.units.get(uid) or {}
        q = recruit_price(uid, ctx.nation, (ctx.od, ctx.gs))
        is_cmdr = recruitment.is_commander(ctx.nation, uid)
        eta = commander_eta(ctx, pid, uid) if is_cmdr else None
        rows.append({"unit": {"id": uid, "name": STATIC.unit_name(uid)}, "commander": is_cmdr,
                     "gold": q.amount, "gold_evidence": q.evidence, "resources": resource_cost(row),
                     "rec_points": eta["points_needed"] if eta else rc.rec, "max_per_month": rc.max_per_month,
                     "months": eta["months"] if eta else None,
                     "sacred": CI.is_sacred_type(uid), "mage": CI.is_mage_type(uid),
                     **({"site": {"id": site_of[uid], "name": STATIC.site_name(site_of[uid])}} if uid in site_of else {}),
                     "where": why if ok else (f"independent: {ind[1]}" if not rc.places and (ind := recruitment.independent(
                         f.get("poptype"), uid)) else rc.describe()), **v})
    rows.sort(key=lambda r: (["ok", "suspect", "blocked"].index(r["status"]), not r["commander"], r["gold"] or 0))
    known = recruitment.poptype_complete(ptid)
    return {"province": province_summary(ctx, pid), "gold": ctx.gold, "units": rows,
            "independents": ("complete" if known else "unknown") if not f["capital"] else "none (capital)",
            "note": "national recruits, site recruits, and the independents of this province's population type. "
                    "What a magic site of the province offers is listed even when blocked (the status says what is "
                    "missing, usually a laboratory or a temple). "
                    + ("The independents listed are all this population offers (the game's own table"
                       + (", checked on the host" if recruitment.poptype_host_checked(ptid) else "")
                       + "): any other non-national unit is refused, also one with the same name and another id. "
                       if known else
                       "This population type has not been measured: it offers independents that are not listed here; "
                       "`order recruit` takes their ids with a NOT_NATIONAL warning, and the host drops a wrong one "
                       "(units with the same name have different ids in different population types). ")
                    + "A province's queue holds 10 commanders. status: ok, suspect (the CLI believes the game refuses it but has not "
                    "confirmed that; listed with --all) or blocked. resources is the unit's resource cost. rec_points: "
                    "commander points for commanders (the manual's Rec), recruitment points for troops; months: when a "
                    "commander queued now would arrive, from the province's commander points (per month and stored). "
                    "CLI policy: mages only where there is a laboratory, sacred units (priests too) only where there "
                    "is a temple"}


def national_paths(nid: int) -> frozenset[str]:
    """Every magic path (holy left out) a national recruit can have, fixed or as a random pick."""
    from ..staticdata.decode import magic_of
    out: set[str] = set()
    for uid in recruitment.national_units(nid):
        if not recruitment.is_commander(nid, uid):
            continue
        fixed, random = magic_of(STATIC.units.get(uid) or {})
        out |= set(fixed)
        for r in random:
            out |= set(r["paths"])
    out.discard("holy")
    return frozenset(out)


def national_fixed_levels(nid: int) -> dict[str, int]:
    """path -> the highest level a national recruit has for certain (random picks left out)."""
    from ..staticdata.decode import magic_of
    out: dict[str, int] = {}
    for uid in recruitment.national_units(nid):
        if recruitment.is_commander(nid, uid):
            for p, n in magic_of(STATIC.units.get(uid) or {})[0].items():
                out[p] = max(out.get(p, 0), n)
    return out


def special_recruits(ctx, pid: int) -> list[dict]:
    """What this province offers beyond the national list: site recruits (troops and commanders) and independent
    mages of the population. Each with its paths, price, and whether it can be recruited now (and what blocks it)."""
    from ..staticdata.decode import magic_of
    f = ctx.facts(pid)
    if f is None:
        return []
    national = set(recruitment.national_units(ctx.nation))
    cands: dict[int, dict | None] = {}
    for sid in f["site_ids"]:
        for u in recruitment.site_units(ctx.nation, sid):
            if u not in national:
                cands.setdefault(u, {"id": sid, "name": STATIC.site_name(sid)})
    if not f["capital"]:
        for u, kind in recruitment.poptype_recruits((f.get("poptype") or {}).get("id")):
            if kind == "commander" and u not in national and CI.is_mage_type(u):
                cands.setdefault(u, None)
    rows = []
    for uid, site in cands.items():
        v = _verdict(check_order({"kind": "recruit", "province": pid, "unit": uid, "count": 1}, ctx, tags=("recruit",)))
        fixed, random = magic_of(STATIC.units.get(uid) or {})
        paths = set(fixed)
        for r in random:
            if r["chance_percent"] >= 50:              # a 10% pick is not a reason to hire the mage
                paths |= set(r["paths"])
        paths.discard("holy")
        rows.append({"unit": {"id": uid, "name": STATIC.unit_name(uid)}, "site": site,
                     "commander": recruitment.is_commander(ctx.nation, uid), "mage": CI.is_mage_type(uid),
                     "magic": {p: n for p, n in fixed.items()}, "random": random, "paths": sorted(paths),
                     "gold": recruit_price(uid, ctx.nation, (ctx.od, ctx.gs)).amount,
                     "status": v["status"], "ok": v["ok"], "blocked_by": [b["code"] for b in v["blocked_by"]]})
    return rows


def buildable(ctx, cnr: int) -> dict:
    """Temple, laboratory and the next fort for the commander's province, with this nation's prices."""
    loc = ctx.location(cnr)
    f = ctx.facts(loc) if loc is not None else None
    out = {"commander": cnr, "province": province_summary(ctx, loc) if f else None, "gold": ctx.gold, "options": []}
    if f is None:
        return out
    mason = ctx.is_mason(cnr)
    for kind in ("build_temple", "build_lab", "build_fort"):
        findings = check_order({"kind": kind, "cnr": cnr}, ctx, tags=("build",))
        if kind == "build_fort":
            nxt = forts.next_fort(ctx.nation, f["fort_type"], ctx.era, mason)
            q = fort_price(ctx.nation, f["fort_type"], None, ctx.era, mason)
            cap = forts.max_tier(ctx.nation, ctx.era).value
            here = forts.tier_index(f["fort_type"]) if f["fort_type"] else None
            extra = {"fort": forts.describe(nxt.value) if nxt.value else None, "why": nxt.source, "mason": mason,
                     "ladder": [forts.name(t) for t in forts.ladder(ctx.nation) if t],
                     "max_tier": max(cap, here) if here is not None else cap, "build_cap_tier": cap}
            lad = list(forts.ladder(ctx.nation))
            if cap is not None and 0 <= cap < len(lad) and lad[cap]:
                # the tiers count from 0 = Palisades (hellenika_test2 T10: `max_tier 1` read as Palisades)
                up = lad[cap + 1] if cap + 1 < len(lad) else None
                extra["builds_up_to"] = forts.name(lad[cap]) + (f" ({forts.name(up)} with a mason)" if up else "")
            if here is not None and here > cap:
                extra["note"] = (f"the {forts.name(f['fort_type'])} here (tier {here}) is above what this nation builds "
                                 f"elsewhere (tier {cap}, +1 with a mason): a home or captured fort")
        else:
            q = building_price(ctx.nation, "temple" if kind == "build_temple" else "lab", f)
            extra = {"needs": "a sacred commander (priest)" if kind == "build_temple" else "a mage"}
        out["options"].append({"order": kind, "gold": q.as_dict(), **extra, **_verdict(findings)})
    return out


def castable(ctx, cnr: int, spell: int | None = None, include_blocked: bool = False) -> dict:
    """Known rituals the commander can cast where it stands, with gems, range and reachable provinces."""
    loc = ctx.location(cnr)
    f = ctx.facts(loc) if loc is not None else None
    lv, ev = boosted_paths(ctx, cnr)
    out = {"commander": cnr, "province": loc, "lab": {"value": f["lab"].value, "evidence": f["lab"].evidence} if f else None,
           "magic": lv, "magic_evidence": ev, "gems_pool": ctx.gems_pool, "rituals": []}
    ids = [spell] if spell is not None else sorted(ctx.known_spells)
    for sid in ids:
        if spells.row(sid) is None or (spell is None and not spells.is_ritual(sid)):
            continue
        req = spells.path_requirements(sid)
        rng = spells.provrange(sid)
        findings = [x for x in check_order({"kind": "cast_ritual", "cnr": cnr, "spell": sid}, ctx, tags=("ritual", "lab"))
                    if x.code not in ("RITUAL_TARGET_REQUIRED",)]
        v = _verdict(findings)
        if not v["ok"] and not include_blocked and spell is None:
            continue
        q = ritual_gems(sid)
        r = {"spell": {"id": sid, "name": STATIC.spell_name(sid)}, "paths": [{"path": p, "level": n} for p, n in req],
             "gems": {"amount": q.amount, "path": q.currency, "minimum": True,
                      "extra": spells.extra_gems_note(sid)},
             "range": rng, **v}
        if rng is not None:
            bonus = range_bonus(ctx, cnr, sid)
            rch = reach(ctx, cnr, sid, targetable=True) or {}
            r["range_bonus"] = bonus
            r["reach_count"] = len(rch)
            if spell is not None:
                r["reach"] = sorted(rch)
        conds = spells.conditions(sid)
        if conds:
            r["conditions"] = [c["name"] for c in conds]
        out["rituals"].append(r)
    return out


def special_orders(ctx, cnr: int) -> list[dict]:
    """The situational orders this commander can be given where it stands, each judged by the rules the validator
    runs: storm_castle, break_siege, seduce, assassinate, blood_hunt (only for commanders with Blood magic: anyone may hunt, at
    10%), empower (paths the gem pool can pay). Demolition is available but never advertised."""
    from ..fileformat.kingdom import GEM_PATHS
    from .rules.special import blood_hunt_odds, empower_quote, seduce_kinds
    if ctx.commander(cnr) is None or (ctx.location(cnr) or -1) < 0:
        return []

    def ok(order: dict) -> bool:
        return not any(f.is_error or f.declared == "error" for f in check_order(order, ctx))

    out = []
    for kind, how in (("storm_castle", "assault the fort; every commander that should join needs the order"),
                      ("break_siege", "sortie against the besiegers")):
        if ok({"kind": kind, "cnr": cnr}):
            out.append({"order": kind, "command": f"dom order {kind} {cnr}", "note": how})
    if seduce_kinds(ctx.unit_row(cnr)) and ok({"kind": "seduce", "cnr": cnr}):
        out.append({"order": "seduce", "command": f"dom order seduce {cnr}", "note": "the game picks the enemy commander"})
    if (ctx.unit_row(cnr).get("assassin") or "") not in ("", "0") and ok({"kind": "assassinate", "cnr": cnr}):
        out.append({"order": "assassinate", "command": f"dom order assassinate {cnr}",
                    "note": "the game picks the enemy commander; the assassin fights it alone"})
    if ctx.magic(cnr).value.get("blood", 0) > 0 and ok({"kind": "blood_hunt", "cnr": cnr}):
        d = blood_hunt_odds(ctx, cnr) or {}
        out.append({"order": "blood_hunt", "command": f"dom order blood_hunt {cnr}",
                    "success_percent": d.get("success_percent"), "slaves": d.get("slaves_on_success"),
                    "note": "raises unrest; odds from the manual's formula (hypothesis)"})
    from .rules.special import idle_items, other_shape, shape_changes
    shape = other_shape(ctx.unit_row(cnr))
    if shape:
        to = STATIC.units.get(shape) or {}
        entry = {"order": "change_shape", "command": f"dom order change_shape {cnr}", "to": {"id": shape, "name": to.get("name")},
                 "changes": shape_changes(ctx.unit_row(cnr), to),
                 "note": f"done when the turn is hosted; base values of the two shapes, weapons and abilities differ too: `dom static unit {shape}`"}
        idle = idle_items(ctx.commander(cnr).get("items"), to)
        if idle:
            entry["items_without_slot"] = idle
        out.append(entry)
    f = ctx.facts(ctx.location(cnr))
    if f is not None and f["lab"].value and ctx.is_mage(cnr).value:
        paths = {}
        for p in GEM_PATHS:
            q = empower_quote(ctx, cnr, p)
            if q["gems"] <= q["pool"]:
                paths[p] = {"to": q["to"], "gems": q["gems"]}
        if paths:
            out.append({"order": "empower", "command": f"dom order empower {cnr} <path>", "paths": paths,
                        "note": "one level in one path; the gems leave the pool when the order is given"})
    return out
