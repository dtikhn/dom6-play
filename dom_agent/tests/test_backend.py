"""The Anthropic tool loop against a fake client: tool dispatch, budget, stop reasons, usage."""
from __future__ import annotations

from anthropic.types.beta import BetaMessage

from dom_agent.backend import AnthropicBackend, AnthropicSession, ToolSpec, Usage, estimate_cost


def msg(content, stop="end_turn", inp=50, out=10, cache_read=0):
    return BetaMessage.model_validate({
        "id": "msg_1", "type": "message", "role": "assistant", "model": "claude-opus-5-5", "content": content,
        "stop_reason": stop, "stop_sequence": None,
        "usage": {"input_tokens": inp, "output_tokens": out, "cache_creation_input_tokens": 0, "cache_read_input_tokens": cache_read},
    })


class FakeClient:
    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []
        self.beta = self
        self.messages = self

    def create(self, **kw):
        self.requests.append({**kw, "messages": list(kw["messages"])})
        return self.responses.pop(0)


def make_session(responses, max_tool_calls=40, calls=None):
    calls = calls if calls is not None else []

    def dom_fn(inp):
        calls.append(inp["args"])
        return ('{"ok":true,"data":1}', False) if "bad" not in inp["args"] else ('{"ok":false}', True)

    tools = [ToolSpec("dom", "d", {"type": "object", "properties": {"args": {"type": "string"}}, "required": ["args"],
                                   "additionalProperties": False}, dom_fn)]
    events = []
    s = AnthropicSession(FakeClient(responses), AnthropicBackend(model="claude-opus-5-5", effort="low"),
                         [{"type": "text", "text": "sys", "cache_control": {"type": "ephemeral"}}], tools,
                         lambda ev, **f: events.append((ev, f)), max_tool_calls)
    return s, events, calls


def test_tool_loop_runs_tools_and_stops():
    responses = [
        msg([{"type": "text", "text": "looking"},
             {"type": "tool_use", "id": "t1", "name": "dom", "input": {"args": "show summary"}},
             {"type": "tool_use", "id": "t2", "name": "dom", "input": {"args": "order bad"}}], stop="tool_use"),
        msg([{"type": "text", "text": "done"}], cache_read=1000),
    ]
    s, events, calls = make_session(responses)
    assert s.send("play") == "end_turn"
    assert calls == ["show summary", "order bad"] and s.tool_calls == 2
    # both results went back in one user message, the error flagged
    req2 = s.client.requests[1]
    results = req2["messages"][-1]["content"]
    assert [r["tool_use_id"] for r in results] == ["t1", "t2"] and results[1]["is_error"] is True
    assert req2["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert req2["tools"][0]["strict"] is True and req2["output_config"] == {"effort": "low"}
    assert req2["betas"] == ["server-side-fallback-2026-07-01"] and req2["fallbacks"] == "default"
    assert s.usage.requests == 2 and s.usage.cache_read_input_tokens == 1000
    kinds = [e for e, _ in events]
    assert kinds == ["user", "assistant", "tool_result", "tool_result", "assistant"]
    assert events[2][1]["is_error"] is False and events[3][1]["is_error"] is True


def test_budget_exhaustion_answers_every_tool_use():
    responses = [
        msg([{"type": "tool_use", "id": "t1", "name": "dom", "input": {"args": "a"}},
             {"type": "tool_use", "id": "t2", "name": "dom", "input": {"args": "b"}}], stop="tool_use"),
    ]
    s, events, calls = make_session(responses, max_tool_calls=1)
    assert s.send("play") == "budget_exhausted"
    assert calls == ["a"]
    results = s.messages[-1]["content"]
    assert len(results) == 2 and results[1]["is_error"] and "budget" in results[1]["content"].lower()


def test_refusal_and_unknown_tool():
    responses = [
        msg([{"type": "tool_use", "id": "t1", "name": "nope", "input": {}}], stop="tool_use"),
        msg([], stop="refusal"),
    ]
    s, events, calls = make_session(responses)
    assert s.send("play") == "refusal"
    assert "unknown tool" in s.messages[-2]["content"][0]["content"]


def test_cost_estimate():
    u = Usage(input_tokens=1_000_000, output_tokens=100_000, cache_read_input_tokens=2_000_000)
    assert round(estimate_cost("claude-opus-5-5", u), 2) == round(4 + 2 + 0.4, 2)
    assert estimate_cost("unknown-model", u) is None


def test_make_backend_claude_code():
    import pytest as _pytest
    from dom_agent.backend import make_backend
    from dom_agent.claude_code import ClaudeCodeBackend
    from dom_agent.config import Seat
    be = make_backend(Seat("x", backend="claude-code", model="sonnet", effort="medium", turn_timeout=99, claude_exe="c.exe"))
    assert isinstance(be, ClaudeCodeBackend)
    assert (be.model, be.effort, be.turn_timeout, be.claude_exe) == ("sonnet", "medium", 99, "c.exe")
    with _pytest.raises(ValueError, match="claude-code"):
        make_backend(Seat("x", backend="nope"))
