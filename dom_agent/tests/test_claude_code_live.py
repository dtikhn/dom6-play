"""Real Claude Code CLI + the in-process MCP server. Uses the logged-in subscription:
skipped unless DOMPLAY_LIVE=1.

DOMPLAY_LIVE_PROVIDER=zai runs it against z.ai instead (GLM; needs ZAI_API_KEY; model from
DOMPLAY_LIVE_MODEL, default glm-5.3[1m]; effort from DOMPLAY_LIVE_EFFORT, "" leaves the flag out)."""
from __future__ import annotations

import os

import pytest

from dom_agent.backend import ToolSpec
from dom_agent.claude_code import ClaudeCodeBackend

pytestmark = pytest.mark.skipif(os.environ.get("DOMPLAY_LIVE") != "1", reason="set DOMPLAY_LIVE=1 to call the real CLI")
PROVIDER = os.environ.get("DOMPLAY_LIVE_PROVIDER", "anthropic")
ZAI = PROVIDER == "zai"


def test_live_tool_call():
    calls, events = [], []

    def echo(inp):
        calls.append(inp["args"])
        return f"echo: {inp['args']}", False

    schema = {"type": "object", "additionalProperties": False, "required": ["args"], "properties": {"args": {"type": "string"}}}
    be = ClaudeCodeBackend(model=os.environ.get("DOMPLAY_LIVE_MODEL", "glm-5.3[1m]" if ZAI else "sonnet"),
                           effort=os.environ.get("DOMPLAY_LIVE_EFFORT", "low"), turn_timeout=300, provider=PROVIDER)
    s = be.start([{"type": "text", "text": "You are a test agent. Use the dom tool when asked."}],
                 [ToolSpec("dom", "Echo tool.", schema, echo)], lambda ev, **f: events.append((ev, f)), 5)
    try:
        assert s.send("Call the dom tool with args 'pong', then reply with its output.") == "end_turn"
        assert s.send("Call the dom tool once more with args 'again', then reply OK.") == "end_turn"
        util = s.utilization()
    finally:
        s.close()
    assert calls == ["pong", "again"]
    init = next(f for e, f in events if e == "cc_init")
    assert any(m["name"] == "dom" and m["status"] == "connected" for m in init["mcp_servers"])
    results = [f for e, f in events if e == "tool_result"]
    assert all(r["tool_use_id"] not in (None, "cc-unmatched") for r in results) and len(results) == 2
    assert s.usage.requests >= 4
    if ZAI:
        res = [f for e, f in events if e == "cc_result"]
        print("\nzai probe: init model", init.get("model"), "| cli", init.get("cli_version"),
              "\n  result usage", res[-1].get("usage"), "| total_cost_usd", res[-1].get("total_cost_usd"),
              "\n  context_tokens", s.context_tokens, "| rate_limit events", sum(e == "cc_rate_limit" for e, _ in events),
              "\n  utilization", util, "| credits", s.credits, "| left", s.credits_left)
        assert s.cost_usd is None and util, "the z.ai quota endpoint gave nothing"
        assert s.context_tokens, "no per-call usage (rollover by context size needs it)"
    else:
        assert s.cost_usd
