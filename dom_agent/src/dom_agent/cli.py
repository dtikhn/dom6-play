"""`domplay`: run LLM seats of a Dominions 6 game."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .config import load_config
from .gamefiles import seat_status


def cmd_turn(args) -> int:
    from .backend import UsageLimitReached
    from .player import AlreadyPlayed, NeedsFreshOrderFile, UnreadableTurnFile, play_turn
    cfg = load_config(args.game)
    seats = [cfg.seat(args.nation)] if args.nation else cfg.llm_seats()
    if not seats:
        print("no LLM seats in this game config", file=sys.stderr)
        return 2
    from . import gameover
    over = gameover.read_marker(cfg.runs_dir)
    if over and not args.force:
        print(f"the game is over: {gameover.describe(over)} ({cfg.runs_dir / gameover.MARKER}); "
              "--force plays the turn anyway", file=sys.stderr)
        return 6
    rc = 0
    for seat in seats:
        if args.backend:
            seat.backend = args.backend
        if args.model:
            seat.model = args.model
        if args.effort:
            seat.effort = args.effort
        if args.provider:
            seat.provider = args.provider
        if args.national is not None:
            seat.national = args.national
        try:
            rep = play_turn(cfg, seat, directive=args.say or "", force=args.force)
        except (NeedsFreshOrderFile, UnreadableTurnFile) as e:
            print(f"[{seat.nation_file}] {e}", file=sys.stderr)
            rc = 4
            continue
        except AlreadyPlayed as e:
            print(f"[{seat.nation_file}] {e}", file=sys.stderr)
            rc = 3
            continue
        except UsageLimitReached as e:
            print(f"[{seat.nation_file}] {e}; try again after the reset", file=sys.stderr)
            return 5
        from .review import snapshot_turn
        snapshot_turn(cfg, rep.turn, note=f"after domplay turn for {seat.nation_file}")
        cost = f", ${rep.cost:.3f}" if rep.cost else ""
        if rep.credits is not None:
            cost += f", {rep.credits:.0f} credits"
        print(f"[{seat.nation_file}] turn {rep.turn}: {rep.outcome}, {rep.tool_calls} tool calls, {rep.seconds}s{cost}"
              f"{' , ended' if rep.ended else ' , NOT ended'} -> {rep.run_dir}")
        for e in rep.errors:
            print(f"    {e}")
        if rep.outcome not in ("completed", "budget_exhausted"):
            rc = 1
    return rc


def _mods_arg(args) -> list[str]:
    return [m.strip() for m in (getattr(args, "mods", None) or "").split(",") if m.strip()]


def cmd_design(args) -> int:
    """Design a pretender before a game exists: a pretender file and a strategy note in designs/<name>/."""
    from .backend import UsageLimitReached
    from .config import Seat, home
    from .design import DEFAULT_TOOL_CALLS, AlreadyDesigned, UnknownNation, design_line, prepare, run_design
    seat = Seat(nation_file="", persistent_session=False, max_tool_calls=args.max_tool_calls or DEFAULT_TOOL_CALLS)
    for key in ("backend", "model", "effort", "provider", "persona"):
        if getattr(args, key):
            setattr(seat, key, getattr(args, key))
    if args.national is not None:
        seat.national = args.national
    root = home()
    try:
        if args.dry:
            pre = prepare(args.nation, args.name, seat, args.say or "", root, args.rivals or (), _mods_arg(args))
            if hasattr(sys.stdout, "reconfigure"):   # the prompt has characters a Windows console code page lacks
                sys.stdout.reconfigure(encoding="utf-8", errors="replace")
            for i, b in enumerate(pre.blocks, 1):
                print(f"######## system block {i} of {len(pre.blocks)} ({len(b['text'])} characters) ########\n{b['text']}\n")
            print(f"######## first message ({len(pre.message)} characters) ########\n{pre.message}")
            print(f"\n[dry run: nothing written; the run would go to {pre.dir}]")
            return 0
        rep = run_design(args.nation, args.name, seat, say=args.say or "", force=args.force, root=root,
                         rivals=args.rivals or (), game_mods=_mods_arg(args))
    except UnknownNation as e:
        print(e, file=sys.stderr)
        return 2
    except AlreadyDesigned as e:
        print(e, file=sys.stderr)
        return 3
    except UsageLimitReached as e:
        print(f"{e}; try again after the reset (with --force)", file=sys.stderr)
        return 5
    cost = f", ${rep.cost:.3f}" if rep.cost else ""
    if rep.credits is not None:
        cost += f", {rep.credits:.0f} credits"
    print(f"[{rep.nation.stem}] design {rep.name}: {rep.outcome}, {rep.tool_calls} tool calls, {rep.seconds}s{cost} -> {rep.dir}")
    for e in rep.errors:
        print(f"    {e}")
    if rep.outcome != "completed":
        return 6 if rep.outcome == "design_failed" else 1
    try:
        shown = rep.dir.relative_to(root).as_posix()
    except ValueError:
        shown = rep.dir.as_posix()
    print(f"  god:      {design_line(rep.design)}")
    print(f"  file:     {rep.file}")
    print(f"  strategy: {rep.dir / 'strategy.md'}")
    print(f"  create the game:  dom game new <game> --pretender \"{rep.file}\" --era {rep.nation.era} ...")
    print(f"  then, in this nation's seat of games/<game>.toml:  design = \"{shown}\"")
    return 0


def cmd_export_design(args) -> int:
    """Put a design's pretender file where the game's pretender tool finds it."""
    from .config import default_save_dir, default_save_dir_source, home
    from .design import design_dir, design_line, export_design, read_usage
    save_dir = Path(args.save_dir) if args.save_dir else default_save_dir()
    try:
        dest = export_design(args.name, save_dir, home(), protect=args.password)
    except FileNotFoundError as e:
        print(e, file=sys.stderr)
        return 4
    print(f"save dir {save_dir} (from {'--save-dir' if args.save_dir else default_save_dir_source()})")
    print(f"copied to {dest}")
    if args.password:
        from .design import secrets_file
        print(f"  password-protected; the password is in {secrets_file(home())} under \"{args.name}\" (keep that file "
              "private: you need the password to open the position in the game)")
    else:
        print("  no password: fine for a local game. For a game on a server export with --password, or anybody "
              "can open the position")
    print(f"  god: {design_line(read_usage(design_dir(args.name, home())).get('design'))}")
    print("open Dominions 6, Game Tools -> Create a Pretender God, pick the era and the nation, and load "
          f"'{dest.stem}' (ctrl+l on the design screen)")
    return 0


def cmd_remote(args) -> int:
    """The service for a game hosted elsewhere (remote.py). Separate from `domplay run`."""
    from .remote import LockHeld, RemoteOptions, RemoteService
    cfg = load_config(args.game)
    if not cfg.remote:
        print(f"{cfg.path} has no [remote] table: `domplay remote` is for a game on a server "
              "(for a local game use `domplay run`)", file=sys.stderr)
        return 2
    try:
        opts = RemoteOptions.from_table(cfg.remote)
    except (ValueError, TypeError) as e:
        print(e, file=sys.stderr)
        return 2
    opts.once = args.once
    if args.poll is not None:
        opts.poll_seconds = args.poll
    svc = RemoteService(cfg, opts, log_fn=print)
    try:
        svc.acquire_lock(force=args.break_lock)
    except LockHeld as e:
        print(e, file=sys.stderr)
        return 3
    svc.log_hard_stops()
    try:
        stopped = svc.run()      # logs its own start and stop (events.log), Ctrl-C included
    except KeyboardInterrupt:
        print("stopped by Ctrl-C; run again to resume")
        return 130
    print(f"stopped: {stopped}" if stopped else "one pass done")
    return 0


def cmd_run(args) -> int:
    from .orchestrator import Orchestrator, RunOptions
    cfg = load_config(args.game)
    if cfg.remote:
        print(f"{cfg.path} has a [remote] table: this game is on a server, use `domplay remote --game {args.game}`",
              file=sys.stderr)
        return 2
    if args.backend or args.model or args.effort or args.provider or args.national is not None:
        for seat in cfg.llm_seats():
            seat.backend = args.backend or seat.backend
            seat.provider = args.provider or seat.provider
            seat.model = args.model or seat.model
            seat.effort = args.effort or seat.effort
            seat.national = seat.national if args.national is None else args.national
    opts = RunOptions(host=args.host, turns=args.turns, until_turn=args.until_turn, wait_on_limit=args.wait_on_limit,
                      poll_seconds=args.poll, max_failures=args.max_failures,
                      once=args.once, verify_first=args.verify_first, directive=args.say or "",
                      accept_mod_change=args.accept_mod_change)
    orch = Orchestrator(cfg, opts, log=print)
    try:
        state = orch.run()
    except KeyboardInterrupt:
        orch.log("service stop: Ctrl-C (a turn in progress is replayed from scratch on the next run)")
        print("stopped by Ctrl-C; run again to resume")
        return 130
    if state.stopped == "game_over":
        print("stopped: the game is over (runs/<game>/game_over.json)")
        return 0
    if state.stopped == "usage_limit":
        from datetime import datetime
        when = datetime.fromtimestamp(state.resets_at).strftime("%Y-%m-%d %H:%M") if state.resets_at else "unknown"
        print(f"stopped: usage limit reached (resets {when}); run the same command again then to resume")
        return 0
    return 0 if state.stopped in (None, "turn_limit") else 1


def cmd_say(args) -> int:
    from .operator_inbox import OperatorInbox
    cfg = load_config(args.game)
    seats = [cfg.seat(args.nation)] if args.nation else cfg.llm_seats()
    if not seats:
        print("no LLM seats in this game config", file=sys.stderr)
        return 2
    text = " ".join(args.text).strip()
    turn = None
    try:
        turn = seat_status(cfg.game_dir, seats[0].nation_file).get("turn")
    except Exception:  # noqa: BLE001 - the stamp is a convenience
        pass
    for seat in seats:
        inbox = OperatorInbox(cfg.runs_dir / seat.nation_file)
        if text:
            inbox.add(text, standing=args.standing, turn=turn)
            print(f"[{seat.nation_file}] {'standing instruction' if args.standing else 'message for the next turn'} "
                  f"added -> {inbox.path}")
        else:
            d = inbox.read()
            print(f"[{seat.nation_file}] {inbox.path}\n  new: {d.new or '(none)'}\n  standing: {d.standing or '(none)'}")
    return 0


def cmd_export(args) -> int:
    from .review import export_turn, list_snapshots, turn_report
    cfg = load_config(args.game)
    if args.list or args.turn is None:
        turns = list_snapshots(cfg)
        print(f"snapshots of {cfg.name}: {turns or 'none yet'}")
        return 0
    try:
        dest = export_turn(cfg, args.turn, name=args.name, save_dir=Path(args.save_dir) if args.save_dir else None, force=args.force)
    except (FileNotFoundError, FileExistsError) as e:
        print(e, file=sys.stderr)
        return 4
    rep = turn_report(cfg, args.turn)
    print(f"save dir {cfg.save_dir} (from {cfg.save_dir_source})")
    print(f"exported turn {args.turn} to {dest}")
    print(f"open Dominions 6, load game '{dest.name}', pick a nation: its orders are the ones the agent gave this turn")
    print(f"the orders and the host's verdicts to check them against: {dest / 'REVIEW.txt'}")
    for nf, u in rep.get("seats", {}).items():
        print(f"  {nf}: {u}")
    host = rep.get("host")
    if host:
        print(f"  host: {len(host.get('rejected_orders') or [])} rejected orders, {len(host.get('cheat_warnings') or [])} cheat warnings")
    return 0


def cmd_manual(args) -> int:
    from .manual import INDEX, Manual, build
    if args.manual_cmd == "build":
        pdf = Path(args.pdf)
        if not pdf.exists():
            print(f"{pdf} not found", file=sys.stderr)
            return 4
        info = build(pdf)
        print(f"indexed {info['pages']} pages into {info['sections']} sections -> {info['index']}")
        return 0
    m = Manual()
    if not m.available:
        print(f"manual not built yet: domplay manual build <dom6manual.pdf>  (index would be {INDEX})", file=sys.stderr)
        return 4
    if args.manual_cmd == "toc":
        print(m.toc(depth=args.depth))
    elif args.manual_cmd == "search":
        print(m.search(" ".join(args.words)))
    elif args.manual_cmd == "read":
        print(m.read(" ".join(args.key), part=args.part))
    return 0


def cmd_status(args) -> int:
    cfg = load_config(args.game)
    rows = []
    for s in cfg.seats:
        st = seat_status(cfg.game_dir, s.nation_file)
        last = sorted((cfg.runs_dir / s.nation_file).glob("t*")) if (cfg.runs_dir / s.nation_file).exists() else []
        st.update(controller=s.controller, model=s.model if s.controller == "llm" else "",
                  last_run=last[-1].name if last else "")
        rows.append(st)
    if args.json:
        print(json.dumps({"game": cfg.name, "game_dir": str(cfg.game_dir), "seats": rows}, indent=2))
        return 0
    print(f"game {cfg.name} in {cfg.game_dir}")
    for r in rows:
        print(f"  {r['nation_file']:<16} {r['controller']:<4} turn {r['turn']!s:<4} 2h: "
              f"{'fresh' if r['fresh'] else ('turn ' + str(r['h2_turn']) if r['h2_exists'] else 'missing'):<8} "
              f"{'ended' if r['ended'] else 'open':<6} last run {r['last_run'] or '-'} {r['model']}")
    return 0


def _run_dir(cfg, nation: str, turn: int) -> Path:
    return cfg.runs_dir / nation / f"t{turn:03d}"


def cmd_replay(args) -> int:
    from .transcript import TurnLog
    cfg = load_config(args.game)
    d = _run_dir(cfg, args.nation, args.turn)
    if not d.exists():
        print(f"no archive at {d}", file=sys.stderr)
        return 4
    for ev in TurnLog(d).read_events():
        kind = ev["ev"]
        if kind == "user":
            print(f"\n=== USER ===\n{ev['text']}")
        elif kind == "assistant":
            for b in ev.get("content", []):
                if b.get("type") == "text":
                    print(f"\n--- model ---\n{b['text']}")
                elif b.get("type") == "thinking" and b.get("thinking"):
                    print(f"\n--- thinking ---\n{b['thinking']}")
                elif b.get("type") == "tool_use":
                    print(f"\n> {b.get('name')} {json.dumps(b.get('input'))}")
            if ev.get("stop_reason") != "tool_use":
                print(f"\n[stop: {ev.get('stop_reason')}]")
        elif kind == "tool_result":
            text = ev.get("text", "")
            if not args.full and len(text) > 600:
                text = text[:600] + f"... [{len(text)} chars]"
            print(f"  {'ERROR ' if ev.get('is_error') else ''}{text}")
        elif kind == "finalize":
            print(f"\n[harness: {ev.get('step')} ok={ev.get('ok')}]")
        elif kind == "end":
            spend = f"{ev['credits']:.0f} credits" if ev.get("credits") is not None else f"${ev.get('cost_usd') or 0:.3f}"
            print(f"\n[end: {ev.get('outcome')}, {ev.get('tool_calls')} tool calls, {spend}, {ev.get('seconds')}s]")
    return 0


def cmd_review(args) -> int:
    cfg = load_config(args.game)
    a, _, b = args.turns.partition("-")
    lo, hi = int(a), int(b or a)
    for t in range(lo, hi + 1):
        d = _run_dir(cfg, args.nation, t)
        if not d.exists():
            continue
        print(f"\n######## turn {t} ########")
        if (d / "calls.log").exists():
            print((d / "calls.log").read_text(encoding="utf-8"))
        if (d / "notes.md").exists():
            print("--- notes after the turn ---")
            print((d / "notes.md").read_text(encoding="utf-8"))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="domplay", description="LLM seats for Dominions 6 through the dom CLI")
    sub = p.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("turn", help="play the current turn for one seat (or every LLM seat)")
    t.add_argument("--game", required=True, help="game name (games/<name>.toml) or a config path")
    t.add_argument("--nation", help="nation file stem; default: every LLM seat")
    t.add_argument("--say", help="one-off directive for this turn")
    t.add_argument("--force", action="store_true", help="replay a turn that has an archive already")
    t.add_argument("--backend", choices=["anthropic", "claude-code", "scripted"], help="override the seat's backend")
    t.add_argument("--model")
    t.add_argument("--effort", choices=["low", "medium", "high", "xhigh", "max"])
    t.add_argument("--provider", choices=["anthropic", "zai"], help="claude-code: whose endpoint the CLI talks to")
    t.add_argument("--national", metavar="SET",
                   help="the set of national guides (prompts/national/<SET>/); '' plays without a guide")
    t.set_defaults(func=cmd_turn)
    g = sub.add_parser("design", help="before a game: design a nation's pretender (a pretender file and a strategy note "
                                      "in designs/<name>/)")
    g.add_argument("--nation", required=True, help="nation id, file name (mid_ulm) or era and name ('MA Ulm')")
    g.add_argument("--name", required=True, help="the design's folder: designs/<name>/")
    g.add_argument("--say", help="the game this pretender is for: map size, opponents (AI or players), how long, "
                                 "thrones; and any wish for the design")
    g.add_argument("--rivals", metavar="NATIONS",
                   help="the nations expected in the game, comma-separated (mid_ulm,mid_xibalba or 'MA Ulm,MA Xibalba'): "
                        "the designer gets a short summary of each (prompts/rivals/) and writes how to play around them")
    g.add_argument("--backend", choices=["anthropic", "claude-code", "scripted"], help="default anthropic")
    g.add_argument("--model", help="default claude-opus-5-5")
    g.add_argument("--effort", choices=["low", "medium", "high", "xhigh", "max"], help="default medium")
    g.add_argument("--provider", choices=["anthropic", "zai"], help="claude-code: whose endpoint the CLI talks to")
    g.add_argument("--persona", help="a persona file (prompts/persona/<name>.md) or inline text")
    g.add_argument("--national", metavar="SET",
                   help="the set of national guides (prompts/national/<SET>/); default 'default', '' designs without a guide")
    g.add_argument("--max-tool-calls", type=int, help="tool calls for the run (default 60)")
    g.add_argument("--dry", action="store_true", help="print the system prompt and the first message; no model call, nothing written")
    g.add_argument("--mods", metavar="FILES", help="the game's mod files, comma-separated (Hellenika_v3_00.dm): the "
                                                   "design uses the mods' nations, bodies and blesses (dom_adapter plan 20)")
    g.add_argument("--force", action="store_true", help="run again over a finished design of this name")
    g.set_defaults(func=cmd_design)
    x = sub.add_parser("export-design", help="copy a design's pretender file into the game's newlords folder, to "
                                             "review it in the game's pretender tool")
    x.add_argument("--name", required=True, help="the design: designs/<name>/")
    x.add_argument("--save-dir", help="default: $DOM6_SAVE or %%APPDATA%%/Dominions6/savedgames")
    x.add_argument("--password", action="store_true",
                   help="protect the exported pretender with a generated password (required for a game on a server); "
                        "it is stored in secrets/pretenders.json and never shown to a model")
    x.set_defaults(func=cmd_export_design)
    m = sub.add_parser("remote", help="service for a game hosted on a server: play each new turn file and hand the "
                                      "order file back (the game's toml needs a [remote] table)")
    m.add_argument("--game", required=True)
    m.add_argument("--poll", type=float, help="seconds between looks (default: [remote] poll_seconds, 300)")
    m.add_argument("--once", action="store_true", help="one pass, then exit")
    m.add_argument("--break-lock", action="store_true", help="start although runs/<game>/remote.lock says another "
                                                               "service is running (use when none is)")
    m.set_defaults(func=cmd_remote)
    r = sub.add_parser("run", help="service: play every LLM seat whenever a turn is open; with --host headless also host")
    r.add_argument("--game", required=True)
    r.add_argument("--host", choices=["gui", "headless"], default="gui",
                   help="gui: you press End Turn in the game; headless: the service runs the host when every seat is done")
    r.add_argument("--turns", type=int, help="headless: stop after this many hosted turns (counted per invocation)")
    r.add_argument("--until-turn", type=int, metavar="N",
                   help="headless: stop once the game is at turn N and every seat has played it (survives restarts)")
    r.add_argument("--wait-on-limit", action="store_true",
                   help="on a Claude usage limit, sleep until the window resets and continue instead of stopping")
    r.add_argument("--poll", type=float, default=5.0, help="seconds between checks while waiting")
    r.add_argument("--max-failures", type=int, default=3)
    r.add_argument("--once", action="store_true", help="one pass, then exit")
    r.add_argument("--verify-first", action="store_true", help="run --verify on every .2h before hosting")
    r.add_argument("--accept-mod-change", action="store_true",
                   help="host although a mod file changed after the seats wrote this turn's orders (the service "
                        "stops on such a change: a mod update can renumber spells and units)")
    r.add_argument("--say", help="message posted once to every LLM seat's operator inbox (delivered with its next turn); "
                                 "while the service runs, use `domplay say`")
    r.add_argument("--backend", choices=["anthropic", "claude-code", "scripted"])
    r.add_argument("--model")
    r.add_argument("--effort", choices=["low", "medium", "high", "xhigh", "max"])
    r.add_argument("--provider", choices=["anthropic", "zai"], help="claude-code: whose endpoint the CLI talks to")
    r.add_argument("--national", metavar="SET",
                   help="the set of national guides (prompts/national/<SET>/); '' plays without a guide")
    r.set_defaults(func=cmd_run)
    y = sub.add_parser("say", help="message to a seat, also while `domplay run` is running: delivered with its next turn")
    y.add_argument("--game", required=True)
    y.add_argument("--nation", help="nation file stem; default: every LLM seat")
    y.add_argument("--standing", action="store_true",
                   help="repeat it every turn until removed from runs/<game>/<nation>/operator.md")
    y.add_argument("text", nargs="*", help="the message; none: show what is waiting")
    y.set_defaults(func=cmd_say)
    e = sub.add_parser("export", help="turn an archived turn into a game folder you can open in the GUI")
    e.add_argument("--game", required=True)
    e.add_argument("--turn", type=int, help="turn to export; omit to list the snapshots")
    e.add_argument("--name", help="folder name under the save dir (default <game>_tNN)")
    e.add_argument("--save-dir")
    e.add_argument("--list", action="store_true")
    e.add_argument("--force", action="store_true")
    e.set_defaults(func=cmd_export)
    mn = sub.add_parser("manual", help="the game manual: build the index from the PDF, then toc/search/read")
    ms = mn.add_subparsers(dest="manual_cmd", required=True)
    b = ms.add_parser("build"); b.add_argument("pdf")
    t2 = ms.add_parser("toc"); t2.add_argument("--depth", type=int, default=2)
    sr = ms.add_parser("search"); sr.add_argument("words", nargs="+")
    rd = ms.add_parser("read"); rd.add_argument("key", nargs="+"); rd.add_argument("--part", type=int, default=1)
    mn.set_defaults(func=cmd_manual)
    s = sub.add_parser("status", help="turn and order-file state of every seat")
    s.add_argument("--game", required=True)
    s.add_argument("--json", action="store_true")
    s.set_defaults(func=cmd_status)
    r = sub.add_parser("replay", help="print one archived turn")
    r.add_argument("--game", required=True)
    r.add_argument("--nation", required=True)
    r.add_argument("--turn", type=int, required=True)
    r.add_argument("--full", action="store_true", help="do not trim tool results")
    r.set_defaults(func=cmd_replay)
    v = sub.add_parser("review", help="commands and notes across turns")
    v.add_argument("--game", required=True)
    v.add_argument("--nation", required=True)
    v.add_argument("--turns", required=True, help="A or A-B")
    v.set_defaults(func=cmd_review)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args) or 0


if __name__ == "__main__":
    sys.exit(main())
