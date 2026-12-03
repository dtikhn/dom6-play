"""`dom pretender ...`: pretender design, no game needed (plans/17 part B)."""
from __future__ import annotations

from pathlib import Path

from .. import pretender as PR
from ..staticdata.loader import STATIC
from .output import CliError, emit


def argparse_suppress():
    import argparse
    return argparse.SUPPRESS


def _nation(text) -> int:
    """--nation as an id, a file name (mid_ulm), 'MA Ulm', or a name only one era has."""
    nid, cands = PR.find_nation(text)
    if nid is None:
        era = {"1": "EA", "2": "MA", "3": "LA"}
        hint = ("several: " + ", ".join(f"{c} {era.get(STATIC.nations[c].get('era'), '?')} {STATIC.nations[c]['name']}" for c in cands)
                if cands else "`dom static search <name> --kind nation`")
        raise CliError("NOT_FOUND", f"no nation {text!r}", hint=hint, exit_code=3)
    return nid


def _paths(text: str) -> dict[str, int]:
    """'S3D4 N4' -> {'S': 3, 'D': 4, 'N': 4}."""
    import re
    out = {}
    for p, v in re.findall(r"([A-Za-z])\s*(\d+)", text or ""):
        if p.upper() not in PR.PATHS:
            raise CliError("USAGE", f"no magic path {p!r}; paths are F A W E S D N G B", exit_code=2)
        out[p.upper()] = int(v)
    return out


def cmd_show(args) -> int:
    path = Path(args.file)
    if not path.exists():
        raise CliError("NOT_FOUND", f"no file {path}", exit_code=3)
    try:
        d = PR.describe(PR.read_design(path))
    except ValueError as e:
        raise CliError("NOT_A_PRETENDER", str(e), exit_code=2) from e
    d["password_set"] = PR.password_set(path.read_bytes())
    p = d["points"]
    text = (f"{d['god']} of {d['nation']['name']}: {d['form'].get('name')} ({d['form']['id']}), {d['awake']}\n"
            f"paths {d['paths']} | dominion {d['dominion']} | {d['scales']}\n"
            + "".join(f"  {e['count']}x {e['name']} ({e.get('needs')}){' [incarnate]' if e.get('incarnate') else ''}: {e.get('effect')}\n"
                      for e in d["bless"])
            + f"points: {p['budget']} {p['awakening']}, magic {p['magic']}, dominion {p['dominion']}, scales {p['scales']:+d} "
              f"=> {p['left_for_form']} left for the form; bless points {p['bless_points']}\n")
    emit("pretender.show", d, pretty=args.pretty, pretty_text=text)
    return 0


def cmd_options(args) -> int:
    from .listing import emit_rows
    args.nation = _nation(args.nation)
    rules = PR.nation_rules(args.nation)
    rows = []
    for uid in PR.form_ids(args.nation):
        f = PR.form(uid, args.nation)
        note = ", ".join(f.get("traits") or [])
        if f.get("scale_limits"):
            note += ("; " if note else "") + "scales " + ", ".join(f"{k} {v:+d}" for k, v in f["scale_limits"].items())
        if f.get("min_prison"):
            note += ("; " if note else "") + f"at least {f['min_prison']}"
        rows.append([uid, f["name"], f["cost"] if f["cost"] is not None else "?", f["cheaper_by"] or "",
                     f["new_path_cost"], f["start_dominion"], f["paths"], f["hp"], note])
    rows.sort(key=lambda r: (r[4], r[1] or ""))
    extra = {"nation": STATIC.nation_name(args.nation), "budget": PR.BUDGET,
             "awakening": "awake +0, dormant +150 (arrives after about a year), imprisoned +350 (about three years)",
             "prices": "a path level above the form's own: 8 for the first, 16 for the second, 24 ...; a new path: "
                       "new_path, then 16, 24 ...; dominion above the form's start: 7, 14, 21 ...; a scale step 40 "
                       "(the bad side gives 40), usually two steps each way; temperature gives points only away from "
                       "the nation's preferred value, three steps at most",
             "nation_rules": {k: v for k, v in rules.items() if k in ("scale_limits", "prefers", "bless_points", "other", "dominion", "priests")} or None,
             "bless": "one bless point per path level above 1 (plus the nation's bonus); `dom pretender bless --paths E6S4`",
             "sacred": PR.sacred_summary(args.nation),
             "note": "cost ? = the form's price is not known yet: pick another form or read it on the design screen; "
                     "`dom static unit <id>` "
                     "has a form's or a sacred unit's stats; " + PR.EVIDENCE}
    emit_rows("pretender.options", ["id", "form", "cost", "cheaper_by", "new_path", "start_dom", "paths", "hp", "notes"],
              rows, args, extra=extra)
    return 0


def cmd_sacred(args) -> int:
    """Where a nation's sacred units come from: recruits, summons with their research level, free arrivals."""
    from .listing import emit_rows
    args.nation = _nation(args.nation)
    rows = []
    for r in PR.sacred_sources(args.nation, any_nation=args.any_nation):
        if r.get("priest") and r["kind"] == "commander" and r["source"] == "recruit" and not args.priests:
            continue
        if r["source"] == "recruit":
            how, school, needs = r["where"], "", (f"holy cost {r['holy_cost']}" if r.get("holy_cost") else "")
        elif r["source"] == "free":
            how, school, needs = f"{r['how']} ({r['by']})", "", ""
        else:
            how = r["spell"] + ("" if r.get("national") else " (any nation)") + (f" ({r['note']})" if r.get("note") else "")
            school, needs = r["school"], r["needs"] + (f", {r['gems']}" if r.get("gems") else "")
        rows.append([r["id"], r["unit"] + (f" (priest H{r['priest']})" if r.get("priest") else ""), r["kind"], r["source"],
                     how, school, needs, r.get("count", "")])
    emit_rows("pretender.sacred", ["id", "unit", "kind", "source", "where_or_spell", "school", "needs", "n"], rows, args,
              extra={"nation": STATIC.nation_name(args.nation),
                     "nation_dominion": PR.nation_rules(args.nation).get("dominion"),
                     "nation_priests": PR.nation_rules(args.nation).get("priests"),
                     "note": "sacred units get the bless. source: recruit (every fort, capital only, a terrain, hero), summon "
                             "(ritual; `school` = the research level that opens it, `needs` = caster paths and gems, n = "
                             "units per casting), battle summon (lasts one battle), free (arrives without an order). "
                             "--priests adds the recruitable priests, --any-nation the sacred summons every nation has. "
                             "Units a nation's dominion or its priests raise for free (nation_dominion, nation_priests: the "
                             "game manual's words) are not in the tables: look for sacred ones with `dom static search`. "
                             "`dom static unit <id>` for a unit's stats"})
    return 0


def cmd_bless(args) -> int:
    """What a set of pretender paths can buy."""
    from ..staticdata.decode import bless_flags, bless_needs, bless_short
    from .listing import emit_rows
    paths = _paths(args.paths)
    if not paths:
        raise CliError("USAGE", "--paths takes path levels, e.g. E6S4", exit_code=2)
    if args.nation is not None:
        args.nation = _nation(args.nation)
    points = PR.bless_points(paths, args.nation)
    rows = []
    for i, r in sorted(STATIC.bless.items()):
        if i == 0:
            continue
        need = [(r["path0"], int(r["level0"]))] + ([(r["path1"], int(r["level1"]))] if r["path1"] else [])
        if all(paths.get(p, 0) >= lv for p, lv in need) and int(r["cost"]) <= points:
            rows.append([i, r["name"], bless_needs(r), int(r["cost"]), r["scales"], bless_flags(r), bless_short(r)])
    rows.sort(key=lambda x: (PR.PATHS.index(x[2][0]), x[3], x[0]))
    emit_rows("pretender.bless", ["id", "name", "needs", "cost", "scale", "flags", "effect"], rows, args,
              extra={"paths": "".join(f"{p}{v}" for p, v in paths.items()), "bless_points": points,
                     "note": "effects these paths allow and the points can pay; `scale` = the dominion scale the design "
                             "must also have; incarnate = only while the god is awake and alive, so a dormant or "
                             "imprisoned god gives those later; stackable effects can be taken several times"})
    return 0


def _design(args) -> dict:
    """A design from --file (JSON as `pretender check` prints under design_json, or a pretender .2h) or from flags."""
    import json
    if args.file:
        path = Path(args.file)
        if not path.exists():
            raise CliError("NOT_FOUND", f"no file {path}", exit_code=3)
        if path.suffix.lower() == ".json":
            d = json.loads(path.read_text(encoding="utf-8"))
            d["paths"] = _paths(d["paths"]) if isinstance(d.get("paths"), str) else d.get("paths") or {}
            d["scales"] = PR.parse_scales(d["scales"]) if isinstance(d.get("scales"), str) else d.get("scales") or {}
            d["awake"] = PR.AWAKE_CODES.get(d.get("awake"), d.get("awake") or 0)
            if isinstance(d.get("bless"), str):
                d["bless"], bad = PR.parse_bless(d["bless"])
                if bad:
                    raise CliError("NO_SUCH_BLESS", f"no bless effect {bad}", hint="`dom static bless`", exit_code=2)
            d.setdefault("name", "")
            return d
        try:
            return PR.read_design(path)
        except ValueError as e:
            raise CliError("NOT_A_PRETENDER", str(e), exit_code=2) from e
    if args.nation is None or args.form is None:
        raise CliError("USAGE", "give --file, or --nation and --form with --paths, --dominion, --scales, --awake, --bless",
                       exit_code=2)
    args.nation = _nation(args.nation)
    form = args.form
    if not str(form).isdigit():
        hits = [u for u in PR.form_ids(args.nation) if (STATIC.unit_name(u) or "").lower() == str(form).lower()]
        if len(hits) != 1:
            raise CliError("NOT_FOUND", f"no form named {form!r} for this nation (or several): use the id from "
                                        "`dom pretender options`", exit_code=3)
        form = hits[0]
    try:
        scales = PR.parse_scales(args.scales)
    except ValueError as e:
        raise CliError("USAGE", str(e), exit_code=2) from e
    bless, bad = PR.parse_bless(args.bless)
    if bad:
        raise CliError("NO_SUCH_BLESS", f"no bless effect {bad}", hint="names from `dom static bless`; counts as '2x Resilient'",
                       exit_code=2)
    start = PR.form(int(form), args.nation)["start_dominion"] if int(form) in STATIC.units else 1
    return {"nation": args.nation, "form": int(form), "name": args.name or "", "paths": _paths(args.paths),
            "dominion": args.dominion if args.dominion is not None else start, "scales": scales,
            "awake": PR.AWAKE_CODES[args.awake], "bless": bless}


def cmd_check(args) -> int:
    from ..model.scales import scales_text
    from ..report.bless import names
    d = _design(args)
    res = PR.check(d)
    if "design" in res:
        dd = res["design"]
        res["design_json"] = {"nation": d["nation"], "form": d["form"], "name": d.get("name") or "", "paths": dd["paths"],
                              "dominion": d["dominion"], "scales": scales_text(d["scales"]), "awake": dd["awake"],
                              "bless": names(d["bless"])}
    text = ("OK\n" if res["ok"] else "NOT LEGAL\n") + "".join(f"error {e['code']}: {e['message']}\n" for e in res["errors"]) \
        + "".join(f"note: {n}\n" for n in res["notes"])
    if "design" in res:
        p = res["design"]["points"]
        text += (f"points: {p['budget']} {p['awakening']}, magic {p['magic']} ({', '.join(p['magic_detail'])}), dominion "
                 f"{p['dominion']} ({p['dominion_detail']}), scales {p['scales']:+d}, form {p['form_cost']} => "
                 f"{p.get('points_left', '?')} left; bless points {p['bless_points']}\n")
    emit("pretender.check", res, pretty=args.pretty, pretty_text=text)
    return 0


def _password(args) -> str | None:
    try:
        return PR.read_password_source(getattr(args, "password_env", None), getattr(args, "password_file", None))
    except (ValueError, OSError) as e:
        raise CliError("BAD_PASSWORD", str(e), hint="--password-env NAME reads it from that environment variable, "
                                                    "--password-file PATH from the file's first line", exit_code=2) from e


def cmd_password(args) -> int:
    """Set or clear the password of a pretender file. The password is never printed."""
    path = Path(args.file)
    if not path.exists():
        raise CliError("NOT_FOUND", f"no file {path}", exit_code=3)
    data = path.read_bytes()
    try:
        PR.read_design(path)
    except ValueError as e:
        raise CliError("NOT_A_PRETENDER", str(e), exit_code=2) from e
    if args.clear:
        new = PR.set_password(data, "")
    else:
        pw = _password(args)
        if pw is None:
            emit("pretender.password", {"file": str(path), "password_set": PR.password_set(data), "changed": False},
                 pretty=args.pretty, pretty_text=f"{path}: password {'set' if PR.password_set(data) else 'not set'}\n")
            return 0
        new = PR.set_password(data, pw)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(new)
    tmp.replace(path)
    emit("pretender.password", {"file": str(path), "password_set": PR.password_set(new), "changed": new != data},
         pretty=args.pretty, pretty_text=f"{path}: password {'set' if PR.password_set(new) else 'cleared'}\n")
    return 0


def cmd_build(args) -> int:
    """Check a design and write its pretender file."""
    import json
    d = _design(args)
    res = PR.check(d)
    if not res["ok"]:
        raise CliError("DESIGN_NOT_LEGAL", "; ".join(e["message"] for e in res["errors"]),
                       hint="`dom pretender check` with the same arguments shows the breakdown", exit_code=4)
    design = {**d, "paths": PR.read_paths(res["design"]["paths"])}
    out = Path(args.out)
    if out.suffix.lower() != ".2h":
        raise CliError("USAGE", "--out must be a .2h file, e.g. mid_ulm_7.2h", exit_code=2)
    try:
        data = PR.build_file(design)
    except ValueError as e:
        raise CliError("NO_TEMPLATE", str(e), exit_code=4) from e
    pw = _password(args)
    if pw is not None:
        data = PR.set_password(data, pw)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data)
    back = PR.describe(PR.read_design(out))
    out.with_suffix(".json").write_text(json.dumps({"nation": d["nation"], "form": d["form"], "name": d.get("name") or "",
                                                    "paths": back["paths"], "dominion": back["dominion"],
                                                    "scales": back["scales"], "awake": back["awake"],
                                                    "bless": ", ".join((f"{e['count']}x " if e["count"] > 1 else "") + e["name"]
                                                                       for e in back["bless"])}, indent=1), encoding="utf-8")
    emit("pretender.build", {"file": str(out), "bytes": len(data), "design": back, "notes": res["notes"],
                             "password_set": PR.password_set(data)}, pretty=args.pretty,
         pretty_text=f"wrote {out} ({len(data)} bytes); points left {back['points'].get('points_left')}\n")
    return 0


def register(sub) -> None:
    from .listing import add_paging
    p = sub.add_parser("pretender", help="pretender design: a nation's forms and rules, what paths buy, read a pretender file")
    s = p.add_subparsers(dest="pretender_cmd", required=True)
    q = s.add_parser("options", help="the physical forms a nation can pick, with the design rules and prices")
    q.add_argument("--nation", required=True, help="id, file name (mid_ulm) or 'MA Ulm'")
    add_paging(q, 150)
    q.set_defaults(func=cmd_options)
    q = s.add_parser("sacred", help="where a nation's sacred units come from: recruits (every fort, capital only), "
                     "summons with their research level, free arrivals")
    q.add_argument("--nation", required=True, help="id, file name (mid_ulm) or 'MA Ulm'")
    q.add_argument("--priests", action="store_true", help="also the recruitable priests (they are sacred and cast the blessing)")
    q.add_argument("--any-nation", action="store_true", help="also the sacred summons open to every nation")
    add_paging(q, 80)
    q.set_defaults(func=cmd_sacred)
    q = s.add_parser("bless", help="bless points of a set of paths and the effects they can buy")
    q.add_argument("--paths", required=True, help="pretender path levels, e.g. E6S4 or 'S3 D4 N4'")
    q.add_argument("--nation", help="adds the nation's extra bless points (id, mid_ulm or 'MA Ulm')")
    add_paging(q, 100)
    q.set_defaults(func=cmd_bless)
    q = s.add_parser("check", help="price a design and say whether it is legal: budget, scale limits, bless requirements")
    q.add_argument("--file", help="a design as JSON (the `design_json` this command prints) or a pretender .2h")
    q.add_argument("--nation", help="id, file name (mid_ulm) or 'MA Ulm'")
    q.add_argument("--form", help="the form's id (or exact name) from `pretender options`")
    q.add_argument("--paths", default="", help="final path levels, e.g. S3D3N3G2B3 (the form's own paths are kept)")
    q.add_argument("--dominion", type=int, help="dominion strength 1-10 (default: the form's start)")
    q.add_argument("--scales", default="", help="e.g. 'Order 2, Sloth 1, Heat 3, Misfortune 2' (left out = 0)")
    q.add_argument("--awake", choices=list(PR.AWAKE_CODES), default="awake")
    q.add_argument("--bless", default="", help="effects by name, e.g. 'Undying, 2x Resilient, Poison Resistance'")
    q.add_argument("--name", help="the god's name")
    q.add_argument("--out", help=argparse_suppress())
    q.set_defaults(func=cmd_check)
    b = s.add_parser("build", parents=[q], add_help=False, conflict_handler="resolve",
                     help="check a design and write its pretender .2h (same arguments as check, plus --out)")
    b.add_argument("--out", required=True, help="the file to write, e.g. <save>/newlords/mid_ulm_7.2h")
    b.add_argument("--password-env", metavar="NAME", help="protect the pretender with the password in this environment "
                   "variable (needed on a game server: without one anybody can open the position)")
    b.add_argument("--password-file", metavar="PATH", help="the same, from the first line of a file")
    b.set_defaults(func=cmd_build)
    q = s.add_parser("show", help="a pretender file as a design: form, paths, dominion, scales, bless, points")
    q.add_argument("file", help="path to a pretender .2h (savedgames/newlords/<era>_<nation>_N.2h)")
    q.set_defaults(func=cmd_show)
    q = s.add_parser("password", help="set, clear or check the password of a pretender file (it is never printed)")
    q.add_argument("file", help="path to a pretender .2h")
    q.add_argument("--password-env", metavar="NAME", help="the environment variable holding the password")
    q.add_argument("--password-file", metavar="PATH", help="a file whose first line is the password")
    q.add_argument("--clear", action="store_true", help="remove the password")
    q.set_defaults(func=cmd_password)
