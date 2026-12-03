"""Compact views of commanders, units and provinces (`dom show commanders|commander|units|provinces`).

Commanders and units are read as they will be after this turn's pending orders (the Context's order-file state),
so a transfer or a new squad recorded with `dom order` shows at once. Lists are made for an LLM reader: a few
short fields per row, ids where a later order needs them, everything else in the one-item views.
"""
from __future__ import annotations

from collections import Counter

from ..constraints.knowledge import forts
from ..orders.types import position_name
from ..staticdata import afflictions as AFF
from ..staticdata.loader import STATIC
from ..model import commander_info as CI
from ..orders.idlist import compact_ids, parse_ids  # noqa: F401 - re-exported for the CLI

MOVE, SNEAK, RITUAL, MONTHLY, FORGE, BUILD_FORT = 1, 2, 9, 60, 11, 20

COMMANDER_COLUMNS = ["cnr", "type", "name", "paths", "units", "items", "gems", "prov", "order", "flags"]
UNIT_COLUMNS = ["prov", "cnr", "squad", "type_id", "type", "count", "afflicted", "diseased"]
PROVINCE_COLUMNS = ["id", "name", "owner", "pop", "unrest", "pd", "dom", "res", "corpses", "fort", "temple", "lab", "poptype",
                    "searched", "terrain", "adj"]


mount_types = CI.mount_types


def move_hops(o: dict) -> tuple[int | None, int | None]:
    """(this month's stop, the destination beyond it or None) of a move or sneak order. A destination with no stop
    means the game found no way this month and the army waits (RE_LOG E40)."""
    p, end = o["parameter"] or 0, o.get("param2") or 0
    return (p if p > 0 else None), (end if end > 0 and end != p else None)


def order_text(c: dict) -> str:
    """The order in a few characters: move>24, move>10>>24 (stops in 10 this month, on the way to 24), cast 664@50,
    monthly 930, forge 12, build_fort Fortress."""
    o = c["order"]
    code, p = o["code"], o["parameter"] or 0
    if code in (MOVE, SNEAK) and (p > 0 or (o["param2"] or 0) > 0):
        stop, end = move_hops(o)
        return o["name"] + (f">{stop}" if stop else ">waits") + (f">>{end}" if end else "")
    if code in (RITUAL, MONTHLY) and c.get("ritual"):
        r = c["ritual"]
        return ("cast" if code == RITUAL else "monthly") + f" {r['spell']['id']}" + (f"@{r['province']}" if (r["province"] or 0) > 0 else "")
    if code == FORGE and c.get("forge"):
        return f"forge {c['forge']['id']}"
    if code == BUILD_FORT:
        return "build_fort" + (f" {forts.name(p)}" if p else "")
    return o["name"]


def _unit_index(st) -> dict[int, dict]:
    return {u["id"]: u for u in st.units()}


def _members(c: dict, index: dict[int, dict], squad: dict | None = None) -> list[dict]:
    """The units a commander leads (one squad, or all), mounts and co-riders left out."""
    ids = squad["units"] if squad is not None else [i for s in c["squads"] for i in s["units"]]
    return [index[i] for i in ids if i in index and not CI.is_mount(index[i])]


def _aff_counts(units: list[dict]) -> tuple[int, int]:
    afflicted = sum(1 for u in units if u.get("afflictions_mask"))
    diseased = sum(1 for u in units if (u.get("afflictions_mask") or 0) & AFF.DISEASE)
    return afflicted, diseased


def _flags(c: dict) -> list[str]:
    u = c["unit"] or {}
    out = [k for k in ("pretender", "prophet") if u.get(k)]
    if c.get("status"):
        out.append(c["status"])
    out += [AFF.tag(n) for n in u.get("afflictions") or []]
    return out


def commander_summary(c: dict, magic: dict, index: dict[int, dict]) -> dict:
    u = c["unit"] or {}
    loc = u.get("location")
    tid = (u.get("type") or {}).get("id")
    members = _members(c, index)
    return {"cnr": c["cnr"], "type_id": tid, "type": (u.get("type") or {}).get("name"), "name": c["name"],
            "nation": u.get("nation"), "magic": magic, "paths": CI.paths_text(magic), "units": len(members),
            "items": len(c["items"]), "gems": sum(c["gems"].values()), "prov": loc if loc is not None and loc >= 0 else None,
            "location": loc, "order": order_text(c), "order_name": c["order"]["name"], "flags": _flags(c),
            "mage": any(v for p, v in magic.items() if p != "holy"), "priest": bool(magic.get("holy")),
            "afflictions": u.get("afflictions") or [], "member_types": Counter(m["type"]["id"] for m in members)}


def commanders(ctx, include_foreign: bool = False) -> list[dict]:
    """Own commanders as they stand after the pending orders; others' visible commanders on request."""
    index = _unit_index(ctx.st)
    out = [commander_summary(c, ctx.magic(cnr).value, index) for cnr, c in sorted(ctx.commanders.items())]
    if include_foreign:
        gindex = _unit_index(ctx.gs)
        out += [commander_summary(c, c["magic"], gindex) for c in ctx.gs.commanders(own_only=False)
                if c["unit"] and ctx.foreign_visible(c["unit"]) and not c["unit"].get("pretender")]
    return out


def commander_row(s: dict) -> list:
    return [s["cnr"], s["type"], s["name"], s["paths"], s["units"], s["items"], s["gems"], s["prov"], s["order"],
            ",".join(s["flags"])]


def _province_scale_magic(ctx, loc) -> int:
    p = ctx.province(loc) if loc is not None and loc >= 0 else None
    drain = ((p or {}).get("scales") or {}).get("drain") or 0
    return -drain


def commander_detail(ctx, cnr: int, ids: bool = False) -> dict | None:
    c = ctx.commander(cnr)
    own = c is not None
    if c is None:
        c = next((x for x in ctx.gs.commanders(own_only=False) if x["cnr"] == cnr), None)
        # another nation's commander only where a player sees it, and never a rival pretender (user 2026-11-29)
        if c is None or not ctx.foreign_visible(c["unit"]) or (c["unit"] or {}).get("pretender"):
            return None
    st = ctx.st if own else ctx.gs
    index = _unit_index(st)
    u = c["unit"] or {}
    tid = (u.get("type") or {}).get("id")
    magic = ctx.magic(cnr).value if own else c["magic"]
    mask = u.get("afflictions_mask") or 0
    loc = u.get("location")
    p = ctx.province(loc) if loc is not None and loc >= 0 else None
    item_ids = [i["id"] for i in c["items"].values() if not i.get("inactive")]
    ldr = CI.leadership(tid, magic, item_ids, mask, ctx.bless_leadership if own else None)
    used: Counter = Counter()
    squads = []
    for s in c["squads"]:
        members = _members(c, index, s)
        used.update(CI.needs(m["type"]["id"]) for m in members)
        afflicted, diseased = _aff_counts(members)
        sq = {"index": s["index"], "units": len(members),
              "composition": dict(Counter(m["type"]["name"] for m in members).most_common()),
              "afflicted": afflicted, "diseased": diseased, "formation": s["formation"],
              "order": s["battle_order"], "target": s["target"], "position": position_name(*s["placement"])}
        if ids:
            sq["ids"] = compact_ids(m["id"] for m in members)
        squads.append(sq)
    eff = CI.effective_magic(magic, mask)
    out = {"cnr": cnr, "name": c["name"], "type": {"id": tid, "name": (u.get("type") or {}).get("name")},
           "nation": {"id": u.get("nation"), "name": STATIC.nation_name(u.get("nation"))}, "status": c.get("status") or "on_map",
           "location": ({"id": loc, "name": p["name"], "plane": p.get("plane")} if p else {"id": loc}),
           "hp": u.get("hp"), "flags": _flags(c), "magic": magic,
           "afflictions": AFF.effects(mask),
           "leadership": {k: {"max": ldr[k], "used": used.get(k, 0)} for k in ("troops", "magic", "undead")},
           "leadership_evidence": {"evidence": "hypothesis", "source": CI.LEADERSHIP_SOURCE},
           "order": {**c["order"], "text": order_text(c)}, "ritual": c.get("ritual"), "forge": c.get("forge"),
           "battle": {**{k: v for k, v in c["battle"].items() if k != "placement"},
                      "position": position_name(*c["battle"]["placement"])},
           "items": c["items"], "gems": c["gems"], "squads": squads}
    sm = CI.squad_morale(tid, sum(1 for q in squads if q["units"]))
    if sm:
        out["leadership"]["squad_morale"] = CI.squad_morale_text(sm)
    if eff != magic:
        out["magic_effective"] = eff
    if own:
        from ..constraints.rules.rituals import boosted_paths
        boosted = {k: v for k, v in boosted_paths(ctx, cnr)[0].items() if v}
        own_boost = CI.unit_boost(tid, magic)
        if own_boost:
            # the unit's own magic boost (dragon shapes, Nagas, Hellenika's Titan): the game adds it to every use
            out["magic_boosted"] = {k: v for k, v in boosted_paths(ctx, cnr)[0].items() if v or magic.get(k)}   # 0 = lost in this shape
            out["magic_boost"] = {"unit": own_boost, "note": "the unit's own magic boost (and carried boosters) on top of "
                                  "its paths: casting, forging, site searches and research use the boosted levels"}
        elif boosted != {k: v for k, v in magic.items() if v}:
            out["magic_with_items"] = boosted   # path boosters carried (Earth Boots: earth +1); rituals and forging use these
        from ..constraints.affordances import special_orders
        special = special_orders(ctx, cnr)
        if special:
            out["special_orders"] = special     # storm_castle, break_siege, seduce, blood_hunt, empower: only what applies here
        from ..constraints.knowledge.prices import forge_discount
        disc, parts = forge_discount(tid, [i["id"] for i in c["items"].values() if i and i.get("id")])
        if disc:
            out["forge_discount"] = f"{disc} gems off each forge ({', '.join(parts)})"
        from ..constraints.knowledge.sea import sea_entry
        e = sea_entry(ctx, cnr)
        f = ctx.facts(loc) if loc is not None else None
        if e is not None and f and (e.capacity or f["underwater"] or f["coastal"]):
            # only where it matters: next to a sea, in one, or carrying a Gift of Water Breathing
            out["water"] = {"enters_sea": e.commander_ok, "why": e.why, **({"troops": e.gift_text() + ("" if e.units_ok else
                            ": too small, " + ", ".join(f"{n} {name}" for name, n in e.stay.items()))} if e.stay or e.capacity else {})}
            if CI._int((STATIC.units.get(tid or -1) or {}).get("immobile")):
                # an immobile unit never walks in, amphibious or not (E72; hellenika_test2 T1: a Wise Figure read "true")
                out["water"] = {"enters_sea": False, "why": "immobile: it does not move (a teleport ritual can carry it)"}
    row = STATIC.units.get(tid or -1) or {}
    if own:
        # what this commander and its squads take off enemy walls a month (plans/17 A8: strength, flying and siege
        # bonuses decide it; seats guessed it from unit names)
        from ..constraints.knowledge import siege as SG
        types: dict[int, int] = {}
        for s in c["squads"]:
            for unr in s["units"]:
                uu = ctx.own_units.get(unr) or {}
                t = (uu.get("type") or {}).get("id")
                if t is not None and uu.get("mount_of") is None:
                    types[t] = types.get(t, 0) + 1
        if tid is not None:
            types[tid] = types.get(tid, 0) + 1
        out["siege"] = {"walls_per_month": round(SG.total(types, SG.reduction)),
                        "best": sorted(((round(SG.reduction(t) * n, 1), STATIC.units.get(t, {}).get("name") or t, n)
                                        for t, n in types.items()), reverse=True)[:3],
                        "evidence": SG.EVIDENCE}
    if any(v for k, v in magic.items() if k != "holy") or CI._int(row.get("researchwithoutmagic")) or CI._int(row.get("fixedresearch")):
        from .research import inspiring
        pv = ctx.province(loc) if own and loc is not None and loc >= 0 else None
        sloth = (((pv or {}).get("scales") or {}).get("prod") or 0)   # stored positive = Sloth
        out["research_points"] = {"value": CI.research_points(tid, magic, mask, _province_scale_magic(ctx, loc), sloth=sloth,
                                                              inspired=inspiring(ctx, loc, cnr) if own else 0,
                                                              items=item_ids),
                                  "evidence": "hypothesis",
                                  "source": "5 + 2 x non-holy levels + research bonus + province magic scale (manual 8.8, "
                                            "user; E27); experience adds 1 per level (manual XP table, not counted)"}
    return out


def unit_groups(ctx, foreign: bool = False, nation: int | None = None) -> list[dict]:
    """Units grouped by (province, commander, squad, type): own units after the pending orders, or another
    nation's visible units. Commanders' own unit records and mounts are left out."""
    st = ctx.gs if (foreign or nation is not None) else ctx.st
    if foreign or nation is not None:
        cmdrs = [c for c in ctx.gs.commanders(own_only=False)]
        keep = ((lambda u: u["nation"] == nation and ctx.foreign_visible(u)) if nation is not None
                else (lambda u: ctx.foreign_visible(u)))
    else:
        cmdrs = list(ctx.commanders.values())
        keep = lambda u: u["nation"] == ctx.nation  # noqa: E731
    squad_of: dict[int, tuple[int, int]] = {}
    cmd_units = set()
    for c in cmdrs:
        if c["unit"]:
            cmd_units.add(c["unit"]["id"])
        for s in c["squads"]:
            squad_of[s["id"]] = (c["cnr"], s["index"])
    groups: dict[tuple, dict] = {}
    for u in st.units():
        if not keep(u) or u["id"] in cmd_units or CI.is_mount(u):
            continue
        cnr, sq = squad_of.get(u["squad"], (None, None)) if u["squad"] not in (None, -1) else (None, None)
        key = (u["location"], cnr, sq, u["type"]["id"])
        g = groups.setdefault(key, {"prov": u["location"], "cnr": cnr, "squad": sq, "type_id": u["type"]["id"],
                                    "type": u["type"]["name"], "nation": u["nation"], "count": 0, "afflicted": 0,
                                    "diseased": 0, "_ids": []})
        g["count"] += 1
        m = u.get("afflictions_mask") or 0
        g["afflicted"] += bool(m)
        g["diseased"] += bool(m & AFF.DISEASE)
        g["_ids"].append(u["id"])
    out = sorted(groups.values(), key=lambda g: (g["prov"] if g["prov"] is not None else -999, g["cnr"] is not None,
                                                 g["cnr"] or 0, g["squad"] if g["squad"] is not None else -1, g["type_id"]))
    for g in out:
        g["ids"] = compact_ids(g.pop("_ids"))
    return out


def province_rows(ctx, provs: list[dict], capitals=()) -> list[dict]:
    from ..constraints.rules.sites import short
    out = []
    caps = set(capitals)         # a capital recruits the nation's units, not the map's population type
    for p in provs:
        gone = not p.get("visible", True)       # E64: out of sight, the record is blank: unknown, not zero
        was = (p.get("last_known_owner") or {}).get("name")
        q = (lambda v: "?") if gone else (lambda v: v)
        out.append({"id": p["id"], "name": p["name"],
                    "owner": (f"? (was {was})" if was else "?") if gone else p["owner"]["name"] or p["owner"]["id"],
                    "owner_id": p["owner"]["id"], "pop": q(p["population"]), "unrest": q(p["unrest"]), "pd": q(p["defence"]),
                    "dom": q(p["dominion"]), "res": q(p["resources"]), "corpses": p.get("corpses") or "",
                    "fort": forts.name(p["fort_type"]) or "",
                    "temple": "y" if p["temple"] else "", "lab": "y" if p["lab"] else "",
                    "poptype": "" if p["id"] in caps else (p.get("population_type") or {}).get("name") or "",
                    "searched": short(p["searched"]), "terrain": ",".join(p["terrain"][:3]),
                    "adj": ",".join(map(str, p["neighbours"] or [])), "plane": p.get("plane")})
    return out
