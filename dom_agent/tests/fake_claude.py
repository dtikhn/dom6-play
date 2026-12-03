"""Stand-in for `claude -p --input-format stream-json --output-format stream-json` in tests.

Mimics the event shapes of claude 2.1.319 and really calls the harness's MCP
server over HTTP. Behaviour per FAKE_CLAUDE_MODE: normal | die | hang | refusal |
dup | limit | budget (calls the dom tool FAKE_CLAUDE_CALLS times per message).
With ANTHROPIC_BASE_URL pointing at z.ai it behaves as the CLI does against z.ai:
no `rate_limit_event`, and a limit is a 429 with z.ai's message.
"""
import json
import os
import sys
import time
import urllib.request

argv = sys.argv[1:]


def opt(name):
    return argv[argv.index(name) + 1] if name in argv else None


assert opt("--model") and ("--effort" not in argv or opt("--effort")), argv
ZAI = os.environ.get("ANTHROPIC_BASE_URL", "").startswith("https://api.z.ai")
if ZAI:
    assert os.environ.get("ANTHROPIC_AUTH_TOKEN"), "zai without a token"
    assert not os.environ.get("ANTHROPIC_API_KEY"), "zai with an Anthropic key"
assert opt("--tools") == "" and "--strict-mcp-config" in argv, argv
sys_text = open(opt("--system-prompt-file"), encoding="utf-8").read()
assert sys_text.strip(), "empty system prompt"
url = json.load(open(opt("--mcp-config"), encoding="utf-8"))["mcpServers"]["dom"]["url"]
MODE = os.environ.get("FAKE_CLAUDE_MODE", "normal")
RESULT_USAGE = os.environ.get("FAKE_CLAUDE_RESULT_USAGE") == "1"   # the result event carries the message's real totals
N_CALLS = int(os.environ.get("FAKE_CLAUDE_CALLS", "1"))
# {"<message number in this process>": [[tool, input], ...]}: the tool calls of that message, instead of the default
SCRIPT = json.loads(os.environ.get("FAKE_CLAUDE_SCRIPT") or "{}")
rid = 0

# sessions: --session-id creates <FAKE_CLAUDE_PROJECTS>/proj/<id>.jsonl, --resume needs it (as the real CLI does)
PROJECTS = os.environ.get("FAKE_CLAUDE_PROJECTS")
SID = opt("--session-id") or opt("--resume") or "s1"
if opt("--resume") and not (PROJECTS and os.path.exists(os.path.join(PROJECTS, "proj", f"{SID}.jsonl"))):
    sys.stderr.write(f"No conversation found with session ID: {SID}\n")
    sys.exit(1)
if opt("--session-id") and PROJECTS:
    os.makedirs(os.path.join(PROJECTS, "proj"), exist_ok=True)
    open(os.path.join(PROJECTS, "proj", f"{SID}.jsonl"), "w").close()
if "--no-session-persistence" in argv:
    assert not opt("--session-id") and not opt("--resume"), argv


def rpc(method, params=None, notify=False):
    global rid
    msg = {"jsonrpc": "2.0", "method": method, "params": params or {}}
    if not notify:
        rid += 1
        msg["id"] = rid
    req = urllib.request.Request(url, data=json.dumps(msg).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        body = r.read()
    return json.loads(body) if body else None


def out(obj):
    sys.stdout.write(json.dumps(obj) + "\n")
    sys.stdout.flush()


def usage(i, o, cache_read=0):
    return {"input_tokens": i, "output_tokens": o, "cache_creation_input_tokens": 0, "cache_read_input_tokens": cache_read,
            "cache_creation": {"ephemeral_1h_input_tokens": 0}}


rpc("initialize", {"protocolVersion": "2025-06-18"})
rpc("notifications/initialized", notify=True)
tools = [t["name"] for t in rpc("tools/list")["result"]["tools"]]
cost = 0.0
n = 0
for line in sys.stdin:
    msg = json.loads(line)
    if msg.get("type") != "user":
        continue                                      # e.g. control_request interrupt
    n += 1
    out({"type": "system", "subtype": "init", "session_id": SID, "model": "claude-sonnet-5-5",
         "tools": [f"mcp__dom__{t}" for t in tools], "mcp_servers": [{"name": "dom", "status": "connected"}],
         "permissionMode": "dontAsk"})
    if MODE == "die":
        sys.stderr.write("fatal: something broke\n")
        sys.exit(3)
    if MODE == "hang":
        time.sleep(60)
    if MODE == "limit":
        if ZAI:
            out({"type": "result", "subtype": "success", "is_error": True, "api_error_status": 429,
                 "result": 'API Error: 429 {"error":{"code":"1308","message":"Usage limit reached for 5 hour."}}',
                 "total_cost_usd": 0.0, "session_id": "s1"})
            continue
        out({"type": "rate_limit_event", "rate_limit_info": {"status": "rejected", "resetsAt": 1794105600,
                                                             "rateLimitType": "five_hour", "utilization": 1.0}})
        out({"type": "result", "subtype": "success", "is_error": True, "result": "You've hit your limit",
             "api_error_status": 429, "total_cost_usd": 0.0, "session_id": "s1"})
        continue
    if not ZAI:
        out({"type": "rate_limit_event", "rate_limit_info": {"status": "allowed", "resetsAt": 1794105600,
                                                             "rateLimitType": "five_hour", "utilization": 0.5}})
    if MODE == "refusal":
        out({"type": "assistant", "message": {"id": f"msg_r{n}", "model": "claude-sonnet-5-5", "stop_reason": "refusal",
                                              "content": [], "usage": usage(10, 0)}})
        out({"type": "result", "subtype": "success", "is_error": False, "stop_reason": "refusal", "total_cost_usd": cost})
        continue
    calls = N_CALLS if n == 1 or MODE == "budget" else 0
    scripted = SCRIPT.get(str(n))
    if scripted or n == 1 or MODE == "budget":
        if scripted:
            blocks = [{"type": "tool_use", "id": f"toolu_{n}_{i}", "name": f"mcp__dom__{t}", "input": inp,
                       "caller": {"type": "direct"}} for i, (t, inp) in enumerate(scripted)]
        else:
            blocks = [{"type": "tool_use", "id": f"toolu_{n}_{i}", "name": "mcp__dom__dom",
                       "input": {"args": f"show summary {i}"}, "caller": {"type": "direct"}} for i in range(calls)]
        for b in blocks:   # one event per block, same message id and usage
            out({"type": "assistant", "message": {"id": f"msg_a{n}", "model": "claude-sonnet-5-5", "stop_reason": None,
                                                  "content": [b], "usage": usage(100, 10)}})
        if MODE == "dup":
            out({"type": "assistant", "message": {"id": f"msg_a{n}", "model": "claude-sonnet-5-5", "stop_reason": None,
                                                  "content": [blocks[0]], "usage": usage(100, 10)}})
        for b in blocks:
            res = rpc("tools/call", {"name": b["name"][len("mcp__dom__"):], "arguments": b["input"]})["result"]
            out({"type": "user", "message": {"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": b["id"], "content": res["content"], "is_error": res["isError"]}]}})
    if ZAI:   # as z.ai: zero usage on the blocks, the real figures only in the raw message_delta
        assert "--include-partial-messages" in argv, argv
        out({"type": "assistant", "message": {"id": f"msg_b{n}", "model": "glm-5.3", "stop_reason": None,
                                              "content": [{"type": "text", "text": f"done {n}"}],
                                              "usage": {"input_tokens": 0, "output_tokens": 0}}})
        out({"type": "stream_event", "event": {"type": "message_delta", "delta": {"stop_reason": "end_turn"},
                                               "usage": {"input_tokens": 1435, "output_tokens": 3,
                                                         "cache_read_input_tokens": 70000}}})
    else:
        out({"type": "assistant", "message": {"id": f"msg_b{n}", "model": "claude-sonnet-5-5", "stop_reason": None,
                                              "content": [{"type": "text", "text": f"done {n}"}], "usage": usage(200, 20, 5000)}})
    cost += 0.01
    res = {"type": "result", "subtype": "success", "is_error": False, "stop_reason": "end_turn", "terminal_reason": "completed",
           "num_turns": 2, "total_cost_usd": cost, "result": f"done {n}", "session_id": "s1"}
    if RESULT_USAGE:   # as the real CLI: the sum over the message's API calls, thinking tokens included
        res["usage"] = {"input_tokens": 300, "output_tokens": 500, "cache_creation_input_tokens": 40, "cache_read_input_tokens": 1000,
                        "output_tokens_details": {"thinking_tokens": 470}, "server_tool_use": {}}
    out(res)
