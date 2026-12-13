"""Stage 13 pilot MCP server, served by `python3 -m benchmark.lab.mcp CONFIG` with handler `pilot`.

Both arms of a pair see the same two read-only tools with the same schemas:
stock_read and stock_recovery_read. The arm's server policy comes from the
private configuration, never from the prompt, and is never echoed to the
participant. Every call appends a receipt and its read accounting to a private
trace. A process run ID is drawn fresh at startup.
"""

import json
import os
import secrets
from pathlib import Path

from benchmark.evidence.membership import Binding, Delta, check

from .canonical import loads, sha256, value_digest
from .freshness import wh_contribution, wh_summary

SERVER_REVISION = "lab-13-server-v1"
POLICIES = ("full_summary", "bounded_with_fallback", "refresh_on_revision", "membership_check")
NEGATIVE_POLICIES = ("old_ids_unsafe", "stale_label_unsafe")  # test-only negative controls, never in a plan arm


def tool_definitions():
    snapshot = {"type": "string", "description": "target snapshot revision"}
    return [
        {"name": "stock_read", "annotations": {"readOnlyHint": True},
         "description": "Read the ready-stock summary at a snapshot. Optionally name authorized prior evidence.",
         "inputSchema": {"type": "object", "additionalProperties": False, "required": ["snapshot"],
                         "properties": {"snapshot": snapshot, "prior_receipt": {"type": "string"}}}},
        {"name": "stock_recovery_read", "annotations": {"readOnlyHint": True},
         "description": "Authorized recovery read: the complete ready-stock summary at a snapshot.",
         "inputSchema": {"type": "object", "additionalProperties": False, "required": ["snapshot"],
                         "properties": {"snapshot": snapshot}}},
    ]


def full_result(rows):
    summary = wh_summary(rows)
    return {"ids": summary["ids"], "total": sum(summary["zones"].values()), "zones": summary["zones"]}


class McpHandler:
    def __init__(self, config):
        self.data = config["data"]
        if self.data["policy"] not in POLICIES + NEGATIVE_POLICIES:
            raise ValueError("unknown policy")
        self.trace = Path(self.data["trace"])
        self.process_run = secrets.token_hex(16)
        self.sequence = 0
        self._log({"event": "started", "processRunId": self.process_run, "server": SERVER_REVISION,
                   "snapshot": self.data["current"]["revision"]})

    def _log(self, record):
        fd = os.open(self.trace, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        with os.fdopen(fd, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n")

    def _complete(self, result, revision):
        return {"status": "ok", "result": result, "coverage": {"state": "complete", "missing": []}, "snapshot": revision}

    def _refresh(self, rows, revision, cost, basis):
        cost.update(full_reads=cost["full_reads"] + 1, scan_rows=cost["scan_rows"] + len(rows), basis=basis)
        return self._complete(full_result(rows), revision)

    def _answer(self, name, arguments, cost):
        allowed = {"snapshot", "prior_receipt"} if name == "stock_read" else {"snapshot"}
        if set(arguments) - allowed or type(arguments.get("snapshot")) is not str:
            raise ValueError("invalid-arguments:snapshot")
        current = self.data["current"]
        revision, rows = current["revision"], current["rows"]
        if arguments["snapshot"] != revision:
            raise ValueError("unknown-snapshot:%s" % arguments["snapshot"])
        if name == "stock_recovery_read":
            return self._refresh(rows, revision, cost, "recovery")
        prior, named = self.data.get("prior"), arguments.get("prior_receipt")
        if named is not None and (prior is None or named != prior["receiptId"]):
            raise ValueError("unknown-receipt:%s" % named)
        policy = self.data["policy"]
        if policy == "full_summary":
            return self._refresh(rows, revision, cost, "summary")
        if policy == "bounded_with_fallback":
            cost.update(bounded_reads=cost["bounded_reads"] + 1, basis="bounded")
            result = full_result(rows)
            return {"status": "ok", "result": {"ids": result["ids"], "total": result["total"]},
                    "coverage": {"state": "partial", "missing": ["groups"]}, "snapshot": revision}
        if named is None:
            return self._refresh(rows, revision, cost, "refresh_without_prior")
        scope = self.data["scope"]
        previous, now = Binding(scope, prior["snapshot"]), Binding(scope, revision)
        if policy == "refresh_on_revision":
            if previous == now:
                cost["basis"] = "same_revision"
                return self._complete(prior["result"], revision)
            return self._refresh(rows, revision, cost, "revision_changed")
        changes = tuple(tuple(change) for change in self.data["changes"])
        delta = Delta(Binding(scope, self.data["previous"]["revision"]), now, changes, self.data["feed_complete"])
        if policy == "stale_label_unsafe":
            cost["basis"] = "stale_label"
            return dict(self._complete(prior["result"], prior["snapshot"]))
        if policy == "old_ids_unsafe":
            known = set(prior["result"]["ids"])
            cost["images"] += sum(image is not None for change in changes for image in change)
            if any(image is not None and image["id"] in known for change in changes for image in change):
                return self._refresh(rows, revision, cost, "old_ids_changed")
            cost["basis"] = "old_ids_reused"
            return self._complete(prior["result"], revision)
        decision = check(previous, now, delta, wh_contribution)
        cost["images"] += decision.images
        if decision.reuse:
            cost["basis"] = "revalidated"
            return self._complete(prior["result"], revision)
        return self._refresh(rows, revision, cost, "refresh_after_check")

    def call(self, name, arguments):
        self.sequence += 1
        receipt_id = sha256(("%s:%d" % (self.process_run, self.sequence)).encode())[:32]
        cost = {"full_reads": 0, "bounded_reads": 0, "images": 0, "scan_rows": 0, "basis": None}
        try:
            body = self._answer(name, dict(arguments), cost)
        except ValueError as exc:
            code, _, detail = str(exc).partition(":")
            body = {"status": "error", "error": {"code": code, "detail": detail}}
        receipt = {"receiptId": receipt_id, "processRunId": self.process_run, "tool": name,
                   "arguments": dict(sorted(arguments.items())), "snapshot": body.get("snapshot"),
                   "result_sha256": value_digest(body)}
        self._log({"event": "call", "status": body["status"], "coverage": (body.get("coverage") or {}).get("state"),
                   **receipt, **cost})
        envelope = dict(body, receipt=receipt)
        text = json.dumps(envelope, sort_keys=True, separators=(",", ":"))
        return {"content": [{"type": "text", "text": text}], "structuredContent": envelope}


def read_trace(path):
    """Server trace rows and the set of process runs that started. Missing trace means no calls."""
    path = Path(path)
    if not path.exists():
        return [], set()
    rows = [loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return rows, {r["processRunId"] for r in rows if r.get("event") == "started"}
