"""The in-process MCP server: JSON-RPC over plain HTTP."""
from __future__ import annotations

import json
import urllib.error
import urllib.request

import pytest

from dom_agent.backend import ToolSpec
from dom_agent.mcp_http import ToolServer

SCHEMA = {"type": "object", "additionalProperties": False, "required": ["args"], "properties": {"args": {"type": "string"}}}


def dom_fn(inp):
    if inp["args"] == "crash":
        raise ValueError("kaboom")
    return (f"ran {inp['args']}", "bad" in inp["args"])


@pytest.fixture
def server():
    s = ToolServer([ToolSpec("dom", "the dom tool", SCHEMA, dom_fn)]).start()
    yield s
    s.stop()


def post(url, payload, raw=None):
    data = raw if raw is not None else json.dumps(payload).encode()
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json",
                                                          "Accept": "application/json, text/event-stream"})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            body = r.read()
            return r.status, r.headers.get("Content-Type"), (json.loads(body) if body else None)
    except urllib.error.HTTPError as e:
        body = e.read()
        return e.code, e.headers.get("Content-Type"), (json.loads(body) if body else None)


def test_initialize_and_list(server):
    st, ctype, body = post(server.url, {"jsonrpc": "2.0", "id": 1, "method": "initialize",
                                        "params": {"protocolVersion": "2025-03-26"}})
    assert st == 200 and ctype == "application/json"
    assert body["result"]["protocolVersion"] == "2025-03-26" and "tools" in body["result"]["capabilities"]
    st, _, body = post(server.url, {"jsonrpc": "2.0", "method": "notifications/initialized"})
    assert st == 202 and body is None
    st, _, body = post(server.url, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    assert body["result"]["tools"] == [{"name": "dom", "description": "the dom tool", "inputSchema": SCHEMA}]


def test_call_ok_error_unknown_crash(server):
    def call(name, args):
        return post(server.url, {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                                 "params": {"name": name, "arguments": args}})[2]["result"]
    r = call("dom", {"args": "show summary"})
    assert r == {"content": [{"type": "text", "text": "ran show summary"}], "isError": False}
    assert call("dom", {"args": "order bad"})["isError"] is True
    r = call("nope", {})
    assert r["isError"] is True and "unknown tool" in r["content"][0]["text"]
    r = call("dom", {"args": "crash"})
    assert r["isError"] is True and "tool crashed" in r["content"][0]["text"]


def test_http_edges(server):
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(server.url, timeout=5)
    assert e.value.code == 405
    st, _, body = post(server.url, None, raw=b"{not json")
    assert st == 400 and body["error"]["code"] == -32700
    st, _, body = post(server.url, {"jsonrpc": "2.0", "id": 9, "method": "server/discover"})
    assert body["error"]["code"] == -32601
    assert post(server.url, {"jsonrpc": "2.0", "id": 10, "method": "ping"})[2]["result"] == {}
    st, _, body = post(server.url, [{"jsonrpc": "2.0", "id": 11, "method": "ping"},
                                    {"jsonrpc": "2.0", "method": "notifications/initialized"}])
    assert st == 200 and body == [{"jsonrpc": "2.0", "id": 11, "result": {}}]
    st, _, _ = post(server.url.replace("/mcp", "/other"), {"jsonrpc": "2.0", "id": 1, "method": "ping"})
    assert st == 404


def test_stop_releases_port():
    s = ToolServer([ToolSpec("dom", "d", SCHEMA, dom_fn)]).start()
    url = s.url
    s.stop()
    with pytest.raises(urllib.error.URLError):
        post(url, {"jsonrpc": "2.0", "id": 1, "method": "ping"})


def test_russian_text_end_to_end(tmp_path):
    """foxgame T9: a person's Russian letter must reach the model whole. The `dom` envelope's foreign text goes
    through the message screen and fence, the tool's rendering and the MCP HTTP reply unchanged."""
    from dom_agent.domtool import DomTool
    from dom_agent.screen import Screen
    letter = "Приветствую, правитель Marignon! Наши разведчики наконец-то встретились."
    env = {"ok": True, "schema_version": 1, "command": "show.diplomacy",
           "data": {"incoming": [{"id": 0, "from": {"id": 79, "name": "Vanarus"}, "kind": "message",
                                  "foreign_text": letter}]}}
    screened = Screen(mode="block", nonce="ab12").apply(env)
    text, cut = DomTool(game="g", nation_file="n", save_dir=tmp_path).render(screened)
    assert not cut and letter in text and "\\u04" not in text
    s = ToolServer([ToolSpec("dom", "the dom tool", SCHEMA, lambda inp: (text, False))]).start()
    try:
        status, _, body = post(s.url, {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                       "params": {"name": "dom", "arguments": {"args": "show diplomacy"}}})
    finally:
        s.stop()
    assert status == 200 and letter in body["result"]["content"][0]["text"]
