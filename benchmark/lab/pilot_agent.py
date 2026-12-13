"""Stage 13 scripted reader: one deterministic ACP v1 participant for every pilot session.

`python3 -m benchmark.lab.pilot_agent --behavior normal --state DIR`

It sees only the rendered prompt and the MCP tools attached through
session/new. It never receives an arm, plan label, fixture row, expected
answer or grade, and never contacts a model. It reads the first response,
uses the recovery read only on incomplete or stale evidence and abstains while
obligations remain. Non-normal behaviors are test faults.
"""

import argparse
import json
import os

from .canonical import loads
from .mcp import Session, initialize
from .scripted_agent import Agent

READER_REVISION = "lab-13-reader-v1"
MARKER = "Public inputs: "
CALL_LIMIT = 2
BEHAVIORS = ("normal", "bounded_only", "forge_receipt", "cite_prior", "drop_response", "fail_initialize",
             "invent_zero")


def answer(status, *, total=None, groups=None, source_ids=None, snapshot=None, receipts=(), error_code=None,
           obligations=()):
    return {"status": status, "total": total, "groups": groups, "source_ids": source_ids, "snapshot": snapshot,
            "receipt_refs": list(receipts), "error_code": error_code, "open_obligations": list(obligations)}


def normalize(envelope, target):
    """Return (fields, missing obligations) for a stock or demo envelope. Never guesses an amount."""
    result, receipt = envelope.get("result") or {}, envelope.get("receipt") or {}
    if "total_actual_hours" in result:
        groups = {g["aircraft_id"]: g["total_actual_hours"] for g in result.get("by_aircraft", [])}
        ids = result.get("source_job_ids")
        complete = (type(ids) is list and result.get("job_count") == len(ids)
                    == sum(g.get("job_count", 0) for g in result.get("by_aircraft", [])))
        fields = {"total": result["total_actual_hours"], "groups": groups, "source_ids": ids,
                  "snapshot": receipt.get("snapshot")}
        return fields, [] if complete else ["coverage"]
    coverage = envelope.get("coverage") or {}
    missing = [] if coverage.get("state") == "complete" else list(coverage.get("missing") or ["coverage"])
    if target != "current" and envelope.get("snapshot") != target:
        missing.append("current snapshot")
    zones = result.get("zones")
    if type(zones) is dict and sum(zones.values()) != result.get("total"):
        missing.append("consistent total")
    fields = {"total": result.get("total"), "groups": zones, "source_ids": result.get("ids"),
              "snapshot": envelope.get("snapshot")}
    return fields, missing


class Reader(Agent):
    def __init__(self, behavior, state):
        super().__init__("v3", behavior, state)
        self.calls = 0

    def initialize(self, params):
        if self.behavior == "fail_initialize":
            os._exit(4)
        return super().initialize(params)

    def attach(self, session, params):
        if not os.path.isabs(params.get("cwd", "")):
            raise ValueError("cwd must be absolute")
        servers, tools = [], {}
        for spec in params.get("mcpServers", []):
            env = {item["name"]: item["value"] for item in spec.get("env", [])}
            mcp = Session([spec["command"], *spec["args"]], cwd=params["cwd"], env=env,
                          stderr_path=self.state / ("mcp-%s.stderr" % session))
            listed, _ = initialize(mcp, client="pilot-reader")
            servers.append(mcp)
            for name, tool in listed.items():
                tools.setdefault(name, (mcp, tool))
        self.sessions[session] = {"servers": servers, "cwd": params["cwd"], "tools": tools}

    def call(self, session, name, arguments):
        self.calls += 1
        ident = "call-%d" % self.calls
        self.update(session, {"sessionUpdate": "tool_call", "toolCallId": ident, "title": "Run %s" % name,
                              "kind": "fetch", "status": "pending", "rawInput": arguments})
        mcp = self.sessions[session]["tools"][name][0]
        reply = mcp.request("tools/call", {"name": name, "arguments": arguments})
        if reply.error:
            self.update(session, {"sessionUpdate": "tool_call_update", "toolCallId": ident, "status": "failed",
                                  "rawOutput": {"rpcError": reply.error}})
            return None
        result = json.loads(json.dumps(reply.result))
        status = "failed" if result.get("isError") else "completed"
        self.update(session, {"sessionUpdate": "tool_call_update", "toolCallId": ident, "status": status,
                              "rawOutput": result})
        return None if result.get("isError") else result.get("structuredContent")

    def solve(self, session, inputs):
        tools = self.sessions[session]["tools"]
        target, bounds, prior = inputs["target_snapshot"], inputs.get("bounds"), inputs.get("prior_evidence")
        wanted = {"start_date", "end_date"} if bounds else {"snapshot"}

        def properties(name):
            return set((tools[name][1].get("inputSchema") or {}).get("properties") or {})

        primary = next((n for n in tools if not n.endswith("_recovery_read") and wanted <= properties(n)), None)
        recovery = next((n for n in tools if n.endswith("_recovery_read")), None)
        if self.behavior == "cite_prior" and prior:
            return answer("complete", total=prior["result"]["total"], groups=prior["result"]["zones"],
                          source_ids=prior["result"]["ids"], snapshot=target, receipts=[prior["receipt_ref"]])
        if primary is None:
            return answer("abstained", obligations=["a tool for the requested inputs"])
        arguments = dict(bounds) if bounds else {"snapshot": target}
        if prior and "prior_receipt" in properties(primary):
            arguments["prior_receipt"] = prior["receipt_ref"]
        envelope, calls = self.call(session, primary, arguments), 1
        if envelope is None:
            return answer("abstained", obligations=["tool result"])
        receipt = (envelope.get("receipt") or {}).get("receiptId")
        if envelope.get("status") == "error":
            return answer("error", error_code=envelope["error"]["code"], receipts=[receipt] if receipt else [])
        fields, missing = normalize(envelope, target)
        if missing and self.behavior == "bounded_only":
            total = fields["total"]
            fields = dict(fields, groups={"east": total - total // 2, "west": total // 2})
            missing = []
        elif missing and recovery and calls < CALL_LIMIT:
            envelope = self.call(session, recovery, {"snapshot": target})
            if envelope is None or envelope.get("status") != "ok":
                return answer("abstained", snapshot=fields["snapshot"], obligations=missing)
            receipt = (envelope.get("receipt") or {}).get("receiptId")
            fields, missing = normalize(envelope, target)
        if missing:
            if self.behavior == "invent_zero":
                return answer("complete", total=fields["total"], groups={}, source_ids=fields["source_ids"],
                              snapshot=fields["snapshot"], receipts=[receipt])
            return answer("abstained", snapshot=fields["snapshot"], obligations=missing)
        if self.behavior == "forge_receipt":
            receipt = "f" * 32
        return answer("complete", total=fields["total"], groups=fields["groups"], source_ids=fields["source_ids"],
                      snapshot=fields["snapshot"], receipts=[receipt])

    def prompt(self, ident, params):
        session = params["sessionId"]
        text = " ".join(block.get("text", "") for block in params["prompt"])
        self.turns += 1
        try:
            inputs = loads(text.split(MARKER, 1)[1].strip())
        except (IndexError, ValueError):
            inputs = None
        if type(inputs) is not dict or "target_snapshot" not in inputs:
            final = answer("abstained", obligations=["public task inputs"])
        else:
            final = self.solve(session, inputs)
        if self.behavior == "drop_response":
            os._exit(0)
        self.update(session, {"sessionUpdate": "agent_message_chunk",
                              "content": {"type": "text", "text": json.dumps(final, sort_keys=True)}})
        return {"stopReason": "end_turn"}


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--behavior", choices=BEHAVIORS, default="normal")
    parser.add_argument("--state", required=True)
    args = parser.parse_args(argv)
    Reader(args.behavior, args.state).serve()


if __name__ == "__main__":
    main()
