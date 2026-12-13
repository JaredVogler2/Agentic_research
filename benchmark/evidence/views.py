"""Versioned evidence view, expansion service and Stage 03 experiment."""

import copy
import datetime as dt
import hashlib
import json
import math
import os
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

from .oracle import SQLiteOracle, fixture_digest, grade_candidate, load_fixture
from .preflight import EXPECTED_BLOBS, git_blob_id

TOOL_NAME = "get_demo_rework_evidence_v1"
EXPAND_TOOL_NAME = "expand_demo_rework_evidence_v1"
SUPPORTED_CLAIM = "cc4_hours_and_sources"
VIEW_SCHEMA_VERSION = "1.0.0"
INPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "claim": {"type": "string", "enum": [SUPPORTED_CLAIM]},
        "aircraft_id": {"type": "string"},
        "start_date": {"type": "string"},
        "end_date": {"type": "string"},
    },
    "additionalProperties": False,
}
OUTPUT_SCHEMA = {
    "type": "object",
    "required": ["schema_version", "status", "claim", "query", "snapshot_id", "coverage", "answer", "receipt"],
    "properties": {
        "schema_version": {"const": VIEW_SCHEMA_VERSION},
        "status": {"enum": ["exact", "partial", "error"]},
        "claim": {"const": SUPPORTED_CLAIM},
        "query": {"type": "object"},
        "snapshot_id": {"type": "string"},
        "coverage": {"enum": ["complete", "partial", "unknown"]},
        "answer": {"type": ["object", "null"]},
        "receipt": {"type": "object"},
    },
}


def canonical_json(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def parse_date(value, name):
    if value is None:
        return None
    try:
        return dt.date.fromisoformat(value).isoformat()
    except (TypeError, ValueError):
        raise ValueError("%s must be a valid ISO calendar date" % name)


def normalize_query(fixture, arguments):
    arguments = dict(arguments or {})
    allowed = {"claim", "aircraft_id", "start_date", "end_date"}
    unknown = sorted(set(arguments) - allowed)
    if unknown:
        raise ValueError("unsupported input fields: %s" % ", ".join(unknown))
    claim = arguments.get("claim", SUPPORTED_CLAIM)
    if claim != SUPPORTED_CLAIM:
        raise ValueError("unsupported claim: %s" % claim)
    aircraft_id = arguments.get("aircraft_id")
    if aircraft_id is not None and aircraft_id not in {row["aircraft_id"] for row in fixture["aircraft"]}:
        raise ValueError("unknown aircraft: %s" % aircraft_id)
    start = parse_date(arguments.get("start_date"), "start_date")
    end = parse_date(arguments.get("end_date"), "end_date")
    if start and end and start > end:
        raise ValueError("start_date must not be after end_date")
    return {"claim": claim, "aircraft_id": aircraft_id, "start_date": start, "end_date": end}


def compute_answer(fixture, query):
    selected = []
    for row in fixture["jobs"]:
        if row["charge_code"] != "CC4":
            continue
        if query["aircraft_id"] and row["aircraft_id"] != query["aircraft_id"]:
            continue
        if query["start_date"] and row["work_date"] < query["start_date"]:
            continue
        if query["end_date"] and row["work_date"] > query["end_date"]:
            continue
        selected.append(row)
    return {
        "actual_hours": sum(row["actual_hours"] for row in selected),
        "contributor_count": len(selected),
        "source_job_ids": sorted(row["job_id"] for row in selected),
    }, selected


def validate_schema(envelope, schema=OUTPUT_SCHEMA):
    # This fixture supports exactly the advertised V1 schema. Refuse drift
    # instead of treating unknown schema constraints as satisfied.
    if schema != OUTPUT_SCHEMA:
        return ["unsupported discovered output schema"]
    errors = []
    if not isinstance(envelope, dict):
        return ["result is not an object"]
    for field in schema["required"]:
        if field not in envelope:
            errors.append("missing required field: %s" % field)
    if envelope.get("schema_version") != VIEW_SCHEMA_VERSION:
        errors.append("unsupported schema_version")
    if envelope.get("status") not in ("exact", "partial", "error"):
        errors.append("invalid status")
    if envelope.get("claim") != SUPPORTED_CLAIM:
        errors.append("unsupported claim in result")
    if envelope.get("coverage") not in ("complete", "partial", "unknown"):
        errors.append("invalid coverage")
    if not isinstance(envelope.get("query"), dict):
        errors.append("invalid query")
    if not isinstance(envelope.get("snapshot_id"), str) or not envelope["snapshot_id"]:
        errors.append("invalid snapshot")
    receipt = envelope.get("receipt")
    if not isinstance(receipt, dict) or not all(
        isinstance(receipt.get(key), str) and receipt[key] for key in ("receiptId", "processRunId")
    ):
        errors.append("invalid receipt")
    elif (receipt.get("snapshotId", envelope.get("snapshot_id")) != envelope.get("snapshot_id")
          or receipt.get("query", envelope.get("query")) != envelope.get("query")
          or receipt.get("status", envelope.get("status")) != envelope.get("status")):
        errors.append("receipt contradicts envelope")
    if envelope.get("status") == "exact" and envelope.get("coverage") != "complete":
        errors.append("exact result must have complete coverage")
    if envelope.get("status") == "exact":
        answer = envelope.get("answer")
        if not isinstance(answer, dict):
            return errors + ["invalid exact answer"]
        hours = answer.get("actual_hours")
        if type(hours) is not int and (type(hours) is not float or not math.isfinite(hours)):
            errors.append("invalid exact hours")
        ids = answer.get("source_job_ids")
        if (not isinstance(ids, list) or not all(isinstance(item, str) and item for item in ids)
                or len(set(ids)) != len(ids) or type(answer.get("contributor_count")) is not int
                or len(ids) != answer["contributor_count"]):
            errors.append("invalid source IDs or contributor count")
    elif envelope.get("answer") is not None:
        errors.append("non-exact answer must be null")
    return errors


def validate_transport(result, discovered_schema=OUTPUT_SCHEMA):
    if not isinstance(result, dict) or not isinstance(result.get("content", []), list):
        return {"passed": False, "errors": ["invalid MCP result"], "envelope": None, "text_error": None}
    structured = result.get("structuredContent")
    content = result.get("content", [])
    text_blocks = [block.get("text") for block in content if isinstance(block, dict) and block.get("type") == "text"]
    parsed_text = None
    text_error = None
    if text_blocks:
        try:
            parsed_text = json.loads(text_blocks[-1])
        except (TypeError, ValueError) as exc:
            text_error = str(exc)
    envelope = structured if structured is not None else parsed_text
    errors = validate_schema(envelope, discovered_schema)
    if result.get("isError", False) is not False:
        errors.append("MCP tool error")
    if "structuredContent" in result and structured is None:
        errors.append("null structured result")
    if len(text_blocks) > 1 or len(content) != len(text_blocks):
        errors.append("ambiguous evidence representations")
    if text_blocks and (parsed_text is None or text_blocks[-1] != canonical_json(parsed_text)):
        errors.append("text representation is not canonical JSON")
    if structured is not None and text_blocks and canonical_json(parsed_text) != canonical_json(structured):
        errors.append("text and structured values differ")
    if structured is None and parsed_text is None:
        errors.append("no decodable evidence representation")
    return {"passed": not errors, "errors": errors, "envelope": envelope, "text_error": text_error}


class ViewService:
    def __init__(self, fixture, trace_path=None, coverage="complete", clock=None, ttl_seconds=300, process_run_id=None):
        self.fixture = copy.deepcopy(fixture)
        self.trace_path = Path(trace_path).resolve() if trace_path else None
        self.coverage = coverage
        self.clock = clock or time.time
        self.ttl_seconds = ttl_seconds
        self.process_run_id = process_run_id or str(uuid.uuid4())
        self.handles = {}
        self.snapshots = {}
        self._remember_snapshot(self.fixture)

    def _remember_snapshot(self, fixture):
        snapshot = fixture_digest(fixture)
        self.snapshots[snapshot] = copy.deepcopy(fixture)
        return snapshot

    def update_fixture(self, fixture):
        self.fixture = copy.deepcopy(fixture)
        return self._remember_snapshot(self.fixture)

    def _receipt(self, tool, query, status, snapshot_id):
        record = {
            "receiptId": str(uuid.uuid4()),
            "processRunId": self.process_run_id,
            "observedAt": self.clock(),
            "tool": tool,
            "query": query,
            "status": status,
            "snapshotId": snapshot_id,
            "evidenceType": "direct-mcp" if self.trace_path else "local-computation",
        }
        if self.trace_path:
            self.trace_path.parent.mkdir(parents=True, exist_ok=True)
            with self.trace_path.open("a", encoding="utf-8") as handle:
                handle.write(canonical_json(record) + "\n")
        return record

    def invoke(self, arguments):
        snapshot_id = self._remember_snapshot(self.fixture)
        try:
            query = normalize_query(self.fixture, arguments)
        except ValueError as exc:
            receipt = self._receipt(TOOL_NAME, dict(arguments or {}), "error", snapshot_id)
            return {
                "schema_version": VIEW_SCHEMA_VERSION,
                "status": "error",
                "claim": SUPPORTED_CLAIM,
                "query": dict(arguments or {}),
                "snapshot_id": snapshot_id,
                "coverage": self.coverage,
                "answer": None,
                "error": {"code": "invalid-request", "message": str(exc)},
                "receipt": receipt,
            }
        if self.coverage != "complete":
            receipt = self._receipt(TOOL_NAME, query, "partial", snapshot_id)
            return {
                "schema_version": VIEW_SCHEMA_VERSION,
                "status": "partial",
                "claim": SUPPORTED_CLAIM,
                "query": query,
                "snapshot_id": snapshot_id,
                "coverage": self.coverage,
                "answer": None,
                "next_action": {"tool": "read_complete_fixture_page", "arguments": {"query": query}},
                "receipt": receipt,
            }
        answer, selected = compute_answer(self.fixture, query)
        token = str(uuid.uuid4())
        self.handles[token] = {
            "query": query,
            "snapshot_id": snapshot_id,
            "allowed_scopes": ["source_ids", "supporting_rows"],
            "expires_at": self.clock() + self.ttl_seconds,
            "source_ids": answer["source_job_ids"],
        }
        receipt = self._receipt(TOOL_NAME, query, "exact", snapshot_id)
        return {
            "schema_version": VIEW_SCHEMA_VERSION,
            "status": "exact",
            "claim": SUPPORTED_CLAIM,
            "query": query,
            "snapshot_id": snapshot_id,
            "coverage": "complete",
            "answer": answer,
            "expansion": {
                "handle": token,
                "allowed_scopes": ["source_ids", "supporting_rows"],
                "expires_at": self.handles[token]["expires_at"],
            },
            "receipt": receipt,
        }

    def expand(self, handle, scope, require_current=False):
        entry = self.handles.get(handle)
        current_snapshot = fixture_digest(self.fixture)
        if entry is None:
            return {"status": "expired_or_unknown", "next_action": {"tool": TOOL_NAME, "arguments": {}}}
        if self.clock() > entry["expires_at"]:
            return {"status": "expired", "next_action": {"tool": TOOL_NAME, "arguments": entry["query"]}}
        if scope not in entry["allowed_scopes"]:
            return {"status": "wrong_scope", "allowed_scopes": entry["allowed_scopes"]}
        if require_current and current_snapshot != entry["snapshot_id"]:
            return {"status": "stale", "next_action": {"tool": TOOL_NAME, "arguments": entry["query"]}}
        fixture = self.snapshots.get(entry["snapshot_id"])
        if fixture is None:
            return {"status": "historical_snapshot_unavailable", "next_action": {"tool": TOOL_NAME, "arguments": entry["query"]}}
        rows = [row for row in fixture["jobs"] if row["job_id"] in set(entry["source_ids"])]
        evidence = entry["source_ids"] if scope == "source_ids" else rows
        receipt = self._receipt(EXPAND_TOOL_NAME, {"handle": handle, "scope": scope}, "exact", entry["snapshot_id"])
        return {
            "status": "exact",
            "snapshot_id": entry["snapshot_id"],
            "scope": scope,
            "evidence": evidence,
            "receipt": receipt,
        }


def tool_definitions():
    return [
        {
            "name": TOOL_NAME,
            "description": "Exact CC4 hours and source attribution over a complete synthetic fixture snapshot.",
            "inputSchema": INPUT_SCHEMA,
            "outputSchema": OUTPUT_SCHEMA,
            "annotations": {"readOnlyHint": True, "destructiveHint": False},
        },
        {
            "name": EXPAND_TOOL_NAME,
            "description": "Expand evidence from a scoped opaque handle at the same snapshot.",
            "inputSchema": {
                "type": "object",
                "required": ["handle", "scope"],
                "properties": {
                    "handle": {"type": "string"},
                    "scope": {"enum": ["source_ids", "supporting_rows"]},
                    "require_current": {"type": "boolean"},
                },
            },
            "annotations": {"readOnlyHint": True, "destructiveHint": False},
        },
    ]


def mcp_result(envelope):
    return {
        "content": [{"type": "text", "text": canonical_json(envelope)}],
        "structuredContent": envelope,
    }


class JsonRpcSession:
    def __init__(self, command, cwd=None, env=None):
        self.process = subprocess.Popen(
            command,
            cwd=str(cwd) if cwd else None,
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
        )
        self.next_id = 1

    def notify(self, method):
        self.process.stdin.write(json.dumps({"jsonrpc": "2.0", "method": method}) + "\n")
        self.process.stdin.flush()

    def request(self, method, params=None):
        request_id = self.next_id
        self.next_id += 1
        message = {"jsonrpc": "2.0", "id": request_id, "method": method}
        if params is not None:
            message["params"] = params
        self.process.stdin.write(json.dumps(message) + "\n")
        self.process.stdin.flush()
        while True:
            line = self.process.stdout.readline()
            if not line:
                raise RuntimeError("MCP process exited: %s" % self.process.stderr.read())
            response = json.loads(line)
            if response.get("id") == request_id:
                if "error" in response:
                    raise RuntimeError(response["error"])
                return response["result"]

    def close(self):
        if self.process.stdin:
            self.process.stdin.close()
        try:
            self.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.process.terminate()
            self.process.wait(timeout=5)


def initialize_session(session):
    response = session.request("initialize", {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "evidence-stage-03", "version": "1"},
    })
    if response.get("protocolVersion") != "2025-06-18":
        raise ValueError("unsupported MCP version for evidence fixture")
    session.notify("notifications/initialized")
    return response


def normalize_report(value):
    volatile = {"receiptId", "processRunId", "observedAt", "handle", "expires_at"}
    if isinstance(value, dict):
        return {key: normalize_report(item) for key, item in value.items() if key not in volatile}
    if isinstance(value, list):
        return [normalize_report(item) for item in value]
    return value


def oracle_view_verdict(fixture, arguments, envelope):
    oracle = SQLiteOracle(fixture)
    try:
        expected = oracle.summary({key: value for key, value in arguments.items() if key != "claim"})
    finally:
        oracle.close()
    expected_answer = {
        "actual_hours": expected["total_actual_hours"],
        "contributor_count": expected["job_count"],
        "source_job_ids": expected["source_job_ids"],
    }
    observed = envelope.get("answer")
    return {
        "passed": envelope.get("status") == "exact" and envelope.get("coverage") == "complete" and observed == expected_answer,
        "expected": expected_answer,
        "observed": observed,
    }


def swap_actual_hours(fixture, first, second):
    changed = copy.deepcopy(fixture)
    rows = {row["job_id"]: row for row in changed["jobs"]}
    rows[first]["actual_hours"], rows[second]["actual_hours"] = rows[second]["actual_hours"], rows[first]["actual_hours"]
    return changed


def run_views(fixtures, out, repository_root):
    fixtures = Path(fixtures).resolve()
    out = Path(out).resolve()
    repository_root = Path(repository_root).resolve()
    out.mkdir(parents=True, exist_ok=True)
    fixture_path = fixtures / "demo_jobs.json"
    if not fixture_path.is_file() or git_blob_id(fixture_path.read_bytes()) != EXPECTED_BLOBS["demo_jobs.json"]:
        return {"schema_version": 1, "status": "FAIL", "errors": ["fixture fingerprint mismatch"]}
    fixture = load_fixture(fixtures)
    week = {"start_date": "2026-12-01", "end_date": "2026-12-07"}
    cases = []
    errors = []

    # Controls and exact arm on unchanged and changed weekly data.
    proxy_module = __import__("runpy").run_path(str(repository_root / "proxy/kiro_mcp_proxy.py"))
    policy = proxy_module["DEFAULT_POLICY"]
    raw_text = json.dumps(fixture["jobs"])
    with tempfile.TemporaryDirectory() as spill:
        cap_policy = dict(policy, max_rows=3, spill_dir=spill)
        bounded_text, _ = proxy_module["bound_text"](raw_text, cap_policy)
        bounded_text = bounded_text.split("; full output saved to ")[0]
    plain_oracle = SQLiteOracle(fixture)
    try:
        plain_summary = plain_oracle.summary(week)
    finally:
        plain_oracle.close()
    service = ViewService(fixture)
    exact = service.invoke(week)
    cases.append({
        "case": "baseline-week",
        "arms": [
            {"arm": "raw-job-list", "status": "complete", "response_characters": len(raw_text), "reads": 1, "expansions": 0},
            {"arm": "bounded-cap-3", "status": "lossy-control", "response_characters": len(bounded_text), "reads": 1, "expansions": 0},
            {"arm": "plain-domain-summary", "status": "complete", "response_characters": len(canonical_json(plain_summary)), "reads": 1, "expansions": 0},
            {"arm": "exact-view-v1", "status": exact["status"], "response_characters": len(canonical_json(normalize_report(exact))), "reads": 1, "expansions": 0, "oracle": oracle_view_verdict(fixture, week, exact)},
        ],
    })

    changed_fixture = swap_actual_hours(fixture, "J101-04", "J102-02")
    with tempfile.TemporaryDirectory() as spill:
        cap_policy = dict(policy, max_rows=3, spill_dir=spill)
        changed_bounded, _ = proxy_module["bound_text"](json.dumps(changed_fixture["jobs"]), cap_policy)
        changed_bounded = changed_bounded.split("; full output saved to ")[0]
    changed_exact = ViewService(changed_fixture).invoke(week)
    changed_verdict = oracle_view_verdict(changed_fixture, week, changed_exact)
    cap_collision = changed_bounded == bounded_text
    cases.append({
        "case": "changed-week",
        "cap_three_visible_identical": cap_collision,
        "exact_answer_changed": exact["answer"] != changed_exact["answer"],
        "expected_hours": 11.25,
        "observed_hours": changed_exact["answer"]["actual_hours"],
        "oracle": changed_verdict,
        "snapshot": changed_exact["snapshot_id"],
    })
    if not cap_collision or not changed_verdict["passed"] or changed_exact["answer"]["actual_hours"] != 11.25:
        errors.append("changed-week control or exact view failed")

    expected_doc = json.loads((fixtures / "expected_results.json").read_text(encoding="utf-8"))
    published = []
    for case in expected_doc["summaryCases"]:
        envelope = ViewService(fixture).invoke(case["arguments"])
        verdict = oracle_view_verdict(fixture, case["arguments"], envelope)
        published.append({"case_id": case["caseId"], "oracle": verdict, "schema_errors": validate_schema(envelope)})
        if not verdict["passed"] or validate_schema(envelope):
            errors.append("published view failed: %s" % case["caseId"])
    cases.append({"case": "five-published-examples", "results": published})

    wrong = copy.deepcopy(exact)
    wrong["answer"]["source_job_ids"] = ["J101-02", "J103-03", "J102-02", "J102-03", "J103-02", "J101-03"]
    wrong_verdict = oracle_view_verdict(fixture, week, wrong)
    breakdown_request = service.invoke({"claim": "full_aircraft_breakdown", **week})
    cases.append({
        "case": "provenance-and-unsupported-claim",
        "wrong_provenance_rejected": not wrong_verdict["passed"],
        "wrong_provenance_verdict": wrong_verdict,
        "breakdown_request_status": breakdown_request["status"],
        "breakdown_error": breakdown_request.get("error"),
    })
    if wrong_verdict["passed"] or breakdown_request["status"] != "error":
        errors.append("provenance or unsupported claim gate failed")

    # Transport fixtures.
    direct_result = mcp_result(exact)
    structured_only = {"content": [], "structuredContent": exact}
    text_only = {"content": [{"type": "text", "text": canonical_json(exact)}]}
    mismatch = copy.deepcopy(direct_result)
    mismatch["structuredContent"]["answer"]["actual_hours"] = 999
    missing = copy.deepcopy(exact)
    missing.pop("snapshot_id")
    preamble = {"content": [{"type": "text", "text": "unrelated preamble"}], "structuredContent": exact}
    partial_false = copy.deepcopy(exact)
    partial_false["coverage"] = "partial"
    transport_cases = {
        "combined": validate_transport(direct_result),
        "structured_only": validate_transport(structured_only),
        "text_only": validate_transport(text_only),
        "mismatched": validate_transport(mismatch),
        "missing_field": validate_transport(mcp_result(missing)),
        "preamble_plus_structured": validate_transport(preamble),
        "false_complete_partial": validate_transport(mcp_result(partial_false)),
    }
    expected_transport = {
        "combined": True, "structured_only": True, "text_only": True,
        "mismatched": False, "missing_field": False,
        "preamble_plus_structured": False, "false_complete_partial": False,
    }
    for name, expected_pass in expected_transport.items():
        if transport_cases[name]["passed"] != expected_pass:
            errors.append("transport expectation failed: %s" % name)
    cases.append({"case": "truthful-transport", "discovered_output_schema": OUTPUT_SCHEMA, "results": transport_cases})

    partial = ViewService(fixture, coverage="partial").invoke(week)
    unknown_empty = ViewService({**fixture, "jobs": []}, coverage="unknown").invoke(week)
    if partial["status"] != "partial" or unknown_empty["status"] != "partial":
        errors.append("partial coverage was falsely complete")

    # Controlled-clock freshness and expansion.
    now = [1000.0]
    clock = lambda: now[0]
    fresh_service = ViewService(fixture, clock=clock, ttl_seconds=10)
    original = fresh_service.invoke(week)
    handle = original["expansion"]["handle"]
    valid_expansion = fresh_service.expand(handle, "source_ids")
    wrong_scope = fresh_service.expand(handle, "all_fields")
    entrant = copy.deepcopy(fixture)
    for row in entrant["jobs"]:
        if row["job_id"] == "J101-04":
            row["work_date"] = "2026-12-04"
    fresh_service.update_fixture(entrant)
    historical = fresh_service.expand(handle, "supporting_rows")
    changed_snapshot = fresh_service.expand(handle, "source_ids", require_current=True)
    current = fresh_service.invoke(week)
    now[0] = 1011.0
    expired = fresh_service.expand(handle, "source_ids")
    irrelevant = copy.deepcopy(fixture)
    irrelevant["jobs"][0]["actual_hours"] += 0.25
    irrelevant_answer = ViewService(irrelevant).invoke(week)
    cases.append({
        "case": "freshness-and-expansion",
        "valid_handle_status": valid_expansion["status"],
        "wrong_scope_status": wrong_scope["status"],
        "historical_status": historical["status"],
        "changed_snapshot_status": changed_snapshot["status"],
        "expired_status": expired["status"],
        "current_answer": current["answer"],
        "current_oracle": oracle_view_verdict(entrant, week, current),
        "irrelevant_answer_unchanged": irrelevant_answer["answer"] == exact["answer"],
        "unchanged_control": ViewService(fixture).invoke(week)["answer"] == exact["answer"],
    })
    freshness_expected = (
        valid_expansion["status"] == "exact" and wrong_scope["status"] == "wrong_scope"
        and historical["status"] == "exact" and changed_snapshot["status"] == "stale"
        and expired["status"] == "expired" and current["answer"]["actual_hours"] == 15.25
        and current["answer"]["contributor_count"] == 7
        and oracle_view_verdict(entrant, week, current)["passed"]
        and irrelevant_answer["answer"] == exact["answer"]
    )
    if not freshness_expected:
        errors.append("freshness or expansion gate failed")

    # Direct and proxied MCP wire paths.
    trace_root = out.parent / "traces"
    trace_root.mkdir(parents=True, exist_ok=True)
    direct_trace = trace_root / "stage03-direct.jsonl"
    proxy_trace = trace_root / "stage03-proxy.jsonl"
    for path in (direct_trace, proxy_trace):
        if path.exists():
            path.unlink()
    direct_command = [
        sys.executable, "-m", "benchmark.evidence.view_server",
        "--fixtures", str(fixtures), "--trace", str(direct_trace),
    ]
    direct_session = JsonRpcSession(direct_command, cwd=repository_root)
    try:
        direct_init = initialize_session(direct_session)
        direct_tools = direct_session.request("tools/list")
        direct_wire_result = direct_session.request("tools/call", {"name": TOOL_NAME, "arguments": week})
    finally:
        direct_session.close()
    direct_validation = validate_transport(direct_wire_result, next(tool["outputSchema"] for tool in direct_tools["tools"] if tool["name"] == TOOL_NAME))

    with tempfile.TemporaryDirectory() as temporary:
        config_path = Path(temporary) / "proxy.json"
        config = {
            "upstreams": {
                "fixture": {
                    "command": sys.executable,
                    "args": ["-m", "benchmark.evidence.view_server", "--fixtures", str(fixtures), "--trace", str(proxy_trace)],
                    "env": {"PYTHONPATH": str(repository_root)},
                    "allow_tools": [TOOL_NAME, EXPAND_TOOL_NAME],
                }
            },
            "policy": {"max_chars": 20000, "max_rows": 20, "max_per_page": 20, "describe_tools": False},
        }
        config_path.write_text(json.dumps(config), encoding="utf-8")
        proxy_command = [sys.executable, str(repository_root / "proxy/kiro_mcp_proxy.py"), "--config", str(config_path)]
        proxy_session = JsonRpcSession(proxy_command, cwd=repository_root)
        try:
            proxy_init = initialize_session(proxy_session)
            proxy_tools = proxy_session.request("tools/list")
            exposed = "fixture__" + TOOL_NAME
            proxy_wire_result = proxy_session.request("tools/call", {"name": exposed, "arguments": week})
        finally:
            proxy_session.close()
    proxy_tool = next(tool for tool in proxy_tools["tools"] if tool["name"] == "fixture__" + TOOL_NAME)
    proxy_validation = validate_transport(proxy_wire_result, proxy_tool["outputSchema"])
    wire = {
        "direct": {
            "initialize": direct_init,
            "advertised_tool": next(tool for tool in direct_tools["tools"] if tool["name"] == TOOL_NAME),
            "validation": direct_validation,
            "trace": str(direct_trace),
        },
        "proxy": {
            "initialize": proxy_init,
            "advertised_tool": proxy_tool,
            "validation": proxy_validation,
            "trace": str(proxy_trace),
        },
    }
    for route, received in wire.items():
        validation = received["validation"]
        envelope = validation["envelope"]
        if (not validation["passed"] or envelope["query"] != exact["query"]
                or envelope["snapshot_id"] != exact["snapshot_id"]
                or not oracle_view_verdict(fixture, week, envelope)["passed"]):
            errors.append("%s MCP transport or answer failed" % route)

    report = {
        "schema_version": 1,
        "view_schema_version": VIEW_SCHEMA_VERSION,
        "implementation_digests": {
            "views": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "view_server": hashlib.sha256(Path(__file__).with_name("view_server.py").read_bytes()).hexdigest(),
            "working_proxy": hashlib.sha256((repository_root / "proxy/kiro_mcp_proxy.py").read_bytes()).hexdigest(),
        },
        "status": "PASS" if not errors else "FAIL",
        "fixture_blob": git_blob_id(fixture_path.read_bytes()),
        "input_schema": INPUT_SCHEMA,
        "output_schema": OUTPUT_SCHEMA,
        "cases": cases,
        "coverage_controls": {"partial": normalize_report(partial), "unknown_empty": normalize_report(unknown_empty)},
        "wire": normalize_report(wire),
        "units": {"response_size": "serialized Unicode characters", "reads": "calls", "expansions": "calls"},
        "errors": errors,
    }
    return normalize_report(report)


def write_views(result, out):
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    path = out / "views.json"
    path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path
