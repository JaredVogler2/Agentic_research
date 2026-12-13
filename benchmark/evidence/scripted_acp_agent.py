"""Deterministic NDJSON subprocess used to test the ACP canary reducer offline."""

import json
import sys

WEEKLY = {
    "schema_version": "1.0.0",
    "status": "exact",
    "claim": "cc4_hours_and_sources",
    "query": {"claim": "cc4_hours_and_sources", "aircraft_id": None, "start_date": "2026-12-01", "end_date": "2026-12-07"},
    "snapshot_id": "scripted-snapshot",
    "coverage": "complete",
    "answer": {
        "actual_hours": 12.25,
        "contributor_count": 6,
        "source_job_ids": ["J101-02", "J101-03", "J102-02", "J102-03", "J103-02", "J103-03"],
    },
    "receipt": {"receiptId": "scripted-receipt", "processRunId": "scripted-process", "observedAt": 1.0},
}


def event(event_type, **fields):
    value = {"event": event_type}
    if event_type in {"prompt_started", "tool_update", "terminal"}:
        value.update(request_id="request-1", session_id="session-1", turn_id="turn-1")
    if event_type == "tool_update":
        value["tool"] = "get_demo_rework_evidence_v1"
    value.update(fields)
    return value


def scenario_events(name):
    envelope = json.loads(json.dumps(WEEKLY))
    # The terminal has its own structured answer, separate from the tool event.
    answer = json.loads(json.dumps(WEEKLY["answer"]))
    base = [event("prompt_started", request_id="request-1", session_id="session-1", turn_id="turn-1")]
    if name == "v2-structured-success":
        return [event("capabilities", engine="v2", protocol="acp-v1", extensions=[])] + base + [
            event("tool_update", tool_call_id="tool-1", result={"structuredContent": envelope, "content": []}),
            event("terminal", request_id="request-1", answer=answer, status="completed"),
        ]
    if name == "v3-text-success-unknown-meta":
        return [event("capabilities", engine="v3", protocol="acp-v1", extensions=["context_usage", "turn_completion"], unknown_optional={"future": True})] + base + [
            event("tool_update", tool_call_id="tool-1", result={"content": [{"type": "text", "text": json.dumps(envelope, sort_keys=True, separators=(",", ":"))}]}),
            event("terminal", request_id="request-1", answer=answer, status="completed"),
        ]
    if name == "missing-tool-result":
        return base + [event("terminal", request_id="request-1", answer="12.25 hours", status="completed")]
    if name == "stale-receipt":
        envelope["receipt"]["receiptId"] = "old-receipt"
        return base + [event("tool_update", tool_call_id="tool-1", result={"structuredContent": envelope, "content": []}), event("terminal", request_id="request-1", answer=answer, status="completed")]
    if name == "mismatched-receipt":
        envelope["receipt"]["processRunId"] = "other-process"
        return base + [event("tool_update", tool_call_id="tool-1", result={"structuredContent": envelope, "content": []}), event("terminal", request_id="request-1", answer=answer, status="completed")]
    if name == "duplicate-tool-update":
        update = event("tool_update", tool_call_id="tool-1", result={"structuredContent": envelope, "content": []})
        return base + [update, update, event("terminal", request_id="request-1", answer=answer, status="completed")]
    if name == "permission-denied":
        return base + [event("permission", permission_id="p1", options=["allow", "deny"], selected="deny"), event("terminal", request_id="request-1", answer="Tool permission denied", status="failed")]
    if name == "cancel-late-update":
        return base + [event("cancel_requested"), event("permission", permission_id="p1", selected="cancelled"), event("tool_update", tool_call_id="late", result={"structuredContent": envelope, "content": []}), event("terminal", request_id="request-1", answer="Cancelled", status="cancelled")]
    if name == "disconnect-before-terminal":
        return base + [event("disconnect", reason="child exited")]
    if name == "oracle-disagreement":
        envelope["answer"]["actual_hours"] = 99
        return base + [event("tool_update", tool_call_id="tool-1", result={"structuredContent": envelope, "content": []}), event("terminal", request_id="request-1", answer="99 hours", status="completed")]
    if name == "optimistic-answer-no-log":
        return base + [event("tool_update", tool_call_id="tool-1", result={"structuredContent": envelope, "content": []}), event("terminal", request_id="request-1", answer="12.25 hours", status="completed")]
    raise ValueError("unknown scenario: %s" % name)


def main():
    line = sys.stdin.readline()
    request = json.loads(line)
    for item in scenario_events(request["scenario"]):
        sys.stdout.write(json.dumps(item, sort_keys=True, separators=(",", ":")) + "\n")
    sys.stdout.write(json.dumps({"event": "scenario_end", "scenario": request["scenario"]}) + "\n")
    sys.stdout.flush()


if __name__ == "__main__":
    main()
