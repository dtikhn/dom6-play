"""`dom mods ...`: compile a mod stack into a data set and look at it (plan 20)."""
from __future__ import annotations

import json
from pathlib import Path

from .output import CliError, emit


def register(sub) -> None:
    p = sub.add_parser("mods", help="mod data sets: compile a mod stack, show what it changed")
    ms = p.add_subparsers(dest="mods_cmd", required=True)
    c = ms.add_parser("compile", help="compile mods (in load order) into a data set; prints its folder and counts")
    c.add_argument("mod_files", nargs="+", metavar="MOD", help="a .dm path, folder/name.dm, or a file name in the mods folder or workshop")
    c.add_argument("--force", action="store_true", help="recompile even when the cached data set exists")
    c.set_defaults(func=cmd_compile)
    i = ms.add_parser("info", help="what a data set holds: mods, counts, unhandled commands, compile errors")
    i.add_argument("mod_files", nargs="*", metavar="MOD", help="mods as for `compile`; none: the turn file's (--trn/--game)")
    i.add_argument("--trn", type=Path, help="take the mod list from this turn file")
    i.add_argument("--errors", action="store_true", help="list every compile error and unresolved name")
    i.set_defaults(func=cmd_info)
    f = ms.add_parser("find", help="where a mod file is found on this machine")
    f.add_argument("mod")
    f.set_defaults(func=cmd_find)


def _refs(names: list[str]):
    from ..mods.locate import from_user
    refs = []
    for n in names:
        r = from_user(n)
        if r is None:
            raise CliError("MOD_NOT_FOUND", f"mod {n!r} not found",
                           hint="give a path, folder/name.dm, or a file name; DOM_MOD_PATH adds folders", exit_code=4)
        refs.append(r)
    return refs


def _summary(folder: Path, errors: bool = False) -> dict:
    man = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    out = {"folder": str(folder), "key": man["key"], "mods": [{k: m[k] for k in ("name", "folder", "path")} for m in man["mods"]],
           "compiled_at": man.get("compiled_at"), "seconds": man.get("seconds"), "counts": man.get("counts"),
           "events": man.get("events"), "internal": man.get("internal_counts"), "n_errors": man.get("n_errors"),
           "n_unresolved": len(man.get("unresolved") or []), "id_policy": man.get("id_policy"),
           "unhandled_top": dict(list((man.get("unhandled") or {}).items())[:25])}
    if errors:
        out["errors"] = man.get("errors")
        out["unresolved"] = man.get("unresolved")
    return out


def cmd_compile(args) -> int:
    from ..mods.compile import compile_stack
    folder = compile_stack(_refs(args.mod_files), force=args.force)
    emit("mods.compile", _summary(folder), pretty=args.pretty)
    return 0


def cmd_info(args) -> int:
    from ..mods.compile import compile_stack
    if args.mod_files:
        refs = _refs(args.mod_files)
    elif args.trn:
        from ..mods.locate import find_mod
        from ..model.game import load_game, mod_records
        gs = load_game(args.trn)
        refs = []
        for r in mod_records(gs.doc):
            ref = find_mod(r["name"], r["folder"], [args.trn.parent])
            if ref is None:
                raise CliError("MOD_NOT_FOUND", f"mod {r['folder']}/{r['name']} of the game not found", exit_code=4)
            refs.append(ref)
        if not refs:
            emit("mods.info", {"mods": [], "data_set": "vanilla"}, pretty=args.pretty)
            return 0
    else:
        raise CliError("USAGE", "name the mods or give --trn", exit_code=2)
    emit("mods.info", _summary(compile_stack(refs), args.errors), pretty=args.pretty)
    return 0


def cmd_find(args) -> int:
    from ..mods.locate import from_user, search_dirs
    r = from_user(args.mod)
    emit("mods.find", {"found": str(r.path) if r else None, "folder": r.folder if r else None,
                       "searched": [str(d) for d in search_dirs() or []]}, pretty=args.pretty)
    return 0 if r else 4
