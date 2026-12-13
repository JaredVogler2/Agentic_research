"""Local stdio MCP plumbing for lab stages.

A fixed-handler server (`python3 -m benchmark.lab.mcp CONFIG`), a client that
counts the exact bytes of every JSON-RPC line, and a launcher for the
repository proxy. Handlers come from a fixed registry. No configuration value
is ever imported or evaluated as code.
"""

import json
import os
import select
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from .canonical import EvidenceError, loads

PROTOCOL = "2025-06-18"


def _handler(name):
    if name == "synthesis":
        from . import synthesis
        return synthesis.McpHandler
    if name == "expansion":
        from . import expansion
        return expansion.McpHandler
    if name == "acpdemo":
        from . import acp_demo
        return acp_demo.McpHandler
    raise KeyError(name)


def _line(message):
    return (json.dumps(message, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n").encode("utf-8")


def serve(config_path):
    config = loads(Path(config_path).read_bytes())
    handler = _handler(config["handler"])(config)
    tools = {tool["name"]: tool for tool in config["tools"]}
    out = sys.stdout.buffer
    for raw in sys.stdin.buffer:
        try:
            request = loads(raw)
        except EvidenceError:
            out.write(_line({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}))
            out.flush()
            continue
        if type(request) is not dict or "id" not in request:
            continue
        reply = {"jsonrpc": "2.0", "id": request["id"]}
        method, params = request.get("method"), request.get("params") or {}
        if method == "initialize":
            if params.get("protocolVersion") != PROTOCOL:
                reply["error"] = {"code": -32602, "message": "unsupported protocol version"}
            else:
                reply["result"] = {"protocolVersion": PROTOCOL, "capabilities": {"tools": {}},
                                   "serverInfo": config["server"]}
        elif method == "tools/list":
            reply["result"] = {"tools": list(tools.values())}
        elif method == "tools/call" and params.get("name") in tools:
            try:
                reply["result"] = handler.call(params["name"], params.get("arguments") or {})
            except (KeyError, TypeError, ValueError) as exc:
                reply["error"] = {"code": -32602, "message": "invalid arguments: %s" % exc.__class__.__name__}
        elif method == "tools/call":
            reply["error"] = {"code": -32602, "message": "unknown tool"}
        else:
            reply["error"] = {"code": -32601, "message": "unknown method"}
        out.write(_line(reply))
        out.flush()


@dataclass
class Reply:
    result: dict | None
    error: dict | None
    request_bytes: int
    response_bytes: int


class Session:
    """JSON-RPC over stdio with exact byte accounting for every line."""

    def __init__(self, command, *, cwd, env, stderr_path, timeout=30.0):
        self._stderr = open(stderr_path, "ab")
        self.process = subprocess.Popen(command, cwd=cwd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=self._stderr)
        self.timeout = timeout
        self.next_id = 1
        self.sent = self.received = self.requests = self.notifications = 0

    def _write(self, message):
        data = _line(message)
        self.process.stdin.write(data)
        self.process.stdin.flush()
        self.sent += len(data)
        return len(data)

    def notify(self, method, params=None):
        message = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            message["params"] = params
        self.notifications += 1
        return self._write(message)

    def request(self, method, params=None):
        request_id = self.next_id
        self.next_id += 1
        message = {"jsonrpc": "2.0", "id": request_id, "method": method}
        if params is not None:
            message["params"] = params
        sent = self._write(message)
        self.requests += 1
        received = 0
        while True:
            ready, _, _ = select.select([self.process.stdout], [], [], self.timeout)
            if not ready:
                raise TimeoutError("no MCP response within the timeout")
            line = self.process.stdout.readline()
            if not line:
                raise RuntimeError("MCP process exited")
            received += len(line)
            self.received += len(line)
            response = loads(line)
            if type(response) is dict and response.get("id") == request_id:
                return Reply(response.get("result"), response.get("error"), sent, received)

    def close(self):
        try:
            if self.process.stdin:
                self.process.stdin.close()
            self.process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait(timeout=10)
        finally:
            self._stderr.close()
        return self.process.returncode


def initialize(session, client="benchmark-lab"):
    """Negotiate, send the initialized notification and discover tools. Returns (tools, setup accounting)."""
    before = (session.sent, session.received)
    reply = session.request("initialize", {"protocolVersion": PROTOCOL, "capabilities": {},
                                           "clientInfo": {"name": client, "version": "1"}})
    if reply.error or (reply.result or {}).get("protocolVersion") != PROTOCOL:
        raise EvidenceError("protocol negotiation failed")
    session.notify("notifications/initialized")
    listed = session.request("tools/list")
    if listed.error:
        raise EvidenceError("tool discovery failed")
    tools = {tool["name"]: tool for tool in listed.result["tools"]}
    return tools, {"round_trips": 2, "notifications": 1, "bytes_sent": session.sent - before[0],
                   "bytes_received": session.received - before[1]}


def server_command(config_path):
    return [sys.executable, "-m", "benchmark.lab.mcp", str(config_path)]


def proxy_command(upstream, directory, repo_root):
    """Route through the repository proxy with default policy. Tool names gain the fixture__ prefix."""
    path = Path(directory) / "proxy.json"
    path.write_text(json.dumps({"upstreams": {"fixture": {"command": upstream[0], "args": upstream[1:]}}}),
                    encoding="utf-8")
    os.chmod(path, 0o600)
    return [sys.executable, str(Path(repo_root) / "proxy/kiro_mcp_proxy.py"), "--config", str(path)], "fixture__"


if __name__ == "__main__":
    serve(sys.argv[1])
