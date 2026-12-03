"""A design run (`domplay design`): one conversation, before any game exists, that builds a pretender file and a
strategy note for the seat that will play it.

Output in `designs/<name>/`: `<era>_<nation>.2h` (the pretender file `dom game new --pretender` takes),
`design.json` (the same design as `dom pretender check --file` reads), `strategy.md` (the note the player gets on
its first turn when its seat has `design = "designs/<name>"`), and the archive of the run: `prompt.json`,
`transcript.jsonl`, `calls.log`, `usage.json`."""
from __future__ import annotations

import json
import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import mods, prompt
from .backend import Backend, ScriptedBackend, ToolSpec, estimate_cost, make_backend
from .config import Seat, home
from .domtool import DesignTool
from .manual import Manual
from .notes import DESIGN_NOTE_MAX, NotesStore
from .transcript import TurnLog

DEFAULT_TOOL_CALLS = 60
FIX_ROUND_CALLS = 8
STANDING_MAX_CHARS = 5000   # (3500 until 2026-11-28) the standing part of the note is in the player's system prompt every turn
ERA_NAMES = {"1": "EA", "2": "MA", "3": "LA"}


class AlreadyDesigned(Exception):
    pass


class UnknownNation(ValueError):
    pass


@dataclass
class Nation:
    id: int
    stem: str      # the nation's file name: mid_ulm
    name: str
    era: int

    @property
    def label(self) -> str:
        return f"{ERA_NAMES.get(str(self.era), '?')} {self.name} (nation {self.id}, file {self.stem})"


@dataclass
class DesignReport:
    name: str
    nation: Nation
    dir: Path
    file: Path
    outcome: str = "completed"       # completed | design_failed | refusal | error
    stop_reason: str | None = None
    tool_calls: int = 0
    cost: float | None = None
    credits: float | None = None
    usage: dict = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    seconds: float = 0.0
    design: dict | None = None       # `pretender show` of the built file


def resolve_nation(text: str) -> Nation:
    """A nation from an id, a file name (`mid_ulm`) or `MA Ulm`, through dom_adapter's own lookup."""
    from dom_adapter import pretender as PR
    from dom_adapter.staticdata.loader import STATIC
    nid, cands = PR.find_nation(text)
    if nid is None:
        hint = ("; several match: " + ", ".join(f"{c} {ERA_NAMES.get(str(STATIC.nations[c].get('era')), '?')} "
                                                f"{STATIC.nations[c].get('name')}" for c in cands)) if cands else ""
        raise UnknownNation(f"no nation {text!r}{hint} (give an id, a file name such as mid_ulm, or 'MA Ulm')")
    row = STATIC.nations[nid]
    stem = row.get("file_name_base") or ""
    if not stem:
        raise UnknownNation(f"nation {nid} ({row.get('name')}) has no file name in the data: not a playable nation")
    return Nation(nid, stem, row.get("name") or stem, int(row.get("era") or 0))


def design_dir(name: str, root: Path | None = None) -> Path:
    return (root or home()) / "designs" / name


@dataclass
class Prepared:
    """What a design run starts from; `--dry` prints it."""
    nation: Nation
    dir: Path
    tool: DesignTool
    blocks: list[dict]
    message: str
    manual: Manual
    options: dict


def resolve_rivals(rivals) -> list[str]:
    """`--rivals`: nation ids, file names or 'MA Ulm' forms, as a list or one comma-separated string -> file names."""
    if isinstance(rivals, str):
        rivals = [x for x in rivals.split(",")]
    out: list[str] = []
    for r in rivals or []:
        r = str(r).strip()
        if r:
            stem = resolve_nation(r).stem
            if stem not in out:
                out.append(stem)
    return out


def prepare(nation: str, name: str, seat: Seat, say: str = "", root: Path | None = None, rivals=(),
            game_mods=()) -> Prepared:
    """Resolve the nation, build the tool and the prompt, and run `pretender options` for the first message.
    Creates nothing on disk. `game_mods`: the mod files of the game the pretender is for (none: vanilla)."""
    root = root or home()
    modded = mods.use(game_mods)
    nat = resolve_nation(nation)
    d = design_dir(name, root)
    tool = DesignTool("", nat.stem, None, max_result_chars=seat.max_result_chars, strip_unconfirmed=seat.strip_unconfirmed,
                      nation_id=nat.id, out_file=d / f"{nat.stem}.2h")
    opts = tool.run_harness("pretender", "options", "--nation", str(nat.id), "--limit", "500")
    if not opts.ok:
        raise RuntimeError(f"`dom pretender options --nation {nat.id}` failed: {opts.error}")
    manual = Manual(extra=mods.mod_documents(game_mods)) if game_mods else Manual()
    blocks = prompt.design_blocks(seat.persona_text(root), nation_file=nat.stem, national=seat.national,
                                  rivals=resolve_rivals(rivals), mods_text=mods.mods_text(game_mods) if modded else "")
    message = prompt.design_message(nat.label, seat.max_tool_calls, opts.text, game=say, has_manual=manual.available,
                                    standing_max=STANDING_MAX_CHARS)
    return Prepared(nat, d, tool, blocks, message, manual, opts.data if isinstance(opts.data, dict) else {})


def scripted_backend(options: dict) -> ScriptedBackend:
    """`--backend scripted`: the plumbing without a model. Builds the cheapest priced form with nothing bought."""
    rows = [r for r in options.get("rows") or [] if isinstance(r[2], int)]
    if not rows:
        raise RuntimeError("no form with a known price: nothing to build in a scripted run")
    form = min(rows, key=lambda r: r[2])[0]
    return ScriptedBackend(script=[("dom", {"args": f"pretender check --form {form}"}),
                                   ("dom", {"args": f"pretender build --form {form}"}),
                                   ("dom", {"args": "pretender show"}),
                                   ("notes", {"action": "write", "text": "# Standing\nScripted dry run: the cheapest "
                                                                         "form, nothing bought.\n# Opening\nNo design "
                                                                         "decisions were made."})])


def problems(tool: DesignTool, notes: NotesStore, nation: Nation) -> list[str]:
    """What still keeps the run from being accepted: no file, a file that fails `check`, an empty note."""
    out: list[str] = []
    f = tool.out_file
    if not f.exists():
        out.append("there is no pretender file yet: run `pretender build` with the arguments of a `pretender check` that passed")
    else:
        r = tool.run_harness("pretender", "check", "--file", str(f))
        data = r.data if r.ok and isinstance(r.data, dict) else None
        if data is None:
            out.append(f"the built file could not be checked ({(r.error or {}).get('code')}: {(r.error or {}).get('message')}): build it again")
        else:
            got = ((data.get("design") or {}).get("nation") or {}).get("id")
            if got != nation.id:
                out.append(f"the built file is for nation {got}, not {nation.id}: build it for your nation")
            for e in data.get("errors") or []:
                out.append(f"the built file is not legal: {e.get('code')}: {e.get('message')}")
    note = notes.read()
    if not note.strip():
        out.append("the strategy note is empty: write it with `notes write`")
    else:
        standing, opening = prompt.split_design_note(note)
        if not standing:
            out.append("the strategy note has no standing part: it starts with `# Standing`, and the line `# Opening` "
                       "starts the part for the first turns")
        elif len(standing) > STANDING_MAX_CHARS:
            out.append(f"the standing part of the note is {len(standing)} characters, the limit is {STANDING_MAX_CHARS}: "
                       "it is in the player's prompt every turn. Cut what the national guide already says and move "
                       "the reasoning and the first turns under `# Opening`")
        if standing and not opening:
            out.append("the strategy note has nothing under `# Opening`: why this design, and the first turns")
    return out


def run_design(nation: str, name: str, seat: Seat, *, say: str = "", force: bool = False, root: Path | None = None,
               backend: Backend | None = None, rivals=(), game_mods=()) -> DesignReport:
    from .player import DOM_SCHEMA, MANUAL_SCHEMA, NOTES_SCHEMA   # the tool schemas are the play run's
    t_start = time.perf_counter()
    root = root or home()
    d = design_dir(name, root)
    if (d / "usage.json").exists() and not force:
        raise AlreadyDesigned(f"{d} holds a finished design run (use --force to run it again, or another --name)")
    pre = prepare(nation, name, seat, say, root, rivals, game_mods)
    nat, tool = pre.nation, pre.tool
    if backend is None:
        backend = scripted_backend(pre.options) if seat.backend == "scripted" else make_backend(seat)
    if d.exists():
        shutil.rmtree(d)
    log = TurnLog(d)
    notes = NotesStore(d / "strategy.md", max_chars=DESIGN_NOTE_MAX)

    def dom_fn(inp: dict) -> tuple[str, bool]:
        res = tool.run(str(inp.get("args", "")))
        log.event("dom", args=inp.get("args"), argv=res.argv, exit_code=res.exit_code, seconds=round(res.seconds, 3),
                  truncated=res.truncated, envelope=res.envelope)
        log.call_line(f"dom {inp.get('args')}  ->  {'ok' if res.ok else 'ERR ' + str((res.error or {}).get('code'))}"
                      f", {len(res.stdout)} B, {res.seconds * 1000:.0f} ms{' (truncated)' if res.truncated else ''}")
        return res.text, not res.ok

    def notes_fn(inp: dict) -> tuple[str, bool]:
        action = inp.get("action")
        if action == "read":
            return notes.read() or "(no strategy note yet)", False
        if action != "write":
            return "ERROR: there is no findings file in a design run; `write` saves the strategy note", True
        out = notes.write(str(inp.get("text", "")))
        log.call_line(f"notes write  ->  {out}")
        return out, out.startswith("ERROR")

    def manual_fn(inp: dict) -> tuple[str, bool]:
        out, err = pre.manual.tool(str(inp.get("action", "")), str(inp.get("query", "")), int(inp.get("part") or 1))
        log.call_line(f"manual {inp.get('action')} {inp.get('query', '')!r}  ->  {len(out)} chars")
        return out, err

    tools = [ToolSpec("dom", "Run one dom command (`static ...` or `pretender ...`). Pass the arguments that follow the "
                             "word `dom` in the manual.", DOM_SCHEMA, dom_fn),
             ToolSpec("notes", "Read or replace the strategy note: what the player of this nation gets from you.",
                      NOTES_SCHEMA, notes_fn)]
    if pre.manual.available:
        tools.append(ToolSpec("manual", "The official Dominions 6 manual: `toc` lists sections, `search` finds the sections "
                                        "containing all the given words (else the 3 with the most of them), `read` returns a "
                                        "section (long ones in parts).",
                              MANUAL_SCHEMA, manual_fn))

    log.save_json("prompt.json", {"hash": prompt.prompt_hash(pre.blocks), "model": seat.model, "effort": seat.effort,
                                  "backend": seat.backend, "blocks": pre.blocks, "message": pre.message})
    if seat.national and not prompt.national_path(nat.stem, seat.national).exists():
        log.call_line(f"harness: no national guide {prompt.national_path(nat.stem, seat.national)}")
    log.call_line(f"harness: dom pretender options --nation {nat.id}  ->  ok, {len(pre.options.get('rows') or [])} forms")
    report = DesignReport(name, nat, d, tool.out_file)
    log.event("start", design=name, nation=nat.__dict__, seat=seat.__dict__, say=say, rivals=resolve_rivals(rivals))

    session = backend.start(pre.blocks, tools, lambda ev, **f: log.event(ev, **f), seat.max_tool_calls)
    try:
        try:
            report.stop_reason = session.send(pre.message)
            if report.stop_reason == "refusal":
                report.outcome = "refusal"
            _accept(report, seat, tool, notes, session, log)
        finally:
            close = getattr(session, "close", None)
            if close:
                close()
    except Exception as e:  # noqa: BLE001 - archive what happened, then re-raise
        report.outcome = "error"
        report.errors.append(repr(e))
        log.event("error", error=repr(e))
        _write_report(report, seat, tool, session, log, notes, t_start)
        raise
    _write_report(report, seat, tool, session, log, notes, t_start)
    return report


def _accept(report: DesignReport, seat: Seat, tool: DesignTool, notes: NotesStore, session, log: TurnLog) -> None:
    """The run counts when the file exists, passes `check` and the note is written; otherwise the model gets
    `max_fix_rounds` messages saying what is missing, with a few calls each."""
    for attempt in range(seat.max_fix_rounds + 1):
        left = problems(tool, notes, report.nation)
        log.event("finalize", step="check", attempt=attempt, ok=not left, problems=left)
        if not left:
            if report.outcome != "refusal":
                report.outcome = "completed"
            return
        if attempt == seat.max_fix_rounds or report.outcome == "refusal":
            report.errors += left
            break
        log.call_line(f"harness: fix round {attempt + 1}: {'; '.join(left)}")
        session.max_tool_calls = session.tool_calls + FIX_ROUND_CALLS
        stop = session.send("The design run is not finished:\n\n" + "\n".join(f"- {p}" for p in left)
                            + f"\n\nYou have {FIX_ROUND_CALLS} more tool calls for this.")
        log.event("finalize", step="fix_round", stop_reason=stop)
    if report.outcome != "refusal":
        report.outcome = "design_failed"


def _write_report(report: DesignReport, seat: Seat, tool: DesignTool, session, log: TurnLog, notes: NotesStore,
                  t_start: float) -> None:
    report.tool_calls = session.tool_calls
    report.usage = session.usage.as_dict()
    cost = getattr(session, "cost_usd", None)
    if getattr(session, "provider", None) == "zai":
        report.cost = None
    elif cost is not None:
        report.cost = cost
    else:
        report.cost = estimate_cost(seat.model, session.usage) if seat.backend == "anthropic" else 0.0
    report.credits = getattr(session, "credits", None)
    report.seconds = round(time.perf_counter() - t_start, 1)
    f = tool.out_file
    if f.exists():
        shown = tool.run_harness("pretender", "show", str(f))
        report.design = shown.data if shown.ok else None
        built_json = f.with_suffix(".json")      # `pretender build` writes the design next to the file
        if built_json.exists():
            built_json.replace(f.with_name("design.json"))
    log.save_json("usage.json", {"outcome": report.outcome, "stop_reason": report.stop_reason, "tool_calls": report.tool_calls,
                                 "usage": report.usage, "cost_usd": report.cost, "seconds": report.seconds,
                                 "errors": report.errors, "model": seat.model, "effort": seat.effort,
                                 "backend": seat.backend, "nation": report.nation.__dict__,
                                 "file": f.name if f.exists() else None, "notes_written": notes.writes,
                                 "design": report.design,
                                 **({"provider": seat.provider, "credits": report.credits}
                                    if seat.provider != "anthropic" else {})})
    log.event("end", outcome=report.outcome, tool_calls=report.tool_calls, cost_usd=report.cost, seconds=report.seconds)


def design_line(design: dict | None) -> str:
    """One line for the console: the god as built."""
    if not design:
        return "(no file)"
    bless = ", ".join((f"{e['count']}x " if e.get("count", 1) > 1 else "") + e["name"] for e in design.get("bless") or [])
    form = design.get("form") or {}
    return (f"{form.get('name')} ({form.get('id')}), {design.get('awake')}, paths {design.get('paths') or '-'}, dominion "
            f"{design.get('dominion')}, {design.get('scales')}; bless: {bless or 'none'}; "
            f"points left {(design.get('points') or {}).get('points_left')}")


def note_for_seat(root: Path, seat: Seat) -> tuple[str, str]:
    """(standing, opening) of the strategy note of the design a seat names (`design = "designs/<name>"`): the
    standing part goes into the seat's system prompt every turn, the opening part into its first turn's message.
    An error when the folder has no note or holds another nation's pretender: a wrong hand-over misleads the
    whole game."""
    if not seat.design:
        return "", ""
    d = Path(seat.design) if Path(seat.design).is_absolute() else root / seat.design
    note = d / "strategy.md"
    if not note.exists():
        raise FileNotFoundError(f"seat {seat.nation_file}: design folder {d} has no strategy.md (run `domplay design`)")
    if not (d / f"{seat.nation_file}.2h").exists():
        other = sorted(p.name for p in d.glob("*.2h"))
        raise ValueError(f"seat {seat.nation_file}: design folder {d} holds {other or 'no pretender file'}, "
                         f"not {seat.nation_file}.2h")
    return prompt.split_design_note(note.read_text(encoding="utf-8"))


def secrets_file(root: Path | None = None) -> Path:
    """Passwords of exported pretenders: `<home>/secrets/pretenders.json` (git-ignored, outside `runs/` and
    `designs/`). Only the operator reads it; nothing in it reaches a prompt, a transcript or a log."""
    from .config import home
    return (root or home()) / "secrets" / "pretenders.json"


def pretender_password(name: str, root: Path | None = None) -> str:
    """The password of a design's exported pretender, made on first use and kept in `secrets_file`."""
    import secrets as _secrets
    f = secrets_file(root)
    try:
        known = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        known = {}
    if name not in known:
        # four lower-case letters and four digits, no look-alike characters: easy to type into the game by hand,
        # and enough for a game among friends (user, 2026-11-17)
        known[name] = ("".join(_secrets.choice("abcdefghjkmnpqrstuvwxyz") for _ in range(4))
                       + "".join(_secrets.choice("23456789") for _ in range(4)))
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(known, indent=1), encoding="utf-8")
    return known[name]


def seat_password(seat, root: Path | None = None) -> str:
    """The password of a seat's nation for a game on a server: the entry of the seat's design in `secrets_file`
    (the one `export-design --password` made), else an entry under the seat's file name (put there by hand for a
    pretender made in the game). "" when there is none. Never created here, never logged."""
    try:
        known = json.loads(secrets_file(root).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    for key in (Path(seat.design).name if seat.design else "", seat.nation_file):
        if key and isinstance(known.get(key), str):
            return known[key]
    return ""


def export_design(name: str, save_dir: Path, root: Path | None = None, protect: bool = False) -> Path:
    """Copy a design's pretender file into the game's own pretender folder (`<save dir>/newlords/`) under the
    game's naming, `<era>_<nation>_<N>.2h` with the first free N, so the game's pretender tool lists it. A file
    there with the same bytes is reused, not copied again. Returns the path in `newlords`.

    `protect`: the exported copy gets a password (`pretender_password`), as a game on a server needs: without one
    anybody can open the position. The design run's own file stays as the model built it, so the model never
    holds the password."""
    d = design_dir(name, root)
    files = sorted(d.glob("*.2h"))
    if len(files) != 1:
        raise FileNotFoundError(f"{d} holds {[f.name for f in files] or 'no pretender file'}: expected one .2h "
                                "(run `domplay design` first)")
    src = files[0]
    lords = Path(save_dir) / "newlords"
    lords.mkdir(parents=True, exist_ok=True)
    data = src.read_bytes()
    if protect:
        from dom_adapter import pretender as PR
        data = PR.set_password(data, pretender_password(name, root))
    n = 0
    while True:
        dest = lords / f"{src.stem}_{n}.2h"
        if not dest.exists():
            break
        if dest.read_bytes() == data:
            return dest
        n += 1
    dest.write_bytes(data)
    return dest


def read_usage(d: Path) -> dict:
    try:
        return json.loads((d / "usage.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
