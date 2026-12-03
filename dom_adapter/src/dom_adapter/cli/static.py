"""`dom static ...`: look up vanilla game data (units, items, spells, sites, nations)."""
from __future__ import annotations

from ..staticdata.datasets import on_switch
from ..staticdata.loader import STATIC
from .output import CliError, emit
from .show import _pretty_table

TABLES = {"unit": "units", "item": "items", "spell": "spells", "site": "sites", "nation": "nations", "merc": "mercenaries",
          "bless": "bless"}


def _rows(kind: str) -> dict:
    return getattr(STATIC, TABLES[kind])


def _norm_name(text) -> str:
    """A name as lookups compare it: case, extra spaces and a leading "The" do not count (foxgame: "Throne of Night"
    was NOT_FOUND, the site is "The Throne of Night")."""
    words = str(text or "").lower().split()
    if len(words) > 1 and words[0] == "the":
        words = words[1:]
    return " ".join(words)


def _closest(text: str, names: list[str], n: int = 5) -> list[str]:
    """Up to n names closest to `text` (difflib), compared without case and a leading "The"."""
    import difflib
    by = {}
    for name in names:
        by.setdefault(_norm_name(name), name)
    return [by[k] for k in difflib.get_close_matches(_norm_name(text), list(by), n=n, cutoff=0.5)]


def cmd_get(args) -> int:
    args.key = " ".join(args.key) if isinstance(args.key, list) else args.key
    rows = _rows(args.kind)
    try:
        key = int(args.key)
        r = rows.get(key)
    except ValueError:
        want = _norm_name(args.key)
        r = next((v for v in rows.values() if v.get("name", "").lower() == args.key.lower()), None) or \
            next((v for v in rows.values() if _norm_name(v.get("name")) == want), None)
        if r is None and args.kind == "merc":          # a company by its leader's name (ulm60 T65)
            r = next((v for v in rows.values() if _norm_name(v.get("bossname")) == want), None)
    if r is None:
        hits = _search(args.key, [args.kind])[:5]
        if len(hits) < 5:
            from ..staticdata.datasets import hidden
            seen = {h["id"] for h in hits}
            ids = {}
            for i, v in rows.items():
                if v.get("name") and i not in seen and not hidden(args.kind, i):
                    ids.setdefault(v["name"], i)
            hits += [{"id": ids[nm], "name": nm} for nm in _closest(args.key, list(ids), 5 - len(hits))]
        hint = ("did you mean: " + ", ".join(f"{h['id']} {h['name']}" for h in hits)) if hits else "try `dom static search`"
        raise CliError("NOT_FOUND", f"no {args.kind} {args.key!r}", hint=hint, exit_code=3)
    if args.raw:
        data = {k: v for k, v in r.items() if v not in ("", None)}
    else:
        from ..staticdata.decode import DECODERS
        data = DECODERS[args.kind](r)
        descr = {"spell": STATIC.spell_descr, "item": STATIC.item_descr, "unit": STATIC.unit_descr}.get(args.kind, {}).get(int(r["id"])) if args.kind in ("spell", "item", "unit") else None
        if args.kind == "nation" and isinstance(data, dict):     # a mod nation's own texts (only mod data sets have them)
            nd = STATIC.nation_descr.get(int(r["id"])) or {}
            if nd.get("summary"):
                data["summary"] = nd["summary"]
            if nd.get("descr"):
                data["description"] = nd["descr"]
        twins = [int(v["id"]) for v in rows.values() if r.get("name") and v.get("name") == r.get("name") and v is not r]
        if twins and isinstance(data, dict):        # weapon variants and population-specific types share a name
            data["same_name_ids"] = twins[:12]
        if descr:                                   # the game's own text; only on one record, never in lists
            data["description"] = descr["text"]
            if descr.get("details"):
                data["details"] = descr["details"]
        _mod_notes(args.kind, int(r["id"]), data)
        if args.kind == "spell" and isinstance(data, dict) and data.get("research_level") == 9:
            from ..model import research as RR
            school, _ = RR.spell_school(int(r["id"]))
            if school and school not in RR.NOT_RESTRICTED:     # E81: level 9 goes spell by spell
                data["research"] = (f"legendary: researched on its own once {school} is at 8, by its id in the queue "
                                    f"(`dom order research_queue {r['id']}`), {RR.cost(8)} points; the school name at "
                                    "8 learns nothing")
    emit("static.get", data, pretty=args.pretty, pretty_text="\n".join(f"{k}: {v}" for k, v in data.items()) + "\n")
    return 0


def _mod_notes(kind: str, eid: int, data: dict) -> None:
    """In a mod data set: which mod made or changed the entry, what the CLI cannot show, and whether it is hidden
    mod machinery. Nothing is added for vanilla data (plan 20)."""
    from ..staticdata import datasets
    ds = datasets.current()
    if ds.is_vanilla or not isinstance(data, dict):
        return
    prov = ds.provenance(kind, eid)
    if prov:
        data["mod"] = {"by": sorted({p["mod"] for p in prov}),
                       "new": "new" in ds.touched(kind, eid)}
        extra = ds.extras(kind, eid)
        if kind == "spell" and isinstance(extra.get("farsumcom"), int):
            uid = extra.pop("farsumcom")
            eff = data.get("effect") if isinstance(data.get("effect"), dict) else None
            if eff is not None:
                eff.setdefault("summons", {})["commander"] = {"unit": uid, "name": STATIC.unit_name(uid)}
        if kind == "nation":
            data["mod"].update(_nation_mod(extra))      # pops the fields it decodes
        if kind == "spell" and extra.get("notfornation") is not None:
            v = extra.pop("notfornation")
            data["mod"]["not_for"] = [STATIC.nation_name(int(x)) or x if isinstance(x, (int, float)) else x
                                      for x in (v if isinstance(v, list) else [v])]
        known = {k: f"{_fmt(v)}: {MOD_ABILITY_TEXT[k]}" for k, v in extra.items() if k in MOD_ABILITY_TEXT}
        if known:
            data["mod"]["abilities"] = known        # modding manual meaning; the CLI does not model them
        rest = {k: v for k, v in extra.items() if k not in MOD_ABILITY_TEXT}
        if rest:
            data["mod"]["not_decoded"] = rest
    if kind == "unit" and str(data.get("name") or "").lower().endswith("pretender information"):
        data["mod_note"] = ("NOT A UNIT: the mod's notes on this nation's pretenders, kept in the god list; the stats "
                            "mean nothing, the description is the text")
    why = ds.internal(kind, eid)
    if why:
        data["internal"] = why


# mod commands the compiler keeps aside (no vanilla column), with the modding manual's meaning (plan 21)
MOD_ABILITY_TEXT = {
    "monpresentrec": "recruitable only while a unit of this type or tag is in the recruiting province",
    "ownsmonrec": "recruitable only while the nation owns a unit of this type or tag",
    "addupkeep": "upkeep counted as if the unit cost this much more gold (negative: cheaper upkeep)",
    "reconst": "regenerates this % of hit points each turn, inanimate beings only (negative: loses them)",
    "statstorm": "can storm a fort although it cannot move",
    "statsiege": "takes part in sieges although it cannot move",
    "miscshape": "an object shape (cube, fountain, stone): no item slots but misc",
    "magicimmune": "research ignores Magic and Drain scales",
    "deserter": "% chance a month that this commander deserts",
    "restricteditem": "usable only by units with the matching #userestricteditem value",
    "userestricteditem": "can use items restricted with this #restricteditem value",
    "allrange": "every spell it casts has this much more range",
    "blesshp": "blessed troops get this many more hit points (a throne or site bless)",
    "decscale": "lowers this scale one step a turn, to -3/3 (the opposite of #incscale)",
    "montag": "member of this monster tag (a mod's group of units: recruit conditions, summons)",
    "farsumcom": "the commander that leads far-summoned units of this spell",
}


def _fmt(v) -> str:
    return "yes" if v is True else (", ".join(str(x) for x in v) if isinstance(v, list) else str(v))


def _search(text: str, kinds: list[str]) -> list[dict]:
    """Every word must occur in the name; exact and prefix matches first (`staticdata.loader.search_names`)."""
    from ..staticdata.loader import search_names
    from ..staticdata.datasets import hidden
    if not text.strip():        # every entry (the caller filters: `search --nation N` without words)
        hits = ((k, i, (r or {}).get("name")) for k in kinds for i, r in _rows(k).items())
    else:
        hits = ((k, i, n) for k in kinds for i, n in search_names(text, _rows(k)))
    out = [{"kind": k, "id": i, "name": n} for k, i, n in hits if not hidden(k, i) and n]
    words = text.lower().split()
    out.sort(key=lambda h: (h["name"].lower() != text.lower(), not h["name"].lower().startswith(words[0]) if words else 0,
                            len(h["name"]), h["id"]))
    return out


def _spell_nations() -> dict[int, set[int]]:
    import csv
    out: dict[int, set[int]] = {}
    with STATIC.path("attributes_by_spell.csv").open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            if r.get("attribute") == "278" and (r.get("raw_value") or "").lstrip("-").isdigit():
                out.setdefault(int(r["spell_number"]), set()).add(int(r["raw_value"]))
    return out


def _mod_unit(v) -> dict | str:
    """A mod's monster reference: a name, an id, or a negative id = a random unit of that #montag."""
    from ..staticdata import datasets
    if isinstance(v, (int, float)) and int(v) < 0:
        tag = -int(v)
        names = sorted({STATIC.unit_name(u) or str(u) for u, tags in datasets.montags().items() if tag in tags})
        return {"montag": tag, "one_of": names}
    if isinstance(v, (int, float)):
        return {"id": int(v), "name": STATIC.unit_name(int(v))}
    return str(v)


def _nation_mod(extra: dict) -> dict:
    """The mod's nation fields as text: start army, province defence (modding manual: units per 10 points of
    defence; negative ids are #montag groups), start terrain."""
    from ..staticdata import terrain as T
    out: dict = {}
    if any(k.startswith("start") for k in extra):
        army = {"commander": extra.pop("startcom", None), "scout": extra.pop("startscout", None)}
        for i in (1, 2):
            t, n = extra.pop(f"startunittype{i}", None), extra.pop(f"startunitnbrs{i}", None)
            if t is not None:
                army[f"squad{i}"] = {"unit": _mod_unit(t), "count": n if n is not None else 20}
        out["start_army"] = {k: (_mod_unit(v) if k in ("commander", "scout") and v is not None else v)
                             for k, v in army.items() if v is not None}
    pd = extra.pop("pd", None)
    if pd:
        rows, slot, last = [], {}, {}
        for cmd, v in pd:
            if cmd.startswith("defmult"):           # defmult1b goes with defunit1b, wherever it stands
                target = slot.get("defunit" + cmd[len("defmult"):])
                if target is not None:
                    target["per_10_defence"] = v
                continue
            if cmd in ("wallmult", "guardmult"):     # "from the previous #wallunit / #guardunit command"
                target = last.get(cmd[:-4])
                if target is not None:
                    target["per_10"] = v
                continue
            row = {"slot": cmd, "unit": _mod_unit(v)}
            slot[cmd] = row
            last[cmd[:-4] if cmd.endswith("unit") else cmd] = row
            rows.append(row)
        out["province_defence"] = rows
        out["province_defence_note"] = ("modding manual: defcom1 leads the defence; defunit1/1b appear in fort "
                                        "provinces (elsewhere from defence 20); defcom2 and defunit2/2b only in forts "
                                        "at defence 20+; wall and guard units defend the castle walls and gate")
    for key, word in (("likesterr", "prefers"), ("hatesterr", "avoids")):
        v = extra.pop(key, None)
        if isinstance(v, int):
            out[f"start_terrain_{word}"] = T.names(v) if v else []
    return out


def spell_barred(sid: int, nid: int | None) -> bool:
    """A mod's #notfornation keeps this nation from the spell (Hellenika: Tangle Vines, Web, Earth Grip ... for the
    immobile Karanaac). Vanilla has none."""
    from ..staticdata import datasets
    ds = datasets.current()
    if ds.is_vanilla or nid is None:
        return False
    v = ds.extras("spell", sid).get("notfornation")
    for x in (v if isinstance(v, list) else [v] if v is not None else []):
        if isinstance(x, (int, float)) and int(x) == nid:
            return True
        if isinstance(x, str) and (x.isdigit() and int(x) == nid or (STATIC.nation_name(nid) or "").lower() == x.lower()):
            return True
    return False


def _recruited_by() -> dict[int, set[int]]:
    global _RECRUITED_BY
    if _RECRUITED_BY is None:
        from ..constraints.knowledge.recruitment import national_units
        _RECRUITED_BY = {}
        for n in STATIC.nations:
            for u in national_units(n):
                _RECRUITED_BY.setdefault(u, set()).add(n)
    return _RECRUITED_BY


_RECRUITED_BY: dict[int, set[int]] | None = None


@on_switch
def _reset_recruited_by() -> None:
    global _RECRUITED_BY
    _RECRUITED_BY = None


def _for_nation(hit: dict, nid: int, spell_nations: dict) -> bool:
    """Units: not another nation's recruit (the nation's own, independents, summons). Items and spells: open to
    every nation or restricted to this one."""
    if hit["kind"] == "unit":
        return not (_recruited_by().get(hit["id"], set()) - {nid})
    if hit["kind"] == "item":
        r = STATIC.items.get(hit["id"]) or {}
        rest = {int(r[k]) for k in (f"restricted{i}" for i in range(1, 7)) if (r.get(k) or "").isdigit() and int(r[k])}
        return not rest or nid in rest
    if hit["kind"] == "spell":
        rest = spell_nations.get(hit["id"])
        return (not rest or nid in rest) and not spell_barred(hit["id"], nid)
    return True


def _national(hit: dict, nid: int, spell_nations: dict) -> bool:
    """An entry that belongs to this nation: its recruit, or a spell or item restricted to it."""
    if hit["kind"] == "unit":
        return nid in _recruited_by().get(hit["id"], set())
    if hit["kind"] == "item":
        r = STATIC.items.get(hit["id"]) or {}
        return nid in {int(r[k]) for k in (f"restricted{i}" for i in range(1, 7)) if (r.get(k) or "").isdigit()}
    if hit["kind"] == "spell":
        return nid in (spell_nations.get(hit["id"]) or set())
    return False


def cmd_search(args) -> int:
    args.text = " ".join(args.text) if isinstance(args.text, list) else args.text
    if not args.text and args.nation is None:
        raise CliError("USAGE", "give words to search for, or --nation N for that nation's own entries", exit_code=2)
    kinds = [args.kind] if args.kind else list(TABLES)
    out = _search(args.text, kinds)
    if args.nation is not None:
        sn = _spell_nations()
        keep = _national if not args.text else _for_nation     # no words: the national ones (hellenika_test2 T1)
        out = [h for h in out if keep(h, args.nation, sn)]
    total = len(out)
    out = out[:args.limit]
    emit("static.search", out, warnings=[{"code": "TRUNCATED", "message": f"{total} matches, showing {len(out)}", "hint": "add words or --kind"}] if total > len(out) else None,
         pretty=args.pretty, pretty_text=_pretty_table(out, ["kind", "id", "name"]))
    return 0


def _item_column(text: str) -> str:
    """`--gives`: an item data column, without case; underscores, dashes and spaces do not count. On a miss: the columns
    that hold a word of it, then the closest by spelling, five at most (foxgame: `--gives ritual_range_bonus`)."""
    import difflib
    cols = [k for k in next(iter(STATIC.items.values())) if not k.startswith("#")]
    squash = lambda s: "".join(ch for ch in s.lower() if ch.isalnum())     # noqa: E731
    by = {squash(c): c for c in cols}
    if squash(text) in by:
        return by[squash(text)]
    if squash(text) == "ritualrangebonus":       # `static item` shows the per-path range columns under this name
        ranges = [c for c in cols if c.endswith("range")]
        raise CliError("NO_SUCH_ABILITY", f"no item column {text!r}: `ritual_range_bonus` in `static item` is one "
                       "column per path", hint="--gives one of " + ", ".join(ranges), exit_code=2)
    # the unit ability labels name many of the same columns ("firerange": Fire Ritual Range)
    label = {g["key"]: g["label"] for g in STATIC.abilities.values() if g.get("key") in cols and g.get("label")}
    words = [w for w in text.lower().replace("-", "_").replace(" ", "_").split("_") if len(w) >= 3]
    hits = lambda c: sum(1 for w in words if w in c.lower() or w in label.get(c, "").lower())     # noqa: E731
    near = [c for c in cols if hits(c)]
    near.sort(key=lambda c: (-hits(c), -difflib.SequenceMatcher(None, squash(text), c.lower()).ratio()))
    near += [by[k] for k in difflib.get_close_matches(squash(text), list(by), n=5, cutoff=0.5) if by[k] not in near]
    raise CliError("NO_SUCH_ABILITY", f"no item column {text!r}",
                   hint=("closest columns: " + ", ".join(c + (f" ({label[c]})" if c in label else "") for c in near[:5]))
                   if near else
                   "columns such as waterbreathing, giftofwater, airbr, fixforge, fireres ...; `dom static item <id> "
                   "--raw` shows an item's columns", exit_code=2)


def cmd_items(args) -> int:
    """Items by construction level and path: what a forger can make."""
    from ..staticdata.decode import decode_item
    from .listing import emit_rows
    want = None
    if args.path:
        letters = "".join(ch for ch in args.path if ch.isalpha()).upper()
        lvl = "".join(ch for ch in args.path if ch.isdigit())
        want = (letters[:1], int(lvl) if lvl else None)
    rows = []
    boost = None
    if args.boosts:
        boost = {"ASTRAL": "S"}.get(args.boosts.upper(), args.boosts[:1].upper())
        if boost not in "FAWESDNGBH":
            raise CliError("USAGE", f"--boosts takes a path letter (F A W E S D N G B H), not {args.boosts!r}", exit_code=2)
    if args.gives:
        args.gives = _item_column(args.gives)
    for iid, r in sorted(STATIC.items.items()):
        d = decode_item(r)
        if args.const is not None and d["construction_level"] > args.const:
            continue
        if want:
            main = (r.get("mainpath") or "").strip(), int(r.get("mainlevel") or 0)
            sec = (r.get("secondarypath") or "").strip(), int(r.get("secondarylevel") or 0)
            if not any(p == want[0] and (want[1] is None or lv <= want[1]) for p, lv in (main, sec) if lv):
                continue
        if args.type and args.type.lower() not in str(d["type"]).lower():
            continue
        if args.gives and (r.get(args.gives) or "0") in ("", "0"):
            continue
        if boost and (r.get(boost) or "0") in ("", "0"):
            continue
        if args.nation is not None and not _for_nation({"kind": "item", "id": iid}, args.nation, {}):
            continue
        paths = "".join(f"{(p['path'][:1].upper() if p['path'] != 'astral' else 'S')}{p['level']}" for p in d["paths"])
        gems = " ".join(f"{n} {k}" for k, n in (d.get("forge_gems") or {}).items())
        from ..constraints.rules.forge import restricted_to
        nats = restricted_to(r)
        name = d["name"] + (f" [{', '.join(dict.fromkeys(STATIC.nation_name(n) or str(n) for n in sorted(nats)))} only]" if nats else "")
        rows.append([iid, name, d["type"], d["construction_level"], paths, gems])
    rows.sort(key=lambda x: (x[3], x[4], x[1]))
    emit_rows("static.items", ["id", "name", "type", "const", "paths", "gems"], rows, args,
              extra={"note": "--const N: construction level N or lower; --path E2: needs earth 2 or less (main or "
                             "second path); `dom static item <id>` for the effects"})
    return 0


def cmd_ability(args) -> int:
    """One unit ability explained: the game's name, what its value means, and which units have it."""
    from ..staticdata.decode import is_ability_column
    text = " ".join(args.key).lower()
    gl = STATIC.abilities
    hits = [g for g in gl.values() if g["fmt"] != "hide" and text in (g["key"].lower(), g["label"].lower())]
    if not hits:
        hits = [g for g in gl.values() if g["fmt"] != "hide" and all(w in g["label"].lower() for w in text.split())]
    if not hits:
        near = _closest(text, [g["label"] for g in gl.values() if g["fmt"] != "hide"])
        raise CliError("NOT_FOUND", f"no ability {text!r}",
                       hint=("did you mean: " + ", ".join(near)) if near else "use a word of the label shown by `dom static unit`",
                       exit_code=3)
    out = []
    nat = None
    if args.nation is not None:
        nat = {u for ids in STATIC.nation_recruits(args.nation).values() for u in ids}
    for g in hits[:args.limit]:
        if g["key"] == "mindless":
            have = [(i, r) for i, r in STATIC.units.items() if r.get("mor") == "50"]
        else:
            have = [(i, r) for i, r in STATIC.units.items() if is_ability_column(g["key"]) and r.get(g["key"]) not in (None, "", "0")]
        if nat is not None:
            have = [(i, r) for i, r in have if i in nat]
        values = sorted({r.get(g["key"]) for _, r in have} - {None}, key=lambda v: (len(v), v))
        d = {"ability": g["label"], "key": g["key"], "note": g["note"] or None, "units_with_it": len(have),
             "examples": [f"{r.get('name')} ({i})" for i, r in have[:5]]}
        if nat is not None:       # the nation's own: all of them, with the value
            d["units"] = [f"{r.get('name')} ({i})" + ("" if g["fmt"] == "flag" else f" {r.get(g['key'])}") for i, r in have]
            del d["examples"]
        if g["fmt"] not in ("flag", "unit", "spell", "item") and g["key"] != "mindless":
            d["values"] = values[:12]
        out.append(d)
    data = out[0] if len(out) == 1 else out
    emit("static.ability", data, pretty=args.pretty,
         pretty_text="".join(f"{d['ability']}: {d['note'] or '(no note)'} [{d['units_with_it']} units]\n" for d in out))
    return 0


def cmd_bless(args) -> int:
    """Bless effects: the list (filters), or one effect with the game's text."""
    from ..staticdata.decode import bless_flags, bless_needs, bless_short
    from .listing import emit_rows
    if args.key:
        args.kind, args.raw = "bless", False
        return cmd_get(args)
    path = (args.path or "")[:1].upper()
    if path == "A" and (args.path or "").lower().startswith("as"):
        path = "S"
    if path and path not in "FAWESDNGB":
        raise CliError("USAGE", f"--path takes a path letter (F A W E S D N G B), not {args.path!r}", exit_code=2)
    rows = []
    for i, r in sorted(STATIC.bless.items()):
        if i == 0:
            continue
        if path and path not in (r["path0"], r["path1"]):
            continue
        if args.max_cost is not None and int(r["cost"]) > args.max_cost:
            continue
        if args.incarnate is not None and (r["incarnate"] == "1") != args.incarnate:
            continue
        rows.append([i, r["name"], bless_needs(r), int(r["cost"]), r["scales"], bless_flags(r), bless_short(r)])
    rows.sort(key=lambda x: ("FAWESDNGB".index(x[2][0]), x[3], x[0]))
    cols = ["id", "name", "needs", "cost", "scale", "flags", "effect"]
    if not path and args.max_cost is None and args.incarnate is None:      # the whole table: no texts (size)
        cols, rows = cols[:-1], [r[:-1] for r in rows]
    emit_rows("static.bless", cols, rows, args,
              extra={"note": "needs = pretender path levels; cost = bless points (a pretender has one per path level "
                             "above 1). incarnate = only while the god is awake and alive; passive = always on, no "
                             "blessing needed; stackable = can be taken several times. Every blessed unit also gets "
                             "+1 morale. A filter (--path, --max-cost, --incarnate, --always) adds the effect column; "
                             "`dom static bless <name>` has the full text"})
    return 0


def cmd_recruits(args) -> int:
    from ..staticdata.decode import decode_nation
    row = STATIC.nations.get(args.nation)
    if row is None:
        raise CliError("NOT_FOUND", f"no nation {args.nation}", exit_code=3)
    data = decode_nation(row)
    text = ""
    for bucket, units in data["recruits"].items():
        text += f"{bucket}:\n" + _pretty_table(units, ["id", "name", "where", "rec"] if bucket == "manual_only" else ["id", "name", "sacred", "priest"])
    emit("static.recruits", data, pretty=args.pretty, pretty_text=text or "(nothing listed)\n")
    return 0


def register(sub) -> None:
    p = sub.add_parser("static", help="vanilla game data lookups")
    s = p.add_subparsers(dest="static_cmd", required=True)
    for kind in TABLES:
        if kind == "bless":
            continue
        q = s.add_parser(kind, help=f"show one {kind} by id or exact name, decoded (names, costs, paths)")
        q.add_argument("key", nargs="+", help="id, or the exact name (several words need no quotes)")
        q.add_argument("--raw", action="store_true", help="the raw data row instead of the decoded view")
        q.set_defaults(func=cmd_get, kind=kind)
    q = s.add_parser("ability", help="explain a unit ability from `static unit` (Exhaustion, Poison Barbs ...)")
    q.add_argument("key", nargs="+", help="the ability's label or a word of it (no quotes needed)")
    q.add_argument("--limit", type=int, default=8)
    q.add_argument("--nation", type=int, help="only the units this nation recruits, all listed with their value")
    q.set_defaults(func=cmd_ability)
    q = s.add_parser("search", help="find ids by name: every word must occur in the name")
    q.add_argument("text", nargs="*", help="words that must all occur in the name (no quotes needed); none with "
                   "--nation: the nation's own entries (its recruits, national spells and items)")
    q.add_argument("--kind", choices=list(TABLES))
    q.add_argument("--nation", type=int, help="only this nation's units, and the items and spells it may use")
    q.add_argument("--limit", type=int, default=30)
    q.set_defaults(func=cmd_search)
    q = s.add_parser("items", help="items by construction level, path and type: what can be forged")
    q.add_argument("--const", type=int, help="construction level N or lower")
    q.add_argument("--path", help="a path letter with an optional level, e.g. E or E2 (a level or lower)")
    q.add_argument("--type", help="part of the item type: boots, helm, misc, 1-h, armor ...")
    q.add_argument("--gives", help="only items with this ability column: waterbreathing (the wearer), giftofwater (troops, "
                   "size points), airbr, fixforge ...")
    q.add_argument("--boosts", metavar="PATH", help="only items that raise this magic path of the bearer: a path letter, e.g. D")
    q.add_argument("--nation", type=int, help="leave out other nations' national items (your nation id: `dom show summary`)")
    from .listing import add_paging
    add_paging(q, 50)
    q.set_defaults(func=cmd_items)
    q = s.add_parser("bless", help="bless effects a pretender design can give: list with filters, or one by name or id")
    q.add_argument("key", nargs="*", help="an effect's id or exact name (no quotes needed); none = the list")
    q.add_argument("--path", help="only effects that need this path: a letter, e.g. N")
    q.add_argument("--max-cost", type=int, help="only effects that cost this many bless points or fewer")
    g = q.add_mutually_exclusive_group()
    g.add_argument("--incarnate", dest="incarnate", action="store_true", default=None, help="only incarnate effects")
    g.add_argument("--always", dest="incarnate", action="store_false", help="only effects that work without the god")
    add_paging(q, 100)
    q.set_defaults(func=cmd_bless)
    q = s.add_parser("recruits", help="national commander and troop types of a nation")
    q.add_argument("nation", type=int)
    q.set_defaults(func=cmd_recruits)
