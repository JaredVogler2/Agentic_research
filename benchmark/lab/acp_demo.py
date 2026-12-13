"""Demo MCP server for the ACP stage, served by `python3 -m benchmark.lab.mcp CONFIG` with handler `acpdemo`.

Tools follow the pinned ACP_test reference: list_demo_aircraft,
get_demo_rework_summary and get_demo_job. Every call appends a receipt to a
private trace outside the agent workspace. A process run ID is drawn fresh at
startup, so receipts from different processes are disjoint.
"""

import datetime as dt
import json
import os
import secrets
from pathlib import Path

from .canonical import loads, sha256, value_digest

TOOLS = ("list_demo_aircraft", "get_demo_rework_summary", "get_demo_job")


def tool_definitions():
    def tool(name, properties, description):
        return {"name": name, "description": description, "annotations": {"readOnlyHint": True},
                "inputSchema": {"type": "object", "additionalProperties": False, "properties": properties}}
    date = {"type": "string", "description": "inclusive UTC calendar date YYYY-MM-DD"}
    return [tool("list_demo_aircraft", {}, "List synthetic demo aircraft"),
            tool("get_demo_rework_summary", {"start_date": date, "end_date": date, "aircraft_id": {"type": "string"}},
                 "Summarize CC4 actual hours with sources and a receipt"),
            tool("get_demo_job", {"job_id": {"type": "string"}}, "Retrieve one synthetic job and its discovery link")]


def _date(text, field):
    try:
        return dt.date.fromisoformat(text)
    except (TypeError, ValueError):
        raise ValueError("invalid-date:%s" % field) from None


def answer(fixture, tool, arguments):
    """The server's own computation. Raises ValueError('code:detail') for structured errors."""
    jobs, aircraft = fixture["jobs"], fixture["aircraft"]
    if tool == "list_demo_aircraft":
        if arguments:
            raise ValueError("invalid-arguments:unexpected")
        return {"aircraft": [{"aircraft_id": a["aircraft_id"], "label": a["label"]} for a in aircraft]}
    if tool == "get_demo_job":
        if set(arguments) != {"job_id"}:
            raise ValueError("invalid-arguments:job_id")
        job = next((j for j in jobs if j["job_id"] == arguments["job_id"]), None)
        if job is None:
            raise ValueError("unknown-job:%s" % arguments["job_id"])
        return {"job": dict(job), "discovery_link_semantics": fixture["discoveryLinkSemantics"]}
    if set(arguments) - {"start_date", "end_date", "aircraft_id"}:
        raise ValueError("invalid-arguments:unexpected")
    start = _date(arguments["start_date"], "start_date") if "start_date" in arguments else None
    end = _date(arguments["end_date"], "end_date") if "end_date" in arguments else None
    if start and end and end < start:
        raise ValueError("invalid-range:start after end")
    known = {a["aircraft_id"] for a in aircraft}
    if "aircraft_id" in arguments and arguments["aircraft_id"] not in known:
        raise ValueError("unknown-aircraft:%s" % arguments["aircraft_id"])
    chosen = [j for j in jobs if j["charge_code"] == "CC4"
              and (start is None or dt.date.fromisoformat(j["work_date"]) >= start)
              and (end is None or dt.date.fromisoformat(j["work_date"]) <= end)
              and arguments.get("aircraft_id") in (None, j["aircraft_id"])]
    by = {}
    for job in chosen:
        cell = by.setdefault(job["aircraft_id"], {"aircraft_id": job["aircraft_id"], "total_actual_hours": 0,
                                                 "job_count": 0})
        cell["total_actual_hours"] += job["actual_hours"]
        cell["job_count"] += 1
    return {"total_actual_hours": sum(j["actual_hours"] for j in chosen), "job_count": len(chosen),
            "by_aircraft": [by[k] for k in sorted(by)], "source_job_ids": sorted(j["job_id"] for j in chosen)}


class McpHandler:
    def __init__(self, config):
        data = config["data"]
        self.fixture = loads(Path(data["fixture"]).read_bytes())
        self.trace = Path(data["trace"])
        self.fault = data.get("fault")
        self.process_run = secrets.token_hex(16)
        self.sequence = 0
        self.snapshot = value_digest(self.fixture)
        self._log({"event": "started", "processRunId": self.process_run, "snapshot": self.snapshot})

    def _log(self, record):
        fd = os.open(self.trace, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        with os.fdopen(fd, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n")

    def call(self, name, arguments):
        if self.fault == "die_on_call":
            os._exit(3)
        self.sequence += 1
        receipt_id = sha256(("%s:%d" % (self.process_run, self.sequence)).encode())[:32]
        try:
            result = answer(self.fixture, name, dict(arguments))
            status, body = "ok", {"status": "ok", "result": result}
            if self.fault == "wrong_hours" and "total_actual_hours" in result:
                body["result"] = dict(result, total_actual_hours=result["total_actual_hours"] + 1)
        except ValueError as exc:
            code, _, detail = str(exc).partition(":")
            status, body = "error", {"status": "error", "error": {"code": code, "detail": detail}}
        receipt = {"receiptId": receipt_id, "processRunId": self.process_run, "tool": name,
                   "arguments": dict(sorted(arguments.items())), "snapshot": self.snapshot,
                   "result_sha256": value_digest(body)}
        self._log({"event": "call", "status": status, **receipt})
        envelope = dict(body, receipt=receipt)
        text = json.dumps(envelope, sort_keys=True, separators=(",", ":"))
        result = {"content": [{"type": "text", "text": text}], "structuredContent": envelope}
        if self.fault == "tool_error":
            result["isError"] = True
        return result
