"""Pre-turn brief (`dom show brief`): the turn's first-order facts in about 2k tokens.

`build_brief` returns the sections as JSON-able data; `render_brief` turns them into the compact text a
player (or an LLM harness) reads at the start of a turn. Everything comes from the player's own files:
the `.trn`, the `.2h` with this turn's pending orders (gold, queues and orders as they stand now), the
map and the static tables. Values from fields whose meaning is a hypothesis carry `~` in the text and
`evidence` in the data. Other nations' score-graph rows are never shown (the game shows them only with
score graphs on or through spies).
"""
from __future__ import annotations

from collections import Counter, defaultdict

from ..constraints import Context
from ..constraints.affordances import recruitable
from ..constraints.knowledge import borders, forts
from ..constraints.knowledge import recruitment as R
from ..constraints.knowledge.prices import fort_price
from ..constraints.rules.recruit import points_per_month, queue_etas
from ..constraints.rules.sites import nothing_new as search_nothing_new
from ..model import commander_info as CI
from ..model import turnlog
from ..staticdata import afflictions as AFF
from ..fileformat.kingdom import PATH_LETTERS
from ..model.game import GameState
from ..staticdata import terrain as T
from ..staticdata.loader import STATIC
from . import economy

LETTER = {p: L for L, p in PATH_LETTERS.items()}
CONTROLLERS = {1: "human", 2: "AI", 3: "special", -1: "defeated", -2: "defeated"}
DEFEND, MOVE, SNEAK, RESEARCH, SEARCH, FORGE, BUILD_FORT = 0, 1, 2, 4, 7, 11, 20
RITUALS = (9, 60)
NEWS_ORDER = ("battle", "event", "diplomacy", "retreat", "ritual", "commander", "site", "research", "proclamation")
SCHOOL_ABBR = {"conjuration": "conj", "alteration": "alt", "evocation": "evo", "construction": "const",
               "enchantment": "ench", "thaumaturgy": "thau", "blood": "blood"}
LEGEND = "~ = from a turn-file field whose meaning is a hypothesis"


# ---- helpers --------------------------------------------------------------
def _pname(provs: dict, pid: int | None) -> dict | None:
    if pid is None:
        return None
    return {"id": pid, "name": (provs.get(pid) or {}).get("name")}


def _counts(c: Counter) -> list[dict]:
    return [{"name": n, "count": k} for n, k in c.most_common()]


def _paths(d: dict) -> str:
    """Path levels or gems in the game's order: F2E1H1."""
    return "".join(f"{L}{d[p]}" for L, p in PATH_LETTERS.items() if d.get(p))


def _where(provs: dict, loc) -> str:
    if loc is None or loc < 0:
        return f"off the map (location {loc})"
    return f"in {loc} {(provs.get(loc) or {}).get('name')}"


def _crossing(ctx, cnr, a: int, b: int) -> dict | None:
    """The border a-b when it is special (river, pass, impassable), with this turn's verdict."""
    if ctx.map is None or a is None or b is None or a < 0 or b < 0:
        return None
    k = borders.kind(ctx.map.border(a, b))
    if k in (None, "road"):
        return None
    cr = borders.crossing(ctx, cnr, a, b)
    return {"from": a, "to": b, "border": k, "verdict": cr.verdict, "reason": cr.reason}


# ---- sections -------------------------------------------------------------
def _economy(ctx, gs, own: list[dict], queues: dict) -> dict:
    lt = economy.last_turn(gs)
    up = economy.upkeep(ctx, queues)
    sites = economy.site_gems(own)
    out = {"gold": ctx.gold,
           "income_last_turn": lt["income"] if lt else None,
           "upkeep": up["gold"],
           "net": (lt["income"] - up["gold"]) if lt else None,
           "queued": {"units": sum(g["count"] for q in queues.values() for g in q),
                      "gold": sum(g["gold"] for q in queues.values() for g in q),
                      "note": "queued recruits are paid when queued: the gold above is after them"},
           "gems": {p: n for p, n in ctx.gems_pool.items() if n},
           "gem_income_last_turn": lt["gem_income"] if lt else None,
           "site_gems": sites,
           "provinces": len(own),
           "forts": sum(1 for p in ctx.provinces.values() if p["fort_type"] and p["fort_owner"] == ctx.nation),
           "history": lt["history"] if lt else [],
           "lab_items": [i["name"] for i in ctx.st.lab_items()],
           "evidence": {"income_last_turn": "hypothesis", "gem_income_last_turn": "confirmed", "upkeep": "hypothesis",
                        "history": "confirmed"},
           "sources": {"income": economy.STATS_SOURCE, "upkeep": up["source"]}}
    return out


def _nations(ctx, gs) -> list[dict]:
    rel = gs.relations()
    codes = {r["nation"]["id"]: r["code"] for r in rel.get("own", []) if r["nation"]}
    # turn 1 has no relation records yet: an empty list says nothing about who is still in the game
    in_game = {n["id"] for n in rel.get("participants", [])} if rel.get("available") else None
    if in_game is not None and gs.nation not in in_game:
        in_game = None
    received: dict[int, list[str]] = defaultdict(list)
    for m in gs.messages():
        if m.get("diplo"):             # facts only: text a player typed never enters the brief (`show diplomacy` has it)
            received[m["from"]["id"]].append(turnlog.diplo_fact(m["diplo"]))
    queued: dict[int, list[str]] = defaultdict(list)
    for a in (ctx.od.diplomacy() if ctx.od is not None else []):
        queued[a["nation"]["id"]].append(a["kind"])
    war = {}                           # nation id -> months left of a war countdown with us (E29, hypothesis)
    for t in rel.get("war_countdowns") or []:
        other = t["to"] if t["from"] and t["from"]["id"] == gs.nation else t["from"]
        if other:
            war[other["id"]] = (t["months"], "you" if t["from"]["id"] == gs.nation else other["name"])
    out = []
    for n in gs.nations():
        if n["id"] == gs.nation:
            continue
        code = codes.get(n["id"])
        # a positive code counts the fighting with that nation (0-100, E56); it is not a diplomatic state
        relation = "pact" if code is not None and -99 < code < 0 else "no pact"
        if code is not None and -12 <= code <= -1:
            # war declared over a pact: -3, -2, -1, then fighting (foxgame: Marignon-Vanarus T33-T36, Marignon-Ulm
            # T86-T89); an attack given at -1 was still dropped (T35), so attacks go through from turn + |code|
            relation = (f"pact ending: war from turn {gs.turn - code} ({-code} month(s); "
                        "attacks ordered before then are dropped if pacts are binding)")
        fought = code if code is not None and code > 0 else None
        cap = n.get("capital")
        guess = n.get("capital_guess")
        out.append({"id": n["id"], "name": n["name"],
                    "capital": (f"{cap} {ctx.provinces.get(cap, {}).get('name') or ''}".strip() if cap is not None else
                                f"{guess['id']} {guess['name']} (??)" if guess else None),
                    "controller": CONTROLLERS.get(n["controller"], f"controller {n['controller']}"),
                    "in_game": (n["id"] in in_game) if in_game is not None else None,
                    "relation": relation, "relation_code": code, "fought": fought,
                    "war_countdown": ({"months": war[n["id"]][0], "declared_by": war[n["id"]][1]} if n["id"] in war else None),
                    "bless_known": bool(code),
                    "received": received.get(n["id"], []), "queued": queued.get(n["id"], []),
                    "evidence": {"controller": "hypothesis", "relation": "confirmed", "fought": "confirmed"}})
    return out


def _provinces(ctx, own: list[dict], queues: dict) -> list[dict]:
    out = []
    for p in own:
        f = ctx.facts(p["id"])
        held = p["fort_owner"] if p["fort_type"] and p["fort_owner"] not in (None, ctx.nation) else None
        out.append({"id": p["id"], "name": p["name"], "capital": f["capital"], "fort": forts.name(p["fort_type"]),
                    "walls": forts.walls(p),
                    "fort_held_by": {"id": held, "name": _nation_name(held)} if held is not None else None,
                    "temple": p["temple"], "lab": f["lab"].value, "population": p["population"], "unrest": p["unrest"],
                    "defence": p["defence"], "dominion": p["dominion"], "searched": p["searched"],
                    "commander_points": {"per_month": points_per_month(f)[0],
                                         "stored": (p.get("commander_points") or {}).get("stored") or 0,
                                         "waiting": bool((p.get("commander_points") or {}).get("waiting"))},
                    "waiting_commanders": queue_etas(ctx, p["id"]),
                    "queue": queues.get(p["id"], [])})
    out.sort(key=lambda x: (not x["capital"], not x["fort"], x["id"]))
    return out


def _gear(uid: int) -> list[str]:
    row = STATIC.units.get(uid) or {}
    names = []
    for table, col, n in ((STATIC.weapons, "wpn", 8), (STATIC.armors, "armor", 5)):
        for i in range(1, n):
            x = table.get(_as_int(row.get(f"{col}{i}")))
            if x and x.get("name"):
                names.append(x["name"])
    return names


def _as_int(v) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


def _tag_variants(units: list[dict]) -> None:
    """Units that share a name (four `Commander of Ulm`) get `variant`: the weapons and armour the others lack."""
    by_name: dict[str, list[dict]] = {}
    for u in units:
        by_name.setdefault(u["name"], []).append(u)
    for same in by_name.values():
        if len(same) < 2:
            continue
        gear = {u["id"]: _gear(u["id"]) for u in same}
        shared = set.intersection(*(set(g) for g in gear.values()))
        for u in same:
            own = [g for g in gear[u["id"]] if g not in shared]
            if own:
                u["variant"] = ", ".join(dict.fromkeys(own))


def _recruitable(ctx, provinces: list[dict]) -> list[dict]:
    """Recruitable commanders (Rec, gold) and troops in full at the first fort (the capital); every other fort as
    the difference from it (`commanders_adds`/`_lacks`, `troops_adds`/`_lacks`). Capital-only units are marked."""
    out, base, base_c = [], None, None
    for p in provinces:
        if not p["fort"] or (ctx.facts(p["id"]) or {}).get("besieging"):
            continue                                  # no fort, or the fort is still the enemy's: nothing to recruit
        rows = [r for r in recruitable(ctx, p["id"])["units"] if r["ok"]]
        cmdrs = [{"id": r["unit"]["id"], "name": r["unit"]["name"], "gold": r["gold"], "rec": r["rec_points"],
                  "capital_only": R.for_unit(ctx.nation, r["unit"]["id"]).places == (R.CAPITAL,)}
                 for r in rows if r["commander"]]
        troops = {r["unit"]["id"]: {"id": r["unit"]["id"], "name": r["unit"]["name"], "gold": r["gold"],
                                    "capital_only": R.for_unit(ctx.nation, r["unit"]["id"]).places == (R.CAPITAL,)}
                  for r in rows if not r["commander"]}
        e = {"province": {"id": p["id"], "name": p["name"]}, "commanders": cmdrs}
        _tag_variants(cmdrs)
        _tag_variants(list(troops.values()))
        if base is None:
            base, base_c = troops, {u["id"]: u for u in cmdrs}
            e["troops"] = list(troops.values())
        else:
            here = {u["id"] for u in cmdrs}
            e["commanders_adds"] = [u for u in cmdrs if u["id"] not in base_c]
            e["commanders_lacks"] = [u for i, u in base_c.items() if i not in here]
            e["troops_adds"] = [u for i, u in troops.items() if i not in base]
            e["troops_lacks"] = [u for i, u in base.items() if i not in troops]
        out.append(e)
    return out


def _order(ctx, c: dict, loc, provs: dict) -> dict:
    o = c["order"]
    code = o["code"]
    d = {"code": code, "name": o["name"]}
    if code in (MOVE, SNEAK) and ((o["parameter"] or 0) > 0 or (o["param2"] or 0) > 0):
        from .views import move_hops
        stop, end = move_hops(o)
        d["route"] = [_pname(provs, stop)] if stop else []
        if end:
            d["destination"] = _pname(provs, end)       # the game picks the stops after this month's (E40)
        d["crossings"] = [x] if stop and (x := _crossing(ctx, c["cnr"], loc, stop)) else []
    elif code in RITUALS and c.get("ritual"):
        d["spell"] = c["ritual"]["spell"]
        tgt = c["ritual"]["province"]
        d["target"] = _pname(provs, tgt) if tgt and tgt > 0 else None
    elif code == FORGE and c.get("forge"):
        d["item"] = c["forge"]
    elif code == BUILD_FORT:
        d["fort"] = forts.name(o["parameter"])
    return d


def _commanders(ctx, provs: dict) -> tuple[list[dict], dict]:
    cmd_units = {c["unit"]["id"] for c in ctx.commanders.values() if c["unit"]}
    units = ctx.own_units
    out = []
    for cnr, c in sorted(ctx.commanders.items()):
        u = c["unit"] or {}
        loc = u.get("location")
        members = [units[i] for s in c["squads"] for i in s["units"] if i in units and not CI.is_mount(units[i])]
        army = Counter(m["type"]["name"] for m in members)
        magic = {p: n for p, n in ctx.magic(cnr).value.items() if n}
        from ..constraints.rules.rituals import boosted_paths
        allb = {p: n - magic.get(p, 0) for p, n in boosted_paths(ctx, cnr)[0].items() if n != magic.get(p, 0)}
        own = CI.unit_boost((u.get("type") or {}).get("id"), magic)        # the unit's own magic boost (dragon shapes)
        boost = {p: v - own.get(p, 0) for p, v in allb.items() if v - own.get(p, 0)}   # carried boosters only
        flags = [k for k in ("pretender", "prophet") if u.get(k)] + [AFF.tag(n) for n in u.get("afflictions") or []]
        ldr = CI.leadership((u.get("type") or {}).get("id"), magic, [i["id"] for i in c["items"].values() if not i.get("inactive")],
                            u.get("afflictions_mask") or 0, ctx.bless_leadership)
        need = Counter(CI.needs(m["type"]["id"]) for m in members)
        out.append({"cnr": cnr, "name": c["name"], "type": (u.get("type") or {}).get("name"),
                    "province": _pname(provs, loc) if loc is not None and loc >= 0 else None, "location": loc,
                    "status": c.get("status"), "order": _order(ctx, c, loc, provs), "magic": magic,
                    **({"item_paths": boost} if boost else {}), **({"unit_boost": own} if own else {}),
                    "mage": bool(ctx.is_mage(cnr).value), "items": [(i["name"] or f"item {i['id']}") + (" (inactive~)" if i.get("inactive") else "") for i in c["items"].values()],
                    "gems": c["gems"], "army": _counts(army), "flags": flags,
                    "afflictions": u.get("afflictions") or [],
                    "army_afflicted": sum(1 for m in members if m.get("afflictions_mask")),
                    "army_diseased": sum(1 for m in members if (m.get("afflictions_mask") or 0) & AFF.DISEASE),
                    "army_starving": sum(1 for m in members if (m.get("afflictions_mask") or 0) & AFF.STARVING),
                    "leadership_gaps": {k: need[k] for k in ("magic", "undead") if need[k] and ldr[k] <= 0}})
    unled: dict[int, Counter] = defaultdict(Counter)
    for u in ctx.own_units.values():
        if u["id"] in cmd_units or u["squad"] not in (None, -1) or CI.is_mount(u):
            continue
        unled[u["location"]][u["type"]["name"]] += 1
    return out, {loc: _counts(c) for loc, c in unled.items()}


def _research(ctx, commanders: list[dict]) -> dict:
    from .research import research_view
    r = ctx.research
    v = research_view(ctx)
    out = {"levels": r.get("levels", {}), "progress": r.get("progress", {}), "cost_next": r.get("cost_next", {}),
           "queue": v["queue"], "per_turn": v["per_turn"]["estimate"],
           "researchers": [c["cnr"] for c in commanders if c["order"]["code"] == RESEARCH],
           "next_levels": v["plan"][:4]}
    if v.get("level9"):     # E81: schools at 8 go on one legendary spell at a time
        out["level9"] = [{"school": x["school"], "left": len(x["to_research"]), "known": len(x["known"])}
                         for x in v["level9"]["schools"]]
    if v.get("warning") and v["queue"]:
        out["warning"] = v["warning"]
    return out


def _pd_lineup(p: dict, enchantments=()) -> dict | None:
    from ..constraints.knowledge import pd as PD
    try:
        return PD.of_province(p, enchantments)
    except Exception:  # noqa: BLE001 - a frontier line without the head count is still a line
        return None


def _frontier(ctx, gs, own: set[int], provs: dict, prev: GameState | None, limit: int) -> dict:
    foreign: dict[int, dict[int, Counter]] = defaultdict(lambda: defaultdict(Counter))
    for u in gs.units():
        if u["nation"] != gs.nation and u["location"] in provs and ctx.foreign_visible(u):
            foreign[u["location"]][u["nation"]][u["type"]["name"]] += 1
    scout: dict[int, dict] = {}
    for r in gs.scouting():
        pid = r["province"]["id"]
        if pid not in scout or (r["about_units"] or 0) > (scout[pid]["about_units"] or 0):
            scout[pid] = r
    old_scout = {r["province"]["id"]: r for r in prev.scouting()} if prev is not None else {}
    battles = {}
    for b in gs.battles(setup=False):
        if b.get("offmap"):
            continue
        a, d = b["attacker"], b["defender"]
        side = lambda s: (s["nation"] or {}).get("name") or "Independents"  # noqa: E731
        pd = (d.get("pd") or {}).get("start") or 0
        battles[b["province"]["id"]] = (f"{side(a)} {a['start']} attacked {side(d)} {d['start']}" + (f" + PD {pd}" if pd else "")
                                        + f" ({a['survived']} and {d['survived'] + ((d.get('pd') or {}).get('survived') or 0)} survived)")
    cand = {n for pid in own for n in ctx.neighbours(pid) if n not in own and n in provs}
    cand |= {pid for pid in own if any(n != 0 for n in foreign.get(pid, {}))}
    cand |= {pid for pid, p in provs.items() if p["fort_type"] and p["fort_owner"] == gs.nation and pid not in own}

    def scout_of(r):
        return {"about": r["about_units"], "uncertainty_pct": r["uncertainty_pct"], "at_least": r["at_least"],
                "main": [f"{u['count']} {u['name']}" if u.get("count") else u["name"] for u in r["main_units"]],
                **({"seen": r["seen"]} if r.get("seen") else {}), "evidence": "confirmed"} if r else None

    def next_door(pid):
        """The largest rival-nation army reported one move away: it can walk in before a battle here (E29)."""
        best = None
        for n in ctx.neighbours(pid):
            if n in own or n not in provs:
                continue
            seen_n = sum(sum(c.values()) for k, c in foreign.get(n, {}).items() if k not in (0, gs.nation))
            r = scout.get(n)
            size = max(seen_n, (r["about_units"] or 0) if r and provs[n]["owner"]["id"] not in (0, gs.nation) else 0)
            if size and (best is None or size > best["about"]):
                owner = provs[n]["owner"]["id"]
                best = {"province": n, "about": size, "owner": _nation_name(owner) if owner else None}
        return best

    def unseen(pid):
        """Rival provinces one move away that we have no report on: an army can stand there unseen (ulm60 T38: 87
        read "at least 10" while Man's army waited in 80, which nobody watched)."""
        if provs[pid]["owner"]["id"] in (0, gs.nation):
            return []                    # only for a rival's province: the place one attacks
        out = []
        for n in sorted(ctx.neighbours(pid)):
            if n in own or n not in provs or n in scout or foreign.get(n):
                continue
            o = provs[n]["owner"]["id"]
            if not provs[n].get("visible", True):       # out of sight (E64): the owner is not known either
                was = (provs[n].get("last_known_owner") or {}).get("name")
                out.append(f"{n} (not visible{', was ' + was if was else ''})")
            elif o not in (0, gs.nation):
                out.append(f"{n} ({_nation_name(o)}{', fort' if provs[n]['fort_type'] else ''})")
            elif not provs[n]["population"]:     # nothing known of it at all, the owner included
                out.append(str(n))
        return out[:5] + ([f"+{len(out) - 5}"] if len(out) > 5 else [])

    divers: list[int] | None = None

    def sea_note(pid: int) -> dict | None:
        """For a sea province: which of our commanders can enter it at all (knowledge/sea.py)."""
        nonlocal divers
        if not T.is_sea(ctx.terrain_mask(pid)):
            return None
        if divers is None:
            from ..constraints.knowledge.sea import sea_entry
            divers = [c for c in ctx.commanders if (e := sea_entry(ctx, c)) is not None and e.commander_ok
                      and ctx.unit_row(c).get("immobile") in (None, "", "0")]     # E72: an immobile one cannot walk in
        return {"can_enter": len(divers), "commanders": divers[:6]}

    rows = []
    try:
        ench = gs.enchantments()           # Mechanical Militia and the like add defenders (E89)
    except Exception:  # noqa: BLE001
        ench = []
    for pid in cand:
        p = provs[pid]
        owner = p["owner"]["id"]
        seen = {_nation_name(n): _counts(c) for n, c in foreign.get(pid, {}).items()}
        rows.append({"id": pid, "name": p["name"], "own": pid in own,
                     "owner": {"id": owner, "name": "Independents" if owner == 0 else p["owner"]["name"]},
                     "visible": p.get("visible", True), "last_known_owner": p.get("last_known_owner"),
                     "defence_lineup": _pd_lineup(p, ench) if pid not in own else None,
                     "terrain": T.kinds(ctx.terrain_mask(pid), ctx.terrain_known(pid)), "population": p["population"], "defence": p["defence"],
                     "fort": forts.name(p["fort_type"]), "walls": forts.walls(p),
                     "fort_owner": ({"id": p["fort_owner"], "name": _nation_name(p["fort_owner"])}
                                    if p["fort_type"] and p["fort_owner"] is not None else None),
                     "scout": scout_of(scout.get(pid)),
                     "scout_last_turn": scout_of(old_scout.get(pid)) if pid not in scout else None,
                     "seen": seen, "battle": battles.get(pid), "next_door": next_door(pid), "next_door_unseen": unseen(pid),
                     "sea": sea_note(pid),
                     "from": [{"id": a, **({k: v for k, v in x.items() if k in ("border", "verdict", "reason")}
                                         if (x := _crossing(ctx, None, a, pid)) else {"border": None, "verdict": "open"}),
                               **({"cave_entrance": True} if ctx.map is not None and (a, pid) in ctx.map.links else {})}
                              for a in sorted(n for n in ctx.neighbours(pid) if n in own and n != pid)]})

    def rank(r):
        nation_units = any(n not in (0, gs.nation) for n in foreign.get(r["id"], {}))
        our_fort = (r["fort_owner"] or {}).get("id") == gs.nation
        return (0 if r["own"] or our_fort else 1 if r["owner"]["id"] not in (0, None, gs.nation) else 2 if nation_units else 3, r["id"])

    rows.sort(key=rank)
    far = []
    for pid, by in sorted(foreign.items()):
        if pid in cand or pid in own:
            continue
        for n, c in by.items():
            if n not in (0, gs.nation):
                far.append({"province": _pname(provs, pid), "nation": _nation_name(n), "units": sum(c.values())})
    return {"provinces": rows[:limit], "more": max(0, len(rows) - limit), "more_ids": [r["id"] for r in rows[limit:]],
            "seen_elsewhere": far}


def _nation_name(nid: int) -> str:
    return "Independents" if nid == 0 else (STATIC.nation_name(nid) or f"nation {nid}")


def _news(gs, own: set[int], limit: int) -> dict:
    items = []
    # when the battle list could not be read, the battle messages are the news (and say so)
    no_battles = any("battles" in (w.get("unavailable") or []) for w in gs.warnings)
    for b in gs.battles():
        a, d = b["attacker"], b["defender"]
        side = lambda s: s["nation"]["name"] if s["nation"] else "Independents"  # noqa: E731
        msg = " ".join(b["message"]["text"].partition("\n\n")[2].split()) if b["message"] else ""
        pd = d.get("pd")
        before = turnlog.battle_standouts(b)
        kind = b.get("kind")
        tag = "" if kind in (None, "field") else f"[{kind}] "
        it = {"kind": "battle", "province": b["province"], "offmap": bool(b.get("offmap")),
              "us": gs.nation in ((a["nation"] or {}).get("id"), (d["nation"] or {}).get("id")),
              "text": tag + f"{side(a)} attacked {side(d)}: attacker {a['survived']}/{a['start']}, "
                      f"defender {d['survived']}/{d['start']}" + (f", PD {pd['survived']}/{pd['start']}" if pd else "")
                      + (" (the armies inside the fort did not fight)" if b.get("note") else "")
                      + (f". {msg}" if msg else ""),
              "detail": f"show battle {b['index']} --text"}
        if before:
            it["before"] = before       # the armies' standouts from the replay data (model/turnlog.py)
        items.append(it)
    for m in gs.messages():
        k = m["kind"]
        if k == "scouting" or (k == "battle" and not no_battles):
            continue
        text = turnlog.diplo_fact(m["diplo"]) if m.get("diplo") else m["title"]
        if m.get("effect"):
            text += " [" + "; ".join(x.strip() for x in m["effect"].splitlines() if x.strip()) + "]"
        if k == "diplomacy" and m["from"]:
            text = f"{m['from']['name']}: {text}"
        items.append({"kind": k, "province": m["province"], "text": " ".join(text.split()),
                      "keep": (m.get("diplo") or {}).get("kind") == "war"})
    order = {k: i for i, k in enumerate(NEWS_ORDER)}
    me = (STATIC.nation_name(gs.nation) or "").lower()
    god = next((c["name"].lower() for c in gs.commanders(own_only=True) if "pretender" in (c.get("flags") or [])), None)

    def mine(x) -> bool:
        """News about our thrones, our pretender or a war: never under "... N more" (ulm60 T56: our own throne's
        proclamation was cut)."""
        t = x["text"].lower()
        return bool(x.get("keep")) or x["kind"] != "battle" and ("throne" in t and (me in t or (x["province"] or {}).get("id") in own)
                                          or bool(god) and god in t or "war" in t.split() and me in t)

    def rank(x):
        if mine(x):
            return -1, 0
        r = order.get(x["kind"], len(order))
        if x.get("offmap"):           # the Arena, nightmares, special battles: after the news that moves the map
            r = len(order) + (0 if x["us"] else 1)
        return r, 0 if (x["province"] or {}).get("id") in own else 1

    items.sort(key=rank)
    for x in items:
        x.pop("us", None)
    return {"items": items[:limit], "more": max(0, len(items) - limit)}


def _changes(gs, prev: GameState | None, own: set[int], provs: dict) -> dict | None:
    if prev is None:
        return None
    prev_own = {p["id"] for p in prev.provinces() if p["owner"]["id"] == gs.nation}
    now_c = {c["cnr"]: c["name"] for c in gs.commanders(own_only=True)}
    old_c = {c["cnr"]: c["name"] for c in prev.commanders(own_only=True)}
    return {"since_turn": prev.turn,
            "gained": [_pname(provs, p) for p in sorted(own - prev_own)],
            "lost": [_pname(provs, p) for p in sorted(prev_own - own)],
            "new_commanders": [{"cnr": k, "name": v} for k, v in sorted(now_c.items()) if k not in old_c],
            "gone_commanders": [{"cnr": k, "name": v} for k, v in sorted(old_c.items()) if k not in now_c]}


def _fort_upgrades(ctx, provinces: list[dict]) -> list[str]:
    """Forts that can be upgraded, with what the next tier gives. Commander points only where the gain is known: the
    standard ladder (manual 3.4.3.4 table); other ladders sit on the same tiers by name order (hypothesis)."""
    groups: dict[str, list[str]] = {}
    for p in provinces:
        f = ctx.facts(p["id"])
        if not f or not f["fort_type"]:
            continue
        building = f["under_construction"] or any(
            c["unit"] and c["unit"]["location"] == p["id"] and c["order"]["code"] == BUILD_FORT
            for c in ctx.commanders.values())
        if building:                     # ai40: the upgrade was offered again while it was being built
            continue
        nxt = forts.next_fort(ctx.nation, f["fort_type"], ctx.era)
        if not nxt.value:
            continue
        cur, new = forts.tier(f["fort_type"]) or {}, forts.tier(nxt.value) or {}
        q = fort_price(ctx.nation, f["fort_type"], None, ctx.era)
        gains = []
        if new.get("admin") and new["admin"] > (cur.get("admin") or 0):
            gains.append(f"admin {cur.get('admin')}->{new['admin']} (draws more resources, more income)")
        if new.get("rec_pct") and new["rec_pct"] > (cur.get("rec_pct") or 0):
            gains.append(f"recruitment points +{new['rec_pct']}%")
        std = (forts.ladder_of(f["fort_type"]) or ("",))[0] == "standard"
        if std and (new.get("com_points") or 0) > (cur.get("com_points") or 0):
            gains.append(f"commander points {1 + (cur.get('com_points') or 0)}->{1 + new['com_points']} a month")
        wall = forts.wall_max(nxt.value)
        if wall:
            gains.append(f"wall {wall}")
        what = (f"{forts.name(f['fort_type'])} -> {forts.name(nxt.value)} "
                f"({q.amount if q.amount is not None else '?'} gold, {new.get('months', '?')} months~): " + ", ".join(gains))
        groups.setdefault(what, []).append(str(p["id"]))
    return [f"{' '.join(ids)}: {what}" for what, ids in groups.items()]


def _merc_attention(ctx) -> list[str]:
    """Own mercenary companies in their last month: the employer can renew them now for half the asking price, and
    they stay where they are (E30: the GUI writes province -2; 49 and 50 renewed a company asking 99)."""
    out = []
    try:
        mercs = ctx.gs.mercenaries()
    except Exception:  # noqa: BLE001 - news not parsed
        return out
    for m in mercs:
        if m.get("renewal"):
            out.append(f"mercenary company {m['index']} {m['name']} serves you one more month and leaves next turn "
                       f"unless renewed: renew it now for {m['ask']}~ gold (half its price; it stays where it is) with "
                       f"`order merc --company {m['index']} --gold {m['ask']}`")
    return out


MONTHLY = 60
PATROL = 3
THREAT_MIN = 15             # a rival army of this size next door is worth a line


def _siege_attention(ctx, provinces: list[dict], provs: dict) -> list[str]:
    """Own forts with a rival army in the province or one move away: how long the walls last against it with what
    stands inside now (srvtest T26: about 600 mostly mindless units went into a fort whose 300 walls fell in a month)."""
    from ..constraints.knowledge import siege as SG
    scout: dict[int, dict] = {}
    for r in ctx.gs.scouting():
        pid = r["province"]["id"]
        if pid not in scout or (r["about_units"] or 0) > (scout[pid]["about_units"] or 0):
            scout[pid] = r
    inside: dict[int, Counter] = defaultdict(Counter)
    for u in ctx.own_units.values():
        inside[u["location"]][u["type"]["id"]] += 1
    out = []
    for p in provinces:
        raw = provs.get(p["id"]) or {}
        if not p["fort"] or p["fort_held_by"] or not raw.get("wall_integrity"):
            continue
        best = None
        for n in [p["id"], *ctx.neighbours(p["id"])]:
            r = scout.get(n)
            if n not in provs or r is None or (n != p["id"] and provs[n]["owner"]["id"] in (0, ctx.nation)):
                continue
            about = r["about_units"] or 0
            main = {m["id"]: m["count"] or 0 for m in r["main_units"] if m.get("id")}
            if about < THREAT_MIN or not main:
                continue
            known = SG.total(main, SG.reduction)
            counted = sum(main.values())
            attack = known + max(0, about - counted) * (known / counted if counted else 1.0)   # the rest at the same average
            if best is None or attack > best[1]:
                best = (n, attack, about)
        if best is None:
            continue
        defence = SG.total(inside[p["id"]], SG.repair)
        walls = raw["wall_integrity"]
        months = SG.months_to_breach(walls, best[1], defence)
        if months is None or months > 6:
            continue
        troops = sum(inside[p["id"]].values())
        out.append(f"{p['id']} {p['name']} ({p['fort']}, walls {walls}): the ~{best[2]} in {best[0]} break about "
                   f"{best[1]:.0f}~ a month, the {troops} of ours inside repair about {defence:.0f}~ (mindless units count "
                   f"1/8): down in about {months} month(s)")
    if not out:
        return []
    return ["walls against the rival army next to them (an estimate from the scout report and the manual's siege "
            "formula): " + "; ".join(out) + ". Once the walls are down the fort can be stormed, and a storm that is lost "
            "kills everything inside. An army that leaves before the siege closes still exists"]


def _fort_defend_attention(ctx, provinces: list[dict], commanders: list[dict], provs: dict) -> list[str]:
    """Own fort provinces with a rival army next door and troops inside that no commander leads on patrol.
    In a province with a fort, commanders on `defend` (or busy in the lab) stay inside the walls: an invader takes
    the province against the province defence alone and the fort is besieged (manual 6.3.0.4; asph1 T27 at 41 and
    T34 at 18: "the armies inside the fort did not fight"). `patrol` fights in the field."""
    foreign: dict[int, Counter] = defaultdict(Counter)
    for u in ctx.gs.units():
        if u["nation"] not in (0, ctx.nation) and u["location"] in provs and ctx.foreign_visible(u):
            foreign[u["location"]][u["nation"]] += 1
    scout = {}
    for r in ctx.gs.scouting():
        pid = r["province"]["id"]
        if provs.get(pid) and provs[pid]["owner"]["id"] not in (0, ctx.nation):
            scout[pid] = max(scout.get(pid, 0), r["about_units"] or 0)
    out = []
    for p in provinces:
        if not p["fort"] or p["fort_held_by"]:
            continue
        threat = None
        for n in ctx.neighbours(p["id"]):
            if n not in provs or provs[n]["owner"]["id"] == ctx.nation:
                continue
            size = max(sum(foreign.get(n, {}).values()), scout.get(n, 0))
            if size >= THREAT_MIN and (threat is None or size > threat[1]):
                who = provs[n]["owner"]["id"]
                threat = (n, size, _nation_name(who) if who else "a rival")
        if threat is None:
            continue
        inside = [c for c in commanders if c["location"] == p["id"] and c.get("status") != "dead" and c["army"]]
        if not inside or any(c["order"]["code"] == PATROL for c in inside):
            continue
        troops = sum(u["count"] for c in inside for u in c["army"])
        out.append(f"{p['id']} {p['name']} (~{threat[1]} of {threat[2]} in {threat[0]}; {troops} troops under "
                   + " ".join(f"#{c['cnr']}" for c in inside[:8]) + (f" +{len(inside) - 8}" if len(inside) > 8 else "") + ")")
    if not out:
        return []
    return ["fort provinces with a rival army next door and nobody on patrol: " + "; ".join(out)
            + ". Commanders on defend (or busy in the lab) stay inside the walls: an attacker fights only the province "
              "defence, takes the province and besieges the fort. `dom order patrol <cnr> ...` makes them fight in the field"]


def monthly_shortfall(ctx) -> list[dict]:
    """Gem paths whose pool, as this turn's orders leave it, cannot renew every standing monthly ritual.

    A monthly cast is paid a month ahead: the pool at the start of a turn already lacks the gems of this month's
    casts, and when the turn is hosted each caster takes the gems of the next cast from what the orders left
    (the month's gem income comes after). A caster that finds too few goes back to defend, without a message
    (asph1 T50: 11 nature left, 9 casters at 2 each: 5 renewed, 4 dropped; also T27-T29, T42, T51)."""
    from ..constraints.knowledge.prices import ritual_gems
    need: dict[str, list[tuple[int, int, str]]] = {}
    for cnr, c in sorted(ctx.commanders.items()):
        if (c.get("order") or {}).get("code") != MONTHLY or not c.get("ritual"):
            continue
        sid = (c["ritual"].get("spell") or {}).get("id")
        if sid is None:
            continue
        q = ritual_gems(sid)
        gems = max(c["ritual"].get("gems") or 0, q.amount or 0)
        if q.currency in (None, "none", "gold") or not gems:
            continue
        need.setdefault(q.currency, []).append((cnr, gems, STATIC.spell_name(sid) or f"spell {sid}"))
    out = []
    for path, rows in need.items():
        pool = ctx.gems_pool.get(path) or 0
        total = sum(g for _, g, _ in rows)
        if pool >= total:
            continue
        left, drop = pool, []
        for cnr, g, name in rows:              # the game's order of renewal is not known: commander number is a guess
            if left >= g:
                left -= g
            else:
                drop.append(cnr)
        out.append({"path": path, "pool": pool, "needed": total, "casters": [r[0] for r in rows],
                    "spells": sorted({r[2] for r in rows}), "short_by": total - pool, "about_to_drop": len(drop)})
    return out


def _monthly_attention(ctx) -> list[str]:
    out = []
    for s in monthly_shortfall(ctx):
        out.append(f"monthly rituals will stop: the {s['path']} pool is {s['pool']} after this turn's orders and the "
                   f"{len(s['casters'])} monthly casts ({', '.join(s['spells'])}) need {s['needed']} to renew at "
                   f"hosting (before the month's gem income). About {s['about_to_drop']} caster(s) fall back to defend "
                   f"with no message. Leave {s['short_by']} more {s['path']} in the pool (spend less, `order alchemy`), "
                   f"or re-order the casts next turn. Casters: {' '.join('#' + str(c) for c in s['casters'])}")
    return out


HIRED_ENOUGH = 3            # a special mage hired this often needs no reminder
SEARCH_SHARE = 0.5          # a path with mages and fewer own provinces searched than this share gets a line (user 2026-12-02)
SEARCH_TARGET = 2           # searched means searched to min(this, the best mage's level) (user 2026-12-02)
SEARCH_MIN_PROVINCES = 5
BLOCK_TEXT = {"RECRUIT_MAGE_NEEDS_LAB": "needs a laboratory there", "RECRUIT_SACRED_NEEDS_TEMPLE": "needs a temple there",
              "RECRUIT_NEEDS_FORT": "needs a fort there"}


def _special_mage_attention(ctx, provinces: list[dict]) -> list[str]:
    """Mages from a magic site or from the population that bring magic the national mages do not: a path no
    national mage can have, or a sure level above any national mage's sure level. One line per unit type, while
    fewer than HIRED_ENOUGH are owned or queued (asph1: Crystal Mage E2G2 at The Crystal Throne was never hired in
    37 turns; a Cynocephalian Shaman with astral picks stood unhired while the seat empowered a mage in astral)."""
    from ..constraints.affordances import national_fixed_levels, national_paths, special_recruits
    national = national_paths(ctx.nation)
    sure = national_fixed_levels(ctx.nation)
    have = Counter(c["unit"]["type"]["id"] for c in ctx.commanders.values() if c.get("unit") and c["unit"].get("type"))
    for p in provinces:
        for g in p["queue"]:
            if g.get("commander"):
                have[g["unit"]["id"]] += g["count"]
    found: dict[int, dict] = {}
    for p in provinces:
        for r in special_recruits(ctx, p["id"]):
            if not (r["commander"] and r["mage"]):
                continue
            new = [x for x in r["paths"] if x not in national]
            higher = [x for x, lv in r["magic"].items() if x != "holy" and x in national and lv > sure.get(x, 0)]
            if not new and not higher:
                continue
            e = found.setdefault(r["unit"]["id"], {"row": r, "new": new, "higher": higher, "at": []})
            need = ", ".join(BLOCK_TEXT.get(c, c) for c in r["blocked_by"])
            e["at"].append(f"{p['id']} {p['name']}" + (f" from {r['site']['name']}" if r["site"] else "")
                           + (f" ({need})" if need else ""))
    parts = []
    for uid, e in sorted(found.items()):
        if have[uid] >= HIRED_ENOUGH:
            continue
        r = e["row"]
        rnd = "+".join(f"{x['picks']}x{''.join(LETTER[p] for p in x['paths'])}"
                       + (f"@{x['chance_percent']}%" if x["chance_percent"] < 100 else "") for x in r["random"])
        magic = " ".join(x for x in (_paths(r["magic"]), f"random {rnd}" if rnd else "") if x) or "?"
        why = ", ".join(x for x in (
            f"new path {'/'.join(e['new'])}" if e["new"] else "",
            "above national " + "/".join(f"{LETTER[x]}{sure.get(x, 0)}" for x in e["higher"]) if e["higher"] else "") if x)
        parts.append(f"{uid} {r['unit']['name']} ({magic}; {r['gold']}g; {why}; have {have[uid]}) at {'; '.join(e['at'])}")
    if not parts:
        return []
    return [f"mages to recruit that bring magic your national mages lack (listed while you have fewer than {HIRED_ENOUGH}; "
            "`dom static unit <id>`): " + " | ".join(parts)]


def _search_attention(ctx, provinces: list[dict], commanders: list[dict], research: dict | None) -> list[str]:
    """Paths the nation has mages for and has hardly searched its own provinces with (asph1: two astral mages from
    T35 and T50, 84 pearls, not one of 26 provinces searched for astral sites)."""
    from ..constraints.knowledge.spells import site_search_rituals
    from ..fileformat.kingdom import GEM_PATHS
    from ..fileformat.nation import SCHOOLS
    n = len(provinces)
    if n < SEARCH_MIN_PROVINCES:
        return []
    remote = site_search_rituals()
    levels = (research or {}).get("levels") or {}
    thrones = {p["id"] for p in provinces if (ctx.province(p["id"]) or {}).get("throne_level")}
    out = []
    for path in GEM_PATHS:
        who = [(c["magic"][path] + (c.get("item_paths") or {}).get(path, 0) + (c.get("unit_boost") or {}).get(path, 0), c) for c in commanders
               if c.get("status") != "dead" and (c["magic"].get(path) or 0) >= 1]
        if not who:
            continue
        who.sort(key=lambda x: -x[0])
        # searched means searched to the level our best mage reaches, capped at SEARCH_TARGET: a province searched at
        # level 1 while a level-2 mage exists still holds level-2 sites (user 2026-12-02; higher levels add little)
        target = min(SEARCH_TARGET, who[0][0])
        short = [p for p in provinces if ((p["searched"] or {}).get(path) or 0) < target]
        done = n - len(short)
        if done >= SEARCH_SHARE * n:
            continue
        where = {c["location"] for lv, c in who if lv >= target}
        short.sort(key=lambda p: (p["id"] not in thrones, p["id"] not in where, p["id"]))
        names = " ".join(f"#{c['cnr']} {LETTER[path]}{lv}" for lv, c in who[:3]) + (f" +{len(who) - 3}" if len(who) > 3 else "")
        todo = " ".join(str(p["id"]) + ("(throne)" if p["id"] in thrones else "") for p in short[:5]) + \
            (f" +{len(short) - 5}" if len(short) > 5 else "")
        t = f"{path} {done}/{n} to {LETTER[path]}{target} ({names}; not yet: {todo}"
        r = remote.get(path)
        if r and 0 <= r["school"] < len(SCHOOLS):
            school = SCHOOLS[r["school"]]
            have = levels.get(school)
            if have is not None and have >= r["level"]:
                t += f"; ritual {r['id']} {r['name']} {LETTER.get(r['path'], '?')}{r['path_level']} searches from afar"
            else:
                t += f"; {r['name']} needs {SCHOOL_ABBR.get(school, school)} {r['level']}"
        out.append(t + ")")
    if not out:
        return []
    return [f"site search lags behind your mages (own provinces searched to the level your best mage reaches, at most "
            f"{SEARCH_TARGET}, / all; under {SEARCH_SHARE:.0%}): " + ", ".join(out)
            + ". `order search_sites <cnr>` or `auto_search <cnr>`"]


def _attention(ctx, eco: dict, provinces: list[dict], commanders: list[dict], unled: dict, research: dict,
               provs: dict, prev_walls: dict[int, int] | None = None) -> list[str]:
    out = []
    for c in commanders:
        if c.get("status") == "dead" and "pretender" in c["flags"]:
            out.append(f"#{c['cnr']} {c['name']}, your pretender, is dead: priests on `call_god` bring it back "
                       "(each priest level adds a point a turn, about 50 in all; manual 4.1.7.2)")
    try:
        from . import bless as BL
        b = BL.bless(ctx.gs)
        off = [e["name"] for e in b.get("effects") or [] if e.get("incarnate") and not e.get("works_now")]
        if off:
            out.append(f"incarnate bless effects are off while your god is {b['god_state']}: " + ", ".join(off)
                       + " (`show bless`)")
    except Exception:  # noqa: BLE001 - a brief without the bless line is still a brief
        pass
    dead = [c for c in commanders if c.get("status") == "dead" and "pretender" not in c["flags"]]
    if dead:
        out.append("dead (not listed above; the host drops their orders): " + ", ".join(f"#{c['cnr']} {c['name']}" for c in dead))
    afflicted: dict[str, list[str]] = {}       # one line per affliction, not one per commander (ai40 T40: 28 lines)
    for c in commanders:
        if c.get("status") == "dead":
            continue
        if c["location"] is None or c["location"] < 0:
            out.append(f"#{c['cnr']} {c['name']} is not on the map yet (location {c['location']}): the host drops its orders")
        for n in c["afflictions"]:
            e = AFF.EFFECTS.get(n)
            if e and n in ("feeble minded", "mute", "dementia", "disease", "crippled", "limp"):
                busy = ""
                if n == "feeble minded" and c["order"]["code"] in (RESEARCH, FORGE, SEARCH) + RITUALS:
                    busy = f" (its {c['order']['name']} order fails)"
                elif n == "mute" and c["order"]["code"] in (FORGE,) + RITUALS:
                    busy = f" (its {c['order']['name']} order may fail: paths count as lower~)"
                afflicted.setdefault(n, []).append(f"#{c['cnr']} {c['name']}{busy}")
        for key, n in (("army_diseased", c["army_diseased"]), ("army_starving", c["army_starving"])):
            if n:
                afflicted.setdefault(key, []).append(f"#{c['cnr']} {n}")
        for k, n in c["leadership_gaps"].items():
            out.append(f"#{c['cnr']} {c['name']} has no {k} leadership: its {n} {'magic being' if k == 'magic' else 'undead'}"
                       f" unit(s) are not led")
    for n, who in afflicted.items():
        if n == "army_diseased":
            out.append("diseased units in armies (they lose hit points every month), commander and count: " + ", ".join(who))
        elif n == "army_starving":
            out.append("starving units in armies (-4 morale, may become diseased), commander and count: " + ", ".join(who))
        else:
            out.append(f"{n}: {', '.join(who)}: {AFF.EFFECTS[n][0]}")
    for p in provinces:
        for w in p["waiting_commanders"]:
            if w["drop_risk"]:
                out.append(f"{p['name']} ({p['id']}): {w['unit']['name']} is a mage queued without a laboratory and the "
                           f"province cannot pay its {w['rec']} commander points this month: the host drops it (E27)")
    ups = _fort_upgrades(ctx, provinces)
    if ups:
        out.append("forts that can be upgraded: " + "; ".join(ups))
    unsearched = [p for p in provinces if not any((p["searched"] or {}).values())]
    unsearched.sort(key=lambda p: not (ctx.province(p["id"]) or {}).get("throne_level"))     # thrones first (foxgame: Shem never)
    never = [str(p["id"]) + ("(throne)" if (ctx.province(p["id"]) or {}).get("throne_level") else "") for p in unsearched]
    if never:
        out.append(f"own provinces never searched for sites: {' '.join(never)}")
    idle: dict[int, list[str]] = {}
    for c in commanders:
        if c["mage"] and c["order"]["code"] == DEFEND and c["location"] is not None and c["location"] >= 0:
            idle.setdefault(c["location"], []).append(f"#{c['cnr']}")
    if idle:
        out.append("mages on defend, by province: " + "; ".join(f"{loc}: {' '.join(v)}" for loc, v in sorted(idle.items())))
    if research is not None and not research["queue"]:
        out.append("research queue is empty")
    elif research is not None:
        from .research import queue_leavers, queue_runs_out
        rv = research if research.get("plan") else {**research, "plan": research.get("next_levels") or []}
        line = queue_runs_out(rv) or queue_leavers(rv)
        if line:
            out.append(line)
    offmap, loose = 0, []
    for loc, units in sorted(unled.items(), key=lambda x: x[0] if x[0] is not None else -1):
        n = sum(u["count"] for u in units)
        if loc is None or loc < 0:
            offmap += n                 # e.g. a knight that lost his mount (ai40: location -20 for 25 turns)
            continue
        loose.append(f"{n} in {loc}")
    if loose:
        out.append("units in no commander's squad (count in province): " + ", ".join(loose))
    if offmap:
        out.append(f"{offmap} unit(s) are not on the map (riders that lost their mount and the like): nothing to order")
    if eco and eco["net"] and eco["net"] > 0 and eco["gold"] > eco["net"]:
        out.append(f"gold {eco['gold']} unspent: more than a turn of net income~ (+{eco['net']})")
    spent = set()                       # gem paths a ritual or a forge order of this turn draws on
    for c in ctx.commanders.values():
        if c.get("ritual") and (c["ritual"].get("spell") or {}).get("id"):
            from ..constraints.knowledge.spells import primary_gem_path
            spent.add(primary_gem_path(c["ritual"]["spell"]["id"]))
        if c.get("forge") and c["forge"].get("id") in STATIC.items:
            from ..staticdata.decode import decode_item
            spent.update(p["path"] for p in decode_item(STATIC.items[c["forge"]["id"]])["paths"])
    hoard = [f"{k} {v}" for k, v in ctx.gems_pool.items() if v > 40 and k not in spent]
    if hoard:
        out.append("gems lying idle (over 40, no ritual or forge order draws on them): " + ", ".join(hoard)
                   + ": `dom show castable <cnr>`, `dom show summons`, `dom static items --path`")
    for c in commanders:
        for x in c["order"].get("crossings", []):
            if x["verdict"] == "blocked":
                out.append(f"#{c['cnr']} {c['name']}: move {x['from']} -> {x['to']} is blocked ({x['reason']})")
        if c["order"]["code"] == SEARCH:
            f = search_nothing_new({"kind": "search_sites", "cnr": c["cnr"]}, ctx)
            if f:
                out.append(f"#{c['cnr']} {c['name']}: {f.message}")
    out += _merc_attention(ctx)
    out += _fort_defend_attention(ctx, provinces, commanders, provs)
    try:
        out += _siege_attention(ctx, provinces, provs)
    except Exception:  # noqa: BLE001 - an estimate: the brief stands without it
        pass
    out += _monthly_attention(ctx)
    out += _special_mage_attention(ctx, provinces)
    out += _search_attention(ctx, provinces, commanders, research)
    for p in provinces:
        if (p["unrest"] or 0) >= 100:
            out.append(f"{p['name']} ({p['id']}) has unrest {p['unrest']}: it cannot recruit")
    for pid, p in sorted(provs.items()):
        w = forts.walls(p) or {}
        wtxt = f" (walls {w['now']}/{w['max']}{_wall_trend(w.get('now'), (prev_walls or {}).get(pid))})" if w.get("max") else ""
        if p["fort_type"] and p["fort_owner"] == ctx.nation and p["owner"]["id"] != ctx.nation:
            out.append(f"our {forts.name(p['fort_type'])} in {pid} {p['name']} stands in a province owned by "
                       f"{_nation_name(p['owner']['id'])}: it is under siege{wtxt}. Mages inside research, cast "
                       "rituals and forge as usual and get gems from the pool; nothing can be recruited; "
                       "`dom order break_siege <cnrs>` sorties with the commanders inside")
        elif p["fort_type"] and p["owner"]["id"] == ctx.nation and p["fort_owner"] not in (None, ctx.nation):
            out.append(f"we besiege the {forts.name(p['fort_type'])} of {_nation_name(p['fort_owner'])} in {pid} {p['name']}{wtxt}: "
                       "its lab and recruits are not ours until it falls (no research, rituals or forging there), and "
                       "the garrison inside is not visible"
                       + (". Its walls are down, so it can be stormed: `dom order storm_castle <cnrs>` (every commander "
                          "that should join)" if w.get("down") else ""))
    return out


def _prev_walls(prev: GameState | None) -> dict[int, int]:
    """Last turn's wall points per fort province, from the previous turn file (`--prev`)."""
    if prev is None:
        return {}
    return {p["id"]: p["wall_integrity"] for p in prev.provinces()
            if p.get("fort_type") and p.get("wall_integrity") is not None}


def _wall_trend(now: int | None, before: int | None) -> str:
    """", was 200 last turn: down 136 a month, about 1 month to breach" for a siege the brief can compare."""
    if now is None or before is None or now == before:
        return ""
    if now > before:
        return f", was {before} last turn: repaired {now - before}"
    drop = before - now
    if now == 0:
        return f", was {before} last turn: breached"
    months = -(-now // drop)
    return (f", was {before} last turn: down {drop} a month, about {months} more month{'s' if months > 1 else ''} "
            "to breach at this rate")


# ---- entry points ---------------------------------------------------------
def _remember_owners(provs: dict, prev: GameState) -> None:
    """A province out of sight now but seen last turn: its owner then is the last known owner. Since game 6.38 the
    turn file has no event log for a province out of sight (E69), so the previous file is the only source left."""
    old = {p["id"]: p for p in prev.provinces()}
    for pid, p in provs.items():
        if p.get("visible", True) or p.get("last_known_owner") or not p.get("seen", True):
            continue
        o = old.get(pid)
        if o is None:
            continue
        if o.get("visible", True) and o["owner"]["id"] is not None:
            oid = o["owner"]["id"]
            p["last_known_owner"] = {"name": "Independents" if oid == 0 else o["owner"]["name"],
                                     "when": f"turn {prev.turn}", "source": "previous turn file"}
        elif o.get("last_known_owner"):
            p["last_known_owner"] = o["last_known_owner"]


def build_brief(gs: GameState, od: GameState | None = None, prev: GameState | None = None,
                max_frontier: int = 20, max_news: int = 10) -> dict:
    """Each section is built on its own: one that fails is listed under `unavailable` (and in `warnings`) and the
    others are kept, so a single odd record cannot cost the whole brief (ai40 lost it for 14 turns)."""
    ctx = Context(gs, od)
    provs = ctx.provinces
    own_ids = ctx.own_provinces
    own = [provs[p] for p in sorted(own_ids)]
    unavailable: dict[str, str] = {}

    def safe(name, fn, default=None):
        try:
            return fn()
        except Exception as e:                     # noqa: BLE001 - reported, never raised
            unavailable[name] = f"{type(e).__name__}: {e}"
            return default

    if prev is not None:
        safe("frontier", lambda: _remember_owners(provs, prev))
    st_provs = safe("provinces", lambda: {p["id"]: p for p in ctx.st.provinces()} if od is not None else {}, {})
    queues = safe("provinces", lambda: {p["id"]: economy.queue_of(st_provs.get(p["id"]) or p) for p in own}, {})
    eco = safe("economy", lambda: _economy(ctx, gs, own, queues))
    provinces = safe("provinces", lambda: _provinces(ctx, own, queues), [])
    commanders, unled = safe("commanders", lambda: _commanders(ctx, provs), ([], {}))
    research = safe("research", lambda: _research(ctx, commanders))
    info = gs.game_info()
    d = {"game": info["name"], "turn": gs.turn, "date": info.get("date"), "nation": info["nation"], "era": info["era"],
         "diplomacy": info.get("diplomacy"),
         "legend": LEGEND,
         "economy": eco,
         "nations": safe("nations", lambda: _nations(ctx, gs), []),
         "provinces": provinces,
         "recruitable": safe("provinces", lambda: _recruitable(ctx, provinces), []),
         "commanders": commanders,
         "unled": safe("commanders", lambda: [
             {"province": _pname(provs, loc) if loc is not None and loc >= 0 else {"id": loc, "name": None}, "units": u}
             for loc, u in sorted(unled.items(), key=lambda x: x[0] if x[0] is not None else -1)], []),
         "research": research,
         "frontier": safe("frontier", lambda: _frontier(ctx, gs, own_ids, provs, prev, max_frontier)),
         "cave_entrances": safe("cave_entrances", lambda: [
             {"from": {k: c["from"][k] for k in ("id", "name", "plane")} | {"owner": c["from"]["owner"]["name"]},
              "to": {k: c["to"][k] for k in ("id", "name", "plane")} | {"owner": c["to"]["owner"]["name"]}}
             for c in gs.connections()], []),
         "news": safe("news", lambda: _news(gs, own_ids, max_news)),
         "changes": safe("changes", lambda: _changes(gs, prev, own_ids, provs)),
         "attention": safe("attention", lambda: _attention(ctx, eco, provinces, commanders, unled, research, provs,
                                                           _prev_walls(prev)), [])}
    def _mage_summons() -> dict:
        from . import summons as SM
        rows = SM.summons(ctx, mages=True)
        return {"ready": sum(1 for r in rows if str(r[-1]).startswith("ok")), "research": sum(1 for r in rows if str(r[-1]).startswith("research"))}
    d["mage_summons"] = safe("research", _mage_summons)
    from . import thrones as TH
    d["thrones"] = th = safe("thrones", lambda: TH.thrones(ctx))
    if th and isinstance(d["attention"], list):
        first = []
        for r in th["thrones"]:
            if r.get("fort_enemy") and not r["ours"]:
                first.append(f"throne at {r['province']}: the field is ours, the fort {r['fort']}'s. A throne is claimed "
                             "only by its fort's holder" + (f"; {r['claimed_by']}'s claim stands until the fort falls"
                                                           if r["claimed_by"] else "")
                             + ": take the fort, then claim (no claim_throne before that)")
            elif r["own"] and not r["ours"]:
                c = r.get("claimer")
                first.append(f"throne at {r['province']} is ours and " + (f"claimed by {r['claimed_by']}" if r["claimed_by"] else "unclaimed")
                             + ": " + (f"`dom order claim_throne {c['cnr']}`" if c and not c["provinces_away"] else
                                       f"send #{c['cnr']} ({c['what']}, {c['provinces_away']} province(s) away), then claim_throne" if c
                                       else "no pretender, prophet or H3 priest of ours can reach it"))
            elif r["ours"] and not r["own"]:
                first.append(f"our claimed throne at {r['province']} is held by {r['owner']}")
        bare = [str(r["province"]) for r in th["thrones"] if r["own"] and not r["fort"]]
        if bare:
            first.append(f"own throne provinces without a fort (nothing holds them against a raid): {' '.join(bare)}")
        d["attention"][:0] = first
    def _globals() -> list[dict]:
        out = []
        for e in gs.enchantments():
            if e.get("global"):
                descr = STATIC.spell_descr.get(e["spell"]["id"]) or {}
                what = " ".join((descr.get("details") or descr.get("text") or "").split())
                nat = e.get("nation") or {}
                out.append({"spell": e["spell"], "nation": nat, "ours": nat.get("id") == gs.nation,
                            "effect": what[:117] + "..." if len(what) > 120 else what})
        return out
    d["globals"] = safe("globals", _globals, [])
    d["unavailable"] = unavailable
    d["file_warnings"] = [w["message"] for w in gs.warnings if w.get("code") == "TURN_FILE_PARTLY_READ"]
    d["game_over"] = safe("game_over", lambda: _game_over(gs))
    return d


def _game_over(gs: GameState) -> dict | None:
    """The end of the game for the reader: a winner (settings `winnerid`), or the own nation defeated."""
    w = gs.winner()
    if w:
        return {"winner": w, "text": f"GAME OVER: {w['name']} ({w['id']}) has won the game"
                + (". That is us: nothing is left to do, orders are refused." if w["ours"]
                   else ". Orders are refused; there is no next turn.")}
    me = next((n for n in gs.nations() if n["id"] == gs.nation), None)
    if me and isinstance(me.get("controller"), int) and me["controller"] < 0:
        return {"winner": None, "text": "GAME OVER for us: our nation is defeated. Nothing is left to order."}
    return None


def brief_warnings(d: dict) -> list[dict]:
    """One warning per section that could not be built or rendered (call after `render_brief`)."""
    return [{"code": "BRIEF_SECTION_FAILED", "section": k, "message": f"brief section {k} unavailable: {v}"}
            for k, v in (d.get("unavailable") or {}).items()]


# ---- text -----------------------------------------------------------------
def _units_text(units: list[dict]) -> str:
    return ", ".join(f"{u['count']} x {u['name']}" for u in units)


def _gold_list(units: list[dict]) -> str:
    return ", ".join(f"{u['id']} {u['name']}{'*' if u['commander'] else ''} {u['gold'] if u['gold'] is not None else '?'}"
                     for u in units)


def _order_text(o: dict) -> str:
    t = o["name"]
    if o.get("route"):
        t += " -> " + " -> ".join(f"{r['id']} {r['name']}" for r in o["route"])
        for x in o.get("crossings", []):
            t += f" ({x['border']} {x['from']}-{x['to']}: {x['verdict']})"
    if o.get("destination"):
        t += (" -> " if not o.get("route") else ", on to ") + f"{o['destination']['id']} {o['destination']['name']}" + (
            "" if o.get("route") else " (no way this month: waits)")
    elif o.get("spell"):
        t += f" {o['spell']['name']}" + (f" at {o['target']['id']} {o['target']['name']}" if o.get("target") else "")
    elif o.get("item"):
        t += f" {o['item']['name']}"
    elif o.get("fort"):
        t += f" {o['fort']}"
    return t


def _r_thrones(d: dict, L: list[str]) -> None:
    from . import thrones as TH
    if not d.get("thrones") or not d["thrones"]["points_on_map"]:
        return
    L.append("\n## Thrones (`dom show thrones`)")
    L.extend(TH.text(d["thrones"]))


def _r_economy(d: dict, L: list[str]) -> None:
    e = d["economy"]
    L.append("\n## Economy")
    inc = (f" | income last turn~ {e['income_last_turn']} | upkeep~ {e['upkeep']} | net~ {e['net']:+d}"
           if e["income_last_turn"] is not None else f" | upkeep~ {e['upkeep']}")
    q = e["queued"]
    L.append(f"gold {e['gold']}{inc}" + (f" | queued recruits: {q['units']} ({q['gold']} gold, already paid)" if q["units"] else ""))
    gems = " ".join(f"{LETTER[p]}{k}" for p, k in e["gems"].items()) or "none"
    sites = _paths(e["site_gems"])
    gi = e["gem_income_last_turn"]
    line = f"gems {gems}"
    if gi is not None:
        line += f" | gem income last turn {gi}"
    line += f" | from sites {sites or 'none'} = {sum(e['site_gems'].values())}/turn"
    if gi is not None and gi != sum(e["site_gems"].values()):
        line += f", other {gi - sum(e['site_gems'].values()):+d}"
    L.append(line)
    hist = " ".join(f"{h['provinces']}" for h in e["history"])
    L.append(f"provinces {e['provinces']}" + (f" (last turns: {hist})" if hist else "") + f" | forts {e['forts']}"
             + (f" | lab items: {', '.join(e['lab_items'])}" if e["lab_items"] else ""))


def _r_nations(d: dict, L: list[str]) -> None:
    if d["nations"]:
        L.append("\n## Nations")
        for x in d["nations"]:
            alive = "defeated" if x["controller"] == "defeated" or x["in_game"] is False else "in the game"
            ctl = "" if x["controller"] == "defeated" else f"{x['controller']}~, "
            t = f"{x['name']} ({x['id']}): {ctl}{alive} | {x['relation']}"
            if x.get("capital"):
                t += f" | capital {x['capital']}"
            if x.get("fought"):
                t += f" | at blows with you (fighting count {x['fought']}/100)"
            if x.get("war_countdown"):
                w = x["war_countdown"]
                t += f" | war declared by {w['declared_by']}, countdown {w['months']} months~"
            if x.get("bless_known"):
                t += f" | bless known: `show bless --nation {x['id']}`"
            if x["received"]:
                t += " | received: " + "; ".join(r[:90] for r in x["received"])
            if x["queued"]:
                t += " | queued by you: " + ", ".join(x["queued"])
            L.append(t)


def _r_globals(d: dict, L: list[str]) -> None:
    if d.get("globals"):
        L.append(f"\n## Global enchantments in effect ({len(d['globals'])})")
        for g in d["globals"]:
            who = "ours" if g["ours"] else (g["nation"].get("name") or "?")
            L.append(f"{g['spell']['name']} ({who})" + (f": {g['effect']}" if g["effect"] else ""))


def _r_provinces(d: dict, L: list[str]) -> None:
    L.append("\n## Own provinces")
    for p in d["provinces"]:
        w = p.get("walls") or {}
        hurt = f" walls {w['now']}/{w['max']}" if w and w.get("max") and w["now"] != w["max"] else ""
        fort = p["fort"] + hurt + (f" (held by {p['fort_held_by']['name']}~; its garrison and fort defence are not visible)" if p["fort_held_by"] else "") if p["fort"] else None
        b = ", ".join(x for x in (fort, "temple" if p["temple"] else None, "lab" if p["lab"] else None) if x) or "-"
        t = (f"{p['id']} {p['name']}{' [capital]' if p['capital'] else ''} | {b} | pop {p['population']} unrest {p['unrest']} "
             f"PD {p['defence']}{' (ours, outside the walls)' if p['fort'] and p['fort_held_by'] else ''} dom {p['dominion']} | searched {_paths(p['searched']) or 'never'}")
        cp = p["commander_points"]
        if p["fort"] or p["waiting_commanders"]:
            # stored points carry over only after a month in which no commander arrived: the land's waiting flag
            # (E73; hellenika2 T2: the brief said "1 stored", a recruit warning "0 stored")
            kept = "" if not cp["stored"] or cp["waiting"] else " (not carried: they carry only after a month with no arrival)"
            t += f" | cmd pts {cp['per_month']}/mo, {cp['stored']} stored{kept}"
        if p["queue"]:
            t += (" | queue: " + ", ".join(f"{g['count']} x {g['unit']['name']}{'*' if g['commander'] else ''}" for g in p["queue"])
                  + f" ({sum(g['gold'] for g in p['queue'])}g)")
        if p["waiting_commanders"]:
            t += " | commanders arrive: " + ", ".join(f"{w['unit']['name']} ({w['rec']}pt) in {w['months']}" for w in p["waiting_commanders"])
        L.append(t)
    def name(u):
        return f"{u['id']} {u['name']}" + (f" [{u['variant']}]" if u.get("variant") else "")

    def cmdr(u):
        return (f"{name(u)} {u['rec'] or '?'}pt {u['gold'] if u['gold'] is not None else '?'}g"
                + (" (capital only)" if u["capital_only"] else ""))

    def diff(adds, lacks, show):
        parts = ([f"+{', '.join(show(u) for u in adds)}"] if adds else []) + (
            [f"-{', '.join(f'{u['id']} {u['name']}' for u in lacks)}"] if lacks else [])
        return "as the capital" + (" " + "; ".join(parts) if parts else "")

    for r in d["recruitable"]:
        pr = r["province"]
        if "troops" in r:
            t = (f"recruitable at {pr['id']} {pr['name']}: commanders (id name Rec gold): "
                 + (", ".join(cmdr(u) for u in r["commanders"]) or "none")
                 + " | troops (id name gold): " + ", ".join(
                     f"{name(u)} {u['gold'] if u['gold'] is not None else '?'}" + (" (capital only)" if u["capital_only"] else "")
                     for u in r["troops"]))
        else:
            t = (f"recruitable at {pr['id']} {pr['name']}: commanders: " + diff(r["commanders_adds"], r["commanders_lacks"], cmdr)
                 + " | troops: " + diff(r["troops_adds"], r["troops_lacks"], name))
        L.append(t)


def _r_commanders(d: dict, L: list[str]) -> None:
    L.append("\n## Commanders")
    by_loc: dict = defaultdict(list)
    for c in d["commanders"]:
        if c.get("status") == "dead":
            continue
        by_loc[c["location"]].append(c)
    unled = {(u["province"] or {}).get("id"): u["units"] for u in d["unled"]}
    for loc in sorted(set(by_loc) | set(unled), key=lambda x: (x is None or x < 0, x if x is not None else 0)):
        cs = by_loc.get(loc, [])
        where = (cs[0]["province"] if cs and cs[0]["province"] else
                 {"id": loc, "name": next((u["province"]["name"] for u in d["unled"] if u["province"]["id"] == loc), None)})
        L.append((f"{where['id']} {where['name']}" if loc is not None and loc >= 0 else f"off the map (location {loc})") + ":")
        for c in cs:
            parts = [f"#{c['cnr']} {c['name']} ({c['type']})" + "".join(f" [{f}]" for f in c["flags"]), _order_text(c["order"])]
            if c["magic"]:
                parts.append(_paths(c["magic"]) + (f" (+{_paths(c['item_paths'])} items)" if c.get("item_paths") else "")
                             + (" (own boost " + " ".join(f"{_paths({p: 1})[:1]}{v:+d}" for p, v in c["unit_boost"].items()) + ")"
                                if c.get("unit_boost") else ""))
            if c["items"]:
                parts.append("items: " + ", ".join(c["items"]))
            if c["gems"]:
                parts.append("gems " + _paths(c["gems"]))
            if c["army"]:
                hurt = ", ".join(x for x in (f"{c['army_afflicted']} afflicted" if c["army_afflicted"] else "",
                                             f"{c['army_diseased']} diseased" if c["army_diseased"] else "") if x)
                parts.append("army: " + _units_text(c["army"]) + (f" ({hurt})" if hurt else ""))
            L.append("  " + " | ".join(parts))
        if loc in unled:
            L.append("  unled: " + _units_text(unled[loc]))


def _other_mages(d: dict, r: dict) -> str:
    """How many mages do something else than research (srvtest T32: 4 of 30 mages researched, about 48 points a turn)."""
    busy = set(r.get("researchers") or [])
    n = sum(1 for c in d.get("commanders") or [] if c.get("mage") and c["cnr"] not in busy and c.get("status") != "dead")
    return f" ({n} more mages on other orders)" if n >= 3 else ""


def _r_research(d: dict, L: list[str]) -> None:
    r = d["research"]
    L.append("\n## Research")
    L.append(" ".join(f"{SCHOOL_ABBR.get(k, k)} {v}" + (f" ({r['progress'].get(k) or 0}/{r['cost_next'][k]})"
                                                          if r.get("cost_next", {}).get(k) else "")
                      for k, v in r["levels"].items())
             + f" | researching: {', '.join(map(str, r['queue'])) or 'nothing queued'}"
             + f" | ~{r.get('per_turn', 0)} points/turn from "
             + (" ".join("#" + str(x) for x in r["researchers"]) if len(r["researchers"]) <= 8 else
                f"{len(r['researchers'])} researchers (`dom show research` lists them)" if r["researchers"] else "nobody")
             + _other_mages(d, r)
             + ("" if not r.get("next_levels") else " | next: " + ", ".join(
                 (f"{x.get('name') or x['spell']} in {x['turns']}" if x.get("spell") else
                  f"{SCHOOL_ABBR.get(x['school'], x['school'])} WASTED in {x['turns']}" if x.get("wasted") else
                  f"{SCHOOL_ABBR.get(x['school'], x['school'])} {x['to_level']} in {x['turns']}") for x in r["next_levels"])))
    if r.get("level9"):
        L.append("Level 9 goes one legendary spell at a time (queue the spell id, 8100 points each; a school name at 8 "
                 "learns nothing): " + ", ".join(f"{SCHOOL_ABBR.get(x['school'], x['school'])} {x['known']} known, "
                                                 f"{x['left']} left" for x in r["level9"])
                 + " - ids in `dom show research`")
    if r.get("warning"):
        L.append("RESEARCH WARNING: " + r["warning"])
    ms = d.get("mage_summons")
    if ms and (ms["ready"] or ms["research"]):
        L.append(f"mage summons: {ms['ready']} castable now, {ms['research']} one research step away (`dom show summons --mages`)")


def _scout_size(s: dict) -> str:
    """`about 50 (50% uncertain), at least 21`; the exact count of the main types wins when it is the larger."""
    about, least = s.get("about") or 0, s.get("at_least") or 0
    if not about and not least:
        return "no army seen"
    if least >= about:
        return f"at least {least}"
    unc = f" ({s['uncertainty_pct']}% uncertain)" if s.get("uncertainty_pct") else ""
    return f"about {about}{unc}" + (f", at least {least}" if least else "")


def _r_frontier(d: dict, L: list[str]) -> None:
    f = d["frontier"]
    L.append("\n## Frontier (threats first; border verdicts assume an army that cannot fly, float or swim)")
    L.append("(scout reports show the start of this turn: `about` is within half to twice the truth at 50% uncertainty, "
             "`at least` counts the main types exactly, and mages, commanders and single monsters there can be missing "
             "from it; a rival army next door can move in before a battle there, also from a province listed as `unseen next door`)")
    for p in f["provinces"]:
        if p.get("visible", True):
            who = p["owner"]["name"]
        else:
            was = (p.get("last_known_owner") or {}).get("name")
            who = "not visible now" + (f" (was {was})" if was else "")
        parts = [f"{p['id']}{' ' + p['name'] if p['name'] else ''}{' [own]' if p['own'] else ''}", who,
                 ", ".join(p["terrain"]) or "-"]
        if p["population"]:
            parts.append(f"pop {p['population']}")
        lu = p.get("defence_lineup")
        if p["defence"]:
            from ..constraints.knowledge import pd as PD
            short = PD.short(lu, storm=False) if lu and lu["defenders"] >= 10 else ""
            parts.append(f"PD {p['defence']}" + (f" ({short})" if short else ""))
        if p["fort"]:
            fo = p["fort_owner"] or {}
            ours = fo.get("id") == d["nation"]["id"]
            w = p.get("walls") or {}
            parts.append(f"{p['fort']}" + (" held by us~ (besieged)" if ours and not p["own"] else
                                           f" held by {fo.get('name')}~" if fo and fo.get("id") != p["owner"]["id"] else "")
                         + (f", walls {w['now']}/{w['max']}" if w and w.get("max") and w["now"] != w["max"] else "")
                         + (" (down: it can be stormed)" if w.get("down") else ""))
            if lu and lu.get("storm"):
                from ..constraints.knowledge import pd as PD
                parts.append(PD.short(lu, field=False))
        s = p["scout"] or p["scout_last_turn"]
        if s:
            when = "" if p["scout"] else " (last turn)"
            who = "besiegers outside, scout" if p["fort"] and (p["fort_owner"] or {}).get("id") == d["nation"]["id"] and not p["own"] else "scout"
            parts.append(f"{who}{when} " + _scout_size(s) + (f": {', '.join(s['main'])}" if s["main"] else "")
                         + (f"; {turnlog.scout_seen_text(s['seen'])}" if s.get("seen") else ""))
        nd = p.get("next_door")
        if nd:
            parts.append(f"next door: ~{nd['about']} in {nd['province']}" + (f" ({nd['owner']})" if nd["owner"] else ""))
        if p.get("next_door_unseen"):
            parts.append("unseen next door: " + ", ".join(p["next_door_unseen"]))
        if p["seen"]:
            parts.append("seen: " + "; ".join(f"{n} {_units_text(u)}" for n, u in p["seen"].items()))
        if p["battle"]:
            parts.append(f"battle this turn: {p['battle']}")
        plain = [str(a["id"]) + (" (cave entrance)" if a.get("cave_entrance") else "") for a in p["from"] if not a["border"]]
        if plain:
            parts.append("from " + ", ".join(plain))
        parts += [f"{a['border']} from {a['id']}: {a['verdict']}" for a in p["from"] if a["border"]]
        if p.get("sea"):
            sn = p["sea"]
            first = not any(q.get("sea") for q in f["provinces"][:f["provinces"].index(p)])   # the ids once
            who = (" (" + " ".join(f"#{c}" for c in sn["commanders"]) + (" ..." if sn["can_enter"] > len(sn["commanders"]) else "")
                   + "; troops need a Gift of Water Breathing)") if first else ""
            parts.append(f"sea: {sn['can_enter']} of our commanders can enter{who}" if sn["can_enter"]
                         else "sea: no commander of ours can enter" + (" (needs water breathing)" if first else ""))
        L.append(" | ".join(parts))
    if f["more"]:
        L.append(f"... {f['more']} more frontier provinces: {' '.join(map(str, f.get('more_ids', [])))} "
                 "(dom show province <id>, or --max-frontier)")
    if f["seen_elsewhere"]:
        L.append("seen elsewhere: " + "; ".join(f"{x['nation']} {x['units']} in {x['province']['id']} {x['province']['name']}"
                                                for x in f["seen_elsewhere"]))


def _r_cave_entrances(d: dict, L: list[str]) -> None:
    if d.get("cave_entrances"):
        L.append("\n## Cave entrances (links between planes: a move crosses one like a border; dom show connections)")
        for c in d["cave_entrances"]:
            a, b = c["from"], c["to"]
            L.append(f"{a['id']} {a['name'] or '?'} ({a['plane']}, {a['owner']}) <-> {b['id']} {b['name'] or '?'} ({b['plane']}, {b['owner']})")


def _r_changes(d: dict, L: list[str]) -> None:
    ch = d.get("changes")
    if ch:
        L.append(f"\n## Since turn {ch['since_turn']}")
        for k, label in (("gained", "gained"), ("lost", "lost")):
            if ch[k]:
                L.append(f"{label}: " + ", ".join(f"{p['id']} {p['name']}" for p in ch[k]))
        for k, label in (("new_commanders", "new commanders"), ("gone_commanders", "commanders gone")):
            if ch[k]:
                L.append(f"{label}: " + ", ".join(f"#{c['cnr']} {c['name']}" for c in ch[k]))


def _r_news(d: dict, L: list[str]) -> None:
    nw = d["news"]
    if nw["items"]:
        L.append("\n## News this turn")
        for it in nw["items"]:
            pr = it["province"]
            where = (f" {pr['id']} {pr['name']}:" if pr.get("id") else f" {pr['name']}:") if pr else ""
            L.append(f"[{it['kind']}]" + where + f" {it['text'][:220]}")
            if it.get("detail"):
                L.append("    " + (f"before the battle: {it['before'][:300]}; " if it.get("before") else "")
                         + f"full report: dom {it['detail']}")
        if nw["more"]:
            L.append(f"... {nw['more']} more: dom show messages")


def _r_attention(d: dict, L: list[str]) -> None:
    if d["attention"]:
        L.append("\n## Attention")
        L += [f"- {a}" for a in d["attention"]]


SECTION_TITLES = {'thrones': 'Thrones', 'economy': 'Economy', 'nations': 'Nations', 'globals': 'Global enchantments', 'provinces': 'Own provinces', 'commanders': 'Commanders', 'research': 'Research', 'frontier': 'Frontier', 'cave_entrances': 'Cave entrances', 'changes': 'Changes', 'news': 'News this turn', 'attention': 'Attention'}
SECTIONS = [("thrones", _r_thrones), ("economy", _r_economy), ("nations", _r_nations), ("globals", _r_globals), ("provinces", _r_provinces), ("commanders", _r_commanders), ("research", _r_research), ("frontier", _r_frontier), ("cave_entrances", _r_cave_entrances), ("changes", _r_changes), ("news", _r_news), ("attention", _r_attention)]


def render_brief(d: dict) -> str:
    L: list[str] = []
    n = d["nation"]
    date = d.get("date") or {}
    when = f", {date['month']} of year {date['year']}" if date else ""
    L.append(f"# {d['game']} turn {d['turn']}{when}: {n['name']} ({n['id']}), era {d['era']}")
    if d.get("game_over"):
        L.append(d["game_over"]["text"])
    dip = d.get("diplomacy")
    if dip:
        L.append({"binding": "diplomacy: binding (attacks on a pact partner are dropped)",
                  "non-binding": "diplomacy: non-binding (a pact is a promise; either side may break it)",
                  "none": "diplomacy: none (no formal pacts)"}.get(dip, f"diplomacy: {dip}"))
    L.append(f"({d['legend']})")
    L += [f"WARNING: {w}" for w in d.get("file_warnings") or []]
    bad = d.setdefault("unavailable", {})
    for key, fn in SECTIONS:
        if key in bad:
            L.append(f"\n## {SECTION_TITLES[key]}: unavailable ({bad[key]})")
            continue
        mark = len(L)
        try:
            fn(d, L)
        except Exception as e:                       # one bad section must not cost the whole brief
            del L[mark:]
            bad[key] = f"{type(e).__name__}: {e}"
            L.append(f"\n## {SECTION_TITLES[key]}: unavailable ({bad[key]})")
    return "\n".join(L) + "\n"
