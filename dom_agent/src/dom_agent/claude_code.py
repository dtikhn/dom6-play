"""The `claude-code` backend: a seat-turn played by the Claude Code CLI.

`claude -p` runs in stream-json mode (one process per seat-turn, kept alive across
the harness's follow-up messages) with every built-in tool disabled. The harness's
own tools (`dom`, `notes`, `manual`) are served to it by an in-process MCP server
(mcp_http.ToolServer), so the guards, the logging and the tool budget stay here.
Billing goes to the Claude subscription the CLI is logged in with: the API key
variables are removed from the child environment. With `provider="zai"` the same CLI
talks to z.ai's Anthropic-compatible endpoint instead (GLM; the key comes from the
variable `api_key_env`), and the subscription windows, the limit's reset time and the
credits a turn spent come from z.ai's quota endpoint (zai_quota), since z.ai sends no
`rate_limit_event` and the CLI's `total_cost_usd` is a meaningless list-price guess there.
z.ai's `assistant` events carry zero usage (checked 2026-11-14, claude 2.1.323), so for it
the CLI runs with `--include-partial-messages` and each API call's real usage is taken from
its raw `message_delta` stream event (the other stream events are dropped unlogged).

With `session_dir` set (the player sets it to runs/<game>/<nation>/ unless the seat
turns `persistent_session` off), all turns of a seat are one Claude Code
conversation: the first turn starts it with `--session-id <uuid>`, later turns
`--resume` it (from a fixed working directory, which is where the CLI files its
sessions). The id is kept in `<session_dir>/claude_session.json`; if the CLI's
session file is gone, a new conversation starts and `is_new` says so. `retire()`
ends a conversation on purpose (the player's episodic rollover): the id moves to
`previous` and the next session starts a new one.

Stream facts this parser relies on (checked against claude 2.1.319):
- every user message starts with a `system/init` event listing `tools` and `mcp_servers`;
- one `assistant` event per content block, blocks of one API message share `message.id`
  and carry the same `usage`, and `message.stop_reason` is null. They are merged back
  into one logged `assistant` event per API message (as the Anthropic backend logs).
  Their `usage` is a snapshot without the thinking tokens (cc20: 4-6x below the real
  output), so it only counts requests; the token totals come from the `result` event;
- tool results come back as `user` events with the `tool_use_id`. The tool wrapper runs
  in the MCP server's thread and only buffers what it ran; the parser logs each result
  when its `user` event arrives (matched by tool name and input), so the transcript
  keeps call-then-result order and the real tool_use ids;
- `rate_limit_event` events report the subscription window (`rate_limit_info.status`
  allowed | allowed_warning | rejected, `resetsAt`, `utilization`);
- every user message ends with one `result` event whose `usage` sums the message's API
  calls (the authoritative token counts); `total_cost_usd` is cumulative for the whole
  conversation, across `--resume` (list-price estimate, not a bill on a subscription).
"""
from __future__ import annotations

import collections
import json
import os
import queue
import re
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

from .backend import BUDGET_MSG, ToolSpec, UsageLimitReached, Usage
from .mcp_http import ToolServer
from . import zai_quota

SERVER = "dom"
PREFIX = f"mcp__{SERVER}__"
MAX_OVER_BUDGET = 5          # over-budget calls in one message before the harness interrupts the model
LIMIT_TEXT = re.compile(r"usage limit|limit reached|rate limit|out of (extra )?usage|hit your limit", re.I)


class ClaudeCodeError(RuntimeError):
    pass


def _version_key(d: Path) -> tuple:
    m = re.search(r"anthropic\.claude-code-(\d+(?:\.\d+)*)", d.name)
    return tuple(int(x) for x in m.group(1).split(".")) if m else ()


def find_claude_exe(explicit: str = "", ext_root: Path | None = None) -> str:
    """seat.claude_exe, else $CLAUDE_EXE, else `claude` on PATH, else the newest VS Code extension binary."""
    tried = []
    for cand in (explicit, os.environ.get("CLAUDE_EXE", "")):
        if cand:
            if Path(cand).exists():
                return str(cand)
            tried.append(cand)
    which = shutil.which("claude")
    if which:
        return which
    tried.append("claude on PATH")
    root = ext_root or Path.home() / ".vscode" / "extensions"
    name = "claude.exe" if os.name == "nt" else "claude"
    found = [d for d in root.glob("anthropic.claude-code-*") if (d / "resources" / "native-binary" / name).exists()]
    if found:
        best = max(found, key=_version_key)
        return str(best / "resources" / "native-binary" / name)
    tried.append(str(root / "anthropic.claude-code-*" / "resources" / "native-binary" / name))
    raise FileNotFoundError("Claude Code CLI not found; tried " + ", ".join(tried) +
                            ". Set CLAUDE_EXE or the seat's claude_exe.")


GLM_MODEL, GLM_SMALL_MODEL = "glm-5.3", "glm-5.3-flash"   # z.ai: what the CLI's opus/sonnet and haiku aliases mean


def child_env(provider: str = "anthropic", api_key_env: str = "ZAI_API_KEY") -> dict:
    drop = {"ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL", "ANTHROPIC_MODEL",
            "ANTHROPIC_SMALL_FAST_MODEL", "CLAUDECODE"}
    keep_oauth = provider == "anthropic"
    env = {k: v for k, v in os.environ.items()
           if k not in drop and not k.startswith("ANTHROPIC_DEFAULT_")
           and not (k.startswith("CLAUDE_CODE_") and not (keep_oauth and k == "CLAUDE_CODE_OAUTH_TOKEN"))}
    env.update(MCP_TIMEOUT="60000", MCP_TOOL_TIMEOUT="600000", DISABLE_AUTOUPDATER="1", NO_COLOR="1")
    if provider == "zai":
        env.update(ANTHROPIC_BASE_URL=zai_quota.BASE_URL, ANTHROPIC_AUTH_TOKEN=zai_quota.api_key(api_key_env),
                   API_TIMEOUT_MS="3000000", ANTHROPIC_DEFAULT_OPUS_MODEL=GLM_MODEL,
                   ANTHROPIC_DEFAULT_SONNET_MODEL=GLM_MODEL, ANTHROPIC_DEFAULT_HAIKU_MODEL=GLM_SMALL_MODEL,
                   CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1",
                   # the CLI does not know GLM's window ("unrecognized_model"); z.ai's recommended settings
                   CLAUDE_CODE_AUTO_COMPACT_WINDOW="1000000", CLAUDE_CODE_MAX_CONTEXT_TOKENS="1000000")
    elif provider != "anthropic":
        raise ValueError(f"unknown provider {provider!r} (anthropic | zai)")
    return env


def projects_root(override: Path | None = None) -> Path:
    if override:
        return Path(override)
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "projects"


def find_session_file(session_id: str, projects: Path | None = None) -> Path | None:
    hits = sorted(projects_root(projects).glob(f"*/{session_id}.jsonl"))
    return hits[0] if hits else None


STATE_FILE = "claude_session.json"


@dataclass
class ClaudeCodeBackend:
    model: str = "sonnet"
    effort: str = "medium"
    turn_timeout: float = 1800            # seconds one message may take before the process is killed
    claude_exe: str = ""
    max_budget_usd: float = 0.0           # >0: `--max-budget-usd`, the CLI stops the message past this (list-price) spend
    argv_prefix: list[str] | None = None  # tests: [sys.executable, "fake_claude.py"] instead of the real binary
    session_dir: Path | None = None       # set: one persistent conversation per seat (see the module doc)
    projects_dir: Path | None = None      # where the CLI keeps sessions (default ~/.claude/projects); tests override
    provider: str = "anthropic"           # anthropic (subscription) | zai (GLM via z.ai, see the module doc)
    api_key_env: str = "ZAI_API_KEY"      # zai: the variable holding the key
    quota_fetch: object = None            # zai: fetch(key) -> quota data; tests override (default zai_quota.fetch)

    def start(self, system_blocks, tools, on_event, max_tool_calls) -> "ClaudeCodeSession":
        return ClaudeCodeSession(self, system_blocks, tools, on_event, max_tool_calls)

    def quota(self) -> dict:
        """zai: the quota endpoint's data ({} for other providers or on failure)."""
        if self.provider != "zai":
            return {}
        return (self.quota_fetch or zai_quota.fetch)(zai_quota.api_key(self.api_key_env)) or {}

    def check_quota(self, need: float | None) -> None:
        """zai, before a turn: raise UsageLimitReached when a window has fewer credits left than `need` (the seat's
        last turn), so the turn waits for the reset instead of dying half-way. No-op elsewhere or without data."""
        if self.provider != "zai" or not need:
            return
        w = zai_quota.windows(self.quota())
        short = zai_quota.shortfall(w, need)
        if short:
            name, reset = short
            when = time.strftime("%Y-%m-%d %H:%M", time.localtime(reset)) if reset else "unknown"
            raise UsageLimitReached(f"z.ai {name} window has {w[name]['remaining']} credits left, the last turn "
                                    f"took {need:.0f}; resets {when}", reset)


class ClaudeCodeSession:
    def __init__(self, cfg: ClaudeCodeBackend, system_blocks: list[dict], tools: list[ToolSpec], on_event,
                 max_tool_calls: int):
        self.cfg = cfg
        self.on_event = on_event
        self.max_tool_calls = max_tool_calls
        self.tool_calls = 0
        self.usage = Usage()
        self.cost_usd: float | None = None
        self.session_id: str | None = None
        self.rate_limit: dict | None = None
        self.context_tokens: int | None = None   # the latest API request's context (input + cache read + cache write)
        self._lock = threading.Lock()
        self._stdin_lock = threading.Lock()
        self._seen_ids: set[str] = set()
        self._msg_usage = Usage()                 # this message's usage from assistant events, used when `result` has none
        self._pending: list[dict] = []          # results the wrapper produced, not yet logged
        self._tool_uses: dict[str, tuple[str, dict]] = {}   # tool_use id -> (tool name, input)
        self._cur: dict | None = None             # the API message whose content blocks are still streaming
        self._over_budget = 0
        self._interrupted = False
        self._init_logged = False
        self._closed = False
        self.persistent = cfg.session_dir is not None
        self.provider = cfg.provider
        self.credits: float | None = None          # zai: credits this session spent (quota delta), set by utilization()
        self._quota_start = zai_quota.windows(cfg.quota()) if cfg.provider == "zai" else {}
        self._quota_end: dict = {}
        self.is_new = True                         # a new conversation (always, unless a persistent one is resumed)
        self.proc: subprocess.Popen | None = None
        self.server = ToolServer([ToolSpec(t.name, t.description, t.input_schema, self._wrap(t)) for t in tools],
                                 server_name=SERVER).start()
        self.work = Path(tempfile.mkdtemp(prefix="domplay-cc-"))
        try:
            sys_path = self.work / "system_prompt.md"
            sys_path.write_text("\n\n".join(b["text"] for b in system_blocks), encoding="utf-8")
            mcp_path = self.work / "mcp.json"
            mcp_path.write_text(json.dumps({"mcpServers": {SERVER: {"type": "http", "url": self.server.url}}}),
                                encoding="utf-8")
            cwd, session_args = self._session_args()
            prefix = cfg.argv_prefix or [find_claude_exe(cfg.claude_exe)]
            self.argv = [*prefix, "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
                         "--system-prompt-file", str(sys_path), "--model", cfg.model,
                         *(["--effort", cfg.effort] if cfg.effort else []),
                         *(["--include-partial-messages"] if cfg.provider == "zai" else []), "--tools", "", "--mcp-config", str(mcp_path), "--strict-mcp-config",
                         "--allowedTools", ",".join(PREFIX + t.name for t in tools),
                         "--permission-mode", "dontAsk", "--permission-prompts", "none",
                         "--disable-slash-commands", "--setting-sources", "", *session_args]
            if cfg.max_budget_usd and cfg.max_budget_usd > 0:
                self.argv += ["--max-budget-usd", str(cfg.max_budget_usd)]
            self.proc = subprocess.Popen(
                self.argv, cwd=cwd, env=child_env(cfg.provider, cfg.api_key_env), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", bufsize=1,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except BaseException:
            self.close()
            raise
        self._q: queue.Queue = queue.Queue()
        self._stderr: collections.deque[str] = collections.deque(maxlen=200)
        self._readers = [threading.Thread(target=self._read_stdout, daemon=True, name="cc-stdout"),
                         threading.Thread(target=self._read_stderr, daemon=True, name="cc-stderr")]
        for t in self._readers:
            t.start()

    # ---- persistent conversation ------------------------------------------------------
    def _session_args(self) -> tuple[Path, list[str]]:
        """(working directory, session flags) for this process."""
        if not self.persistent:
            return self.work, ["--no-session-persistence"]
        sdir = Path(self.cfg.session_dir)
        cwd = sdir / "claude_cwd"            # fixed: the CLI files sessions by working directory
        cwd.mkdir(parents=True, exist_ok=True)
        state_path = sdir / STATE_FILE
        state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
        sid = state.get("session_id")
        found = find_session_file(sid, self.cfg.projects_dir) if sid else None
        if found:
            self.is_new = False
            self.session_id = sid
            self.on_event("cc_session", session_id=sid, resumed=True, file=str(found), cwd=str(cwd))
            return cwd, ["--resume", sid]
        if sid:
            self.on_event("cc_session_lost", session_id=sid, reason="the CLI's session file was not found")
        new = str(uuid.uuid4())
        self.session_id = new
        state_path.write_text(json.dumps({
            "session_id": new, "created": time.strftime("%Y-%m-%dT%H:%M:%S"), "model": self.cfg.model,
            "effort": self.cfg.effort, "provider": self.cfg.provider, "cwd": str(cwd),
            "previous": [*state.get("previous", []), *([sid] if sid else [])],
            **({"last_retired": state["last_retired"]} if state.get("last_retired") else {})}, indent=2), encoding="utf-8")
        self.on_event("cc_session", session_id=new, resumed=False, cwd=str(cwd))
        return cwd, ["--session-id", new]

    def retire(self, reason: str, turn: int | None = None) -> None:
        """End this persistent conversation: the next session of the seat starts a new one (episodic rollover).
        The id moves to `previous`; `last_retired` says when and why."""
        if not self.persistent or not self.session_id:
            return
        state_path = Path(self.cfg.session_dir) / STATE_FILE
        state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
        previous = [*state.get("previous", [])]
        if self.session_id not in previous:
            previous.append(self.session_id)
        state = {k: v for k, v in state.items() if k != "session_id"}
        state.update(previous=previous, last_retired={"session_id": self.session_id, "turn": turn, "reason": reason,
                                                      "at": time.strftime("%Y-%m-%dT%H:%M:%S")})
        state_path.write_text(json.dumps(state, indent=2), encoding="utf-8")
        self.on_event("cc_session_retired", session_id=self.session_id, turn=turn, reason=reason)

    # ---- tools -------------------------------------------------------------------
    def _wrap(self, spec: ToolSpec):
        def fn(inp: dict) -> tuple[str, bool]:
            with self._lock:   # run_dom swaps the process-wide stdout and environment: one call at a time
                if self.tool_calls >= self.max_tool_calls:
                    self._over_budget += 1
                    self._pending.append(dict(tool=spec.name, input=inp, is_error=True, call_index=self.tool_calls,
                                              text=BUDGET_MSG))
                    if self._over_budget > MAX_OVER_BUDGET and not self._interrupted:
                        self._interrupt()
                    return BUDGET_MSG, True
                self.tool_calls += 1
                try:
                    out, is_err = spec.fn(inp)
                except Exception as e:  # noqa: BLE001 - a tool crash is a tool error, not a harness crash
                    out, is_err = f"tool crashed: {e!r}", True
                self._pending.append(dict(tool=spec.name, input=inp, is_error=is_err, call_index=self.tool_calls, text=out))
                return out, is_err
        return fn

    def _interrupt(self) -> None:
        self._interrupted = True
        try:
            self._write({"type": "control_request", "request_id": str(uuid.uuid4()), "request": {"subtype": "interrupt"}})
            self.on_event("cc_interrupt", reason=f"{self._over_budget} calls past the tool budget")
        except Exception as e:  # noqa: BLE001
            self.on_event("cc_interrupt", reason="failed", error=repr(e))

    # ---- process I/O ----------------------------------------------------------------
    def _read_stdout(self) -> None:
        assert self.proc and self.proc.stdout
        for line in self.proc.stdout:
            line = line.strip()
            if not line:
                continue
            try:
                self._q.put(json.loads(line))
            except json.JSONDecodeError:
                self._q.put({"type": "_raw", "line": line})
        self._q.put(None)

    def _read_stderr(self) -> None:
        assert self.proc and self.proc.stderr
        for line in self.proc.stderr:
            self._stderr.append(line.rstrip("\n"))

    def _write(self, obj: dict) -> None:
        assert self.proc and self.proc.stdin
        with self._stdin_lock:
            self.proc.stdin.write(json.dumps(obj) + "\n")
            self.proc.stdin.flush()

    def stderr_tail(self, n: int = 30) -> str:
        return "\n".join(list(self._stderr)[-n:])

    def _exit_info(self) -> tuple[int | None, str]:
        """(return code, stderr tail) of a process that stopped talking; waits briefly for both."""
        rc = None
        try:
            rc = self.proc.wait(10) if self.proc else None
        except subprocess.TimeoutExpired:
            pass
        for t in getattr(self, "_readers", []):
            t.join(2)
        return rc, self.stderr_tail()

    # ---- tool-result logging -------------------------------------------------------------
    def _on_tool_results(self, ev: dict) -> None:
        content = (ev.get("message") or {}).get("content")
        for b in content if isinstance(content, list) else []:
            if not isinstance(b, dict) or b.get("type") != "tool_result":
                continue
            tid = b.get("tool_use_id")
            name, inp = self._tool_uses.get(tid, ("?", {}))
            with self._lock:
                i = next((i for i, r in enumerate(self._pending) if r["tool"] == name and r["input"] == inp), None)
                rec = self._pending.pop(i) if i is not None else None
            if rec is not None:
                self.on_event("tool_result", tool_use_id=tid, **rec)
            else:   # the CLI answered without calling the harness (permission denial, MCP error, ...)
                c = b.get("content")
                text = c if isinstance(c, str) else "".join(x.get("text", "") for x in c or [] if isinstance(x, dict))
                self.on_event("tool_result", tool=name, tool_use_id=tid, input=inp, is_error=bool(b.get("is_error")),
                              call_index=None, text=text, source="cli")

    def _flush_pending(self) -> None:
        with self._lock:
            left, self._pending = self._pending, []
        for rec in left:
            self.on_event("tool_result", tool_use_id="cc-unmatched", **rec)

    # ---- one user message -------------------------------------------------------------
    def send(self, text: str) -> str:
        try:
            return self._send(text)
        finally:
            self._flush_assistant()
            self._flush_pending()

    def _send(self, text: str) -> str:
        if self._closed or self.proc is None:
            raise ClaudeCodeError("session is closed")
        self.on_event("user", text=text)
        self._over_budget = 0
        self._interrupted = False
        self._msg_usage = Usage()
        refusal = False
        try:
            self._write({"type": "user", "message": {"role": "user", "content": [{"type": "text", "text": text}]},
                         "parent_tool_use_id": None, "session_id": self.session_id or ""})
        except OSError as e:
            rc, tail = self._exit_info()
            raise ClaudeCodeError(f"claude is not accepting input ({e!r}, rc={rc}); stderr:\n{tail}") from e
        deadline = time.monotonic() + self.cfg.turn_timeout
        while True:
            try:
                ev = self._q.get(timeout=max(0.1, deadline - time.monotonic()))
            except queue.Empty:
                self._kill()
                raise TimeoutError(f"claude took more than {self.cfg.turn_timeout}s for one message; "
                                   f"stderr:\n{self.stderr_tail()}") from None
            if ev is None:
                rc, tail = self._exit_info()
                if self._limit_rejected() or LIMIT_TEXT.search(tail):
                    raise UsageLimitReached(f"Claude usage limit reached ({self._limit_desc()}); claude exited rc={rc}",
                                            self._resets_at())
                raise ClaudeCodeError(f"claude exited rc={rc} before finishing the message; stderr:\n{tail}")
            kind = ev.get("type")
            if kind in ("user", "result"):
                self._flush_assistant()
            if kind == "system" and ev.get("subtype") == "init":
                self._on_init(ev)
            elif kind == "system":   # e.g. compact_boundary when the CLI summarizes a long conversation
                self.on_event("cc_system", subtype=ev.get("subtype"),
                              data={k: v for k, v in ev.items() if k not in ("type", "subtype", "uuid", "session_id")})
            elif kind == "rate_limit_event":
                self.rate_limit = ev.get("rate_limit_info") or {}
                self.on_event("cc_rate_limit", info=self.rate_limit)
            elif kind == "assistant":
                if self._on_assistant(ev):
                    refusal = True
            elif kind == "result":
                return self._on_result(ev, refusal)
            elif kind == "user":
                self._on_tool_results(ev)
            elif kind == "stream_event":
                self._on_stream_event(ev)
            elif kind == "_raw":
                self._stderr.append(ev["line"])

    def _on_init(self, ev: dict) -> None:
        self.session_id = ev.get("session_id") or self.session_id
        servers = ev.get("mcp_servers") or []
        tools = ev.get("tools") or []
        if not self._init_logged:
            self._init_logged = True
            self.on_event("cc_init", session_id=self.session_id, model=ev.get("model"), tools=tools, mcp_servers=servers,
                          permission_mode=ev.get("permissionMode"), cli_version=ev.get("claude_code_version"))
        ok = any(s.get("name") == SERVER and s.get("status") == "connected" for s in servers)
        if not ok or not any(str(t).startswith(PREFIX) for t in tools):
            self._kill()
            raise ClaudeCodeError(f"the {SERVER} MCP server is not available to claude: servers {servers}, tools {tools}")

    def _on_assistant(self, ev: dict) -> bool:
        m = ev.get("message") or {}
        content = []
        for b in m.get("content") or []:
            b = dict(b)
            if b.get("type") == "tool_use" and str(b.get("name", "")).startswith(PREFIX):
                b["name"] = b["name"][len(PREFIX):]
            if b.get("type") == "tool_use":
                self._tool_uses[b.get("id")] = (b.get("name"), b.get("input") or {})
            b.pop("caller", None)
            content.append(b)
        mid = m.get("id")
        usage = m.get("usage") or {}
        if mid and mid not in self._seen_ids:   # one event per content block; count each API message once
            self._seen_ids.add(mid)
            self.usage.requests += 1
            self._msg_usage.add(SimpleNamespace(**{k: v for k, v in usage.items() if isinstance(v, (int, float))}))
            ctx = sum(int(usage.get(k) or 0) for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
            if ctx:
                self.context_tokens = ctx
        if self._cur is not None and mid and self._cur["id"] == mid:
            self._cur["content"].extend(content)
            self._cur["stop"] = m.get("stop_reason") or self._cur["stop"]
            if not self._cur.get("final_usage"):
                self._cur["usage"] = usage or self._cur["usage"]
        else:
            self._flush_assistant()
            self._cur = {"id": mid, "model": m.get("model"), "content": content, "usage": usage, "stop": m.get("stop_reason")}
        return m.get("stop_reason") == "refusal"

    def _on_stream_event(self, ev: dict) -> None:
        """Raw API stream (zai only): the `message_delta` closing each call has that call's real usage."""
        e = ev.get("event") or {}
        usage = e.get("usage") if e.get("type") == "message_delta" else None
        if not isinstance(usage, dict):
            return
        ctx = sum(int(usage.get(k) or 0) for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
        if ctx:
            self.context_tokens = ctx
        if self._cur is not None:          # the call's assistant blocks came first: log them with the real usage
            self._cur["usage"] = usage
            self._cur["final_usage"] = True

    def _flush_assistant(self) -> None:
        cur, self._cur = self._cur, None
        if cur is None:
            return
        stop = cur["stop"] or ("tool_use" if any(b.get("type") == "tool_use" for b in cur["content"]) else "end_turn")
        self.on_event("assistant", stop_reason=stop, model=cur["model"], content=cur["content"], usage=cur["usage"],
                      request_id=cur["id"], session_id=self.session_id)

    def _on_result(self, ev: dict, refusal: bool) -> str:
        if ev.get("total_cost_usd") is not None and self.provider != "zai":   # zai: a list-price guess for GLM
            self.cost_usd = float(ev["total_cost_usd"])
        ru = ev.get("usage") if isinstance(ev.get("usage"), dict) else None
        src = SimpleNamespace(**{k: v for k, v in ru.items() if isinstance(v, (int, float))}) if ru else self._msg_usage
        self.usage.add_tokens(src)           # the result's totals include the thinking tokens the block events lack
        self._msg_usage = Usage()
        self.on_event("cc_result", subtype=ev.get("subtype"), is_error=ev.get("is_error"), stop_reason=ev.get("stop_reason"),
                      terminal_reason=ev.get("terminal_reason"), num_turns=ev.get("num_turns"),
                      duration_ms=ev.get("duration_ms"), total_cost_usd=ev.get("total_cost_usd"),
                      api_error_status=ev.get("api_error_status"), result=ev.get("result"), usage=ev.get("usage"),
                      permission_denials=ev.get("permission_denials"))
        if ev.get("is_error"):
            text = str(ev.get("result") or "")
            if self._limit_rejected() or ev.get("api_error_status") == 429 or LIMIT_TEXT.search(text):
                raise UsageLimitReached(f"Claude usage limit reached ({self._limit_desc()}): {text[:300]}", self._resets_at())
            raise ClaudeCodeError(f"claude ended the message with an error: {ev.get('subtype')} / "
                                  f"{ev.get('terminal_reason')} / {ev.get('api_error_status')}: {text[:500]}")
        if self._over_budget:
            return "budget_exhausted"
        if refusal or ev.get("stop_reason") == "refusal":
            return "refusal"
        return "end_turn"

    def utilization(self) -> dict:
        """Subscription window utilization (0..1) from the last `rate_limit_event`: {five_hour, seven_day, resets_at}.
        Real events carry `unifiedWindows.<window>.utilization`; older/simpler ones a top-level `utilization`.
        zai: from the quota endpoint (fetched now), which also sets `credits` and `credits_left`."""
        if self.provider == "zai":
            return self._zai_utilization()
        r = self.rate_limit or {}
        out: dict = {}
        windows = r.get("unifiedWindows") or {}
        for w in ("five_hour", "seven_day"):
            win = windows.get(w)
            v = win.get("utilization") if isinstance(win, dict) else None
            if v is None and r.get("rateLimitType") == w:
                v = r.get("utilization")
            if v is not None:
                out[w] = float(v)
        if r.get("resetsAt"):
            out["resets_at"] = float(r["resetsAt"])
        return out

    def _zai_utilization(self) -> dict:
        data = self.cfg.quota()
        w = zai_quota.windows(data)
        if not w:
            return {}
        self._quota_end = w
        for name in ("seven_day", "five_hour"):   # the weekly window first: it does not roll, so its delta is exact
            a, b = (self._quota_start.get(name) or {}).get("used"), (w.get(name) or {}).get("used")
            if isinstance(a, (int, float)) and isinstance(b, (int, float)) and b >= a:
                self.credits = round(b - a, 2)
                break
        return zai_quota.to_utilization(data)

    @property
    def credits_left(self) -> dict:
        """zai: {window: credits remaining} as of the last utilization() call."""
        return {k: v.get("remaining") for k, v in self._quota_end.items()}

    def _limit_rejected(self) -> bool:
        return bool(self.rate_limit and self.rate_limit.get("status") == "rejected")

    def _resets_at(self) -> float | None:
        if self.provider == "zai":
            return zai_quota.reset_time(zai_quota.windows(self.cfg.quota()), exhausted_only=True)
        r = (self.rate_limit or {}).get("resetsAt")
        return float(r) if r else None

    def _limit_desc(self) -> str:
        if self.provider == "zai":
            w = zai_quota.windows(self.cfg.quota())
            return "z.ai " + (", ".join(f"{k} {v['used']}/{v['limit']}" for k, v in w.items()) or "quota unknown")
        r = self.rate_limit or {}
        when = time.strftime("%Y-%m-%d %H:%M", time.localtime(r["resetsAt"])) if r.get("resetsAt") else "unknown"
        return f"{r.get('rateLimitType', 'window')} {r.get('status', '?')}, resets {when}"

    # ---- lifecycle ----------------------------------------------------------------------
    def _kill(self) -> None:
        p = self.proc
        if p is None or p.poll() is not None:
            return
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
        else:
            p.kill()
        try:
            p.wait(10)
        except subprocess.TimeoutExpired:
            pass

    def abort(self) -> None:
        """End the session at once: the process (and its children) killed, the tool server stopped. For a turn that
        is being abandoned (an exception, Ctrl-C), where close() would wait for the model to finish its message."""
        if self._closed:
            return
        try:
            self._kill()
        finally:
            self.close()

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        p = self.proc
        if p is not None:
            try:
                if p.stdin and not p.stdin.closed:
                    p.stdin.close()
            except OSError:
                pass
            try:
                p.wait(15)
            except subprocess.TimeoutExpired:
                self._kill()
            for t in getattr(self, "_readers", []):
                t.join(2)
        self.server.stop()
        shutil.rmtree(self.work, ignore_errors=True)
