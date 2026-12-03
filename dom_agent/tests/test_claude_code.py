"""The claude-code backend against a fake `claude` process (tests/fake_claude.py)."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

from dom_agent.backend import BUDGET_MSG, ToolSpec, UsageLimitReached
from dom_agent.claude_code import ClaudeCodeBackend, ClaudeCodeError, find_claude_exe

FAKE = str(Path(__file__).with_name("fake_claude.py"))
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["args"], "properties": {"args": {"type": "string"}}}
BLOCKS = [{"type": "text", "text": "sys prompt", "cache_control": {"type": "ephemeral"}},
          {"type": "text", "text": "# Instructions for this seat\n\nplay well"}]


def start(monkeypatch, mode="normal", max_tool_calls=40, turn_timeout=60, calls_per_msg=1):
    monkeypatch.setenv("FAKE_CLAUDE_MODE", mode)
    monkeypatch.setenv("FAKE_CLAUDE_CALLS", str(calls_per_msg))
    calls, events = [], []

    def dom_fn(inp):
        calls.append(inp["args"])
        return f'{{"ok":true,"cmd":"{inp["args"]}"}}', False

    be = ClaudeCodeBackend(model="sonnet", effort="medium", turn_timeout=turn_timeout, argv_prefix=[sys.executable, FAKE])
    s = be.start(BLOCKS, [ToolSpec("dom", "d", SCHEMA, dom_fn)], lambda ev, **f: events.append((ev, f)), max_tool_calls)
    return s, calls, events


def test_full_loop(monkeypatch):
    s, calls, events = start(monkeypatch)
    try:
        assert "--system-prompt-file" in s.argv and "mcp__dom__dom" in s.argv
        assert s.send("play") == "end_turn"
        assert calls == ["show summary 0"] and s.tool_calls == 1
        kinds = [e for e, _ in events]
        assert kinds == ["user", "cc_init", "cc_rate_limit", "assistant", "tool_result", "assistant", "cc_result"]
        tool_use = events[3][1]["content"][0]
        assert tool_use["name"] == "dom" and "caller" not in tool_use and events[3][1]["stop_reason"] == "tool_use"
        assert events[4][1]["is_error"] is False and events[4][1]["call_index"] == 1
        assert s.usage.requests == 2 and s.usage.input_tokens == 300 and s.usage.output_tokens == 30
        assert s.context_tokens == 5200                   # the last request: input 200 + cache read 5000
        assert s.cost_usd == pytest.approx(0.01)
        # a second message in the same conversation (the harness's fix round)
        assert s.send("fix it") == "end_turn"
        assert s.cost_usd == pytest.approx(0.02) and [e for e, _ in events].count("cc_init") == 1
    finally:
        s.close()
    assert s.proc.poll() is not None and not s.work.exists()
    s.close()  # idempotent


def test_budget(monkeypatch):
    s, calls, events = start(monkeypatch, max_tool_calls=0)
    try:
        assert s.send("play") == "budget_exhausted"
        assert calls == [] and s.tool_calls == 0
        res = [f for e, f in events if e == "tool_result"]
        assert res[0]["is_error"] is True and res[0]["text"] == BUDGET_MSG
    finally:
        s.close()


def test_budget_raised_between_messages(monkeypatch):
    s, calls, events = start(monkeypatch, mode="budget", max_tool_calls=1, calls_per_msg=2)
    try:
        assert s.send("play") == "budget_exhausted" and s.tool_calls == 1
        first = next(f for e, f in events if e == "assistant")   # two streamed blocks, one logged message
        assert [b["name"] for b in first["content"]] == ["dom", "dom"] and first["stop_reason"] == "tool_use"
        s.max_tool_calls = s.tool_calls + 8          # what player._finalize does
        assert s.send("fix it") == "end_turn" and s.tool_calls == 3
        assert calls == ["show summary 0", "show summary 0", "show summary 1"]
    finally:
        s.close()


def test_too_many_over_budget_calls_interrupt(monkeypatch):
    s, calls, events = start(monkeypatch, mode="budget", max_tool_calls=0, calls_per_msg=7)
    try:
        assert s.send("play") == "budget_exhausted"
        assert any(e == "cc_interrupt" for e, _ in events)
    finally:
        s.close()


def test_process_death(monkeypatch):
    s, _, _ = start(monkeypatch, mode="die")
    try:
        with pytest.raises(ClaudeCodeError, match="something broke"):
            s.send("play")
    finally:
        s.close()


def test_timeout_kills(monkeypatch):
    s, _, _ = start(monkeypatch, mode="hang", turn_timeout=2)
    try:
        with pytest.raises(TimeoutError):
            s.send("play")
        assert s.proc.poll() is not None
    finally:
        s.close()


def test_abort_kills_at_once(monkeypatch):
    """A turn being abandoned (Ctrl-C, an exception) ends the model's process now; close() would wait for it to
    finish its message (foxgame Marignon T40, T53: an orphaned claude went on calling a tool server that was gone)."""
    import time
    s, _, _ = start(monkeypatch, mode="hang")
    s._write({"type": "user", "message": {"role": "user", "content": [{"type": "text", "text": "play"}]},
              "parent_tool_use_id": None, "session_id": ""})
    t0 = time.monotonic()
    s.abort()
    assert s.proc.poll() is not None and time.monotonic() - t0 < 12 and not s.work.exists()
    s.abort()     # idempotent, and close() after it too
    s.close()


def test_refusal(monkeypatch):
    s, _, events = start(monkeypatch, mode="refusal")
    try:
        assert s.send("play") == "refusal"
    finally:
        s.close()


def test_usage_dedupe(monkeypatch):
    s, _, _ = start(monkeypatch, mode="dup")
    try:
        assert s.send("play") == "end_turn"
        assert s.usage.requests == 2 and s.usage.input_tokens == 300
    finally:
        s.close()


def test_usage_comes_from_the_result_event(monkeypatch):
    """The block events' usage lacks the thinking tokens; the result event's totals are what the turn used."""
    monkeypatch.setenv("FAKE_CLAUDE_RESULT_USAGE", "1")
    s, _, _ = start(monkeypatch)
    try:
        assert s.send("play") == "end_turn"
        assert s.usage.requests == 2                      # still counted from the API messages
        assert s.usage.output_tokens == 500 and s.usage.input_tokens == 300
        assert s.usage.cache_read_input_tokens == 1000 and s.usage.cache_creation_input_tokens == 40
        s.send("fix it")
        assert s.usage.requests == 3 and s.usage.output_tokens == 1000
    finally:
        s.close()


def test_utilization_and_budget_flag(monkeypatch):
    monkeypatch.setenv("FAKE_CLAUDE_MODE", "normal")
    be = ClaudeCodeBackend(model="sonnet", effort="medium", argv_prefix=[sys.executable, FAKE], max_budget_usd=2.5)
    s = be.start(BLOCKS, [ToolSpec("dom", "d", SCHEMA, lambda i: ("ok", False))], lambda ev, **f: None, 40)
    try:
        assert s.argv[s.argv.index("--max-budget-usd") + 1] == "2.5"
        assert s.utilization() == {}
        assert s.send("play") == "end_turn"
        assert s.utilization() == {"five_hour": 0.5, "resets_at": 1794105600.0}   # the fake's simple shape
        s.rate_limit = {"status": "allowed", "resetsAt": 1794123600, "rateLimitType": "five_hour",
                        "unifiedWindows": {"five_hour": {"utilization": 0.28, "resetsAt": 1794123600, "status": "allowed"},
                                           "seven_day": {"utilization": 0.35, "resetsAt": 1794351600, "status": "allowed"}}}
        assert s.utilization() == {"five_hour": 0.28, "seven_day": 0.35, "resets_at": 1794123600.0}   # claude 2.1.319's shape
    finally:
        s.close()
    be2 = ClaudeCodeBackend(model="sonnet", effort="medium", argv_prefix=[sys.executable, FAKE])
    s2 = be2.start(BLOCKS, [ToolSpec("dom", "d", SCHEMA, lambda i: ("ok", False))], lambda ev, **f: None, 40)
    try:
        assert "--max-budget-usd" not in s2.argv
    finally:
        s2.close()


def test_usage_limit(monkeypatch):
    s, _, events = start(monkeypatch, mode="limit")
    try:
        with pytest.raises(UsageLimitReached) as e:
            s.send("play")
        assert e.value.resets_at == 1794105600
    finally:
        s.close()


def test_find_claude_exe(monkeypatch, tmp_path):
    name = "claude.exe" if os.name == "nt" else "claude"
    for v in ("2.1.9", "2.1.319", "2.1.40"):
        d = tmp_path / f"anthropic.claude-code-{v}-win32-x64" / "resources" / "native-binary"
        d.mkdir(parents=True)
        (d / name).write_text("")
    monkeypatch.delenv("CLAUDE_EXE", raising=False)
    monkeypatch.setattr("shutil.which", lambda _: None)
    assert "2.1.319" in find_claude_exe(ext_root=tmp_path)
    explicit = tmp_path / "my_claude.exe"
    explicit.write_text("")
    monkeypatch.setenv("CLAUDE_EXE", str(explicit))
    assert find_claude_exe(ext_root=tmp_path) == str(explicit)
    monkeypatch.delenv("CLAUDE_EXE")
    with pytest.raises(FileNotFoundError, match="CLAUDE_EXE"):
        find_claude_exe(ext_root=tmp_path / "empty")


def test_persistent_session_new_resume_lost(monkeypatch, tmp_path):
    projects, seat_dir = tmp_path / "projects", tmp_path / "runs" / "g" / "nation"
    monkeypatch.setenv("FAKE_CLAUDE_PROJECTS", str(projects))
    monkeypatch.setenv("FAKE_CLAUDE_MODE", "normal")

    def session():
        events = []
        be = ClaudeCodeBackend(argv_prefix=[sys.executable, FAKE], session_dir=seat_dir, projects_dir=projects)
        s = be.start(BLOCKS, [ToolSpec("dom", "d", SCHEMA, lambda i: ("ok", False))],
                     lambda ev, **f: events.append((ev, f)), 40)
        return s, events

    s1, ev1 = session()                       # turn 1: a new conversation
    try:
        assert s1.persistent and s1.is_new and "--session-id" in s1.argv and "--no-session-persistence" not in s1.argv
        assert s1.send("turn 1") == "end_turn"
    finally:
        s1.close()
    sid = s1.session_id
    state = json.loads((seat_dir / "claude_session.json").read_text())
    assert state["session_id"] == sid and (seat_dir / "claude_cwd").is_dir()
    assert s1.proc.args[s1.proc.args.index("--session-id") + 1] == sid

    s2, ev2 = session()                       # turn 2: the same conversation, resumed
    try:
        assert not s2.is_new and s2.session_id == sid and s2.argv[s2.argv.index("--resume") + 1] == sid
        assert s2.send("turn 2") == "end_turn"
        assert next(f for e, f in ev2 if e == "cc_session")["resumed"] is True
    finally:
        s2.close()

    (projects / "proj" / f"{sid}.jsonl").unlink()   # the CLI lost the session: start a new one, keep the old id
    s3, ev3 = session()
    try:
        assert s3.is_new and s3.session_id != sid
        assert any(e == "cc_session_lost" for e, _ in ev3)
    finally:
        s3.close()
    assert json.loads((seat_dir / "claude_session.json").read_text())["previous"] == [sid]

    s4, ev4 = session()                       # the rollover: retire() ends the conversation on purpose
    try:
        assert not s4.is_new and s4.session_id == s3.session_id
        s4.send("turn 4")
        s4.retire("8 turns in this conversation", turn=4)
    finally:
        s4.close()
    state = json.loads((seat_dir / "claude_session.json").read_text())
    assert "session_id" not in state and state["previous"] == [sid, s3.session_id]
    assert state["last_retired"]["turn"] == 4 and any(e == "cc_session_retired" for e, _ in ev4)
    s5, ev5 = session()                       # a new conversation, without a "lost" event
    try:
        assert s5.is_new and s5.session_id not in (sid, s3.session_id)
        assert not any(e == "cc_session_lost" for e, _ in ev5)
    finally:
        s5.close()
    state = json.loads((seat_dir / "claude_session.json").read_text())
    assert state["session_id"] == s5.session_id and state["previous"] == [sid, s3.session_id]
    assert state["last_retired"]["session_id"] == s3.session_id


def test_resume_failure_is_reported(monkeypatch, tmp_path):
    monkeypatch.setenv("FAKE_CLAUDE_PROJECTS", str(tmp_path / "other"))   # the harness sees a file the CLI does not
    seat_dir, projects = tmp_path / "seat", tmp_path / "projects"
    (projects / "p").mkdir(parents=True)
    (projects / "p" / "abc.jsonl").write_text("")
    seat_dir.mkdir()
    (seat_dir / "claude_session.json").write_text(json.dumps({"session_id": "abc"}))
    be = ClaudeCodeBackend(argv_prefix=[sys.executable, FAKE], session_dir=seat_dir, projects_dir=projects)
    s = be.start(BLOCKS, [ToolSpec("dom", "d", SCHEMA, lambda i: ("ok", False))], lambda ev, **f: None, 40)
    try:
        with pytest.raises(ClaudeCodeError, match="No conversation found"):
            s.send("turn")
    finally:
        s.close()
