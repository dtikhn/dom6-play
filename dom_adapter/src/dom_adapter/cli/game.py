"""`dom game ...`: what an orchestrator needs from the game folder and the exe.

  dom game status <game>      turn, order-file freshness and end flags per nation, controllers
  dom game host <game>        run `Dominions6.exe -g <game>` (next turn), report rejected orders
  dom game dryrun <game>      host a scratch copy: the host's verdict on the current order files
  dom game new <game> ...     create a game headlessly (--newgame), experimental
"""
from __future__ import annotations

import re
import shutil
from pathlib import Path

from ..model.status import game_status
from .output import CliError, emit
from .show import DEFAULT_SAVE


def _save_dir(args) -> Path:
    return Path(args.save_dir) if args.save_dir else DEFAULT_SAVE


def _status_text(st: dict) -> str:
    lines = [f"game {st['game']} turn {st['turn']} ({st['dir']})"]
    if st.get("winner"):
        lines.append(f"  GAME OVER: {st['winner']['name']} ({st['winner']['id']}) has won")
    for n in st["nations"]:
        h2 = "fresh" if n["fresh"] else ("turn " + str(n["h2"]["turn"]) if n["h2"]["exists"] else "missing")
        led = n["ledger"]
        lines.append(f"  {n['file']:<16} nation {n['nation']!s:<4} {n.get('controller') or '?':<6} trn {n['turn']!s:<4} "
                     f"2h {h2:<8} {'ended' if n['ended'] else 'open':<6} ledger {led['pending']}{' stale' if led['stale'] else ''}")
    for c in st.get("controllers", []):
        if c["file"] is None:
            lines.append(f"  {'(no file)':<16} nation {c['nation']!s:<4} {c['controller']:<6} {c['name']}")
    return "\n".join(lines) + "\n"


def cmd_status(args) -> int:
    gdir = _save_dir(args) / args.game
    try:
        st = game_status(gdir, controllers=not args.no_controllers)
    except FileNotFoundError as e:
        raise CliError("NO_GAME_DIR", str(e), exit_code=4) from e
    emit("game.status", st, pretty=args.pretty, pretty_text=_status_text(st))
    return 0


def cmd_host(args) -> int:
    from ..oracle.game_exe import host_game, verify_game
    save = _save_dir(args)
    gdir = save / args.game
    try:
        before = game_status(gdir, controllers=False)
    except FileNotFoundError as e:
        raise CliError("NO_GAME_DIR", str(e), exit_code=4) from e
    data = {"turn_before": before["turn"], "nations_before": [{k: n[k] for k in ("file", "nation", "fresh", "ended")} for n in before["nations"]]}
    if args.verify_first:
        data["verify"] = {}
        for n in before["nations"]:
            if n["h2"]["exists"]:
                res = verify_game(save, args.game, n["file"])
                data["verify"][n["file"]] = res.ok
                if not res.ok:
                    raise CliError("GAME_VERIFY_FAILED", f"{n['file']}.2h fails Dominions6.exe --verify; not hosting", exit_code=5)
    from ..oracle.verdict import enrich, index_before_host
    idx = index_before_host(gdir, [n["file"] for n in before["nations"]])   # before: a commander that dies is gone after
    try:
        res = host_game(save, args.game, timeout=args.timeout)
    except RuntimeError as e:
        raise CliError("GAME_RUNNING", str(e), exit_code=5) from e
    after = game_status(gdir, controllers=False)
    enrich(res, idx)
    data.update({"ok": res.ok and after["turn"] == (before["turn"] or 0) + 1, "hosted": res.hosted, "returncode": res.returncode,
                 "turn_after": after["turn"], "rejected_orders": res.rejected_orders, "stale_nations": res.stale_nations,
                 "stale_names": res.stale_names, "cheat_warnings": res.cheat_warnings, "cd_key_violations": res.cd_key_violations,
                 "illegal_recruits": res.illegal_recruits, "illegal_moves": res.illegal_moves, "unreadable_2h": res.unreadable_2h,
                 "events": res.events,
                 "new_turn_files": res.new_turn_files, "victory": res.victory})
    if args.log:
        Path(args.log).write_text(res.log, encoding="utf-8", errors="replace")
        data["log"] = str(args.log)
    if data["ok"]:
        # archive the ledgers: the orders of the hosted turn are no longer pending
        for n in before["nations"]:
            lp = gdir / f"{n['file']}.orders.json"
            if lp.exists():
                shutil.move(lp, gdir / f"{n['file']}.orders.t{before['turn']}.json")
    pretty = (f"hosted {args.game}: turn {data['turn_before']} -> {data['turn_after']}"
              f"{', ' + str(len(res.rejected_orders)) + ' rejected orders' if res.rejected_orders else ''}"
              f"{', ' + str(len(res.illegal_recruits)) + ' recruits dropped' if res.illegal_recruits else ''}"
              f"{', stale: ' + ', '.join(res.stale_names) if res.stale_names else ''}"
              f"{'; GAME OVER: ' + str(res.victory.get('name') or res.victory['winner']) + ' has won' if res.victory else ''}\n")
    if not data["ok"]:
        emit("game.host", data, pretty=args.pretty, pretty_text="host failed: " + pretty)
        return 5
    emit("game.host", data, pretty=args.pretty, pretty_text=pretty)
    return 0


def cmd_dryrun(args) -> int:
    """Host a scratch copy of the game and report the host's verdicts; the real folder is untouched."""
    from ..oracle.dryrun import dryrun
    save = _save_dir(args)
    if not (save / args.game).is_dir():
        raise CliError("NO_GAME_DIR", f"{save / args.game} is not a game folder", exit_code=4)
    try:
        res = dryrun(save, args.game, timeout=args.timeout, keep=args.keep, root=args.root)
    except RuntimeError as e:
        raise CliError("GAME_RUNNING", str(e), exit_code=5) from e
    except ValueError as e:
        raise CliError("BAD_SCRATCH", str(e), exit_code=2) from e
    data = res.as_dict(with_log=False)
    if args.log:
        Path(args.log).write_text(res.host.log, encoding="utf-8", errors="replace")
        data["log"] = str(args.log)
    lines = [f"dry run {args.game}: turn {res.turn_before} -> {res.turn_after}, {'clean' if res.ok else 'problems'}"]
    for r in res.host.rejected_orders:
        lines.append(f"  rejected: {r['who']} order {r['order']} (lnr {r['lnr']}, myland {r['myland']}, myfort {r['myfort']}, lab {r['lab']}, sneaking {r['sneaking']})")
    for c in res.host.cheat_warnings:
        lines.append(f"  cheat: {c['who']} gold {c['gold']} gems {c['gems']} items {c['items']}")
    for nf, n in res.nations.items():
        if n.get("dropped_recruits"):
            lines.append(f"  {nf}: dropped recruits {n['dropped_recruits']}")
    emit("game.dryrun", data, pretty=args.pretty, pretty_text="\n".join(lines) + "\n")
    return 0 if res.ok else 5


def _find_pretender(p: str, save: Path) -> Path:
    """A pretender path as given (absolute, or relative to the current directory), else relative to the save
    directory, else to its newlords/ folder, where the game's pretender editor saves them."""
    src = Path(p)
    cands = [src] if src.is_absolute() else [src, save / src, save / "newlords" / src]
    for c in cands:
        if c.is_file():
            return c
    raise CliError("FILE_NOT_FOUND", f"pretender file {p} not found",
                   hint="looked in: " + ", ".join(str(c) for c in cands), exit_code=4)


def _pretender_target(src: Path) -> str:
    """The name a pretender file gets in the game folder: the editor's save number is dropped
    (newlords/mid_ind_0.2h -> mid_ind.2h). A mod nation's file is modnat_<id>; its id is kept
    (modnat_229_0.2h and modnat_226.2h -> modnat_229.2h, modnat_226.2h)."""
    m = re.fullmatch(r"(modnat_\d+)(?:_\d+)?", src.stem)
    return f"{m.group(1) if m else re.sub(r'_[0-9]+$', '', src.stem)}.2h"


def cmd_new(args) -> int:
    """Experimental (docs/RE_LOG.md E16): copy the pretender files in, run --newgame.

    Every input is checked before the game folder is touched, so a bad argument leaves nothing behind."""
    from ..oracle.game_exe import game_running, run_game_full
    save = _save_dir(args)
    gdir = save / args.game
    if gdir.exists() and any(gdir.iterdir()) and not args.force:
        raise CliError("GAME_EXISTS", f"{gdir} exists and is not empty", hint="--force replaces it", exit_code=3)
    pretenders = [_find_pretender(p, save) for p in args.pretender or []]
    targets = [_pretender_target(src) for src in pretenders]
    dup = sorted({t for t in targets if targets.count(t) > 1})
    if dup:
        raise CliError("DUPLICATE_PRETENDER", f"two pretender files would both be copied in as {', '.join(dup)}",
                       hint="one pretender per nation", exit_code=2)
    ai_flags = []
    for spec in args.ai or []:
        nation, _, level = spec.partition("=")
        level = level or "normal"
        flag = {"easy": "--easyai", "normal": "--normai", "difficult": "--diffai", "mighty": "--mightyai",
                "master": "--masterai", "impossible": "--impai"}.get(level)
        if not flag:
            raise CliError("BAD_AI_LEVEL", f"unknown AI level {level!r}", hint="easy normal difficult mighty master impossible", exit_code=2)
        if not nation.isdigit():
            raise CliError("BAD_AI_NATION", f"AI nation {nation!r} is not a nation number", exit_code=2)
        ai_flags += [flag, nation]
    if game_running():
        raise CliError("GAME_RUNNING", "Dominions6.exe is already running", exit_code=5)
    if gdir.exists() and args.force:
        shutil.rmtree(gdir)
    gdir.mkdir(parents=True, exist_ok=True)          # an empty leftover folder is reused
    copied = []
    for src, name in zip(pretenders, targets):
        shutil.copy(src, gdir / name)
        copied.append(name)
    flags = ["--era", str(args.era)]
    if args.mapfile:
        flags += ["--mapfile", args.mapfile]
    else:
        flags += ["--randmap", str(args.randmap)]
    flags += ai_flags
    if args.renaming:
        flags.append("--renaming")
    if args.no_cheat_detection:
        flags.append("--nocheatdet")
    if getattr(args, "thrones", None):
        flags += ["--thrones", *map(str, args.thrones)]
    if getattr(args, "required_ap", None) is not None:
        flags += ["--requiredap", str(args.required_ap)]
    if getattr(args, "no_uw_thrones", False):
        flags.append("--nouwthrones")
    if getattr(args, "seapart", None) is not None:
        flags += ["--seapart", str(args.seapart)]
    if getattr(args, "cavepart", None) is not None:
        flags += ["--cavepart", str(args.cavepart)]
    if getattr(args, "no_caves", False):
        flags.append("--noundercaves")
    flags += args.flag or []
    for m in getattr(args, "mod", None) or []:
        from ..mods.locate import from_user
        ref = from_user(m)
        if ref is None:
            raise CliError("MOD_NOT_FOUND", f"mod {m!r} not found",
                           hint="give a path, folder/name.dm or a file name; DOM_MOD_PATH adds folders", exit_code=4)
        flags += ["--enablemod", f"{ref.folder}/{ref.name}"]
    if not any(f in ("--enablemod", "-M", "--nomods") for f in flags):
        # E69: --newgame enables the mods ticked in the game's own menu (Hellenika on 2026-11-28 gave "no players");
        # the project is vanilla, so a game made here is too unless a mod is named
        flags.append("--nomods")
    log, out, rc = run_game_full([*flags, "--newgame", args.game], save, timeout=args.timeout, debug=1)
    data = {"dir": str(gdir), "pretenders": copied, "flags": flags, "returncode": rc,
            "stdout_tail": out[-3000:], "files": sorted(p.name for p in gdir.iterdir())}
    try:
        data["status"] = game_status(gdir)
    except Exception as e:  # noqa: BLE001
        data["status_error"] = repr(e)
    ok = any(n.endswith(".trn") for n in data["files"])
    emit("game.new", data, pretty=args.pretty,
         pretty_text=f"{'created' if ok else 'FAILED to create'} {gdir}: {data['files']}\n")
    return 0 if ok else 5


def register(sub) -> None:
    p = sub.add_parser("game", help="game folder status, headless hosting, game creation")
    s = p.add_subparsers(dest="game_cmd", required=True)
    q = s.add_parser("status", help="turn and order-file state of every nation in the game folder")
    q.add_argument("game")
    q.add_argument("--save-dir", help="save directory (default $DOM6_SAVE or the game's)")
    q.add_argument("--no-controllers", action="store_true", help="skip the turn-file parse that reads the controllers")
    q.set_defaults(func=cmd_status)
    q = s.add_parser("host", help="generate the next turn with Dominions6.exe -g and report")
    q.add_argument("game")
    q.add_argument("--save-dir")
    q.add_argument("--timeout", type=int, default=900)
    q.add_argument("--verify-first", action="store_true", help="--verify every .2h before hosting")
    q.add_argument("--log", help="write the host log to this file")
    q.set_defaults(func=cmd_host)
    q = s.add_parser("dryrun", help="host a scratch copy of the game and report rejected orders, cheat deltas and dropped recruits")
    q.add_argument("game")
    q.add_argument("--save-dir")
    q.add_argument("--timeout", type=int, default=900)
    q.add_argument("--keep", action="store_true", help="keep the scratch copy (see `scratch` in the output)")
    q.add_argument("--root", help="scratch root (default $DOM6_DRYRUN or %%LOCALAPPDATA%%/dom_adapter/dryrun)")
    q.add_argument("--log", help="write the host log to this file")
    q.set_defaults(func=cmd_dryrun)
    q = s.add_parser("new", help="create a game headlessly (experimental)")
    q.add_argument("game")
    q.add_argument("--save-dir")
    q.add_argument("--pretender", action="append", help="pretender .2h for a human nation (repeatable)")
    q.add_argument("--era", type=int, default=2, help="1 early, 2 middle, 3 late")
    q.add_argument("--randmap", type=int, default=15, help="random map, provinces per player (10, 15, 20)")
    q.add_argument("--mapfile", help="use this map instead of a random one")
    q.add_argument("--ai", action="append", metavar="NATION[=LEVEL]", help="AI nation by number, level easy|normal|difficult|mighty|master|impossible")
    q.add_argument("--renaming", action="store_true")
    q.add_argument("--no-cheat-detection", action="store_true",
                   help="disable the game's cheat detection (on by default: its warnings in `dom game host` show where the writer's treasury mirror is off)")
    q.add_argument("--thrones", type=int, nargs=3, metavar=("L1", "L2", "L3"),
                   help="number of thrones of level 1, 2 and 3 (a throne is worth its level in points)")
    q.add_argument("--required-ap", type=int, metavar="N",
                   help="throne points needed to win (the game's default: all points on the map minus 1)")
    q.add_argument("--no-uw-thrones", action="store_true", help="no thrones under water")
    q.add_argument("--seapart", type=int, metavar="PCT", help="percent of the map under water (game default 45)")
    q.add_argument("--cavepart", type=int, metavar="PCT", help="percent of the cave plane that is caves (default 20)")
    q.add_argument("--no-caves", action="store_true", help="no underground cave plane")
    q.add_argument("--flag", action="append", help="extra flag passed through verbatim (repeatable); for a flag that "
                   "starts with -- write --flag=--name")
    q.add_argument("--mod", action="append", metavar="MOD",
                   help="enable a mod (repeatable, in load order): a .dm path, folder/name.dm or a file name found in "
                        "the mods folder or the Steam workshop (plan 20); without it the game is vanilla (--nomods)")
    q.add_argument("--timeout", type=int, default=600)
    q.add_argument("--force", action="store_true")
    q.set_defaults(func=cmd_new)
