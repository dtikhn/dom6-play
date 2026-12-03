"""A minimal in-process MCP server over HTTP for a list of `ToolSpec`s.

Claude Code (the `claude-code` backend) connects to it as an `"type": "http"`
MCP server. Only the part of the protocol a tool server needs is implemented:
`initialize`, `notifications/*`, `ping`, `tools/list`, `tools/call`, answered
with plain JSON (no SSE stream, no session id). The tool functions run in this
process, so the harness keeps its own guards, logging and state.
"""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .backend import ToolSpec

DEFAULT_PROTOCOL = "2025-06-18"


class _Server(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):  # the client dropping a keep-alive socket is not an error
        import sys
        if isinstance(sys.exc_info()[1], (ConnectionResetError, ConnectionAbortedError, BrokenPipeError)):
            return
        super().handle_error(request, client_address)


def _error(id_, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": id_, "error": {"code": code, "message": message}}


class ToolServer:
    def __init__(self, tools: list[ToolSpec], server_name: str = "dom", host: str = "127.0.0.1", port: int = 0):
        self.tools = {t.name: t for t in tools}
        self.server_name = server_name
        self.requests: list[dict] = []          # every JSON-RPC message received, for debugging and tests
        server = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):  # noqa: D401 - silence the default stderr access log
                pass

            def _send(self, status: int, body: bytes = b"", ctype: str = "application/json", extra: dict | None = None):
                self.send_response(status)
                if body:
                    self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                for k, v in (extra or {}).items():
                    self.send_header(k, v)
                self.end_headers()
                if body:
                    self.wfile.write(body)

            def do_POST(self):  # noqa: N802
                if self.path.split("?")[0] != "/mcp":
                    return self._send(404)
                n = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(n) if n else b""
                try:
                    msg = json.loads(raw.decode("utf-8"))
                except Exception:  # noqa: BLE001
                    return self._send(400, json.dumps(_error(None, -32700, "parse error")).encode())
                if isinstance(msg, list):
                    out = [r for r in (server.handle(m) for m in msg) if r is not None]
                    if not out:
                        return self._send(202)
                    return self._send(200, json.dumps(out).encode())
                resp = server.handle(msg)
                if resp is None:
                    return self._send(202)
                return self._send(200, json.dumps(resp).encode())

            def do_GET(self):  # noqa: N802 - no server-initiated stream
                self._send(405, extra={"Allow": "POST"})

            def do_DELETE(self):  # noqa: N802
                self._send(405, extra={"Allow": "POST"})

        self.httpd = _Server((host, port), Handler)
        self.port = self.httpd.server_address[1]
        self.url = f"http://{host}:{self.port}/mcp"
        self._thread: threading.Thread | None = None

    # ---- JSON-RPC ------------------------------------------------------------
    def handle(self, msg: dict) -> dict | None:
        if not isinstance(msg, dict):
            return _error(None, -32600, "invalid request")
        self.requests.append(msg)
        method = msg.get("method")
        id_ = msg.get("id")
        params = msg.get("params") or {}
        if "id" not in msg:                       # a notification (or a response from the client): no reply
            return None
        if method == "initialize":
            return {"jsonrpc": "2.0", "id": id_, "result": {
                "protocolVersion": params.get("protocolVersion") or DEFAULT_PROTOCOL,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": self.server_name, "version": "0.1"}}}
        if method == "ping":
            return {"jsonrpc": "2.0", "id": id_, "result": {}}
        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": id_, "result": {"tools": [
                {"name": t.name, "description": t.description, "inputSchema": t.input_schema} for t in self.tools.values()]}}
        if method == "tools/call":
            name = params.get("name")
            args = params.get("arguments") or {}
            spec = self.tools.get(name)
            if spec is None:
                out, is_err = f"unknown tool {name}", True
            else:
                try:
                    out, is_err = spec.fn(args if isinstance(args, dict) else {})
                except Exception as e:  # noqa: BLE001 - a tool crash is a tool error, not a server crash
                    out, is_err = f"tool crashed: {e!r}", True
            return {"jsonrpc": "2.0", "id": id_, "result": {"content": [{"type": "text", "text": out}], "isError": bool(is_err)}}
        return _error(id_, -32601, f"method not found: {method}")

    # ---- lifecycle -------------------------------------------------------------
    def start(self) -> "ToolServer":
        if self._thread is None:
            self._thread = threading.Thread(target=self.httpd.serve_forever, name="mcp-http", daemon=True)
            self._thread.start()
        return self

    def stop(self) -> None:
        if self._thread is not None:
            self.httpd.shutdown()
            self._thread.join(5)
            self._thread = None
        self.httpd.server_close()
