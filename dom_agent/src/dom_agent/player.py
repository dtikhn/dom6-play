"""One turn for one LLM seat: read, decide, record, write, end turn, archive."""
from __future__ import annotations

import csv
import json
import secrets
import shlex
import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import mods, prompt
from .backend import Backend, ToolSpec, estimate_cost, make_backend
from .config import GameConfig, Seat
from .design import note_for_seat
from .diplomacy import Caps, Guard
from .domtool import DomTool
from .screen import Screen
from .effects import effects_report
from .kpi import trend_line, turn_kpis
from .gamefiles import seat_status
from .manual import Manual
from .notes import FindingsStore, NotesStore, notes_limit
from .operator_inbox import OperatorInbox
from .review import snapshot_dir
from .transcript import TurnLog


class NeedsFreshOrderFile(Exception):
    """The .2h is missing or from another turn; nothing can be written."""


class UnreadableTurnFile(Exception):
    """The CLI could not read the whole turn file, or its game version was never checked: the seat must not play on
    figures that may be wrong (dom_adapter RE_LOG E69). Raised before the model is called."""


# `show summary` warnings that stop a seat before its turn
UNREADABLE = ("TURN_FILE_PARTLY_READ", "UNCHECKED_FILE_VERSION")


class AlreadyPlayed(Exception):
    pass


@dataclass
class TurnReport:
    game: str
    nation_file: str
    turn: int
    run_dir: Path
    outcome: str = "completed"       # completed | budget_exhausted | write_failed | game_over | refusal | error
    tool_calls: int = 0
    stop_reason: str | None = None
    ended: bool = False
    wrote: bool = False
    cost: float | None = None        # this turn's cost (claude-code: the delta of the CLI's cumulative estimate)
    cost_cumulative: float | None = None   # claude-code: the CLI's running total for the whole conversation
    utilization: dict = field(default_factory=dict)   # claude-code: subscription window utilization after the turn
    usage: dict = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    seconds: float = 0.0
    study_tool_calls: int = 0        # calls spent in the study phase before this turn (first turn of a session)
    restarted: bool = False          # the turn had been started before (and interrupted)
    session_id: str | None = None    # claude-code: the conversation this turn belongs to
    session_turn: int | None = None  # persistent: this turn's place in its conversation (1 = the first)
    context_tokens: int | None = None   # claude-code: the size of the turn's last request (input + cache)
    handoff: dict | None = None      # persistent: {reason, ok, ...} when the conversation was rolled over after the turn
    rival_provinces: str = ""        # provinces held by each other nation (independents left out), e.g. "Ulm:5 Man:7"
    credits: float | None = None     # provider zai: z.ai credits the turn spent (study and handoff included)
    credits_left: dict = field(default_factory=dict)   # provider zai: {five_hour, seven_day: credits remaining} after it


DOM_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["args"],
              "properties": {"args": {"type": "string",
                                      "description": "Everything after the word `dom`, e.g. `show commanders` or `order move 152 24`."}}}
MANUAL_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["action", "query", "part"],
                 "properties": {"action": {"type": "string", "enum": ["toc", "search", "read"]},
                                "query": {"type": "string", "description": "search words, or the section number/title to read; empty for toc"},
                                "part": {"type": "integer", "description": "part of a long section to read (1 = first)"}}}
NOTES_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["action", "text"],
                "properties": {"action": {"type": "string", "enum": ["read", "write", "add_finding", "read_findings"]},
                               "text": {"type": "string", "description": "`write`: the full new notes. `add_finding`: one "
                                        "entry for the findings file (the harness adds the turn). Empty for the reads."}}}


def changes_game(args: str) -> bool:
    """True for the dom commands that record or write orders (refused in the study phase).
    `order ... --check` only asks, and `orders list` only reads."""
    try:
        from .domtool import split_args
        toks = split_args(args)
    except ValueError:
        return False
    if toks and toks[0] == "dom":
        toks = toks[1:]
    if not toks:
        return False
    if toks[0] == "order":
        return "--check" not in toks
    if toks[0] == "orders":
        return toks[1:2] != ["list"]
    return toks[0] == "write"


REFUSALS = {
    "study": json.dumps({"ok": False, "error": {
        "code": "STUDY_PHASE", "message": "orders and writes are refused in the study phase; the turn starts with the next message",
        "hint": "`order --check <kind> ...` tests an order without recording it"}}),
    "handoff": json.dumps({"ok": False, "error": {
        "code": "HANDOFF", "message": "orders and writes are refused during the handoff: the turn is already written",
        "hint": "read what you need, then `notes write` the handoff"}})}


def _copy_game_files(game_dir: Path, nation_file: str, dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    for suffix in (".trn", ".2h", ".orders.json"):
        p = game_dir / f"{nation_file}{suffix}"
        if p.exists():
            shutil.copy(p, dest / p.name)


def host_report_for(cfg: GameConfig, seat: Seat, turn: int, nation_id: int | None, nation_name: str | None) -> str:
    """The host's verdicts on this seat's orders of the previous turn, when the service hosted it
    (`turns/t<turn-1>/host.json`, written by the orchestrator from `dom game host`). Empty in GUI-hosted games."""
    if turn is None or turn < 2:
        return ""
    p = snapshot_dir(cfg, turn - 1) / "host.json"
    if not p.exists():
        return ""
    try:
        host = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    if host.get("turn_after") not in (None, turn):
        return ""
    return prompt.host_report(host, seat.nation_file, nation_id=nation_id, nation_name=nation_name)


def effects_for(cfg: GameConfig, seat: Seat, turn: int | None, run_dir: Path, log: TurnLog) -> str:
    """effects.py's block: last turn's orders that left no visible effect. Orders the host report already lists as
    rejected are left out. Any failure is logged and gives no block: the check must never cost the turn."""
    if not turn or turn < 2:
        return ""
    skip: set[int] = set()
    p = snapshot_dir(cfg, turn - 1) / "host.json"
    try:
        host = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
        skip = {c.get("cnr") for r in host.get("rejected_orders") or [] for c in r.get("candidates") or []
                if c.get("file") == seat.nation_file}
    except (OSError, ValueError):
        pass
    try:
        return effects_report(cfg.runs_dir / seat.nation_file / f"t{turn - 1:03d}",
                              run_dir / "before" / f"{seat.nation_file}.trn", seat.nation_file, cfg.save_dir, skip)
    except Exception as e:  # noqa: BLE001
        log.call_line(f"harness: effects check failed: {e!r}")
        return ""


ATTEMPT_LOG = "interrupted-{n}.calls.log"


def earlier_attempts(run_dir: Path) -> dict[str, str]:
    """The call logs of a turn's earlier, interrupted attempts, by the name each is kept under next to the new one
    (`interrupted-1.calls.log`, ...; the latest attempt has the highest number). A replay used to delete them, and
    with them the only record of how far an attempt got (foxgame Ulm T90: the service died between 03:32 and 05:11
    and nothing said whether the seat had played at all)."""
    out: dict[str, str] = {}
    n = 0
    while (run_dir / ATTEMPT_LOG.format(n=n + 1)).exists():
        n += 1
        p = run_dir / ATTEMPT_LOG.format(n=n)
        out[p.name] = p.read_text(encoding="utf-8", errors="replace")
    calls = run_dir / "calls.log"
    out[ATTEMPT_LOG.format(n=n + 1)] = calls.read_text(encoding="utf-8", errors="replace") if calls.exists() else ""
    return out


def model_calls(attempts: dict[str, str]) -> int:
    """How many tool calls the seat made in the latest interrupted attempt (the harness's own lines left out)."""
    if not attempts:
        return 0
    latest = attempts[max(attempts, key=lambda k: int(k.split("-")[1].split(".")[0]))]
    return sum(1 for line in latest.splitlines() if line.strip() and not line.split("  ", 1)[-1].startswith("harness:"))


def previous_trn(cfg: GameConfig, nation_file: str, turn: int | None) -> Path | None:
    """Last turn's .trn of this seat, for the brief's "Since turn N": the seat's own archive
    (runs/<game>/<nation>/t<N-1>/before/), else the game snapshot (runs/<game>/turns/t<N-1>/). None when neither
    exists."""
    if not turn or turn < 2:
        return None
    for p in (cfg.runs_dir / nation_file / f"t{turn - 1:03d}" / "before" / f"{nation_file}.trn",
              snapshot_dir(cfg, turn - 1) / f"{nation_file}.trn"):
        if p.exists():
            return p
    return None


def _nation_names(cfg: GameConfig) -> dict[str, str]:
    """nation file -> nation name for the seats, from the game data the turn files use (mods included)."""
    from dom_adapter.staticdata.loader import STATIC
    by_file = {r.get("file_name_base"): r.get("name") for r in STATIC.nations.values()}
    return {s.nation_file: by_file.get(s.nation_file) or s.nation_file for s in cfg.seats}


def play_turn(cfg: GameConfig, seat: Seat, *, directive: str = "", force: bool = False,
              backend: Backend | None = None) -> TurnReport:
    t_start = time.perf_counter()
    st = seat_status(cfg.game_dir, seat.nation_file)
    if not st["trn_exists"]:
        raise FileNotFoundError(f"{st['trn']} not found")
    turn = st["turn"]
    run_dir = cfg.runs_dir / seat.nation_file / f"t{turn:03d}"
    if (run_dir / "usage.json").exists() and not force:
        raise AlreadyPlayed(f"{run_dir} exists: turn {turn} was already played (use --force to replay)")
    be = backend or make_backend(seat)
    check_quota = getattr(be, "check_quota", None)
    if callable(check_quota):   # zai: wait for the window rather than run out of credits half-way through the turn
        check_quota(last_credits(cfg.runs_dir / seat.nation_file, turn))
    restarted = run_dir.exists()
    earlier = earlier_attempts(run_dir) if restarted else {}
    if run_dir.exists() and force:
        shutil.rmtree(run_dir)
    log = TurnLog(run_dir)
    if force:
        for name, text in earlier.items():   # the interrupted attempts' call logs are evidence: kept beside the new one
            (run_dir / name).write_text(text, encoding="utf-8")
    tool = DomTool(cfg.name, seat.nation_file, cfg.save_dir, allow_unconfirmed=seat.allow_unconfirmed,
                   max_result_chars=seat.max_result_chars, strip_unconfirmed=seat.strip_unconfirmed)
    modded = mods.use(cfg.mods)        # a modded game: dom reads the mods' data (nothing happens for vanilla)
    # other players' text: checked by rule and fenced before the model, the transcript or the logs see it; and the
    # operator's limits on what the seat sends out (the same in local and remote games)
    tool.screen = Screen(mode=seat.message_screen, nonce=secrets.token_hex(4), turn=turn,
                         quarantine=cfg.runs_dir / seat.nation_file / "quarantine")
    tool.guard = Guard(Caps.of(seat), tool.run_harness)
    init_result = None
    if not st["fresh"]:
        what = "missing" if not st["h2_exists"] else f"from turn {st['h2_turn']}"
        if not seat.auto_init:
            raise NeedsFreshOrderFile(
                f"{seat.nation_file}.2h is {what} but the turn file is turn {turn}. Open this nation in the game "
                f"once (save and quit) or run `dom init`, then run again (or set auto_init = true).")
        r = tool.run_harness("init", "--force")
        if not r.ok:
            raise NeedsFreshOrderFile(f"{seat.nation_file}.2h is {what}; `dom init` failed: {r.error}")
        init_result = r.data
        log.event("init", was=what, result=r.data)
        log.call_line(f"harness: dom init ({what})  ->  ok, turn {r.data.get('turn')}")
    _copy_game_files(cfg.game_dir, seat.nation_file, run_dir / "before")
    notes = NotesStore(cfg.runs_dir / seat.nation_file / "notes.md", max_chars=notes_limit(turn))
    notes_before = notes.read()
    # the designer's note: its standing part in the system prompt every turn, its opening part once, on the seat's
    # first turn, before it has notes of its own
    design_standing, design_opening = note_for_seat(cfg.root, seat)
    design_note = design_opening if not notes_before.strip() else ""
    findings = FindingsStore(cfg.runs_dir / seat.nation_file / "findings.md")
    inbox = OperatorInbox(cfg.runs_dir / seat.nation_file)
    inbox_now = inbox.read()        # read once: what this turn delivers is what is marked delivered after it
    operator_new = "\n\n".join(x for x in (directive.strip(), inbox_now.new) if x)

    phase = {"readonly": None}       # "study" | "handoff": orders and writes are refused

    def dom_fn(inp: dict) -> tuple[str, bool]:
        ro = phase["readonly"]
        if ro and changes_game(str(inp.get("args", ""))):
            log.event("dom", args=inp.get("args"), refused=f"{ro} phase")
            log.call_line(f"dom {inp.get('args')}  ->  refused ({ro} phase)")
            return REFUSALS[ro], True
        res = tool.run(str(inp.get("args", "")))
        log.event("dom", args=inp.get("args"), argv=res.argv, exit_code=res.exit_code, seconds=round(res.seconds, 3),
                  truncated=res.truncated, envelope=res.envelope)
        log.call_line(f"dom {inp.get('args')}  ->  {'ok' if res.ok else 'ERR ' + str((res.error or {}).get('code'))}"
                      f", {len(res.stdout)} B, {res.seconds * 1000:.0f} ms{' (truncated)' if res.truncated else ''}")
        return res.text, not res.ok

    def notes_fn(inp: dict) -> tuple[str, bool]:
        action = inp.get("action")
        if action == "read":
            return notes.read() or "(no notes yet)", False
        if action == "read_findings":
            return "\n".join(findings.entries()) or "(no findings yet)", False
        if action == "add_finding":
            out = findings.append(turn, str(inp.get("text", "")))
            log.call_line(f"notes add_finding  ->  {out}")
            return out, out.startswith("ERROR")
        out = notes.write(str(inp.get("text", "")))
        log.call_line(f"notes write  ->  {out}")
        return out, out.startswith("ERROR")

    manual = Manual(extra=mods.mod_documents(cfg.mods)) if cfg.mods else Manual()

    def manual_fn(inp: dict) -> tuple[str, bool]:
        out, err = manual.tool(str(inp.get("action", "")), str(inp.get("query", "")), int(inp.get("part") or 1))
        log.call_line(f"manual {inp.get('action')} {inp.get('query', '')!r}  ->  {len(out)} chars")
        return out, err

    tools = [ToolSpec("dom", "Run one dom command. Pass the arguments that follow the word `dom` in the manual.", DOM_SCHEMA, dom_fn),
             ToolSpec("notes", "Read or replace your private notes (memory that survives to the next turn); add an entry "
                               "to, or read, your append-only findings file.", NOTES_SCHEMA, notes_fn)]
    if manual.available:
        tools.append(ToolSpec("manual", "The official Dominions 6 manual: `toc` lists sections, `search` finds the sections "
                                        "containing all the given words (else the 3 with the most of them), `read` returns a "
                                        "section (long ones in parts).",
                              MANUAL_SCHEMA, manual_fn))

    if seat.persistent_session and hasattr(be, "session_dir") and be.session_dir is None:
        be.session_dir = cfg.runs_dir / seat.nation_file      # every turn of this seat in one conversation
    persistent = getattr(be, "session_dir", None) is not None
    blocks = prompt.system_blocks(seat.persona_text(cfg.root), persistent=persistent,
                                  allow_unconfirmed=seat.allow_unconfirmed, show_unconfirmed=not seat.strip_unconfirmed,
                                  nation_file=seat.nation_file, national=seat.national,
                                  design_standing=design_standing, mods_text=mods.mods_text(cfg.mods) if modded else "",
                                  roster=prompt.roster_text(cfg.seats, seat.nation_file, _nation_names(cfg),
                                                            masked=cfg.roster == "masked") if cfg.roster else "")
    if seat.design and not design_standing:
        log.call_line(f"harness: the design note of {seat.design} has no standing part (no `# Opening` heading): "
                      "it is shown on the first turn only")
    if seat.national and not prompt.national_path(seat.nation_file, seat.national).exists():
        log.call_line(f"harness: no national guide {prompt.national_path(seat.nation_file, seat.national)}")
    log.save_json("prompt.json", {"hash": prompt.prompt_hash(blocks), "model": seat.model, "effort": seat.effort,
                                  "backend": seat.backend, "persistent_session": persistent, "blocks": blocks})
    summary = tool.run("show summary")
    bad = [w for w in (summary.envelope or {}).get("warnings") or [] if isinstance(w, dict) and w.get("code") in UNREADABLE]
    if bad:
        log.event("unreadable_turn_file", warnings=bad)
        log.call_line("harness: the turn file is not fully readable: " + "; ".join(w.get("message", w["code"]) for w in bad))
        raise UnreadableTurnFile(f"{seat.nation_file} turn {turn}: " + "; ".join(w["code"] for w in bad)
                                 + ": update dom_adapter for this game version before the seat plays")
    nation_label = seat.nation_file
    nation_id = nation_name = None
    if summary.ok:
        g = summary.envelope.get("game") or {}
        n = g.get("nation") or {}
        nation_id, nation_name = n.get("id"), n.get("name")
        nation_label = f"{n.get('name', seat.nation_file)} (nation {n.get('id')}, file {seat.nation_file})"
    prev = previous_trn(cfg, seat.nation_file, turn)
    brief_r = tool.run("show brief --text" + (f" --prev {shlex.quote(prev.as_posix())}" if prev else ""))
    if brief_r.ok and isinstance(brief_r.data, dict) and brief_r.data.get("text"):
        brief = brief_r.data["text"]
        (run_dir / "brief.md").write_text(brief, encoding="utf-8")
    else:
        brief = prompt.BRIEF_FAILED.format(error=(brief_r.error or {}).get("code") or "no text")
        log.call_line(f"harness: show brief --text failed: {brief_r.error}")
    pending = None
    if restarted:   # the interrupted attempt may have left orders in the ledger
        led = tool.run("orders list")
        if led.ok and isinstance(led.data, dict) and not led.data.get("stale"):
            pending = len([o for o in led.data.get("orders") or [] if o.get("kind") != "end_turn"])
    host_text = host_report_for(cfg, seat, turn, nation_id, nation_name)
    effects_text = effects_for(cfg, seat, turn, run_dir, log)
    tr = tool.run("show treasury")
    trend = trend_line(cfg.runs_dir / "metrics.csv", seat.nation_file,
                       tr.data.get("gems") if tr.ok and isinstance(tr.data, dict) else None)
    host_text = "\n\n".join(x for x in (host_text, effects_text, trend) if x)
    tool.calls = 0  # the harness's own calls do not count against the model
    if host_text:
        (run_dir / "host_report.md").write_text(host_text, encoding="utf-8")

    report = TurnReport(cfg.name, seat.nation_file, turn, run_dir, restarted=restarted)
    log.event("start", game=cfg.name, nation_file=seat.nation_file, turn=turn, seat=seat.__dict__, directive=directive,
              operator_new=inbox_now.new, operator_standing=inbox_now.standing, init=init_result, restarted=restarted)

    def on_event(ev: str, **f) -> None:
        log.event(ev, **f)

    session = be.start(blocks, tools, on_event, seat.max_tool_calls)
    report.session_id = getattr(session, "session_id", None)
    try:
        try:
            studied = cfg.runs_dir / seat.nation_file / "studied.json"
            in_session = persistent and getattr(session, "persistent", False)
            is_new = getattr(session, "is_new", True)
            new_episode = in_session and is_new and studied.exists()
            if seat.study_tool_calls > 0 and not studied.exists():   # once per seat: later conversations get the handoff
                _study(report, seat, session, log, phase, studied,
                       prompt.study_message(cfg.name, turn, nation_label, seat.study_tool_calls, manual.available,
                                            design_note=design_note))
                notes_before = notes.read()
                design_note = ""     # the study message carried it; the conversation holds it
            if in_session:
                report.session_turn = session_turns(run_dir, report.session_id)
            stop = session.send(prompt.turn_message(cfg.name, turn, nation_label, notes_before, seat.max_tool_calls,
                                                    operator_new, standing=inbox_now.standing,
                                                    restarted=restarted, pending_orders=pending,
                                                    attempt_calls=model_calls(earlier) if restarted else None,
                                                    notes_limit=notes.max_chars, host_report=host_text,
                                                    brief=brief, notes_in_context=in_session and not is_new and not restarted,
                                                    new_episode=new_episode, horizon=cfg.horizon,
                                                    findings=findings.tail(), design_note=design_note,
                                                    fence_id=tool.screen.nonce))
            inbox.mark_delivered(inbox_now.new, turn, run_dir)
            report.stop_reason = stop
            if stop == "refusal":
                report.outcome = "refusal"
            elif stop == "budget_exhausted":
                report.outcome = "budget_exhausted"
            _finalize(report, seat, tool, session, log)
            reason = rollover_reason(seat, report.session_turn, getattr(session, "context_tokens", None)) if in_session else None
            if reason and report.wrote:
                _handoff(report, session, log, phase, notes, reason)
        except BaseException:
            # the turn is lost: the model's process goes now, not after it finishes its message against a tool server
            # that is going away (foxgame Marignon T40, T53: after a Ctrl-C the orphaned claude kept calling and got
            # ECONNRESET / ECONNREFUSED, then wrote "Nothing has been ordered" into the conversation)
            abort = getattr(session, "abort", None)
            if abort:
                abort()
            raise
        finally:
            close = getattr(session, "close", None)
            if close:
                close()
    except Exception as e:  # noqa: BLE001 - archive what happened, then re-raise
        report.outcome = "error"
        report.errors.append(repr(e))
        log.event("error", error=repr(e))
        _log_diplomacy(tool, log)
        _write_report(report, seat, tool, session, log, cfg, notes, t_start)
        raise
    _log_diplomacy(tool, log)
    _write_report(report, seat, tool, session, log, cfg, notes, t_start)
    return report


def _log_diplomacy(tool: DomTool, log: TurnLog) -> None:
    """What the message screen withheld or flagged and what the gift limits refused, without the withheld text
    (that is in the seat's quarantine folder, for the operator)."""
    for h in getattr(tool.screen, "hits", []):
        log.event("screen", nation=h.nation, nation_id=h.nation_id, message_id=h.message_id, rules=h.rules,
                  mode=tool.screen.mode)
        log.call_line(f"harness: message screen ({tool.screen.mode}): message {h.message_id} from {h.nation} "
                      f"tripped {', '.join(h.rules)}")
    for r in getattr(tool.guard, "refused", []):
        log.event("diplomacy_limit", refusal=r)
        log.call_line(f"harness: diplomacy limit: {r[:160]}")


def _study(report: TurnReport, seat: Seat, session, log: TurnLog, phase: dict, marker: Path, message: str) -> None:
    """The read-only study phase: the manual, the game data, the CLI. Its calls have their own budget."""
    log.event("study", step="start", max_tool_calls=seat.study_tool_calls)
    log.call_line(f"harness: study phase, up to {seat.study_tool_calls} tool calls, orders refused")
    phase["readonly"] = "study"
    session.max_tool_calls = seat.study_tool_calls
    try:
        stop = session.send(message)
    finally:
        phase["readonly"] = None
    report.study_tool_calls = session.tool_calls
    session.max_tool_calls = session.tool_calls + seat.max_tool_calls   # the turn's own budget on top
    marker.write_text(json.dumps({"turn": report.turn, "tool_calls": session.tool_calls, "stop_reason": stop,
                                  "session_id": report.session_id}), encoding="utf-8")
    log.event("study", step="end", stop_reason=stop, tool_calls=session.tool_calls)
    log.call_line(f"harness: study phase done ({session.tool_calls} calls, {stop}); the turn starts")


def session_turns(run_dir: Path, session_id: str | None) -> int:
    """This turn's place in its conversation: 1 + the run of directly preceding turns archived with the same session."""
    try:
        turn = int(run_dir.name[1:])
    except ValueError:
        return 1
    n = 1
    if not session_id:
        return n
    for t in range(turn - 1, 0, -1):
        p = run_dir.parent / f"t{t:03d}" / "usage.json"
        try:
            sid = json.loads(p.read_text(encoding="utf-8")).get("session_id") if p.exists() else None
        except (OSError, ValueError):
            sid = None
        if sid != session_id:
            break
        n += 1
    return n


def rollover_reason(seat: Seat, session_turn: int | None, context_tokens: int | None) -> str | None:
    """Why the conversation should end after this turn (episodic rollover), or None."""
    if seat.session_max_turns > 0 and session_turn and session_turn >= seat.session_max_turns:
        return f"{session_turn} turn{'' if session_turn == 1 else 's'} in this conversation"
    if seat.session_max_context_tokens > 0 and context_tokens and context_tokens >= seat.session_max_context_tokens:
        return f"the conversation reached {context_tokens // 1000}k tokens"
    return None


HANDOFF_TOOL_CALLS = 12   # a few reads, findings not yet in the file, one `notes write`


def previous_handoff(seat_dir: Path, turn: int) -> str:
    """The handoff that ended the previous conversation: `handoff.md` in the seat folder (saved after every handoff),
    else the notes archived with the latest earlier turn whose usage.json records a successful handoff."""
    p = seat_dir / "handoff.md"
    if p.exists():
        return p.read_text(encoding="utf-8")
    for t in range(turn - 1, 0, -1):
        d = seat_dir / f"t{t:03d}"
        try:
            h = json.loads((d / "usage.json").read_text(encoding="utf-8")).get("handoff") if (d / "usage.json").exists() else None
        except (OSError, ValueError):
            h = None
        if isinstance(h, dict) and h.get("ok") and (d / "notes.md").exists():
            return (d / "notes.md").read_text(encoding="utf-8")
    return ""


def _handoff(report: TurnReport, session, log: TurnLog, phase: dict, notes: NotesStore, reason: str) -> None:
    """End the conversation under our control: the seat writes the handoff into its notes (orders refused), then the
    session is retired and the next turn starts a new one. A failed handoff retires nothing: the next turn is still
    due for a rollover and tries again."""
    log.event("handoff", step="start", reason=reason)
    log.call_line(f"harness: handoff ({reason}), up to {HANDOFF_TOOL_CALLS} tool calls, orders refused")
    writes_before = notes.writes
    phase["readonly"] = "handoff"
    session.max_tool_calls = session.tool_calls + HANDOFF_TOOL_CALLS
    try:
        stop = session.send(prompt.handoff_message(report.turn, reason, notes.max_chars, HANDOFF_TOOL_CALLS,
                                                   previous=previous_handoff(notes.path.parent, report.turn)))
    except Exception as e:  # noqa: BLE001 - the turn is written; keep the conversation and try again next turn
        report.handoff = {"reason": reason, "ok": False, "error": repr(e)}
        log.event("handoff", step="failed", error=repr(e))
        log.call_line(f"harness: handoff failed ({e!r}); the conversation continues")
        return
    finally:
        phase["readonly"] = None
    wrote = notes.writes > writes_before
    if wrote:   # the next handoff is compared with this one
        shutil.copy(notes.path, notes.path.with_name("handoff.md"))
    session.retire(reason, report.turn)
    report.handoff = {"reason": reason, "ok": True, "stop_reason": stop, "notes_written": wrote,
                      "notes_chars": len(notes.read())}
    log.event("handoff", step="end", **report.handoff)
    log.call_line(f"harness: handoff done ({stop}, notes {'written' if wrote else 'NOT written'}); "
                  "the next turn starts a new conversation")


def _finalize(report: TurnReport, seat: Seat, tool: DomTool, session, log: TurnLog) -> None:
    """Make sure the ledger ends the turn and the .2h is written; give the model
    a chance to fix a failed write."""
    verify = " --game-verify" if seat.game_verify else ""
    for attempt in range(seat.max_fix_rounds + 1):
        led = tool.run("orders list")
        kinds = [o.get("kind") for o in (led.data or {}).get("orders", [])] if led.ok else []
        if "end_turn" not in kinds:
            r = tool.run("order end_turn")
            log.event("finalize", step="end_turn", ok=r.ok, envelope=r.envelope)
            if r.game_over:
                report.outcome = "game_over"
                return
        w = tool.run("write" + verify)
        log.event("finalize", step="write", attempt=attempt, ok=w.ok, envelope=w.envelope)
        if w.game_over:      # nothing to fix: there is no next turn
            report.outcome = "game_over"
            return
        if w.ok:
            report.wrote = True
            report.ended = True
            return
        err = w.error or {}
        report.errors.append(f"write failed: {err.get('code')}: {err.get('message')}")
        if attempt < seat.max_fix_rounds and report.outcome not in ("refusal",):
            msg = (f"The harness ran `write` to end your turn and it failed: {err.get('code')}: {err.get('message')}. "
                   f"{('Hint: ' + err['hint'] + '. ') if err.get('hint') else ''}"
                   "Fix the ledger (`orders list`, `orders remove <n>`), run `write`, then `order end_turn` and `write` again. "
                   "You have a few extra tool calls for this.")
            session.max_tool_calls = session.tool_calls + 8
            stop = session.send(msg)
            log.event("finalize", step="fix_round", stop_reason=stop)
    report.outcome = "write_failed"


def previous_usage(run_dir: Path) -> dict:
    """The archived usage.json of this seat's previous turn (runs/<game>/<nation>/t<turn-1>/), or {}."""
    try:
        turn = int(run_dir.name[1:])
    except ValueError:
        return {}
    p = run_dir.parent / f"t{turn - 1:03d}" / "usage.json"
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    except (OSError, ValueError):
        return {}


def last_credits(seat_dir: Path, turn: int) -> float | None:
    """The credits of this seat's latest archived turn before `turn` that recorded them (provider zai)."""
    for t in range(turn - 1, 0, -1):
        p = seat_dir / f"t{t:03d}" / "usage.json"
        try:
            c = json.loads(p.read_text(encoding="utf-8")).get("credits") if p.exists() else None
        except (OSError, ValueError):
            c = None
        if isinstance(c, (int, float)) and c > 0:
            return float(c)
    return None


def cost_delta(cumulative: float, prev: dict, session_id: str | None) -> float:
    """This turn's share of a cumulative conversation cost: the difference from the previous turn's archived
    `cost_usd_cumulative` when that turn belonged to the same conversation, else the whole figure (a new
    conversation, a lost session, or an archive from before this field existed: that turn is overcounted once)."""
    base = prev.get("cost_usd_cumulative")
    if session_id and prev.get("session_id") == session_id and isinstance(base, (int, float)) and base <= cumulative:
        return round(cumulative - base, 6)
    return cumulative


def _write_report(report: TurnReport, seat: Seat, tool: DomTool, session, log: TurnLog, cfg: GameConfig,
                  notes: NotesStore, t_start: float) -> None:
    report.tool_calls = session.tool_calls
    report.usage = session.usage.as_dict()
    cost = getattr(session, "cost_usd", None)   # claude-code: the CLI's cumulative (list-price) estimate for the conversation
    if getattr(session, "provider", None) == "zai":
        report.cost = None                      # no dollar figure: z.ai counts credits (below)
    elif cost is not None:
        report.cost_cumulative = cost
        report.cost = cost_delta(cost, previous_usage(log.dir), report.session_id)
    else:
        report.cost = estimate_cost(seat.model, session.usage) if seat.backend == "anthropic" else 0.0
    util = getattr(session, "utilization", None)
    report.utilization = util() if callable(util) else {}
    report.credits = getattr(session, "credits", None)
    report.credits_left = getattr(session, "credits_left", None) or {}
    report.context_tokens = getattr(session, "context_tokens", None)
    report.seconds = round(time.perf_counter() - t_start, 1)
    _copy_game_files(cfg.game_dir, seat.nation_file, log.dir / "after")
    led = tool.run("orders list")
    if led.ok:
        log.save_json("orders.json", led.data)
    snap = {}
    for cmd in ("show summary", "show treasury", "show research"):
        r = tool.run(cmd)
        snap[cmd.split()[-1]] = r.data if r.ok else {"error": r.error}
    snap["provinces_by_owner"] = provinces_by_owner(tool)
    report.rival_provinces = rival_text(snap["provinces_by_owner"], nation_name(snap.get("summary")))
    snap["kpi"] = turn_kpis(snap.get("treasury"), (led.data or {}).get("orders") if led.ok else None,
                            _rows(tool.run("show commanders --limit 5000")), _rows(tool.run("show thrones")))
    log.save_json("summary.json", snap)
    if notes.path.exists():
        shutil.copy(notes.path, log.dir / "notes.md")
    findings_path = notes.path.with_name("findings.md")
    if findings_path.exists():
        shutil.copy(findings_path, log.dir / "findings.md")
    log.save_json("usage.json", {"outcome": report.outcome, "stop_reason": report.stop_reason, "tool_calls": report.tool_calls,
                                 "usage": report.usage, "cost_usd": report.cost, "cost_usd_cumulative": report.cost_cumulative,
                                 "utilization": report.utilization, "seconds": report.seconds,
                                 "wrote": report.wrote, "ended": report.ended, "errors": report.errors,
                                 "model": seat.model, "effort": seat.effort, "notes_written": notes.writes,
                                 "study_tool_calls": report.study_tool_calls, "restarted": report.restarted,
                                 "session_id": report.session_id, "session_turn": report.session_turn,
                                 "context_tokens": report.context_tokens, "handoff": report.handoff,
                                 "rival_provinces": report.rival_provinces,
                                 **({"provider": seat.provider, "credits": report.credits,
                                     "credits_left": report.credits_left} if seat.provider != "anthropic" else {})})
    _metrics_row(cfg, seat, report, snap)
    log.event("end", outcome=report.outcome, tool_calls=report.tool_calls, cost_usd=report.cost, seconds=report.seconds,
              **({"credits": report.credits} if report.credits is not None else {}))


INDEPENDENTS = {"Independents", "0", "", "?"}


def _rows(res) -> list[dict] | None:
    """A `columns` + `rows` reply as a list of dicts; None when the call failed."""
    d = res.data if res.ok and isinstance(res.data, dict) else None
    if d is None:
        return None
    cols = d.get("columns") or []
    return [dict(zip(cols, r)) for r in d.get("rows") or []]


def provinces_by_owner(tool: DomTool) -> dict:
    """{owner name: provinces} over the whole map as this nation's turn file shows it, largest first ({} on failure)."""
    r = tool.run("show provinces --limit 5000")
    d = r.data if r.ok and isinstance(r.data, dict) else {}
    cols, rows = d.get("columns") or [], d.get("rows") or []
    if "owner" not in cols:
        return {}
    i = cols.index("owner")
    out: dict = {}
    for row in rows:
        k = str(row[i])
        if k.startswith("?"):       # never seen, or out of sight this turn ("? (was Ulm)"): no owner to count
            k = "?"
        out[k] = out.get(k, 0) + 1
    return dict(sorted(out.items(), key=lambda kv: -kv[1]))


def nation_name(summary: object) -> str | None:
    """The seat's own nation name from `show summary` data, if it says."""
    if not isinstance(summary, dict):
        return None
    n = summary.get("nation")
    return n.get("name") if isinstance(n, dict) else (n if isinstance(n, str) else None)


def rival_text(by_owner: dict, own_name: str | None = None) -> str:
    """The other nations' province counts, largest first: "Ulm:12 Man:9" (independents and this nation left out)."""
    return " ".join(f"{k}:{v}" for k, v in by_owner.items() if k not in INDEPENDENTS and k != own_name)


def _metrics_row(cfg: GameConfig, seat: Seat, report: TurnReport, snap: dict) -> None:
    s, t, r = snap.get("summary") or {}, snap.get("treasury") or {}, snap.get("research") or {}
    schools = r.get("schools") if isinstance(r, dict) else None
    levels = [x.get("level") or 0 for x in schools] if isinstance(schools, list) else None
    per_turn = (r.get("per_turn") or {}).get("estimate") if isinstance(r, dict) and isinstance(r.get("per_turn"), dict) else None
    p = cfg.runs_dir / "metrics.csv"
    util = report.utilization or {}
    five = util.get("five_hour")
    # the window's growth since this seat's previous turn: seats on different providers (Fable on the subscription,
    # GLM on z.ai) report different windows, so another seat's row is no base (foxgame_test T2 read 0.39 = Fable's
    # window minus GLM's). None when the window reset in between (the value fell) or there is nothing to compare with.
    # Other use of the same window between this seat's turns (another seat on it, an operator's session) is included
    prev_five = _last_metrics_value(p, "five_hour_util", nation_file=seat.nation_file)
    five_delta = round(five - prev_five, 4) if five is not None and prev_five is not None and five >= prev_five else None
    row = {"game": cfg.name, "nation_file": seat.nation_file, "turn": report.turn, "model": seat.model, "effort": seat.effort,
           "outcome": report.outcome, "tool_calls": report.tool_calls, "cost_usd": report.cost,
           "cost_usd_cumulative": report.cost_cumulative, "requests": report.usage.get("requests"),
           "input_tokens": report.usage.get("input_tokens"), "output_tokens": report.usage.get("output_tokens"),
           "cache_read": report.usage.get("cache_read_input_tokens"), "cache_creation": report.usage.get("cache_creation_input_tokens"),
           "five_hour_util": five, "five_hour_delta": five_delta, "seven_day_util": util.get("seven_day"),
           "credits": report.credits,
           "seconds": report.seconds, "context_tokens": report.context_tokens, "session_turn": report.session_turn,
           "handoff": (report.handoff or {}).get("reason", "") if (report.handoff or {}).get("ok") else "",
           "provinces_owned": s.get("provinces_owned") if isinstance(s, dict) else None,
           "commanders": s.get("commanders_owned") if isinstance(s, dict) else None,
           "units_visible": s.get("units_visible") if isinstance(s, dict) else None,
           "gold": t.get("gold") if isinstance(t, dict) else None,
           "research_total": sum(levels) if levels is not None else None,
           "research_per_turn": per_turn,
           "rival_provinces": report.rival_provinces,
           **{k: v for k, v in (snap.get("kpi") or {}).items()}}
    append_metrics(p, row)


def _read_metrics(p: Path) -> tuple[list[str], list[dict]]:
    if not p.exists():
        return [], []
    with p.open(newline="", encoding="utf-8") as f:
        rd = csv.DictReader(f)
        return list(rd.fieldnames or []), list(rd)


def _last_metrics_value(p: Path, column: str, nation_file: str | None = None) -> float | None:
    """`column` of the last row of metrics.csv, or of the last row of that seat when `nation_file` is given."""
    _, rows = _read_metrics(p)
    if nation_file is not None:
        rows = [r for r in rows if r.get("nation_file") == nation_file]
    v = rows[-1].get(column) if rows else None
    try:
        return float(v) if v not in (None, "") else None
    except ValueError:
        return None


def append_metrics(p: Path, row: dict) -> None:
    """Append one row to metrics.csv. When the columns changed since the file was written (an older harness),
    the file is rewritten with the new header and the old rows padded, so every row has the same columns."""
    p.parent.mkdir(parents=True, exist_ok=True)
    header, rows = _read_metrics(p)
    if header and header != list(row):
        with p.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(row), extrasaction="ignore")
            w.writeheader()
            for old in rows:
                w.writerow({k: old.get(k) for k in row})
        header = list(row)
    with p.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(row))
        if not header:
            w.writeheader()
        w.writerow(row)
