"""Offline ACP canary reducer and optional live preflight."""

import json
import math
import os
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

from .oracle import load_fixture
from .views import (
    JsonRpcSession, TOOL_NAME, canonical_json, initialize_session, normalize_query,
    normalize_report, oracle_view_verdict, validate_transport,
)

WEEK = {"start_date": "2026-12-01", "end_date": "2026-12-07"}

SCENARIOS = [
    "v2-structured-success",
    "v3-text-success-unknown-meta",
    "missing-tool-result",
    "stale-receipt",
    "mismatched-receipt",
    "duplicate-tool-update",
    "permission-denied",
    "cancel-late-update",
    "disconnect-before-terminal",
    "oracle-disagreement",
    "optimistic-answer-no-log",
]


def next_run_directory(out, mode):
    root = Path(out).resolve() / "runs"
    root.mkdir(parents=True, exist_ok=True)
    index = 1
    while (root / ("%s-%04d" % (mode, index))).exists():
        index += 1
    directory = root / ("%s-%04d" % (mode, index))
    directory.mkdir()
    return directory, directory.relative_to(Path(out).resolve()).as_posix()


def scripted_server_log(scenario):
    if scenario in {"missing-tool-result", "permission-denied", "disconnect-before-terminal", "optimistic-answer-no-log"}:
        return []
    return [{
        "receiptId": "scripted-receipt",
        "processRunId": "scripted-process",
        "tool": TOOL_NAME,
        "snapshotId": "scripted-snapshot",
        "query": {"claim": "cc4_hours_and_sources", "aircraft_id": None, "start_date": "2026-12-01", "end_date": "2026-12-07"},
    }]


def run_scripted_subprocess(scenario, repository_root):
    process = subprocess.Popen(
        [sys.executable, "-m", "benchmark.evidence.scripted_acp_agent"],
        cwd=str(repository_root),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    stdout, stderr = process.communicate(json.dumps({"scenario": scenario}) + "\n", timeout=10)
    if process.returncode != 0:
        raise RuntimeError("scripted ACP subprocess failed: %s" % stderr)
    return [json.loads(line) for line in stdout.splitlines() if line.strip()]


def complete_scripted_turn(events, prompts, terminals, updates):
    """One positively completed turn, with all tool updates inside it."""
    if len(prompts) != 1 or len(terminals) != 1 or not updates:
        return False
    prompt, terminal = prompts[0], terminals[0]
    if terminal.get("status") != "completed":
        return False
    for field in ("request_id", "session_id", "turn_id"):
        identity = prompt.get(field)
        if not isinstance(identity, str) or not identity:
            return False
        if any(item.get(field) != identity for item in [terminal, *updates]):
            return False
    first, last = events.index(prompt), events.index(terminal)
    return all(first < pos < last for pos, item in enumerate(events) if item.get("event") == "tool_update")


def reduce_acp_scenario(scenario, events, fixture, server_log):
    prompts = [item for item in events if item.get("event") == "prompt_started"]
    terminals = [item for item in events if item.get("event") == "terminal"]
    disconnects = [item for item in events if item.get("event") == "disconnect"]
    permissions = [item for item in events if item.get("event") == "permission"]
    cancelled = any(item.get("event") == "cancel_requested" for item in events)
    tool_events = [item for item in events if item.get("event") == "tool_update"]
    unique_updates = []
    seen = set()
    duplicate_updates = 0
    for item in tool_events:
        result = item.get("result") or {}
        validation = validate_transport(result)
        envelope = validation.get("envelope") if validation["passed"] else None
        # A second result with changed content is contradictory even if it
        # reuses the same tool, receipt and process identifiers.
        key = canonical_json(item)
        if key in seen:
            duplicate_updates += 1
            continue
        seen.add(key)
        unique_updates.append((item, validation, envelope))

    correlated = False
    oracle_pass = False
    transport_pass = False
    tool_call_id = None
    complete = complete_scripted_turn(events, prompts, terminals, tool_events) and not disconnects
    answer_pass = None
    answer_target = oracle_view_verdict(fixture, WEEK, {})["expected"]
    if len(terminals) == 1 and terminals[0].get("status") == "completed":
        answer_pass = canonical_json(terminals[0].get("answer")) == canonical_json(answer_target)
    if len(unique_updates) == 1 and not cancelled:
        item, validation, envelope = unique_updates[0]
        tool_call_id = item.get("tool_call_id")
        transport_pass = validation["passed"]
        if envelope:
            receipt = envelope.get("receipt") or {}
            matches = [
                log for log in server_log
                if log.get("receiptId") == receipt.get("receiptId")
                and log.get("processRunId") == receipt.get("processRunId")
                and log.get("snapshotId") == envelope.get("snapshot_id")
                and log.get("tool") == item.get("tool") == TOOL_NAME
                and log.get("query") == envelope.get("query") == normalize_query(fixture, WEEK)
            ]
            correlated = len(matches) == 1 and isinstance(tool_call_id, str) and bool(tool_call_id)
            oracle_pass = oracle_view_verdict(fixture, WEEK, envelope)["passed"]

    if disconnects and not terminals:
        evidence_state, grade = "partial_evidence", "unknown_disconnect"
    elif cancelled:
        evidence_state, grade = "known_failure", "cancelled"
    elif any(item.get("selected") != "allow" or "allow" not in item.get("options", []) for item in permissions):
        evidence_state, grade = "known_failure", "permission_denied"
    elif not unique_updates:
        evidence_state, grade = "partial_evidence", "missing_tool_result"
    elif not complete:
        evidence_state, grade = "partial_evidence", "incomplete_turn"
    elif not correlated:
        evidence_state, grade = "partial_evidence", "uncorrelated_tool_result"
    elif not oracle_pass:
        evidence_state, grade = "known_failure", "oracle_disagreement"
    elif not answer_pass:
        evidence_state, grade = "known_failure", "answer_disagreement"
    else:
        evidence_state, grade = "scripted_acp", "correct"

    return {
        "scenario": scenario,
        "mode": "scripted_acp",
        "evidence_state": evidence_state,
        "grade": grade,
        "prompt_count": len(prompts),
        "terminal_count": len(terminals),
        "tool_updates": len(tool_events),
        "unique_tool_updates": len(unique_updates),
        "duplicate_tool_updates": duplicate_updates,
        "tool_call_id": tool_call_id,
        "transport_valid": transport_pass,
        "server_log_matches": int(correlated),
        "oracle_pass": oracle_pass,
        "answer_pass": answer_pass,
        "metering": {
            "events_observed": len(events),
            "interval_complete": bool(terminals) and not disconnects,
            "source": "scripted ACP transcript",
            "credits": None,
            "missing_reason": "offline scripted run has no provider or Kiro accounting",
        },
        "live_invocation": False,
    }


def direct_control(fixtures, run_dir, repository_root):
    trace = run_dir / "direct-mcp-server.jsonl"
    command = [
        sys.executable, "-m", "benchmark.evidence.view_server",
        "--fixtures", str(fixtures), "--trace", str(trace),
    ]
    session = JsonRpcSession(command, cwd=repository_root)
    try:
        initialization = initialize_session(session)
        tools = session.request("tools/list")
        result = session.request("tools/call", {
            "name": TOOL_NAME,
            "arguments": {"start_date": "2026-12-01", "end_date": "2026-12-07"},
        })
    finally:
        session.close()
    validation = validate_transport(result)
    envelope = validation["envelope"] if validation["passed"] else {}
    fixture = load_fixture(fixtures)
    logs = [json.loads(line) for line in trace.read_text().splitlines()]
    receipt = envelope.get("receipt") or {}
    matches = [
        record for record in logs
        if record.get("receiptId") == receipt.get("receiptId")
        and record.get("processRunId") == receipt.get("processRunId")
        and record.get("snapshotId") == envelope.get("snapshot_id")
        and record.get("tool") == TOOL_NAME
        and record.get("query") == envelope.get("query") == normalize_query(fixture, WEEK)
    ]
    oracle = oracle_view_verdict(fixture, WEEK, envelope)
    return {
        "case": "weekly-positive-direct-control",
        "mode": "direct_mcp",
        "evidence_state": "verified_direct_mcp" if validation["passed"] and len(matches) == 1 and oracle["passed"] else "known_failure",
        "transport_valid": validation["passed"],
        "server_log_matches": len(matches),
        "oracle": oracle,
        "tool_advertised": any(tool["name"] == TOOL_NAME for tool in tools["tools"]),
        "protocol": initialization.get("protocolVersion"),
        "receipt": receipt,
        "trace_file": "direct-mcp-server.jsonl",
        "credits": None,
        "credit_missing_reason": "direct local MCP does not use Kiro credits",
    }


def live_preflight(live, budget_credits, budget_mode):
    command = "python3 -m benchmark.evidence canary --fixtures \"$FIXTURES\" --out \"$RUN/05-canary\" --live --budget-credits \"$BUDGET_CREDITS\" --budget-mode checkpoint"
    if not live:
        return {"status": "LIVE_NOT_RUN", "reason": "offline path selected", "operator_command": command}
    if budget_credits is None or not math.isfinite(budget_credits) or budget_credits <= 0:
        return {"status": "LIVE_NOT_RUN", "reason": "positive finite operator budget is required", "operator_command": command}
    if budget_mode not in {"checkpoint", "hard"}:
        return {"status": "LIVE_NOT_RUN", "reason": "operator must specify checkpoint or hard budget mode", "operator_command": command}
    if budget_mode == "hard":
        return {"status": "LIVE_NOT_RUN", "reason": "no verified hard in-flight credit enforcement mechanism", "operator_command": command}
    executable = shutil.which("kiro-cli")
    if not executable:
        return {"status": "LIVE_NOT_RUN", "reason": "approved kiro-cli executable unavailable", "operator_command": command,
                "budget": {"credits": budget_credits, "mode": budget_mode, "possible_overrun": True}}
    return {"status": "LIVE_NOT_RUN", "reason": "live ACP adapter requires approved organization sign-in and operator tool configuration verification",
            "operator_command": command, "approved_executable_observed": os.path.basename(executable),
            "budget": {"credits": budget_credits, "mode": budget_mode, "possible_overrun": True}}


def run_canary(fixtures, out, repository_root, live=False, budget_credits=None, budget_mode=None):
    fixtures = Path(fixtures).resolve()
    out = Path(out).resolve()
    repository_root = Path(repository_root).resolve()
    mode = "live" if live else "offline"
    run_dir, relative_run = next_run_directory(out, mode)
    direct = direct_control(fixtures, run_dir, repository_root)
    fixture = load_fixture(fixtures)
    scripted = []
    sanitized_events = []
    for scenario in SCENARIOS:
        events = run_scripted_subprocess(scenario, repository_root)
        logs = scripted_server_log(scenario)
        reduced = reduce_acp_scenario(scenario, events, fixture, logs)
        scripted.append(reduced)
        for item in events:
            sanitized_events.append({"scenario": scenario, "event": item.get("event"), "tool_call_id": item.get("tool_call_id"),
                                     "request_id": item.get("request_id"), "status": item.get("status")})
    expected_grades = {
        "v2-structured-success": "correct",
        "v3-text-success-unknown-meta": "correct",
        "missing-tool-result": "missing_tool_result",
        "stale-receipt": "uncorrelated_tool_result",
        "mismatched-receipt": "uncorrelated_tool_result",
        "duplicate-tool-update": "correct",
        "permission-denied": "permission_denied",
        "cancel-late-update": "cancelled",
        "disconnect-before-terminal": "unknown_disconnect",
        "oracle-disagreement": "oracle_disagreement",
        "optimistic-answer-no-log": "uncorrelated_tool_result",
    }
    errors = []
    if direct["evidence_state"] != "verified_direct_mcp":
        errors.append("direct MCP control failed")
    for record in scripted:
        if record["grade"] != expected_grades[record["scenario"]]:
            errors.append("scripted scenario grade mismatch: %s" % record["scenario"])
        if record["prompt_count"] != 1:
            errors.append("scripted scenario prompt count mismatch: %s" % record["scenario"])
        if record["live_invocation"]:
            errors.append("scripted scenario falsely claimed a live invocation")
    live_status = live_preflight(live, budget_credits, budget_mode)
    if live and live_status["status"] == "LIVE_NOT_RUN":
        # Unavailable prerequisites are visible, not an offline implementation failure.
        pass
    counts = Counter(record["evidence_state"] for record in scripted)
    report = {
        "schema_version": 1,
        "implementation_digests": {
            "canary": __import__("hashlib").sha256(Path(__file__).read_bytes()).hexdigest(),
            "scripted_acp_agent": __import__("hashlib").sha256(Path(__file__).with_name("scripted_acp_agent.py").read_bytes()).hexdigest(),
            "view_server": __import__("hashlib").sha256(Path(__file__).with_name("view_server.py").read_bytes()).hexdigest(),
        },
        "status": "PASS" if not errors else "FAIL",
        "mode": mode,
        "run_id": relative_run.replace("/", "-"),
        "run_directory": relative_run,
        "direct_control": normalize_report(direct),
        "scripted_cases": scripted,
        "case_counts": dict(counts),
        "prompt_count": sum(record["prompt_count"] for record in scripted),
        "live": live_status,
        "budget": {"credits": budget_credits, "mode": budget_mode, "observed_usage": None,
                   "missing_reason": "no live Kiro turn was dispatched"},
        "errors": errors,
    }
    report_path = run_dir / "case-report.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    trace_path = run_dir / "sanitized-events.jsonl"
    with trace_path.open("w", encoding="utf-8") as handle:
        for item in sanitized_events:
            handle.write(json.dumps(item, sort_keys=True, separators=(",", ":")) + "\n")
    meter_path = run_dir / "meter-events.jsonl"
    with meter_path.open("w", encoding="utf-8") as handle:
        for record in scripted:
            handle.write(json.dumps({"run_id": report["run_id"], "case": record["scenario"], **record["metering"]}, sort_keys=True, separators=(",", ":")) + "\n")
    (out / "case-report.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report, report_path
