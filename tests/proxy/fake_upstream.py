#!/usr/bin/env python3
"""Fake stdio MCP server for proxy tests. Logs received tools/call args as JSONL
to the file named by FAKE_UPSTREAM_LOG so tests can see what the proxy forwarded."""
import json
import os
import sys
import threading
import time

LOG = os.environ.get("FAKE_UPSTREAM_LOG")

TOOLS = [
    {"name": "list_items", "description": "L" * 300, "annotations": {"readOnlyHint": True},
     "inputSchema": {"type": "object", "properties": {
         "per_page": {"type": "integer", "description": "D" * 200}}}},
    {"name": "bare_array", "description": "Bare JSON array", "inputSchema": {"type": "object"}},
    {"name": "big_text", "description": "200k chars", "inputSchema": {"type": "object"}},
    {"name": "get_one", "description": "small", "inputSchema": {"type": "object"}},
    {"name": "secret_tool", "description": "emits a token", "inputSchema": {"type": "object"}},
    {"name": "error_tool", "description": "isError", "inputSchema": {"type": "object"}},
    {"name": "slow_tool", "description": "sleeps", "inputSchema": {"type": "object"}},
    {"name": "crash_tool", "description": "exits", "inputSchema": {"type": "object"}},
    {"name": "echo_args", "description": "echo", "inputSchema": {"type": "object"}},
    {"name": "structured", "description": "structuredContent", "inputSchema": {"type": "object"}},
    {"name": "image", "description": "big image", "inputSchema": {"type": "object"}},
    {"name": "drop_table", "description": "denied by config", "inputSchema": {"type": "object"}},
]


def text(s, err=False):
    r = {"content": [{"type": "text", "text": s}]}
    if err:
        r["isError"] = True
    return r


def rows(n):
    return [{"id": i, "name": "n%d" % (i % 7), "score": i * 1.5} for i in range(n)]


def call(name, args):
    if name == "list_items":
        n = int(args.get("per_page", 100))
        return text(json.dumps({"items": rows(min(n, 1000)), "total": 1000}))
    if name == "bare_array":
        return text(json.dumps(rows(50)))
    if name == "big_text":
        return text("x" * 200000)
    if name == "structured":
        return {"content": [], "structuredContent": {"items": rows(50), "note": "token=ghp_ABCDEF123456"}}
    if name == "image":
        return {"content": [{"type": "image", "mimeType": "image/png", "data": "A" * 100000}]}
    if name == "get_one":
        return text("one")
    if name == "secret_tool":
        return text("ok token=ghp_ABCDEF123456 done")
    if name == "error_tool":
        return text("boom", err=True)
    if name == "slow_tool":
        time.sleep(float(args.get("seconds", 5)))
        return text("late")
    if name == "crash_tool":
        os._exit(1)
    if name == "echo_args":
        return text(json.dumps(args))
    return text("?", err=True)


SEND_LOCK = threading.Lock()


def send(msg):
    with SEND_LOCK:
        sys.stdout.write(json.dumps(msg) + "\n")
        sys.stdout.flush()


def handle_call(rid, p):
    send({"jsonrpc": "2.0", "id": rid, "result": call(p["name"], p.get("arguments") or {})})


def main():
    for line in sys.stdin:
        msg = json.loads(line)
        m, rid = msg.get("method"), msg.get("id")
        if m == "initialize":
            send({"jsonrpc": "2.0", "id": rid, "result": {
                "protocolVersion": msg["params"]["protocolVersion"],
                "capabilities": {"tools": {}}, "serverInfo": {"name": "fake", "version": "0"}}})
        elif m == "tools/list":
            send({"jsonrpc": "2.0", "id": rid, "result": {"tools": TOOLS}})
        elif m == "tools/call":
            p = msg["params"]
            if LOG:
                with open(LOG, "a") as fh:
                    fh.write(json.dumps({"name": p["name"], "arguments": p.get("arguments") or {}}) + "\n")
            threading.Thread(target=handle_call, args=(rid, p), daemon=True).start()
        elif rid is not None:
            send({"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": "nope"}})


if __name__ == "__main__":
    main()
