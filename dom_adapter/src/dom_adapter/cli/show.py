"""`dom show ...`: the player's view of a turn file."""
from __future__ import annotations

import os
from pathlib import Path

from ..model import turnlog
from ..model.game import load_game
from .output import CliError, emit

DEFAULT_SAVE = Path(os.environ.get("DOM6_SAVE", Path(os.environ.get("APPDATA", "")) / "Dominions6" / "savedgames"))


def _trn_path(args) -> Path:
    if args.trn:
        return Path(args.trn)
    if not args.game:
        raise CliError("NO_GAME", "give --trn <file> or --game <name>", exit_code=2)
    gdir = DEFAULT_SAVE / args.game
    trns = sorted(gdir.glob("*.trn"))
    if not trns:
        raise CliError("NO_TRN", f"no .trn file in {gdir}", exit_code=4)
    if len(trns) > 1 and not args.nation_file:
        raise CliError("AMBIGUOUS_TRN", f"several .trn files in {gdir}: {[t.name for t in trns]}; use --nation-file", exit_code=2)
    return gdir / f"{args.nation_file}.trn" if args.nation_file else trns[0]


def _state(args):
    return load_game(_trn_path(args))


def _pretty_table(rows: list[dict], cols: list[str]) -> str:
    if not rows:
        return "(none)\n"
    widths = {c: max(len(c), *(len(str(r.get(c, ""))) for r in rows)) for c in cols}
    line = "  ".join(c.ljust(widths[c]) for c in cols)
    out = [line, "-" * len(line)]
    for r in rows:
        out.append("  ".join(str(r.get(c, "")).ljust(widths[c]) for c in cols))
    return "\n".join(out) + "\n"


def cmd_summary(args) -> int:
    gs = _state(args)
    info = gs.game_info()
    provs = gs.provinces()
    own = [p for p in provs if p["owner"]["id"] == gs.nation]
    cs = gs.commanders(own_only=True)
    data = {**info, "provinces_total": len(provs), "provinces_owned": len(own), "commanders_owned": len(cs),
            "units_visible": len(gs.units()), "nations": gs.nations(),
            "news": {"messages": len(gs.messages()), "battles": len(gs.battles(setup=False)), "scout_reports": len(gs.scouting()),
                     "from_nations": sum(1 for m in gs.messages() if m["kind"] == "diplomacy")}}
    emit("show.summary", data, warnings=gs.warnings, game=info, pretty=args.pretty,
         pretty_text=f"{info['name']} turn {info['turn']}: {info['nation']['name']} ({info['nation']['id']}), "
                     f"{len(own)}/{len(provs)} provinces, {len(cs)} commanders; "
                     f"{data['news']['messages']} messages, {data['news']['battles']} battles (dom show messages | battles)\n")
    return 0


def cmd_provinces(args) -> int:
    from ..report import views as V
    from .listing import emit_rows, int_list
    gs = _state(args)
    provs = gs.provinces()
    if args.owned:
        provs = [p for p in provs if p["owner"]["id"] == gs.nation]
    if args.owner is not None:
        provs = [p for p in provs if p["owner"]["id"] == args.owner]
    if args.plane is not None:
        provs = [p for p in provs if gs.plane_of(p["id"]) == args.plane]
    if args.ids:
        want = set(int_list(args.ids))
        provs = [p for p in provs if p["id"] in want]
    rows = V.province_rows(None, provs, {n.get("capital") for n in gs.nations()})
    emit_rows("show.provinces", V.PROVINCE_COLUMNS, [[r[c] for c in V.PROVINCE_COLUMNS] for r in rows], args,
              warnings=gs.warnings, game=gs.game_info(),
              extra={"note": "one province in full: `dom show province <id>`; plane numbers: `dom show connections`"})
    return 0


def cmd_province(args) -> int:
    gs = _state(args)
    for p in gs.provinces():
        if p["id"] == args.id:
            from ..constraints.knowledge import forts
            from ..model.scales import scales_text
            p = dict(p)
            p["walls"] = forts.walls(p)
            from ..constraints.knowledge import pd as PD
            lu = PD.of_province(p, gs.enchantments())
            if lu:      # the PD number is not a head count: who it puts in the field (E65, E89)
                p["defence_lineup"] = lu | {"text": PD.text(lu)}
            p["scales"] = scales_text(p.get("scales"))      # the game's words, never the signed internal dict
            cap = next((n for n in gs.nations() if n.get("capital") == p["id"]), None)
            if cap:                  # a capital recruits the nation's units; the map's population type does not apply
                p["population_type"] = None
                p["capital_of"] = cap["name"]
            try:
                # local enchantments the turn file lists for this province (a dome, a scrying spell such as Tapestry
                # of Dreams); globals are in `show enchantments` and the brief (asph1: a local one was taken for a global)
                p["enchantments"] = [{"spell": e["spell"], "nation": e.get("nation")} for e in gs.enchantments()
                                     if not e.get("global") and (e.get("province") or {}).get("id") == p["id"]]
            except Exception:  # noqa: BLE001 - the province is shown without them
                pass
            emit("show.province", p, warnings=gs.warnings, game=gs.game_info(), pretty=args.pretty)
            return 0
    raise CliError("NO_SUCH_PROVINCE", f"province {args.id} not in turn file", exit_code=3)


def cmd_connections(args) -> int:
    gs = _state(args)
    conns = gs.connections()
    rows = [{"from": c["from"]["id"], "from_name": c["from"]["name"], "from_plane": c["from"]["plane"],
             "from_owner": c["from"]["owner"]["name"] or c["from"]["owner"]["id"],
             "to": c["to"]["id"], "to_name": c["to"]["name"], "to_plane": c["to"]["plane"],
             "to_owner": c["to"]["owner"]["name"] or c["to"]["owner"]["id"]} for c in conns]
    planes = "".join(f"plane {p['index']} {p['name']}: provinces {p['first_prov']}-{p['last_prov']}\n" for p in gs.planes())
    emit("show.connections", {"planes": gs.planes(), "connections": conns}, warnings=gs.warnings, game=gs.game_info(),
         pretty=args.pretty, pretty_text=planes + _pretty_table(rows, ["from", "from_name", "from_plane", "from_owner",
                                                                       "to", "to_name", "to_plane", "to_owner"]))
    return 0


def cmd_summons(args) -> int:
    from ..report import spells as S
    from ..report import summons as SM
    from .listing import emit_rows
    ctx, gs, warns = _context(args)
    try:
        paths = S.parse_paths(args.path)
    except ValueError as e:
        raise CliError("BAD_FILTER", f"cannot read {e}", hint="--path D or death", exit_code=2)
    rows = SM.summons(ctx, mages=args.mages, path=next(iter(paths)) if paths else None, everything=args.all)
    emit_rows("show.summons", SM.COLUMNS, rows, args, warnings=warns, game=gs.game_info(),
              extra={"note": "ritual summons, nearest first: `ok` = researched and a mage of ours has the paths (cast: `dom order "
                             "cast <cnr> <id>`); `research` = a mage has the paths, the school level is missing; --all adds "
                             "those that need paths we lack. --mages: only summons that are mages; --path D: mages that "
                             "bring that path. `mage` = the summon's own paths; n = how many arrive"})
    return 0


def cmd_bless(args) -> int:
    from ..report import bless as BL
    gs = _state(args)
    if args.all:
        rows = BL.overview(gs)
        data = {"nations": rows, "note": "another nation's bless: " + BL.BASIS + "; `dom show bless --nation N` has "
                                         "its effects, `dom static bless <name>` one effect in full"}
        emit("show.bless", data, warnings=gs.warnings, game=gs.game_info(), pretty=args.pretty,
             pretty_text=_pretty_table(rows, ["id", "nation", "god", "god_state", "bless", "effects"]))
        return 0
    d = BL.bless(gs, args.nation)
    emit("show.bless", d, warnings=gs.warnings, game=gs.game_info(), pretty=args.pretty, pretty_text=BL.text(d))
    return 0


def cmd_thrones(args) -> int:
    from ..report import thrones as TH
    from .listing import emit_rows
    ctx, gs, warns = _context(args)
    d = TH.thrones(ctx)
    cols = ["prov", "name", "throne", "site", "points", "owner", "fort", "claimed_by", "our_claimer"]
    rows = []
    for r in d["thrones"]:
        c = r.get("claimer")
        rows.append([r["province"], r["name"], r["throne"], r["site"], r["points"], r["owner"], r["fort"] or "", r["claimed_by"] or "",
                     (f"#{c['cnr']} {c['what']}, {c['provinces_away']} away" if c else "none in reach") if r["own"] and not r["ours"] else ""])
    extra = {k: d[k] for k in ("points_to_win", "points_on_map", "not_found_yet", "claimed_by_nation", "to_claim", "evidence")}
    extra["claimers"] = [f"#{c['cnr']} {c['name']} ({c['what']}) at {c['province']}" for c in d["claimers"]]
    extra["note"] = ("claim with `dom order claim_throne <cnr>` in an own throne province (pretender, prophet or H3 priest); "
                     "a throne's powers: `dom static site <site>`")
    emit_rows("show.thrones", cols, rows, args, warnings=gs.warnings + warns, game=gs.game_info(), extra=extra,
              head=TH.text(d)[0] + "\n")
    return 0


PATH_ARG = {L: p for L, p in zip("FAWESDNGBH", ("fire", "air", "water", "earth", "astral", "death", "nature",
                                                 "glamour", "blood", "holy"))}


def _path_filter(text: str):
    t = text.strip().upper()
    if not t or t[0] not in PATH_ARG or (t[1:] and not t[1:].isdigit()):
        raise CliError("USAGE", f"--path {text!r}: a path letter and a level, e.g. D2 or S1", exit_code=2)
    path, lvl = PATH_ARG[t[0]], int(t[1:] or 1)
    return lambda s: (s["magic"].get(path) or 0) >= lvl


def _commander_filters(args) -> list:
    from .listing import int_list
    fs = []
    if args.prov:
        provs = set(int_list(args.prov))
        fs.append(lambda s: s["location"] in provs)
    if args.cnr:
        cnrs = set(int_list(args.cnr))
        fs.append(lambda s: s["cnr"] in cnrs)
    if args.type:
        t = args.type.strip()
        fs.append((lambda s: s["type_id"] == int(t)) if t.isdigit() else (lambda s: t.lower() in (s["type"] or "").lower()))
    if args.name:
        fs.append(lambda s: args.name.lower() in (s["name"] or "").lower())
    if args.order:
        fs.append(lambda s: s["order_name"] == args.order or s["order"].startswith(args.order))
    if args.mage:
        fs.append(lambda s: s["mage"])
    if args.priest:
        fs.append(lambda s: s["priest"])
    if args.path:
        fs.append(_path_filter(args.path))
    if args.leading:
        fs.append(lambda s: s["units"] > 0)
    if args.afflicted:
        fs.append(lambda s: bool(s["afflictions"]))
    return fs


def _off_map_key(s: dict):
    return s["prov"] if s["prov"] is not None else f"off-map {s['location']}"


def cmd_commanders(args) -> int:
    from ..report import views as V
    from .listing import emit_rows
    ctx, gs, warns = _context(args)
    cs = V.commanders(ctx, include_foreign=args.all)
    for f in _commander_filters(args):
        cs = [s for s in cs if f(s)]
    if args.summary:
        by: dict = {}
        for s in cs:
            k = _off_map_key(s)
            d = by.setdefault(k, {"prov": k, "commanders": 0, "mages": 0, "priests": 0, "units": 0, "afflicted": 0})
            d["commanders"] += 1
            d["mages"] += s["mage"]
            d["priests"] += s["priest"]
            d["units"] += s["units"]
            d["afflicted"] += bool(s["afflictions"])
        cols = ["prov", "commanders", "mages", "priests", "units", "afflicted"]
        rows = sorted(([d[c] for c in cols] for d in by.values()), key=lambda r: (isinstance(r[0], str), str(r[0]).zfill(6)))
        emit_rows("show.commanders", cols, rows, args, warnings=warns, game=gs.game_info())
        return 0
    keys = None
    if args.group:
        keyf = {"prov": _off_map_key, "type": lambda s: s["type"], "order": lambda s: s["order_name"]}[args.group]
        cs.sort(key=lambda s: (str(keyf(s)).zfill(6), s["cnr"]))
        keys = [keyf(s) for s in cs]
    emit_rows("show.commanders", V.COMMANDER_COLUMNS, [V.commander_row(s) for s in cs], args, warnings=warns,
              game=gs.game_info(), keys=keys,
              extra={"note": "as after your pending orders; paths F A W E S D N G B H(oly); units = units in its squads; "
                             "items and gems carried (counts); one commander in full: `dom show commander <cnr>`"})
    return 0


def cmd_units(args) -> int:
    from ..report import views as V
    from .listing import emit_rows, int_list
    ctx, gs, warns = _context(args)
    groups = V.unit_groups(ctx, foreign=args.foreign, nation=args.nation)
    if args.prov:
        provs = set(int_list(args.prov))
        groups = [g for g in groups if g["prov"] in provs]
    if args.commander is not None:
        groups = [g for g in groups if g["cnr"] == args.commander]
    if args.unled:
        groups = [g for g in groups if g["cnr"] is None]
    if args.type:
        t = args.type.strip()
        groups = [g for g in groups if (g["type_id"] == int(t) if t.isdigit() else t.lower() in g["type"].lower())]
    if args.afflicted:
        groups = [g for g in groups if g["afflicted"]]
    cols = V.UNIT_COLUMNS + (["nation"] if (args.foreign or args.nation is not None) else []) + (["ids"] if args.ids else [])
    emit_rows("show.units", cols, [[g[c] for c in cols] for g in groups], args, warnings=warns, game=gs.game_info(),
              extra={"units": sum(g["count"] for g in groups),
                     "note": "one row per province, commander, squad and unit type (commanders and mounts left out); "
                             "cnr/squad empty = not in any squad; --ids lists the unit ids as ranges; "
                             "`dom order transfer <to> --type <type_id> --count N` moves units without ids"})
    return 0


def cmd_commander(args) -> int:
    from ..report import views as V
    ctx, gs, warns = _context(args)
    d = V.commander_detail(ctx, args.cnr, ids=args.ids)
    if d is None:
        hint = None
        if args.cnr in ctx.provinces:
            hint = (f"{args.cnr} is a province ({ctx.provinces[args.cnr]['name']}): `dom show province {args.cnr}`, "
                    f"`dom show commanders --prov {args.cnr}`")
        raise CliError("NO_SUCH_COMMANDER", f"commander {args.cnr} not in turn file", hint=hint, exit_code=3)
    if args.raw:
        d["raw"] = ctx.commander(args.cnr) or next((x for x in gs.commanders(own_only=False) if x["cnr"] == args.cnr), None)
    emit("show.commander", d, warnings=warns, game=gs.game_info(), pretty=args.pretty)
    return 0


def cmd_research(args) -> int:
    from ..report.research import research_text, research_view
    ctx, gs, warns = _context(args)
    data = research_view(ctx, spells=args.spells)
    emit("show.research", data, warnings=warns, game=gs.game_info(), pretty=args.pretty, pretty_text=research_text(data))
    return 0


def cmd_spells(args) -> int:
    """Known spells as compact rows, filtered; without a filter only the counts (the full list is 10+ KB of names)."""
    from ..report import spells as S
    from .listing import emit_rows
    ctx, gs, warns = _context(args)
    try:
        paths, school, levels = S.parse_paths(args.path), S.parse_school(args.school), S.parse_levels(args.level)
    except ValueError as e:
        raise CliError("BAD_FILTER", f"cannot read {e}", hint="--path F or fire or F,A; --school evo; --level 3 or 3-5", exit_code=2)
    ritual = True if args.ritual else (False if args.battle else None)
    words = [w.lower() for w in (args.name or [])]
    caster = None
    if args.caster is not None:
        if ctx.commander(args.caster) is None:
            raise CliError("NOT_OWN_COMMANDER", f"commander {args.caster} is not one of your commanders", exit_code=3)
        from ..constraints.rules.rituals import boosted_paths
        caster = boosted_paths(ctx, args.caster)[0]
    ids = S.researchable(ctx, levels) if args.next else sorted(ctx.known_spells)
    rows = [r for r in (S.spell_row(i) for i in ids) if r and (args.all or r["school"] != "none")]   # none: no school,
    # three of Ulm's 277 at ai40 (Entrancement, Stun Magic Being, Vine Fatigue): effects of other spells, it seems
    filtered = any((paths, school, levels, ritual is not None, args.kind, words, caster is not None, args.next, args.all))
    if not filtered:
        data = {**S.summary(rows),
                "filters": "--path F | --school evo | --level 3-5 | --battle | --ritual | --kind summon|damage|buff|boost|"
                           "enchantment|other | --caster <cnr> (what that commander's paths allow) | --name <words> | "
                           "--next (what the next research level of each school adds) | --all"}
        emit("show.spells", data, warnings=warns, game=gs.game_info(), pretty=args.pretty,
             pretty_text="".join(f"{k}: {v}\n" for k, v in data.items()))
        return 0
    sel = S.select(rows, paths=paths, school=school, levels=None if args.next else levels, ritual=ritual, kind=args.kind,
                   words=words, caster_levels=caster)
    extra = {"notes": {"paths": "the caster needs these path levels", "fatigue": "a battle spell's fatigue for the caster",
                       "effect": "numbers are at the spell's own path level (the manual's 15+); +N/lvl: what each caster level "
                                 "above it adds; x4: number of effects; `dom static spell "
                                 "<id>` for one spell in full"}}
    if any(r["level"] == 9 and r["school"] != "construction" for r in sel):
        from ..model.research import LEGENDARY_HOWTO
        extra["notes"]["level 9"] = LEGENDARY_HOWTO       # E81: not brought by the school, one spell per queue entry
    keys = None
    if caster is not None:
        NOW, PLUS = "castable with its paths now", "needs +1 in a path it has"
        sel.sort(key=lambda r: not S.can_cast(r, caster))                   # stable: the school order stays within each
        keys = [NOW if S.can_cast(r, caster) else PLUS for r in sel]
        boosts = [f"{r['id']} {r['name']}" for r in rows if r["kind"] == "boost" and S.can_cast(r, caster)]
        extra["caster"] = {"cnr": args.caster, "paths": {k: v for k, v in caster.items() if v},
                           "boosts_it_can_cast": boosts or None}
        extra["notes"]["groups"] = (f"'{NOW}': own paths plus carried boosters. '{PLUS}': opens when a path is one "
                                    "higher in the battle: a boost spell cast first in the script (`--kind boost`), a "
                                    "communion, or a booster item; a path at 0 cannot be boosted")
    if args.next:
        extra["notes"]["next"] = ("not known yet; listed from the data by school and level, without the spells of other "
                                  "nations (hypothesis)")
    emit_rows("show.spells", S.COLUMNS, [S.as_list_row(r) for r in sel], args, warnings=warns, game=gs.game_info(),
              extra=extra, keys=keys)
    return 0


def cmd_treasury(args) -> int:
    ctx, gs, warns = _context(args)     # after this turn's pending orders: what is left to spend
    t = dict(ctx.treasury)
    start = gs.treasury()
    if ctx.od is not None and (t.get("gold"), t.get("gems")) != (start.get("gold"), start.get("gems")):
        t["at_turn_start"] = {"gold": start.get("gold"), "gems": start.get("gems")}
    gems = "  ".join(f"{k[:3]} {v}" for k, v in t.get("gems", {}).items())
    emit("show.treasury", t, warnings=gs.warnings + warns, game=gs.game_info(), pretty=args.pretty,
         pretty_text=f"gold {t.get('gold')}  capital {t.get('capital')}\ngems: {gems}\n")
    return 0


def cmd_items(args) -> int:
    gs = _state(args)
    lab = gs.lab_items()
    carried = [{"cnr": c["cnr"], "commander": c["name"], "slot": s, "id": i["id"], "name": i["name"]}
               | ({"inactive": True} if i.get("inactive") else {})
               for c in gs.commanders(own_only=True) for s, i in c["items"].items()]
    data = {"lab": lab, "carried": carried}
    emit("show.items", data, warnings=gs.warnings, game=gs.game_info(), pretty=args.pretty,
         pretty_text="lab:\n" + _pretty_table(lab, ["slot", "id", "name"]) + "carried:\n" + _pretty_table(carried, ["cnr", "commander", "slot", "id", "name"]))
    return 0


def cmd_diplomacy(args) -> int:
    from ..model.game import load_orders
    gs = _state(args)
    h2 = _trn_path(args).with_suffix(".2h")
    queued = load_orders(h2).diplomacy() if h2.exists() else []
    from ..model import turnlog
    from ..report.brief import CONTROLLERS
    ctl = {n["id"]: CONTROLLERS.get(n["controller"], f"controller {n['controller']}") for n in gs.nations()}
    incoming, txt = [], "received this turn:\n"
    for m in gs.messages():
        d = m.get("diplo")
        if not d:
            continue
        e = {"id": m["id"], "from": m["from"], "controller": ctl.get(m["from"]["id"]),
             **d, "fact": turnlog.diplo_fact(d)}
        if "foreign_text" in d:
            e["foreign_note"] = turnlog.FOREIGN_NOTE
        if m.get("effect"):
            e["effect"] = m["effect"]
        incoming.append(e)
        txt += f"  #{m['id']} {m['from']['name']} ({e['controller']}~): {e['fact']}\n"
        if "foreign_text" in d:
            txt += turnlog.fence_foreign(m["from"]["name"], d["foreign_text"], "    ")
    if not incoming:
        txt += "  (none)\n"
    data = {"incoming": incoming, "queued": queued, "relations": gs.relations()}
    rows = [{"index": a["index"], "nation": a["nation"]["name"], "kind": a["kind"], "value": a["value"], "text": a["text"]} for a in queued]
    pacts = [r["nation"]["name"] or f"nation {r['nation']['id']}" for r in data["relations"].get("own", [])
             if r["state"] == "pact"]       # a nation the data does not name (a mod nation) by its number
    txt += "pacts in force: " + (", ".join(pacts) or "none") + "\n"
    fought = [f"{r['nation']['name'] or 'nation ' + str(r['nation']['id'])} {r['fought']}/100" for r in data["relations"].get("own", [])
              if r.get("fought") and r["nation"] and r["nation"]["id"]]
    txt += "fought (a count of fighting that rises with every month of battle): " + (", ".join(fought) or "nobody") + "\n"
    for w in data["relations"].get("war_countdowns") or []:
        txt += f"war declared by {w['from']['name']} on {w['to']['name']}: countdown {w['months']} months~\n"
    txt += "queued in your order file:\n" + _pretty_table(rows, ["index", "nation", "kind", "value", "text"])
    emit("show.diplomacy", data, warnings=gs.warnings, game=gs.game_info(), pretty=args.pretty, pretty_text=txt)
    return 0


def _news_warnings(gs) -> list[dict]:
    from ..model import turnlog
    if turnlog.available(gs):
        return list(gs.warnings)
    return list(gs.warnings) + [{"code": "NEWS_NOT_PARSED", "message": "this turn file's messages and battles could not be "
                                 "read (a game version the CLI was not checked against? see UNCHECKED_FILE_VERSION); the list is "
                                 "empty for that reason"}]


def _indent(text: str) -> str:
    return "  " + text.strip().replace("\n", "\n  ")


def cmd_messages(args) -> int:
    from ..model import turnlog
    gs = _state(args)
    ms = [turnlog.public_message(m) for m in gs.messages()]
    if args.kind:
        ms = [m for m in ms if m["kind"] == args.kind]
    if args.province is not None:
        ms = [m for m in ms if (m["province"] or {}).get("id") == args.province]
    left_out = 0
    if not args.kind and not args.full:
        left_out = sum(1 for m in ms if m["kind"] == "scouting")
        ms = [m for m in ms if m["kind"] != "scouting"]
    txt = "".join(f"#{m['id']} [{m['kind']}]"
                  + (f" province {m['province']['id']} {m['province']['name']}" if m["province"] else "")
                  + (f" from {m['from']['name']}" if m["from"] else "") + "\n" + _indent(m["text"]) + "\n"
                  + (turnlog.fence_foreign(m["from"]["name"], m["foreign_text"]) if m.get("foreign_text") else "")
                  for m in ms) or "(none)\n"
    if args.full:
        data = ms
    else:
        data = {"messages": [_compact_message(m) for m in ms]}
        if left_out:
            data["left_out"] = f"{left_out} scout reports: `dom show scouting` (or --kind scouting)"
    emit("show.messages", data, warnings=_news_warnings(gs), game=gs.game_info(), pretty=args.pretty, pretty_text=txt)
    return 0


def _compact_message(m: dict) -> dict:
    """One message without the repeats: the title is the text's first paragraph, and type/to/recipient matter only
    for diplomacy (`--full` gives every field)."""
    out = {"id": m["id"], "kind": m["kind"]}
    if m["province"]:
        out["province"] = f"{m['province']['id']} {m['province']['name']}"
    if m["kind"] == "diplomacy":
        out.update({k: m[k] for k in ("type", "from", "to", "recipient") if m.get(k) is not None})
    elif m.get("from"):
        out["from"] = m["from"]["name"]
    for k in ("commander", "effect", "diplo"):
        if m.get(k) is not None:
            out[k] = m[k]
    out["text"] = " ".join((m.get("text") or m.get("title") or "").split())
    if m.get("foreign_text"):
        out["foreign_text"], out["foreign_note"] = m["foreign_text"], m["foreign_note"]
    return out


def cmd_scouting(args) -> int:
    gs = _state(args)
    rs = gs.scouting()
    if args.province is not None:
        rs = [r for r in rs if r["province"]["id"] == args.province]
    from ..model.turnlog import SCOUT_NOTE, scout_seen_text
    rows = [{"prov": r["province"]["id"], "name": r["province"]["name"], "about": r["about_units"],
             "unc": f"{r['uncertainty_pct']}%", "at_least": r["at_least"],
             "main": ", ".join(f"{u['count']} {u['name']}" for u in r["main_units"]), "seen": scout_seen_text(r.get("seen"))}
            for r in rs]
    emit("show.scouting", {"reports": rs, "note": SCOUT_NOTE}, warnings=_news_warnings(gs), game=gs.game_info(),
         pretty=args.pretty, pretty_text=_pretty_table(rows, ["prov", "name", "about", "unc", "at_least", "main", "seen"])
         + SCOUT_NOTE + "\n")
    return 0


def _side_name(side: dict) -> str:
    return side["nation"]["name"] if side["nation"] else "Independents"


def _unit_lines(units: list[dict], pad: str) -> str:
    out = ""
    for u in units:
        out += (f"{pad}{u['unit']['name']} ({u['unit']['id']}){' [commander]' if u['commander'] else ''}: "
                f"{u['survived']}/{u['start']}" + (f", kills {u['kills']}" if u["kills"] else "")
                + (f", {u['lost_mounts']} dismounted" if u.get("lost_mounts") else "") + "\n")
    return out


def _setup_commander(c: dict) -> str:
    head = f"{c['name']} ({c['cnr']}) {c['unit']['name']}"
    if c.get("flags"):
        head += f" [{', '.join(c['flags'])}]"
    parts = [head + (f" {c['paths']}" if c.get("paths") else "")]
    if c.get("items"):
        parts.append(", ".join(i["name"] for i in c["items"]))
    if c.get("gems"):
        parts.append("gems " + "".join(f"{L}{n}" for L, n in c["gems"].items()))
    script = turnlog.runs(c.get("script", []))
    if script or c.get("then"):
        parts.append("script: " + (script or "none") + (f", then {c['then']}" if c.get("then") else ""))
    if c.get("afflictions"):
        parts.append(", ".join(c["afflictions"]))
    if c["units_led"]:
        parts.append(f"leads {c['units_led']}")
    return " | ".join(parts)


def _setup_text(side: dict | None, pad: str) -> str:
    """One side's army before the battle: totals first, then every commander that has paths, items, gems or a
    script; the plain ones share a line."""
    if not side:
        return ""
    out = ""
    if side["items"]:
        out += f"{pad}items: " + ", ".join(f"{i['count']} x {i['name']}" for i in side["items"]) + "\n"
    if side["most_equipped"]:
        out += f"{pad}most equipped: " + ", ".join(f"{m['name']} ({m['cnr']}) {m['items']} items" for m in side["most_equipped"]) + "\n"
    if side["gems"]:
        out += f"{pad}gems carried: " + "".join(f"{L}{n}" for L, n in side["gems"].items()) + "\n"
    if side["scripted"]:
        out += f"{pad}scripted: " + ", ".join(f"{s['spell']} ({s['casters']} caster{'s' if s['casters'] != 1 else ''})"
                                              for s in side["scripted"]) + "\n"
    notable = [c for c in side["commanders"] if any(c.get(k) for k in ("paths", "items", "gems", "script", "flags", "afflictions"))]
    plain = [c for c in side["commanders"] if c not in notable]
    for c in notable:
        out += f"{pad}{_setup_commander(c)}\n"
    if plain:
        out += f"{pad}no magic, items or script: " + ", ".join(
            f"{c['name']} ({c['cnr']}) {c['unit']['name']}" + (f" leads {c['units_led']}" if c["units_led"] else "") for c in plain) + "\n"
    sq: dict[tuple, int] = {}
    for s in side["squads"]:
        key = (s["unit"]["name"], s["order"] or ("no squad" if s["leader_cnr"] is None else "no order"))
        sq[key] = sq.get(key, 0) + s["count"]
    if sq:
        out += f"{pad}squads: " + ", ".join(f"{n} {name} ({order})" for (name, order), n in sq.items()) + "\n"
    return out


def _battle_text(b: dict, detail: bool) -> str:
    pr = b["province"]
    where = (pr["name"] or "off the map") if b.get("offmap") else f"{pr['name']} ({pr['id']})"
    where += "" if b.get("kind") in (None, "field") else f" [{b['kind']}]"
    a, d = b["attacker"], b["defender"]
    pd = d.get("pd")
    st = b.get("setup")
    out = (f"[{b['index']}] {where}: {_side_name(a)} attacked {_side_name(d)}; attacker {a['survived']}/{a['start']} "
           f"survived, defender {d['survived']}/{d['start']}" + (f", province defence {pd['survived']}/{pd['start']}" if pd else "")
           + (f"; about {st['rounds_about']} rounds" if st and st["rounds_about"] else "") + "\n")
    if b.get("note"):
        out += f"  note: {b['note']}\n"
    if b["message"]:
        out += _indent(b["message"]["text"]) + "\n"
    if not detail:
        line = turnlog.battle_standouts(b)
        return out + (f"  before the battle: {line}\n" if line else "")
    for role in ("attacker", "defender"):
        s = b[role]
        out += f"  {role} {_side_name(s)}: kills {s['kills']}\n" + _unit_lines(s["units"], "    ")
        if st:
            out += _setup_text(st.get(role), "    ")
        if s.get("pd"):
            out += f"    province defence: kills {s['pd']['kills']}\n" + _unit_lines(s["pd"]["units"], "      ")
    if st and st.get("enchantments"):
        out += "  enchantments active in the game: " + ", ".join(
            f"{e['spell']['name']} ({(e['nation'] or {}).get('name')})" for e in st["enchantments"]) + "\n"
    return out


BATTLE_NOTE = ("counts, kills per unit type and the province defence come from the battle summary in the turn file "
               "(kills by a type's troops are a hypothesis: they can exceed the other side's losses, e.g. with units "
               "summoned in battle). `setup` is the replay data: both armies before the battle, the enemy's included; "
               "a script is the order given, not what was cast. The round-by-round replay is not decoded")


def cmd_battles(args) -> int:
    gs = _state(args)
    from .listing import emit_rows
    bs = gs.battles(setup=not args.no_setup)
    rows = []
    left = lambda s: f"{s['survived']}/{s['start']}" if s else None
    for b in bs:      # one row a battle; `show battle <n>` has the armies
        line = turnlog.battle_standouts(b)
        pr = b["province"]
        msg = " ".join(t.strip() for t in ((b.get("message") or {}).get("text") or "").split("\n") if t.strip())
        rows.append([b["index"], pr["name"] if b.get("offmap") else f"{pr['id']} {pr['name']}", b.get("kind") or "field",
                     _side_name(b["attacker"]), left(b["attacker"]), _side_name(b["defender"]), left(b["defender"]),
                     left(b["defender"].get("pd")), msg[:160] or None, line or None])
    emit_rows("show.battles", ["n", "where", "kind", "attacker", "a_left", "defender", "d_left", "pd_left", "report", "before"],
              rows, args, warnings=_news_warnings(gs), game=gs.game_info(),
              extra={"note": "a_left, d_left, pd_left: survived/started. Units summoned during the battle and kills by "
                             "spells are not in the turn file's summary: not known, not zero. `dom show battle <n> --text`: "
                             "every unit type, kills, both armies' scripts, items and gems"})
    return 0


def cmd_battle(args) -> int:
    gs = _state(args)
    bs = gs.battles(setup=not args.no_setup)
    if not 0 <= args.index < len(bs):
        raise CliError("NO_SUCH_BATTLE", f"battle {args.index} not in this turn ({len(bs)} battles)", exit_code=3)
    b = bs[args.index]
    text = _battle_text(b, True)
    emit("show.battle", {"text": text, "note": BATTLE_NOTE} if args.text else {**b, "note": BATTLE_NOTE},
         warnings=gs.warnings, game=gs.game_info(), pretty=args.pretty, pretty_text=text)
    return 0


def cmd_mercs(args) -> int:
    from ..model.game import load_orders
    gs = _state(args)
    ms = gs.mercenaries()
    h2 = _trn_path(args).with_suffix(".2h")
    bids = {}
    if h2.exists():
        try:
            st = load_orders(h2)
            if st.turn == gs.turn:
                bids = {b["slot"]: b for b in st.treasury().get("mercenary_bids", [])}
        except Exception:  # noqa: BLE001 - a broken order file only hides the bids
            pass
    for m in ms:
        b = bids.get(m["index"])
        m["your_bid"] = {"gold": b["bid"], "province": b["province"]} if b else None
    rows = [{"index": m["index"], "name": m["name"], "troops": f"{m['count']} x {m['unit']['name']}" if m["count"] else "leader only",
             "ask": (f"{m['ask']} renew" if m["renewal"] else m["ask"]) if m["ask"] is not None else "",
             "hired_by": (m["hired_by"] or {}).get("name", ""),
             "months": m["months"] if m["months"] is not None else "",
             "your_bid": f"{m['your_bid']['gold']} @ {m['your_bid']['province']}" if m["your_bid"] else ""} for m in ms]
    emit("show.mercs", {"companies": ms, "note": "ask is the lowest bid your nation may make for an unhired company "
                        "(the turn file's price plus your nation's mercenary surcharge); your_bid is in the order file "
                        "(`dom write` puts pending orders there). Bid with `dom order merc --company N --gold G --province P`; "
                        "the bid leaves the treasury now and a losing bid comes back; the winner pays once and holds the "
                        "company three months. Bids compete after each nation's surcharge: a bid counts as "
                        "bid x price / ask, so a nation with a surcharge must bid that much more to win. A company of yours "
                        "in its last month (`renewal`) can be renewed for `ask` (half its asking price) with "
                        "`dom order merc --company N --gold G` and no province: it stays where it is"},
         warnings=_news_warnings(gs), game=gs.game_info(), pretty=args.pretty,
         pretty_text=_pretty_table(rows, ["index", "name", "troops", "ask", "hired_by", "months", "your_bid"]))
    return 0


def cmd_enchantments(args) -> int:
    gs = _state(args)
    es = gs.enchantments()
    rows = [{"spell": e["spell"]["name"], "nation": (e["nation"] or {}).get("name", ""),
             "province": "global" if e.get("global") else (e["province"] or {}).get("name") or ""} for e in es]
    emit("show.enchantments", es, warnings=_news_warnings(gs), game=gs.game_info(), pretty=args.pretty,
         pretty_text=_pretty_table(rows, ["spell", "nation", "province"]))
    return 0


def cmd_nations(args) -> int:
    gs = _state(args)
    from ..report.bless import known
    ns = gs.nations()
    for n in ns:
        n["bless"] = "own" if n["id"] == gs.nation else "known" if known(gs, n["id"])[0] else "unknown"
    rows = [{"id": n["id"], "name": n["name"], "controller": n["controller"], "god": (n["pretender"] or {}).get("god"),
             "title": (n["pretender"] or {}).get("title"), "bless": n["bless"]} for n in ns]
    emit("show.nations", ns, warnings=gs.warnings, game=gs.game_info(), pretty=args.pretty,
         pretty_text=_pretty_table(rows, ["id", "name", "controller", "god", "title", "bless"]))
    return 0


def _context(args):
    """Context with the order file as it will be after this turn's pending orders (gold, gems, items moved)."""
    from ..constraints import Context
    from .order import _current_2h_state
    gs = _state(args)
    od, fallback = _current_2h_state(args, gs)
    return Context(gs, od), gs, ([fallback] if fallback else [])


def cmd_recruitable(args) -> int:
    from ..constraints.affordances import recruitable
    ctx, gs, warns = _context(args)
    if ctx.facts(args.province) is None:
        raise CliError("NO_SUCH_PROVINCE", f"province {args.province} not in turn file", exit_code=3)
    data = recruitable(ctx, args.province, include_blocked=args.all)
    rows = [{"id": r["unit"]["id"], "name": r["unit"]["name"], "cmdr": "y" if r["commander"] else "", "gold": r["gold"],
             "res_cost": r["resources"], "rec": r["rec_points"], "months": r["months"] or "",
             "max": r["max_per_month"] or "",
             "status": r["status"] + ("" if r["ok"] else ":" + ",".join(b["code"] for b in r["blocked_by"]))} for r in data["units"]]
    head = data["province"]
    cp = head["commander_points"]
    txt = (f"province {head['id']} {head['name']}: {head['is']}; gold {data['gold']}; resources {head['resources']}; "
           f"commander points {cp['per_month']}/month, {cp['stored']} stored; lab {'yes' if head['lab']['value'] else 'no'}, "
           f"temple {'yes' if head['temple'] else 'no'}\n"
           + _pretty_table(rows, ["id", "name", "cmdr", "gold", "res_cost", "rec", "months", "max", "status"]))
    emit("show.recruitable", data if args.full else _compact_recruitable(data), warnings=warns, game=gs.game_info(),
         pretty=args.pretty, pretty_text=txt)
    return 0


def _compact_recruitable(data: dict) -> dict:
    """Units as `columns` + `rows` (ai40: one province was 12.7k characters, a dict with nested findings per unit).
    Each finding's text is given once under `findings`, with the units it applies to in the row's `notes` codes."""
    head = data["province"]
    fort = head.get("fort") or {}
    prov = {"id": head["id"], "name": head["name"], "is": head["is"], "fort": fort.get("name"),
            "resources": head["resources"], "unrest": head["unrest"], "temple": head["temple"],
            "lab": head["lab"]["value"], "commander_points": {k: head["commander_points"][k] for k in ("per_month", "stored")},
            "population_type": None if head.get("capital") else (head.get("population_type") or {}).get("name")}
    findings: dict[str, str] = {}
    rows = []
    for r in data["units"]:
        codes = []
        for f in list(r.get("blocked_by", [])) + list(r.get("warnings", [])):
            codes.append(f["code"])
            # a commander's waiting time is per unit and already in `months`; the rule is said once
            findings.setdefault(f["code"], f["message"] if f["code"] != "RECRUIT_COMMANDER_POINTS" else
                                "costs more commander points than the province has this month: it waits in the queue "
                                "for `months` (points carry over; removing it loses the points gathered)")
        rows.append([r["unit"]["id"], r["unit"]["name"], "cmdr" if r["commander"] else "", r["gold"], r["resources"],
                     r["rec_points"], r["months"], r["max_per_month"],
                     "+".join(k for k in ("sacred", "mage") if r[k]) or None, r["where"], r["status"],
                     ",".join(dict.fromkeys(codes)) or None])
    out = {"province": prov, "gold": data["gold"],
           "columns": ["id", "name", "cmdr", "gold", "res_cost", "rec", "months", "max", "kind", "where", "status", "notes"],
           "rows": rows, "independents": data.get("independents"),
           "about": "rec: commander points (commanders) or recruitment points (troops); months: when a commander "
                    "queued now arrives; status ok, suspect or blocked (--all lists those); a queue holds 10 "
                    "commanders; --full gives every field and the evidence behind each price"}
    if findings:
        out["findings"] = findings
    if data.get("independents") == "unknown":
        out["about"] += ". This population type is not measured: its independents are not listed (see --full)"
    return out


def cmd_buildable(args) -> int:
    from ..constraints.affordances import buildable
    ctx, gs, warns = _context(args)
    if ctx.commander(args.cnr) is None:
        raise CliError("NOT_OWN_COMMANDER", f"commander {args.cnr} is not one of your commanders", exit_code=3)
    data = buildable(ctx, args.cnr)
    rows = [{"order": o["order"], "what": (o.get("fort") or {}).get("name") or "", "gold": o["gold"]["amount"],
             "evidence": o["gold"]["evidence"], "status": o["status"] + ("" if o["ok"] else ":" + ",".join(b["code"] for b in o["blocked_by"]))}
            for o in data["options"]]
    emit("show.buildable", data, warnings=warns, game=gs.game_info(), pretty=args.pretty,
         pretty_text=f"commander {args.cnr} in province {(data['province'] or {}).get('id')}; gold {data['gold']}\n" +
                     _pretty_table(rows, ["order", "what", "gold", "evidence", "status"]))
    return 0


def _ritual_target(spell: int, rng) -> str | None:
    from ..constraints.knowledge import spells as K
    if rng is None:
        return None
    return "own" if K.attribute(spell, K.ATTR_OWN_TARGET) is not None else "any"


def _compact_castable(data: dict) -> dict:
    """Rituals as `columns` + `rows`; each blocking finding's message is given once under `blocked_by` (ai40: one
    `--all` list was 67k characters, 39k of it the same RITUAL_NEEDS_LAB text 79 times). `show castable <cnr>
    --spell N` gives one ritual in full, with the provinces it reaches."""
    letters ={"fire": "F", "air": "A", "water": "W", "earth": "E", "astral": "S", "death": "D", "nature": "N",
               "glamour": "G", "blood": "B", "holy": "H"}
    from ..constraints.rules.rituals import cord_spell
    blocked: dict[str, str] = {}
    rows = []
    risky = False
    for r in data["rituals"]:
        if cord_spell(r["spell"]["id"]):
            r = dict(r, status=r["status"] + " !")
            risky = True
        for b in r.get("blocked_by", []):
            blocked.setdefault(b["code"], b["message"])
        rows.append([r["spell"]["id"], r["spell"]["name"],
                     "".join(f"{letters.get(p['path'], p['path'])}{p['level']}" for p in r["paths"]),
                     f"{r['gems']['amount']} {letters.get(r['gems']['path'], r['gems']['path'])}" if r["gems"]["amount"] else "",
                     r["range"], _ritual_target(r["spell"]["id"], r["range"]), r.get("reach_count"), r["status"], ",".join(b["code"] for b in r.get("blocked_by", [])) or None])
    out = {k: v for k, v in data.items() if k != "rituals"}
    out.update({"columns": ["id", "name", "paths", "gems", "range", "target", "reach", "status", "blocked"], "rows": rows,
                "notes": {"target": "own: --province must be yours; any: --province needed, any province in range; "
                                    "empty: takes no target","gems": "the minimum; extra gems (`cast --gems N`) extend a limited-duration ritual and make a global "
                                  "enchantment harder to dispel",
                          "detail": "`dom show castable <cnr> --spell <id>` for one ritual in full"}})
    if risky:
        out["notes"]["!"] = "can leave the caster feeble minded (astral cord); not for the pretender or prophet"
    if blocked:
        out["blocked_by"] = blocked
    return out


def cmd_castable(args) -> int:
    from ..constraints.affordances import castable
    ctx, gs, warns = _context(args)
    if ctx.commander(args.cnr) is None:
        raise CliError("NOT_OWN_COMMANDER", f"commander {args.cnr} is not one of your commanders", exit_code=3)
    data = castable(ctx, args.cnr, spell=args.spell, include_blocked=args.all)
    rows = [{"id": r["spell"]["id"], "name": r["spell"]["name"], "gems": f"{r['gems']['amount']} {r['gems']['path']}",
             "range": r["range"] if r["range"] is not None else "", "reach": r.get("reach_count", ""),
             "status": r["status"] + ("" if r["ok"] else ":" + ",".join(b["code"] for b in r["blocked_by"]))} for r in data["rituals"]]
    if args.spell is None:
        data = _compact_castable(data)
    else:
        from ..staticdata.loader import STATIC
        descr = STATIC.spell_descr.get(args.spell)
        if descr and descr.get("details"):         # the game's one line of numbers; the full text: `dom static spell`
            data["details"] = descr["details"]
    emit("show.castable", data, warnings=warns, game=gs.game_info(), pretty=args.pretty,
         pretty_text=f"commander {args.cnr} in province {data['province']} (lab: {(data['lab'] or {}).get('value')}), magic {data['magic']}\n"
                     + _pretty_table(rows, ["id", "name", "gems", "range", "reach", "status"]))
    return 0


def cmd_brief(args) -> int:
    from ..report.brief import brief_warnings, build_brief, render_brief
    ctx, gs, warns = _context(args)
    prev = None
    if args.prev:
        prev_path = Path(args.prev)
        if not prev_path.exists():
            raise CliError("NO_PREV", f"previous turn file {prev_path} does not exist", exit_code=4)
        prev = load_game(prev_path)
        if prev.nation != gs.nation:
            raise CliError("PREV_OTHER_NATION", f"{prev_path} belongs to nation {prev.nation}, not {gs.nation}", exit_code=2)
    data = build_brief(gs, ctx.od, prev=prev, max_frontier=args.max_frontier, max_news=args.max_news)
    text = render_brief(data) if args.text or args.pretty else None
    emit("show.brief", {"text": text} if args.text else data,
         warnings=_news_warnings(gs) + brief_warnings(data) + warns, game=gs.game_info(),
         pretty=args.pretty, pretty_text=text)
    return 0


def register(sub) -> None:
    p = sub.add_parser("show", help="show the player's view of a turn")
    p.add_argument("--trn", help="path to a .trn file")
    p.add_argument("--game", help="game name under the save directory")
    p.add_argument("--nation-file", help="nation file stem when a game folder has several .trn files")
    s = p.add_subparsers(dest="show_cmd", required=True)
    s.add_parser("summary").set_defaults(func=cmd_summary)
    q = s.add_parser("brief", help="the turn at a glance: economy, nations, provinces, commanders, research, frontier, news, attention")
    q.add_argument("--prev", help="the previous turn's .trn of the same nation: adds provinces gained and lost, commanders "
                                  "new and gone, and last turn's scout reports where this turn has none")
    q.add_argument("--max-frontier", type=int, default=20, help="frontier provinces listed (default 20, threats first)")
    q.add_argument("--max-news", type=int, default=10, help="news lines listed (default 10)")
    q.add_argument("--text", action="store_true", help="the envelope's data is {\"text\": <the rendered brief>}, "
                                                       "a third of the JSON's size")
    q.set_defaults(func=cmd_brief)
    from .listing import add_paging
    q = s.add_parser("provinces", help="provinces as compact rows: owner, population, unrest, PD, dominion, resources, "
                                       "fort, temple, lab, population type, searched, terrain, neighbours")
    q.add_argument("--owned", action="store_true", help="only your provinces")
    q.add_argument("--owner", type=int, help="only this nation's provinces (0 = independents)")
    q.add_argument("--plane", type=int, help="only this plane (0 = the surface; `show connections` lists them)")
    q.add_argument("--ids", help="only these provinces, e.g. 12,20,46")
    add_paging(q)
    q.set_defaults(func=cmd_provinces)
    q = s.add_parser("province")
    q.add_argument("id", type=int)
    q.set_defaults(func=cmd_province)
    q = s.add_parser("summons", help="ritual summons we can cast or research, castable ones first; --mages for summoned mages")
    q.add_argument("--mages", action="store_true", help="only summons that have magic paths")
    q.add_argument("--path", help="only summoned mages that bring this path, e.g. D or death")
    q.add_argument("--all", action="store_true", help="also summons that need paths no mage of ours has")
    from .listing import add_paging
    add_paging(q, 40)
    q.set_defaults(func=cmd_summons)
    q = s.add_parser("bless", help="bless effects of your sacred units (or of a nation you have met): each effect, "
                     "incarnate ones on or off, who can bless")
    q.add_argument("--nation", type=int, help="another nation's bless, once known")
    q.add_argument("--all", action="store_true", help="every nation: god, state, bless known or not")
    q.set_defaults(func=cmd_bless)
    s.add_parser("thrones", help="Thrones of Ascension: province, level (points), owner, fort, who of ours can claim; "
                 "points needed to win and claimed").set_defaults(func=cmd_thrones)
    s.add_parser("connections", help="links between planes (cave entrances): a move crosses one like an ordinary border"
                 ).set_defaults(func=cmd_connections)
    q = s.add_parser("commanders", help="one short row per commander: cnr, type, name, paths, units led, items, gems, "
                                        "province, order, flags (pretender, prophet, dead, afflictions)")
    q.add_argument("--prov", help="only in these provinces, e.g. 46 or 46,50")
    q.add_argument("--cnr", help="only these commanders, e.g. 30,119")
    q.add_argument("--type", help="unit type: an id, or part of the name (`--type master`)")
    q.add_argument("--name", help="part of the commander's name")
    q.add_argument("--order", help="only commanders with this order (research, defend, move, cast_ritual ...)")
    q.add_argument("--mage", action="store_true", help="only mages (a non-holy path)")
    q.add_argument("--priest", action="store_true", help="only priests (a holy level)")
    q.add_argument("--path", help="only with this path at this level or more, e.g. D2, S1")
    q.add_argument("--leading", action="store_true", help="only commanders leading units")
    q.add_argument("--afflicted", action="store_true", help="only commanders with an affliction")
    q.add_argument("--all", action="store_true", help="include other nations' visible commanders")
    q.add_argument("--group", choices=["prov", "type", "order"], help="group the rows")
    q.add_argument("--summary", action="store_true", help="counts per province only: commanders, mages, priests, units")
    add_paging(q)
    q.set_defaults(func=cmd_commanders)
    q = s.add_parser("units", help="units grouped by province, commander, squad and type, with afflicted and diseased "
                                   "counts; your own units unless --foreign/--nation")
    q.add_argument("--prov", help="only in these provinces, e.g. 50 or 50,61")
    q.add_argument("--commander", type=int, help="only the units this commander leads")
    q.add_argument("--unled", action="store_true", help="only units outside any squad (garrison)")
    q.add_argument("--type", help="unit type: an id, or part of the name")
    q.add_argument("--afflicted", action="store_true", help="only groups with afflicted units")
    q.add_argument("--ids", action="store_true", help="add the unit ids (as ranges, e.g. 4822-4832)")
    q.add_argument("--foreign", action="store_true", help="other nations' (and independents') visible units instead")
    q.add_argument("--nation", type=int, help="one other nation's visible units (0 = independents)")
    add_paging(q, 200)
    q.set_defaults(func=cmd_units)
    s.add_parser("nations").set_defaults(func=cmd_nations)
    q = s.add_parser("commander", help="one commander in full: location, paths, afflictions, leadership (troops, magic, "
                                       "undead: max and used), research points, order, battle plan, items, gems, squads")
    q.add_argument("cnr", type=int)
    q.add_argument("--ids", action="store_true", help="add each squad's unit ids (as ranges)")
    q.add_argument("--raw", action="store_true", help="also the raw commander record as parsed")
    q.set_defaults(func=cmd_commander)
    q = s.add_parser("research", help="research per school: level, progress, cost of the next level, turns to it; "
                                      "the queue and this turn's researchers")
    q.add_argument("--spells", action="store_true", help="also count the known spells by school and path")
    q.set_defaults(func=cmd_research)
    q = s.add_parser("spells", help="known spells: counts, or with a filter the list (school, paths, battle or ritual, "
                                    "fatigue, gems, effect)")
    q.add_argument("--path", help="spells of a magic path: F, fire, or several (F,A)")
    q.add_argument("--school", help="a research school (a prefix is enough: evo, conj, thaum)")
    q.add_argument("--level", help="research level: 3, or a range 3-5")
    g = q.add_mutually_exclusive_group()
    g.add_argument("--battle", action="store_true", help="only battle spells")
    g.add_argument("--ritual", action="store_true", help="only rituals")
    q.add_argument("--kind", choices=["summon", "damage", "buff", "boost", "enchantment", "other"],
                   help="by what the spell does (boost: raises magic paths for the battle)")
    q.add_argument("--caster", type=int, metavar="CNR", help="what this commander can cast: first with its paths now (items included), then what +1 in a path opens")
    q.add_argument("--name", nargs="+", help="words of the name")
    q.add_argument("--next", action="store_true", help="spells not known yet that the next research level of each school "
                                                       "adds (or the levels given with --level)")
    q.add_argument("--all", action="store_true", help="every known spell")
    from .listing import add_paging
    add_paging(q, 60)
    q.set_defaults(func=cmd_spells)
    s.add_parser("treasury", help="gold and gems").set_defaults(func=cmd_treasury)
    s.add_parser("items", help="items in the lab and carried").set_defaults(func=cmd_items)
    s.add_parser("diplomacy", help="messages received from nations, relations, and the actions queued in the .2h").set_defaults(func=cmd_diplomacy)
    q = s.add_parser("messages", help="this turn's messages: events, battles, scouting, proclamations, other nations")
    q.add_argument("--kind", help="proclamation, event, commander, battle, scouting, research, ritual, retreat, site, diplomacy")
    q.add_argument("--province", type=int)
    q.add_argument("--full", action="store_true", help="every field of every message, scout reports included")
    q.set_defaults(func=cmd_messages)
    q = s.add_parser("scouting", help="scout reports: about how many enemy units stand in a province and of what kind")
    q.add_argument("--province", type=int)
    q.set_defaults(func=cmd_scouting)
    q = s.add_parser("battles", help="this turn's battles: where, who, how many started and survived, what stood out")
    q.add_argument("--no-setup", action="store_true", help="leave out what the replay data says about the armies")
    q.set_defaults(func=cmd_battles)
    q = s.add_parser("battle", help="one battle: every unit type with survivors and kills, the province defence, and both "
                                    "armies before the battle (commanders' paths, items, gems, scripts)")
    q.add_argument("index", type=int)
    q.add_argument("--text", action="store_true", help="the rendered text in data.text instead of the JSON structure (smaller)")
    q.add_argument("--no-setup", action="store_true", help="leave out what the replay data says about the armies")
    q.set_defaults(func=cmd_battle)
    s.add_parser("mercs", help="mercenary companies for hire: troops, price, who hired them").set_defaults(func=cmd_mercs)
    s.add_parser("enchantments", help="enchantments in effect that the turn file lists").set_defaults(func=cmd_enchantments)
    q = s.add_parser("recruitable", help="what a province can recruit now: price, commander points, and why not")
    q.add_argument("province", type=int)
    q.add_argument("--all", action="store_true", help="also list the nation's units this province cannot recruit, with the reason")
    q.add_argument("--full", action="store_true", help="every field per unit: evidence of the price, each finding in full")
    q.set_defaults(func=cmd_recruitable)
    q = s.add_parser("buildable", help="temple, laboratory and next fort for a commander's province: this nation's prices, and why not")
    q.add_argument("cnr", type=int)
    q.set_defaults(func=cmd_buildable)
    q = s.add_parser("castable", help="known rituals a commander can cast where it stands: gems, range, reach")
    q.add_argument("cnr", type=int)
    q.add_argument("--spell", type=int, help="one ritual in detail, with the list of provinces it reaches")
    q.add_argument("--all", action="store_true", help="also list rituals the commander cannot cast, with the reason")
    q.set_defaults(func=cmd_castable)
