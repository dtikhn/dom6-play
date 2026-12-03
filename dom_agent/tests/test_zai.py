"""The `zai` provider: GLM through z.ai's Anthropic endpoint, quota from z.ai's monitor endpoint."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from dom_agent import zai_quota
from dom_agent.backend import ToolSpec, UsageLimitReached, make_backend
from dom_agent.claude_code import ClaudeCodeBackend, child_env
from dom_agent.config import Seat, _seat_from
from dom_agent.player import last_credits

FAKE = str(Path(__file__).with_name("fake_claude.py"))
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["args"], "properties": {"args": {"type": "string"}}}
BLOCKS = [{"type": "text", "text": "sys prompt"}]

# what the endpoint answered for a fresh Lite plan (2026-11-13)
FRESH = {"limits": [{"type": "CREDIT_LIMIT", "unit": 3, "number": 5, "usage": 2000, "currentValue": 0, "remaining": 2000,
                     "percentage": 0},
                    {"type": "CREDIT_LIMIT", "unit": 6, "number": 1, "usage": 10000, "currentValue": 0, "remaining": 10000,
                     "percentage": 0, "nextResetTime": 1795172992999}], "level": "lite"}


def quota(five_used, week_used, five_reset=1794000000000):
    return {"limits": [{"type": "CREDIT_LIMIT", "unit": 3, "number": 5, "usage": 2000, "currentValue": five_used,
                        "remaining": 2000 - five_used, "percentage": five_used / 20, "nextResetTime": five_reset},
                       {"type": "CREDIT_LIMIT", "unit": 6, "number": 1, "usage": 10000, "currentValue": week_used,
                        "remaining": 10000 - week_used, "percentage": week_used / 100, "nextResetTime": 1795172992999}]}


def test_windows_and_utilization():
    w = zai_quota.windows(FRESH)
    assert w["five_hour"] == {"limit": 2000, "used": 0, "remaining": 2000, "utilization": 0.0, "resets_at": None}
    assert w["seven_day"]["resets_at"] == 1795172992.999
    assert zai_quota.to_utilization(FRESH) == {"five_hour": 0.0, "seven_day": 0.0, "resets_at": 1795172992.999}
    spent = quota(2000, 4000)
    assert zai_quota.to_utilization(spent)["resets_at"] == 1794000000.0   # the exhausted window's reset
    assert zai_quota.reset_time(zai_quota.windows(FRESH), exhausted_only=True) is None
    assert zai_quota.windows({}) == {} and zai_quota.to_utilization({}) == {}


def test_shortfall():
    w = zai_quota.windows(quota(1700, 4000))
    assert zai_quota.shortfall(w, 200) is None
    assert zai_quota.shortfall(w, 400) == ("five_hour", 1794000000.0)
    assert zai_quota.shortfall(zai_quota.windows(quota(0, 0)), 5000) is None   # capped at 80% of a window
    assert zai_quota.shortfall(zai_quota.windows(quota(0, 9900)), 300)[0] == "seven_day"


def test_child_env(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant")
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "oauth")
    monkeypatch.setenv("ANTHROPIC_DEFAULT_OPUS_MODEL", "stray")
    monkeypatch.delenv("ZAI_API_KEY", raising=False)
    env = child_env()
    assert "ANTHROPIC_API_KEY" not in env and "ANTHROPIC_BASE_URL" not in env and "ANTHROPIC_DEFAULT_OPUS_MODEL" not in env
    assert env["CLAUDE_CODE_OAUTH_TOKEN"] == "oauth"
    with pytest.raises(RuntimeError, match="ZAI_API_KEY"):
        child_env("zai")
    monkeypatch.setenv("ZAI_API_KEY", "zk")
    env = child_env("zai")
    assert env["ANTHROPIC_BASE_URL"] == "https://api.z.ai/api/anthropic" and env["ANTHROPIC_AUTH_TOKEN"] == "zk"
    assert env["ANTHROPIC_DEFAULT_OPUS_MODEL"] == "glm-5.3" and env["ANTHROPIC_DEFAULT_HAIKU_MODEL"] == "glm-5.3-flash"
    assert "ANTHROPIC_API_KEY" not in env and "CLAUDE_CODE_OAUTH_TOKEN" not in env
    with pytest.raises(ValueError):
        child_env("openai")


def test_seat_provider():
    s = _seat_from({"nation_file": "x", "backend": "claude-code", "provider": "zai", "model": "glm-5.3[1m]"})
    be = make_backend(s)
    assert be.provider == "zai" and be.api_key_env == "ZAI_API_KEY"
    assert Seat("x").provider == "anthropic"
    with pytest.raises(ValueError, match="provider"):
        _seat_from({"nation_file": "x", "provider": "glm"})


def zai_backend(monkeypatch, answers, effort="high", mode="normal"):
    monkeypatch.setenv("ZAI_API_KEY", "zk")
    monkeypatch.setenv("FAKE_CLAUDE_MODE", mode)
    it = iter(answers)
    last = {}

    def fetch(key):
        assert key == "zk"
        last["v"] = next(it, last.get("v", {}))
        return last["v"]
    return ClaudeCodeBackend(model="glm-5.3[1m]", effort=effort, argv_prefix=[sys.executable, FAKE],
                             provider="zai", quota_fetch=fetch)


def test_session_credits_and_utilization(monkeypatch):
    be = zai_backend(monkeypatch, [quota(100, 1000), quota(450, 1350)], effort="")
    events = []
    s = be.start(BLOCKS, [ToolSpec("dom", "d", SCHEMA, lambda i: ("ok", False))], lambda ev, **f: events.append((ev, f)), 40)
    try:
        assert "--effort" not in s.argv
        assert s.send("play") == "end_turn"
        assert not [e for e, _ in events if e == "cc_rate_limit"]
        assert s.cost_usd is None                          # the CLI's total_cost_usd is ignored for GLM
        assert s.context_tokens == 71435                   # from the raw message_delta, not the zero block usage
        logged = [f for e, f in events if e == "assistant"][-1]
        assert logged["usage"]["input_tokens"] == 1435
        assert not [e for e, _ in events if e == "stream_event"]
        u = s.utilization()
        assert u["five_hour"] == pytest.approx(0.225) and u["seven_day"] == pytest.approx(0.135)
        assert s.credits == 350
        assert s.credits_left == {"five_hour": 1550, "seven_day": 8650}
    finally:
        s.close()


def test_limit_gets_reset_time_from_quota(monkeypatch):
    be = zai_backend(monkeypatch, [quota(1900, 3000), quota(2000, 3100)], mode="limit")
    s = be.start(BLOCKS, [ToolSpec("dom", "d", SCHEMA, lambda i: ("ok", False))], lambda ev, **f: None, 40)
    try:
        with pytest.raises(UsageLimitReached) as e:
            s.send("play")
        assert e.value.resets_at == 1794000000.0
        assert "z.ai" in str(e.value)
    finally:
        s.close()


def test_check_quota(monkeypatch):
    be = zai_backend(monkeypatch, [quota(1800, 3000)])
    be.check_quota(None)                     # no history: no guard
    be.check_quota(150)
    with pytest.raises(UsageLimitReached) as e:
        be.check_quota(300)
    assert e.value.resets_at == 1794000000.0
    ClaudeCodeBackend(provider="anthropic").check_quota(10**6)   # other providers: no-op, no fetch


def test_last_credits(tmp_path):
    for t, body in ((3, {"credits": 420}), (4, {"credits": None}), (5, {"outcome": "error"})):
        d = tmp_path / f"t{t:03d}"
        d.mkdir()
        (d / "usage.json").write_text(json.dumps(body), encoding="utf-8")
    assert last_credits(tmp_path, 6) == 420
    assert last_credits(tmp_path, 3) is None
