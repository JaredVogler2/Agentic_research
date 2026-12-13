"""Minimal stdio MCP server for the versioned fixture evidence view."""

import argparse
import json
import sys

from .oracle import load_fixture
from .views import EXPAND_TOOL_NAME, TOOL_NAME, ViewService, mcp_result, tool_definitions


def send(message):
    sys.stdout.write(json.dumps(message, separators=(",", ":")) + "\n")
    sys.stdout.flush()


def serve(fixtures, trace):
    service = ViewService(load_fixture(fixtures), trace_path=trace)
    for line in sys.stdin:
        message = {}
        try:
            message = json.loads(line)
            request_id = message.get("id")
            method = message.get("method")
            if "id" not in message:
                continue
            if method == "initialize":
                result = {
                    "protocolVersion": "2025-06-18",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "evidence-view", "version": "1.0.0"},
                }
            elif method == "tools/list":
                result = {"tools": tool_definitions()}
            elif method == "tools/call":
                params = message.get("params") or {}
                name = params.get("name")
                arguments = params.get("arguments") or {}
                if name == TOOL_NAME:
                    result = mcp_result(service.invoke(arguments))
                elif name == EXPAND_TOOL_NAME:
                    result = mcp_result(service.expand(
                        arguments.get("handle"), arguments.get("scope"), bool(arguments.get("require_current"))
                    ))
                else:
                    result = {"content": [{"type": "text", "text": "unknown tool"}], "isError": True}
            elif method == "ping":
                result = {}
            else:
                send({"jsonrpc": "2.0", "id": request_id, "error": {"code": -32601, "message": "method not found"}})
                continue
            send({"jsonrpc": "2.0", "id": request_id, "result": result})
        except Exception as exc:
            send({"jsonrpc": "2.0", "id": message.get("id") if isinstance(message, dict) else None, "error": {"code": -32000, "message": str(exc)}})


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--fixtures", required=True)
    parser.add_argument("--trace", required=True)
    args = parser.parse_args(argv)
    serve(args.fixtures, args.trace)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
