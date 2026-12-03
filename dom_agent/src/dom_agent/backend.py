"""Model backends. A backend turns (system prompt, tools, a message) into a run of
the agentic loop: the model talks, the harness runs tools, until the model stops.

`AnthropicBackend` is the Messages API with tool use (API-key billing).
`ClaudeCodeBackend` (claude_code.py) runs the Claude Code CLI with the tools served
over MCP (Claude subscription billing).
`ScriptedBackend` replays a fixed list of tool calls without any model, for tests
and for checking the plumbing before spending tokens.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Callable, Protocol

ToolFn = Callable[[dict], tuple[str, bool]]  # input -> (result text, is_error)
EventFn = Callable[..., None]

BUDGET_MSG = "Tool budget exhausted: no more calls this turn. The harness will now write and end the turn."


class UsageLimitReached(RuntimeError):
    """The model provider refused for quota reasons (e.g. the Claude subscription's
    5-hour window). Not the seat's fault: the service stops (or waits) instead of
    counting a failure. `resets_at` is a Unix timestamp when known."""

    def __init__(self, message: str, resets_at: float | None = None):
        super().__init__(message)
        self.resets_at = resets_at


@dataclass
class ToolSpec:
    name: str
    description: str
    input_schema: dict
    fn: ToolFn

    def param(self) -> dict:
        return {"name": self.name, "description": self.description, "input_schema": self.input_schema, "strict": True}


@dataclass
class Usage:
    requests: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cache_creation_input_tokens: int = 0
    cache_read_input_tokens: int = 0

    def add(self, u) -> None:
        self.requests += 1
        self.add_tokens(u)

    def add_tokens(self, u) -> None:
        """Add token counts without counting a request (claude-code: totals come from the `result` event)."""
        for k in ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"):
            setattr(self, k, getattr(self, k) + int(getattr(u, k, 0) or 0))

    def as_dict(self) -> dict:
        return dict(self.__dict__)


# $ per million tokens: input, output, cache read, cache write 5-minute (1.25x input), cache write 1-hour (2x input).
# Used by the Anthropic backend only (5-minute cache). The claude-code backend reports the CLI's own estimate,
# which bills its 1-hour cache writes (cc20: 27% of the total was cache writes at the 1-hour rate).
PRICES = {
    "claude-opus-5-5": (4.0, 20.0, 0.20, 5.0, 8.0),
    "claude-sonnet-5-5": (2.0, 10.0, 0.20, 2.5, 4.0),
    "claude-haiku-5-5": (0.10, 0.50, 0.01, 0.125, 0.20),
    "claude-fable-5-1": (10.0, 50.0, 0.25, 12.5, 20.0),
    "claude-opus-5": (5.0, 25.0, 0.50, 6.25, 10.0),
}


def estimate_cost(model: str, u: Usage, cache_ttl: str = "5m") -> float | None:
    p = PRICES.get(model)
    if not p:
        return None
    write = p[4] if cache_ttl == "1h" else p[3]
    return (u.input_tokens * p[0] + u.output_tokens * p[1] + u.cache_read_input_tokens * p[2]
            + u.cache_creation_input_tokens * write) / 1e6


class Session(Protocol):
    usage: Usage
    tool_calls: int

    def send(self, text: str) -> str: ...   # returns the stop reason

    def close(self) -> None: ...            # release processes/servers; safe to call twice


class Backend(Protocol):
    def start(self, system_blocks: list[dict], tools: list[ToolSpec], on_event: EventFn, max_tool_calls: int) -> Session: ...


# ---------------------------------------------------------------------------
# Anthropic Messages API
# ---------------------------------------------------------------------------
@dataclass
class AnthropicBackend:
    model: str = "claude-opus-5-5"
    effort: str = "medium"
    max_tokens: int = 16000
    fallbacks: bool = True
    thinking_display: str = "summarized"

    def start(self, system_blocks, tools, on_event, max_tool_calls) -> "AnthropicSession":
        import anthropic
        return AnthropicSession(anthropic.Anthropic(), self, system_blocks, tools, on_event, max_tool_calls)


class AnthropicSession:
    def __init__(self, client, cfg: AnthropicBackend, system_blocks, tools: list[ToolSpec], on_event, max_tool_calls: int):
        self.client = client
        self.cfg = cfg
        self.system = system_blocks
        self.tools = {t.name: t for t in tools}
        self.tool_params = [t.param() for t in tools]
        self.on_event = on_event
        self.max_tool_calls = max_tool_calls
        self.messages: list[dict] = []
        self.usage = Usage()
        self.tool_calls = 0
        self.last_stop: str | None = None

    def _request_kwargs(self) -> dict:
        kw = dict(model=self.cfg.model, max_tokens=self.cfg.max_tokens, system=self.system, tools=self.tool_params,
                  messages=self.messages, thinking={"type": "adaptive", "display": self.cfg.thinking_display},
                  output_config={"effort": self.cfg.effort})
        if self.cfg.fallbacks:
            kw["betas"] = ["server-side-fallback-2026-07-01"]
            kw["fallbacks"] = "default"
        return kw

    def send(self, text: str) -> str:
        self.messages.append({"role": "user", "content": text})
        self.on_event("user", text=text)
        while True:
            resp = self.client.beta.messages.create(**self._request_kwargs())
            self.usage.add(resp.usage)
            content = [b.to_dict() for b in resp.content]
            self.messages.append({"role": "assistant", "content": resp.content})
            self.on_event("assistant", stop_reason=resp.stop_reason, model=resp.model, content=content,
                          usage=resp.usage.to_dict(), request_id=getattr(resp, "_request_id", None),
                          stop_details=resp.stop_details.to_dict() if getattr(resp, "stop_details", None) else None)
            self.last_stop = resp.stop_reason
            if resp.stop_reason != "tool_use":
                return resp.stop_reason or "end_turn"
            results = []
            over_budget = False
            for block in resp.content:
                if block.type != "tool_use":
                    continue
                if self.tool_calls >= self.max_tool_calls:
                    over_budget = True
                    results.append({"type": "tool_result", "tool_use_id": block.id, "is_error": True,
                                    "content": BUDGET_MSG})
                    continue
                self.tool_calls += 1
                spec = self.tools.get(block.name)
                inp = block.input if isinstance(block.input, dict) else {}
                if spec is None:
                    out, is_err = f"unknown tool {block.name}", True
                else:
                    try:
                        out, is_err = spec.fn(inp)
                    except Exception as e:  # noqa: BLE001 - a tool crash is a tool error, not a harness crash
                        out, is_err = f"tool crashed: {e!r}", True
                self.on_event("tool_result", tool=block.name, tool_use_id=block.id, input=inp, is_error=is_err,
                              call_index=self.tool_calls, text=out)
                results.append({"type": "tool_result", "tool_use_id": block.id, "content": out, "is_error": is_err})
            self.messages.append({"role": "user", "content": results})
            if over_budget:
                self.last_stop = "budget_exhausted"
                return "budget_exhausted"

    def close(self) -> None:
        pass


# ---------------------------------------------------------------------------
# Scripted (no model): replay tool calls, for tests and plumbing checks
# ---------------------------------------------------------------------------
@dataclass
class ScriptedBackend:
    """`script` is a list of (tool name, input dict); each `send` consumes one batch
    (a list of calls) from `batches`, or the whole script on the first send."""
    script: list[tuple[str, dict]] = field(default_factory=list)
    batches: list[list[tuple[str, dict]]] | None = None

    def start(self, system_blocks, tools, on_event, max_tool_calls) -> "ScriptedSession":
        return ScriptedSession(self, tools, on_event, max_tool_calls)


class ScriptedSession:
    def __init__(self, cfg: ScriptedBackend, tools: list[ToolSpec], on_event, max_tool_calls: int):
        self.cfg = cfg
        self.tools = {t.name: t for t in tools}
        self.on_event = on_event
        self.max_tool_calls = max_tool_calls
        self.usage = Usage()
        self.tool_calls = 0
        self.sends = 0
        self.results: list[tuple[str, dict, str, bool]] = []

    def send(self, text: str) -> str:
        self.on_event("user", text=text)
        if self.cfg.batches is not None:
            batch = self.cfg.batches[self.sends] if self.sends < len(self.cfg.batches) else []
        else:
            batch = self.cfg.script if self.sends == 0 else []
        self.sends += 1
        self.on_event("assistant", stop_reason="tool_use" if batch else "end_turn", model="scripted",
                      content=[{"type": "text", "text": f"scripted batch of {len(batch)} calls"}], usage={})
        for name, inp in batch:
            if self.tool_calls >= self.max_tool_calls:
                return "budget_exhausted"
            self.tool_calls += 1
            out, is_err = self.tools[name].fn(inp)
            self.results.append((name, inp, out, is_err))
            self.on_event("tool_result", tool=name, tool_use_id=f"scripted-{self.tool_calls}", input=inp,
                          is_error=is_err, call_index=self.tool_calls, text=out)
        return "end_turn"

    def close(self) -> None:
        pass


def make_backend(seat) -> Backend:
    if seat.backend == "anthropic":
        return AnthropicBackend(model=seat.model, effort=seat.effort, max_tokens=seat.max_tokens,
                                fallbacks=seat.fallbacks, thinking_display=seat.thinking_display)
    if seat.backend == "claude-code":
        from .claude_code import ClaudeCodeBackend
        return ClaudeCodeBackend(model=seat.model, effort=seat.effort, turn_timeout=seat.turn_timeout,
                                 claude_exe=seat.claude_exe, max_budget_usd=seat.max_turn_cost_usd,
                                 provider=seat.provider, api_key_env=seat.api_key_env)
    if seat.backend == "scripted":
        return ScriptedBackend(script=[("dom", {"args": "show summary"}), ("dom", {"args": "show commanders"}),
                                       ("dom", {"args": "show treasury"}), ("dom", {"args": "orders list"}),
                                       ("notes", {"action": "write", "text": "Scripted dry run: no decisions were made."})])
    raise ValueError(f"unknown backend {seat.backend!r} (anthropic | claude-code | scripted)")


def dump_json(o) -> str:
    return json.dumps(o, default=str)
