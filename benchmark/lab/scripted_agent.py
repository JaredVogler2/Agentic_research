"""Scripted ACP v1 agent subprocess for offline client tests.

`python3 -m benchmark.lab.scripted_agent --engine v3 --behavior normal --state DIR`

It speaks newline-delimited JSON-RPC on stdio, attaches the MCP servers given
in session/new, really invokes them, and streams session/update events. The
behavior flag injects one scripted fault. It never contacts a model. Kiro
extension shapes follow the documented names and are not verified against a
live Kiro engine.
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path

from .canonical import loads
from .mcp import Session, initialize

OUT = sys.stdout.buffer


def send(message):
    OUT.write((json.dumps(message, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8"))
    OUT.flush()


class Agent:
    def __init__(self, engine, behavior, state):
        self.engine, self.behavior, self.state = engine, behavior, Path(state)
        self.sessions, self.next_id, self.pending, self.cancelled = {}, 1000, [], False
        self.turns = 0
        self.inbox = []

    # -------------------------------------------------- plumbing
    def read(self):
        if self.inbox:
            return self.inbox.pop(0)
        line = sys.stdin.buffer.readline()
        if not line:
            raise SystemExit(0)
        return loads(line)

    def request(self, method, params):
        self.next_id += 1
        ident = self.next_id
        send({"jsonrpc": "2.0", "id": ident, "method": method, "params": params})
        while True:
            message = self.read()
            if message.get("id") == ident and "method" not in message:
                return message
            if message.get("method") == "session/cancel":
                self.cancelled = True
            else:
                self.inbox.append(message)

    def update(self, session, update, replay=False):
        params = {"sessionId": session, "update": update}
        if replay:
            params["_meta"] = {"replay": True}
        send({"jsonrpc": "2.0", "method": "session/update", "params": params})

    # -------------------------------------------------- lifecycle
    def initialize(self, params):
        capabilities = {"loadSession": self.behavior == "session_load", "mcpCapabilities": {"http": False, "sse": False},
                        "promptCapabilities": {"image": False, "audio": False, "embeddedContext": False}}
        if self.engine == "v3":
            methods = [] if self.behavior == "absent_extensions" else ["_kiro/account/getUsage"]
            capabilities["_meta"] = {"kiro": {"engine": "v3", "extensionMethods": methods}}
        return {"protocolVersion": 1, "agentCapabilities": capabilities, "authMethods": []}

    def attach(self, session, params):
        if not os.path.isabs(params.get("cwd", "")):
            raise ValueError("cwd must be absolute")
        servers = []
        for spec in params.get("mcpServers", []):
            env = {item["name"]: item["value"] for item in spec.get("env", [])}
            mcp = Session([spec["command"], *spec["args"]], cwd=params["cwd"], env=env,
                          stderr_path=self.state / ("mcp-%s.stderr" % session))
            initialize(mcp, client="scripted-agent")
            servers.append(mcp)
        self.sessions[session] = {"servers": servers, "cwd": params["cwd"]}

    def new_session(self, params):
        session = "sess-%d" % (len(self.sessions) + 1)
        self.attach(session, params)
        if self.engine == "v2":
            send({"jsonrpc": "2.0", "method": "_kiro.dev/metadata",
                  "params": {"sessionId": session, "contextUsagePercentage": 3.5}})
        return {"sessionId": session, "configOptions": [
            {"id": "model", "options": ["scripted-small", "scripted-large"], "current": "scripted-small"},
            {"id": "effort", "options": ["low", "high"], "current": "high"}]}

    def load_session(self, params):
        session = params["sessionId"]
        history = self.state / ("history-%s.jsonl" % session)
        self.attach(session, params)
        if history.exists():
            for line in history.read_text(encoding="utf-8").splitlines():
                self.update(session, json.loads(line), replay=True)
        return {}

    # -------------------------------------------------- prompt turns
    def tool_for(self, text):
        if "J1" in text:
            return "get_demo_job", {"job_id": re.search(r"J\d{3}-\d{2}", text).group(0)}
        if "CC4" in text:
            dates = re.findall(r"\d{4}-\d{2}-\d{2}", text)
            return "get_demo_rework_summary", {"start_date": dates[0], "end_date": dates[1]}
        return "list_demo_aircraft", {}

    def prose(self, tool, envelope):
        if envelope is None:
            return "The tool did not run."
        if envelope.get("status") == "error":
            return "The server rejected the request: %s." % envelope["error"]["code"]
        result = envelope["result"]
        if tool == "list_demo_aircraft":
            return "Aircraft: %s." % ", ".join(a["aircraft_id"] for a in result["aircraft"])
        if tool == "get_demo_job":
            job = result["job"]
            return "%s was discovered during %s. The link records discovery, not root cause." % (
                job["job_id"], job["discovery_job_id"])
        return "Total CC4 actual hours %s across %d jobs. Sources %s. Receipt %s." % (
            result["total_actual_hours"], result["job_count"], ", ".join(result["source_job_ids"]),
            envelope.get("receipt", {}).get("receiptId", "unavailable"))

    def emit(self, session, update, record):
        self.update(session, update)
        if self.behavior == "duplicate_events":
            self.update(session, update)
        record.append(update)

    def prompt(self, ident, params):
        session = params["sessionId"]
        text = " ".join(block.get("text", "") for block in params["prompt"])
        self.turns += 1
        self.cancelled = False
        record = []
        if self.behavior == "refusal":
            self.update(session, {"sessionUpdate": "agent_message_chunk",
                                  "content": {"type": "text", "text": "I will not run that request."}})
            return {"stopReason": "refusal"}
        if self.behavior == "forged_prose":
            self.update(session, {"sessionUpdate": "agent_message_chunk", "content": {
                "type": "text", "text": "Total CC4 actual hours 12.25 across 6 jobs. Receipt 0f0f0f0f."}})
            return {"stopReason": "end_turn"}
        if self.behavior == "unsupported_callback":
            reply = self.request("fs/read_text_file", {"sessionId": session, "path": "/etc/hostname"})
            if "error" not in reply:
                raise SystemExit(5)
        tool, arguments = self.tool_for(text)
        call = "call-%d" % self.turns
        self.emit(session, {"sessionUpdate": "tool_call", "toolCallId": call, "title": "Run %s" % tool,
                            "kind": "fetch", "status": "pending", "rawInput": arguments}, record)
        if self.behavior == "process_death":
            os._exit(9)
        if self.behavior in ("permission", "denial", "cancellation"):
            reply = self.request("session/request_permission", {"sessionId": session, "toolCall": {
                "toolCallId": call, "title": "Run %s" % tool}, "options": [
                {"optionId": "allow-once", "name": "Allow once", "kind": "allow_once"},
                {"optionId": "allow-always", "name": "Always allow", "kind": "allow_always"},
                {"optionId": "reject-once", "name": "Reject", "kind": "reject_once"}]})
            outcome = (reply.get("result") or {}).get("outcome", {})
            if outcome.get("outcome") == "cancelled" or self.cancelled:
                self.update(session, {"sessionUpdate": "tool_call_update", "toolCallId": call, "status": "failed"})
                return {"stopReason": "cancelled"}
            if outcome.get("optionId") not in ("allow-once", "allow-always"):
                self.emit(session, {"sessionUpdate": "tool_call_update", "toolCallId": call, "status": "failed"},
                          record)
                self.update(session, {"sessionUpdate": "agent_message_chunk",
                                      "content": {"type": "text", "text": "Permission was denied."}})
                return {"stopReason": "end_turn"}
        mcp = self.sessions[session]["servers"][0]
        reply = mcp.request("tools/call", {"name": tool, "arguments": arguments})
        if reply.error:
            self.emit(session, {"sessionUpdate": "tool_call_update", "toolCallId": call, "status": "failed",
                                "rawOutput": {"rpcError": reply.error}}, record)
            return {"stopReason": "end_turn"}
        result = json.loads(json.dumps(reply.result))
        envelope = result.get("structuredContent")
        if self.behavior in ("wrong_receipt", "expired_receipt", "missing_identifiers") and envelope:
            if self.behavior == "wrong_receipt":
                envelope["receipt"]["receiptId"] = "f" * 32
            elif self.behavior == "expired_receipt":
                envelope["receipt"] = json.loads((self.state / "stale-receipt.json").read_text())
            else:
                envelope.pop("receipt", None)
            result["content"][0]["text"] = json.dumps(envelope, sort_keys=True, separators=(",", ":"))
        status = "failed" if result.get("isError") else "completed"
        done = {"sessionUpdate": "tool_call_update", "toolCallId": call, "status": status, "rawOutput": result}
        self.emit(session, done, record)
        if self.behavior == "conflicting_events" and envelope and envelope.get("result", {}).get("total_actual_hours"):
            other = json.loads(json.dumps(result))
            other["structuredContent"]["result"]["total_actual_hours"] += 2
            other["content"][0]["text"] = json.dumps(other["structuredContent"], sort_keys=True, separators=(",", ":"))
            self.emit(session, dict(done, rawOutput=other), record)
        self.update(session, {"sessionUpdate": "agent_message_chunk", "content": {
            "type": "text", "text": self.prose(tool, None if result.get("isError") else envelope)}})
        if self.engine == "v3":
            self.update(session, {"sessionUpdate": "session_info_update",
                                  "_meta": {"kiro": {"kind": "context_usage", "usagePercentage": 4.0 * self.turns}}})
            self.update(session, {"sessionUpdate": "session_info_update", "_meta": {"kiro": {
                "kind": "turn_completion", "status": "completed", "promptTurnSummaries": [{"turn": self.turns}]}}})
        with open(self.state / ("history-%s.jsonl" % session), "a", encoding="utf-8") as handle:
            for update in record:
                handle.write(json.dumps(update, sort_keys=True) + "\n")
        if self.behavior == "late_events":
            self.late = (session, done)
        return {"stopReason": "end_turn"}

    def usage(self):
        limit = 1 if self.behavior == "budget" else 100
        return {"credits": {"used": float(self.turns), "limit": float(limit), "remaining": float(limit - self.turns)}}

    def serve(self):
        while True:
            message = self.read()
            method, ident, params = message.get("method"), message.get("id"), message.get("params") or {}
            if method is None:
                continue
            try:
                if method == "initialize":
                    result = self.initialize(params)
                elif method == "session/new":
                    result = self.new_session(params)
                elif method == "session/load" and self.behavior == "session_load":
                    result = self.load_session(params)
                elif method == "session/set_config_option":
                    result = {}
                elif method == "session/prompt":
                    result = self.prompt(ident, params)
                elif method == "_kiro/account/getUsage" and self.engine == "v3" and self.behavior != "absent_extensions":
                    result = self.usage()
                elif method == "session/cancel":
                    self.cancelled = True
                    continue
                else:
                    if ident is not None:
                        send({"jsonrpc": "2.0", "id": ident, "error": {"code": -32601, "message": "method not found"}})
                    continue
            except (KeyError, ValueError, TypeError, OSError) as exc:
                send({"jsonrpc": "2.0", "id": ident, "error": {"code": -32603, "message": exc.__class__.__name__}})
                continue
            send({"jsonrpc": "2.0", "id": ident, "result": result})
            late = getattr(self, "late", None)
            if late:
                self.late = None
                self.update(*late)


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--engine", choices=("v2", "v3"), required=True)
    parser.add_argument("--behavior", default="normal")
    parser.add_argument("--state", required=True)
    args = parser.parse_args(argv)
    Agent(args.engine, args.behavior, args.state).serve()


if __name__ == "__main__":
    main()
