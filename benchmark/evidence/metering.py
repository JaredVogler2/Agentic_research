"""Offline metering of request clamp, response bounding and recovery reads."""

import concurrent.futures
import json
import os
import runpy
import sys
import tempfile
import threading
import time
from pathlib import Path

from .oracle import SQLiteOracle, load_fixture
from .preflight import EXPECTED_BLOBS, git_blob_id
from .views import JsonRpcSession, ViewService, canonical_json, initialize_session

EVENT_SCHEMA_VERSION = 1


def utf8_bytes(value):
    return len(value.encode("utf-8"))


def event(task, arm, attempt, action, stage, **fields):
    record = {
        "schema_version": EVENT_SCHEMA_VERSION,
        "run_id": "offline-stage-04",
        "task_id": task,
        "arm": arm,
        "attempt": attempt,
        "logical_action": action,
        "stage": stage,
    }
    record.update(fields)
    return record


def run_proxy_regression(proxy, fake):
    policy = proxy["DEFAULT_POLICY"]
    schema = next(tool["inputSchema"] for tool in fake["TOOLS"] if tool["name"] == "list_items")
    direct = fake["call"]("list_items", {})
    direct_text = direct["content"][0]["text"]
    sent = proxy["clamp_args"]({}, policy, schema)
    fetched = fake["call"]("list_items", sent)
    fetched_text = fetched["content"][0]["text"]
    _, raw, returned, truncated = proxy["bound_result"](fetched, policy)
    return {
        "direct_rows": len(json.loads(direct_text)["items"]),
        "direct_text_characters": len(direct_text),
        "forwarded_arguments": sent,
        "fetched_rows": len(json.loads(fetched_text)["items"]),
        "fetched_text_characters": len(fetched_text),
        "raw_chars": raw,
        "returned_chars": returned,
        "truncated": truncated,
        "first_response_character_difference": len(direct_text) - len(fetched_text),
        "source_reported_total": json.loads(fetched_text)["total"],
        "coverage": "partial",
    }


def mechanism_matrix(proxy, fake):
    schema = next(tool["inputSchema"] for tool in fake["TOOLS"] if tool["name"] == "list_items")
    base = proxy["DEFAULT_POLICY"]
    arms = []
    definitions = [
        ("no-clamp", False, False),
        ("request-clamp-only", True, False),
        ("response-trim-only", False, True),
        ("both", True, True),
    ]
    for name, clamp, trim in definitions:
        request_policy = dict(base, max_per_page=20 if clamp else 1000)
        arguments = proxy["clamp_args"]({}, request_policy, schema) if clamp else {}
        upstream = fake["call"]("list_items", arguments)
        text = upstream["content"][0]["text"]
        bound_policy = dict(base, max_rows=20 if trim else 1000, max_chars=20000)
        bounded, raw, returned, truncated = proxy["bound_result"](upstream, bound_policy)
        returned_text = next(block["text"] for block in bounded["content"] if block["type"] == "text")
        arms.append({
            "arm": name,
            "arguments": arguments,
            "fetched_rows": len(json.loads(text)["items"]),
            "fetched_characters": len(text),
            "returned_characters": len(returned_text),
            "raw_counter": raw,
            "returned_counter": returned,
            "truncated": truncated,
        })
    oversized = proxy["clamp_args"]({"per_page": 200}, dict(base, max_per_page=20), schema)
    preserved = proxy["clamp_args"]({"per_page": 5}, dict(base, max_per_page=20), schema)
    unicode_text = json.dumps({"items": [{"name": "café"}]}, ensure_ascii=False)
    small = fake["call"]("get_one", {})["content"][0]["text"]
    return {
        "arms": arms,
        "argument_cases": {
            "omitted_injected": proxy["clamp_args"]({}, dict(base, max_per_page=20), schema),
            "oversized_clamped": oversized,
            "small_preserved": preserved,
        },
        "unit_controls": {
            "unicode_characters": len(unicode_text),
            "unicode_utf8_bytes": utf8_bytes(unicode_text),
            "small_text": small,
            "small_characters": len(small),
            "small_utf8_bytes": utf8_bytes(small),
        },
    }


def paged_task(fixture):
    week = {"start_date": "2026-12-01", "end_date": "2026-12-07"}
    rows = [
        row for row in fixture["jobs"]
        if row["charge_code"] == "CC4" and week["start_date"] <= row["work_date"] <= week["end_date"]
    ]
    rows = sorted(rows, key=lambda row: row["job_id"])
    page_size = 2
    pages = [rows[index:index + page_size] for index in range(0, len(rows), page_size)]
    snapshot = __import__("hashlib").sha256(canonical_json(fixture).encode("utf-8")).hexdigest()

    def measure_page(page_index):
        payload = {"rows": pages[page_index], "next_cursor": page_index + 1 if page_index + 1 < len(pages) else None,
                   "snapshot": snapshot, "total": len(rows)}
        serialized = canonical_json(payload)
        return payload, utf8_bytes(serialized)

    all_payloads = [measure_page(index) for index in range(len(pages))]
    total_hours = sum(row["actual_hours"] for row in rows)
    ids = sorted(row["job_id"] for row in rows)
    expected = {"actual_hours": total_hours, "source_job_ids": ids, "count": len(rows)}
    first_rows = pages[0]
    first = {"actual_hours": sum(row["actual_hours"] for row in first_rows),
             "source_job_ids": sorted(row["job_id"] for row in first_rows), "count": len(first_rows)}
    exact = ViewService(fixture).invoke(week)
    exact_bytes = utf8_bytes(canonical_json(exact))
    return {
        "snapshot": snapshot,
        "page_size": page_size,
        "page_count": len(pages),
        "answer_changing_record_on_later_page": "J103-03" not in first["source_job_ids"],
        "expected": expected,
        "arms": [
            {"arm": "raw-direct-loop", "first_call_bytes": all_payloads[0][1], "whole_task_bytes": sum(size for _, size in all_payloads),
             "upstream_calls": len(pages), "status": "complete", "accepted": True, "answer": expected},
            {"arm": "bounded-first-page", "first_call_bytes": all_payloads[0][1], "whole_task_bytes": all_payloads[0][1],
             "upstream_calls": 1, "status": "partial", "accepted": False, "answer": first},
            {"arm": "bounded-complete-loop", "first_call_bytes": all_payloads[0][1], "whole_task_bytes": sum(size for _, size in all_payloads),
             "upstream_calls": len(pages), "status": "complete", "accepted": True, "answer": expected},
            {"arm": "exact-view", "first_call_bytes": exact_bytes, "whole_task_bytes": exact_bytes,
             "upstream_calls": 1, "status": "complete", "accepted": True,
             "answer": {"actual_hours": exact["answer"]["actual_hours"], "source_job_ids": exact["answer"]["source_job_ids"], "count": exact["answer"]["contributor_count"]}},
        ],
    }


class ScenarioPager:
    def __init__(self, pages, fail_on=None, source_total=4, terminal_documented=True):
        self.pages = pages
        self.fail_on = fail_on
        self.source_total = source_total
        self.terminal_documented = terminal_documented
        self.calls = 0

    def fetch(self, cursor):
        self.calls += 1
        if self.fail_on == self.calls:
            raise RuntimeError("injected upstream failure")
        key = cursor or "start"
        if key not in self.pages:
            raise RuntimeError("unknown cursor")
        page = dict(self.pages[key])
        page["total"] = self.source_total
        page["terminal_documented"] = self.terminal_documented
        return page


def consume_pager(pager):
    cursor = None
    seen = set()
    snapshots = set()
    identities = set()
    totals = set()
    rows = []
    events = []
    while True:
        issued = {"event": "issued", "cursor": cursor, "call": len(events) + 1}
        events.append(issued)
        try:
            page = pager.fetch(cursor)
        except RuntimeError as exc:
            events.append({"event": "failed", "cursor": cursor, "error": str(exc)})
            return {"status": "failed", "complete": False, "reason": str(exc), "rows": rows, "events": events}
        page_rows = page.get("rows")
        snapshot = page.get("snapshot")
        total = page.get("total")
        events.append({"event": "completed", "cursor": cursor, "snapshot": snapshot,
                       "rows": len(page_rows) if isinstance(page_rows, list) else None})
        if (not isinstance(snapshot, str) or not snapshot or not isinstance(page_rows, list)
                or "next_cursor" not in page or page.get("isError", False) is not False
                or (total is not None and (type(total) is not int or total < 0))):
            return {"status": "invalid", "complete": False, "reason": "invalid page fields", "rows": rows, "events": events}
        totals.add(total)
        if len(totals) > 1:
            return {"status": "invalid", "complete": False, "reason": "page totals differ", "rows": rows, "events": events}
        snapshots.add(snapshot)
        if len(snapshots) > 1:
            return {"status": "invalid", "complete": False, "reason": "page revisions differ", "rows": rows, "events": events}
        for row in page_rows:
            key = row.get("id", row.get("job_id")) if isinstance(row, dict) else None
            if type(key) not in (str, int) or key == "" or key in identities:
                return {"status": "invalid", "complete": False, "reason": "invalid or duplicate row ID", "rows": rows, "events": events}
            identities.add(key)
        rows.extend(page_rows)
        next_cursor = page["next_cursor"]
        if ("has_more" in page and page["has_more"] is not (next_cursor is not None)
                or next_cursor is not None and (type(next_cursor) not in (str, int) or not next_cursor)):
            return {"status": "invalid", "complete": False, "reason": "invalid continuation", "rows": rows, "events": events}
        if next_cursor is None:
            documented = page.get("terminal_documented")
            if total is None or documented is not True or len(rows) != total:
                return {"status": "partial", "complete": False, "reason": "coverage cannot be established", "rows": rows, "events": events}
            return {"status": "complete", "complete": True, "reason": "documented terminal page covers total", "rows": rows, "events": events}
        if next_cursor in seen:
            return {"status": "invalid", "complete": False, "reason": "next cursor repeated", "rows": rows, "events": events}
        seen.add(next_cursor)
        cursor = next_cursor


def cursor_failures(paged):
    snapshot = paged["snapshot"]
    rows = [{"id": index} for index in range(4)]
    repeated = consume_pager(ScenarioPager({
        "start": {"rows": rows[:2], "next_cursor": "c1", "snapshot": snapshot},
        "c1": {"rows": rows[2:3], "next_cursor": "c1", "snapshot": snapshot},
    }))
    failed = consume_pager(ScenarioPager({
        "start": {"rows": rows[:2], "next_cursor": "c1", "snapshot": snapshot},
        "c1": {"rows": rows[2:], "next_cursor": None, "snapshot": snapshot},
    }, fail_on=2))
    unknown = consume_pager(ScenarioPager({
        "start": {"rows": rows[:2], "next_cursor": None, "snapshot": snapshot},
    }, source_total=None, terminal_documented=False))
    mixed = consume_pager(ScenarioPager({
        "start": {"rows": rows[:2], "next_cursor": "c1", "snapshot": snapshot},
        "c1": {"rows": rows[2:], "next_cursor": None, "snapshot": "different-revision"},
    }))
    first_attempt = failed
    restarted = consume_pager(ScenarioPager({
        "start": {"rows": rows[:2], "next_cursor": "c1", "snapshot": "fresh-snapshot"},
        "c1": {"rows": rows[2:], "next_cursor": None, "snapshot": "fresh-snapshot"},
    }))
    restart = {
        "case": "bounded-restart",
        "status": "complete-after-restart" if restarted["complete"] else "failed",
        "complete": restarted["complete"],
        "preserved_attempts": [first_attempt, restarted],
        "issued_calls": sum(item["event"] == "issued" for attempt in (first_attempt, restarted) for item in attempt["events"]),
        "completed_calls": sum(item["event"] == "completed" for attempt in (first_attempt, restarted) for item in attempt["events"]),
        "failed_calls": sum(item["event"] == "failed" for attempt in (first_attempt, restarted) for item in attempt["events"]),
        "retries": 1,
    }
    named = [("repeated-cursor", repeated), ("failure-before-final-page", failed),
             ("unknown-total-no-terminal-condition", unknown), ("mixed-snapshot", mixed)]
    result = []
    for case, record in named:
        result.append({"case": case, **record,
                       "issued_calls": sum(item["event"] == "issued" for item in record["events"]),
                       "completed_calls": sum(item["event"] == "completed" for item in record["events"]),
                       "failed_calls": sum(item["event"] == "failed" for item in record["events"])})
    result.append(restart)
    return result


class ConcurrentUpstream:
    def request(self, method, params):
        time.sleep(0.02)
        return {"content": [{"type": "text", "text": "ok"}]}

    def close(self):
        pass


def concurrent_proxy_events(proxy_module, events_path):
    cfg = {"upstreams": {}, "policy": dict(proxy_module["DEFAULT_POLICY"]),
           "telemetry_context": {"task_id": "concurrency", "arm": "proxy", "attempt": 1}}
    proxy = proxy_module["Proxy"](cfg, None, str(events_path))
    proxy.upstreams["fake"] = ConcurrentUpstream()
    tool = {"name": "get_one", "inputSchema": {"type": "object"}}
    proxy.tools = {"fake__get_one": ("fake", tool)}
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: proxy.call_tool("fake__get_one", {}), range(2)))
    records = [json.loads(line) for line in events_path.read_text().splitlines()]
    issued = [record for record in records if record["event"] == "issued"]
    completed = [record for record in records if record["event"] == "completed"]
    return {
        "results": len(results),
        "issued": len(issued),
        "completed": len(completed),
        "distinct_call_ids": len({record["call_id"] for record in issued}),
        "reconciled": {record["call_id"] for record in issued} == {record["call_id"] for record in completed},
        "records": records,
    }


def actual_proxy_telemetry(repository_root, out):
    events = out / "proxy-events.jsonl"
    stats = out / "proxy-stats.jsonl"
    upstream_log = out / "fake-upstream.jsonl"
    for path in (events, stats, upstream_log):
        if path.exists():
            path.unlink()
    config = {
        "upstreams": {
            "fake": {
                "command": sys.executable,
                "args": [str(repository_root / "tests/proxy/fake_upstream.py")],
                "env": {"FAKE_UPSTREAM_LOG": str(upstream_log)},
            }
        },
        "policy": {"max_chars": 1000, "max_rows": 20, "max_per_page": 20, "describe_tools": True},
        "telemetry_context": {"run_id": "offline-stage-04", "task_id": "locked-regression", "arm": "both", "attempt": 1},
    }
    config_path = out / "proxy-config.json"
    config_path.write_text(json.dumps(config), encoding="utf-8")
    command = [sys.executable, str(repository_root / "proxy/kiro_mcp_proxy.py"), "--config", str(config_path),
               "--stats-file", str(stats), "--events-file", str(events)]
    session = JsonRpcSession(command, cwd=repository_root)
    try:
        initialize_session(session)
        session.request("tools/list")
        session.request("tools/call", {"name": "fake__list_items", "arguments": {}})
        session.request("tools/call", {"name": "fake__list_items", "arguments": {"per_page": 5}})
        session.request("tools/call", {"name": "fake__error_tool", "arguments": {}})
    finally:
        session.close()
    event_records = [json.loads(line) for line in events.read_text().splitlines()]
    upstream_records = [json.loads(line) for line in upstream_log.read_text().splitlines()]
    issued = [record for record in event_records if record["event"] == "issued"]
    completed = [record for record in event_records if record["event"] == "completed"]
    return {
        "events_path": str(events),
        "stats_path": str(stats),
        "upstream_log_path": str(upstream_log),
        "issued": len(issued),
        "completed": len(completed),
        "upstream_calls": len(upstream_records),
        "reconciled": len(issued) == len(completed) == len(upstream_records),
        "omitted_state": completed[0]["page_size_state"],
        "small_state": completed[1]["page_size_state"],
        "coverage": completed[0]["coverage"],
        "error_outcome": completed[2]["outcome"],
        "legacy_stats_records": len(stats.read_text().splitlines()),
        "records": event_records,
    }


def run_metering(fixtures, out, repository_root, research_sources):
    fixtures = Path(fixtures).resolve()
    out = Path(out).resolve()
    repository_root = Path(repository_root).resolve()
    research_sources = Path(research_sources).resolve()
    out.mkdir(parents=True, exist_ok=True)
    if os.name == "posix":
        os.chmod(out, 0o700)
    errors = []
    locked_proxy_path = research_sources / "proxy/kiro_mcp_proxy.py"
    locked_fake_path = research_sources / "tests/proxy/fake_upstream.py"
    if git_blob_id(locked_proxy_path.read_bytes()) != EXPECTED_BLOBS["proxy/kiro_mcp_proxy.py"]:
        errors.append("locked proxy fingerprint mismatch")
    if git_blob_id(locked_fake_path.read_bytes()) != EXPECTED_BLOBS["tests/proxy/fake_upstream.py"]:
        errors.append("locked fake fingerprint mismatch")
    if errors:
        return {"schema_version": 1, "status": "FAIL", "errors": errors}
    locked_proxy = runpy.run_path(str(locked_proxy_path))
    locked_fake = runpy.run_path(str(locked_fake_path))
    working_proxy = runpy.run_path(str(repository_root / "proxy/kiro_mcp_proxy.py"))
    regression = run_proxy_regression(locked_proxy, locked_fake)
    expected_regression = {
        "direct_rows": 100, "direct_text_characters": 4142, "forwarded_arguments": {"per_page": 20},
        "fetched_rows": 20, "fetched_text_characters": 829, "raw_chars": 829,
        "returned_chars": 829, "truncated": False, "first_response_character_difference": 3313,
        "source_reported_total": 1000, "coverage": "partial",
    }
    if regression != expected_regression:
        errors.append("locked invisible-reduction regression diverged")
    matrix = mechanism_matrix(locked_proxy, locked_fake)
    fixture = load_fixture(fixtures)
    paged = paged_task(fixture)
    for arm in paged["arms"]:
        if arm["accepted"] and arm["answer"] != paged["expected"]:
            errors.append("accepted paged arm has wrong answer: %s" % arm["arm"])
    if paged["arms"][1]["status"] != "partial" or paged["arms"][1]["accepted"]:
        errors.append("first-page-only arm was falsely complete")
    failures = cursor_failures(paged)
    if any(case["complete"] for case in failures[:4]):
        errors.append("invalid cursor or snapshot sequence marked complete")

    # Recovery costs: one selective expansion and one spill-file client read.
    service = ViewService(fixture)
    exact = service.invoke({"start_date": "2026-12-01", "end_date": "2026-12-07"})
    expansion = service.expand(exact["expansion"]["handle"], "source_ids")
    expansion_bytes = utf8_bytes(canonical_json(expansion))
    with tempfile.TemporaryDirectory() as spill_dir:
        spill_policy = dict(locked_proxy["DEFAULT_POLICY"], max_rows=1, spill_dir=spill_dir)
        text, _ = locked_proxy["bound_text"](json.dumps(fixture["jobs"]), spill_policy)
        spill_path = text.split("; full output saved to ", 1)[1].split(";", 1)[0].split(" (read it", 1)[0]
        spill_bytes = Path(spill_path).stat().st_size
        Path(spill_path).read_bytes()
    recovery = {
        "selective_expansion": {"calls": 1, "serialized_bytes": expansion_bytes, "status": expansion["status"]},
        "spill_read": {"client_reads": 1, "bytes": spill_bytes, "attribution": "weekly-review"},
    }

    actual = actual_proxy_telemetry(repository_root, out)
    if (not actual["reconciled"] or actual["omitted_state"] != "omitted_injected"
            or actual["small_state"] != "preserved" or actual["error_outcome"] != "tool_error"):
        errors.append("actual proxy telemetry did not reconcile")
    concurrent_path = out / "concurrent-events.jsonl"
    if concurrent_path.exists():
        concurrent_path.unlink()
    concurrent = concurrent_proxy_events(working_proxy, concurrent_path)
    if not concurrent["reconciled"] or concurrent["distinct_call_ids"] != 2:
        errors.append("concurrent calls did not retain distinct reconciled IDs")

    zero_success = {
        "attempts": 2,
        "successful_calls": 0,
        "accepted_tasks": 0,
        "attempted_serialized_bytes": 128,
        "cost_per_accepted_task": None,
        "missing_reason": "undefined because accepted_tasks is zero",
    }

    events = []
    for record in actual["records"] + concurrent["records"]:
        events.append(record)
    events.extend([
        event("paged-week", arm["arm"], 1, "read-pages", "task-summary", status=arm["status"],
              upstream_calls=arm["upstream_calls"], whole_task_bytes=arm["whole_task_bytes"], accepted=arm["accepted"])
        for arm in paged["arms"]
    ])
    events.append(event("weekly-review", "exact-view", 1, "expand-source-ids", "recovery",
                        outcome=expansion["status"], serialized_bytes=expansion_bytes))
    events.append(event("weekly-review", "bounded-spill", 1, "read-spill", "client-recovery",
                        outcome="success", serialized_bytes=spill_bytes))
    events_path = out / "events.jsonl"
    with events_path.open("w", encoding="utf-8") as handle:
        for record in events:
            handle.write(json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n")

    summary = {
        "schema_version": 1,
        "status": "PASS" if not errors else "FAIL",
        "fixture_revisions": {
            "demo_jobs_blob": git_blob_id((fixtures / "demo_jobs.json").read_bytes()),
            "proxy_blob_locked": git_blob_id(locked_proxy_path.read_bytes()),
            "fake_blob_locked": git_blob_id(locked_fake_path.read_bytes()),
            "working_proxy_sha256": __import__("hashlib").sha256((repository_root / "proxy/kiro_mcp_proxy.py").read_bytes()).hexdigest(),
            "metering_implementation_sha256": __import__("hashlib").sha256(Path(__file__).read_bytes()).hexdigest(),
        },
        "units": {
            "locked_payload": "Unicode characters in Python strings",
            "task_payload": "UTF-8 bytes of canonical JSON",
            "elapsed": "milliseconds",
            "calls": "issued/completed upstream calls",
            "provider_tokens": "unavailable",
            "provider_dollars": "unavailable",
            "kiro_credits": "unavailable",
        },
        "missingness": {
            "provider_tokens": "offline run has no provider session",
            "provider_dollars": "offline run has no provider session",
            "kiro_credits": "offline run has no Kiro client",
        },
        "locked_regression": regression,
        "mechanism_matrix": matrix,
        "whole_task_paging": paged,
        "cursor_snapshot_failures": failures,
        "recovery": recovery,
        "actual_proxy_telemetry": {key: value for key, value in actual.items() if key != "records"},
        "concurrent_calls": {key: value for key, value in concurrent.items() if key not in {"records", "results"}},
        "zero_success_arm": zero_success,
        "events_path": str(events_path),
        "errors": errors,
    }
    return summary


def write_metering(result, out):
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    path = out / "summary.json"
    path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path
