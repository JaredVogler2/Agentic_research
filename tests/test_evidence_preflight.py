"""Focused tests for the staged evidence preflight."""

import hashlib
import json
from pathlib import Path

from benchmark.evidence.preflight import dataset_inventory, git_blob_id, inspect_file


def test_git_blob_id_matches_git_object_format():
    assert git_blob_id(b"hello\n") == "ce013625030ba8dba906f756967f9e9ca394464a"


def test_inspect_file_detects_changed_bytes(tmp_path):
    source = tmp_path / "source.txt"
    source.write_bytes(b"expected\n")
    expected = git_blob_id(source.read_bytes())
    assert inspect_file(source, expected, "source")["matches"] is True
    source.write_bytes(b"changed\n")
    record = inspect_file(source, expected, "source")
    assert record["matches"] is False
    assert record["actual_git_blob"] != expected


def test_dataset_inventory_cross_checks_identity_and_counts(tmp_path):
    fixtures = tmp_path / "reference"
    fixtures.mkdir()
    demo = {
        "datasetId": "synthetic-v1",
        "dataClassification": "synthetic-demo",
        "aircraft": [{"aircraft_id": "A"}],
        "jobs": [
            {"job_id": "J1", "charge_code": "CC3"},
            {"job_id": "J2", "charge_code": "CC4"},
        ],
    }
    expected = {
        "datasetId": "synthetic-v1",
        "fixtureCounts": {"aircraft": 1, "jobs": 2, "cc3Jobs": 1, "cc4Jobs": 1},
        "summaryCases": [{}, {}, {}, {}, {}],
        "errorCases": [],
    }
    (fixtures / "demo_jobs.json").write_text(json.dumps(demo))
    (fixtures / "expected_results.json").write_text(json.dumps(expected))
    inventory = dataset_inventory(fixtures)
    assert inventory["dataset_identity_matches"] is True
    assert inventory["counts_match"] is True
    assert inventory["published_summary_cases"] == 5


def test_replay_summary_uses_cc4_actual_hours():
    from benchmark.evidence.replay import cc4, complete, select

    rows = [
        {"job_id": "A", "aircraft_id": "X", "charge_code": "CC4", "planned_hours": 0, "actual_hours": 2.5, "work_date": "2026-01-01"},
        {"job_id": "B", "aircraft_id": "X", "charge_code": "CC3", "planned_hours": 2, "actual_hours": 9, "work_date": "2026-01-01"},
    ]
    result = complete(select(rows, {}, cc4))
    assert result["actual_hours"] == 2.5
    assert result["job_count"] == 1
    assert result["source_job_ids"] == ["A"]


def test_replay_freshness_detects_newly_eligible_row():
    from benchmark.evidence.replay import compare_freshness

    original = [
        {"job_id": "A", "aircraft_id": "X", "charge_code": "CC4", "planned_hours": 0, "actual_hours": 1, "work_date": "2026-01-02"},
        {"job_id": "B", "aircraft_id": "X", "charge_code": "CC4", "planned_hours": 0, "actual_hours": 2, "work_date": "2026-01-10"},
    ]
    changed = [dict(original[0]), dict(original[1], work_date="2026-01-03")]
    args = {"start_date": "2026-01-01", "end_date": "2026-01-05"}
    observed = compare_freshness(original, changed, args)
    assert observed["same_total"] is False
    assert observed["old_rows_unchanged"] is True


def oracle_fixture():
    return {
        "datasetId": "test-v1",
        "dataClassification": "synthetic-demo",
        "aircraft": [{"aircraft_id": "A", "label": "Aircraft A"}],
        "jobs": [
            {"job_id": "J1", "aircraft_id": "A", "title": "base", "charge_code": "CC3", "planned_hours": 1, "actual_hours": 1, "work_date": "2026-01-01", "discovery_job_id": None},
            {"job_id": "J2", "aircraft_id": "A", "title": "rework", "charge_code": "CC4", "planned_hours": 0, "actual_hours": 2.25, "work_date": "2026-01-02", "discovery_job_id": "J1"},
        ],
    }


def test_sqlite_oracle_rejects_invalid_calendar_date():
    from benchmark.evidence.oracle import OracleInputError, SQLiteOracle

    oracle = SQLiteOracle(oracle_fixture())
    try:
        try:
            oracle.summary({"start_date": "2026-02-30"})
            assert False, "invalid date should fail"
        except OracleInputError as exc:
            assert exc.code == "invalid-date"
    finally:
        oracle.close()


def test_grader_rejects_schema_valid_wrong_attribution():
    from benchmark.evidence.oracle import LocalCandidate, SQLiteOracle, grade_candidate

    fixture = oracle_fixture()
    candidate = LocalCandidate(fixture)
    result = candidate.call("get_demo_rework_summary", {})
    result["content"]["source_job_ids"] = ["WRONG"]
    oracle = SQLiteOracle(fixture)
    try:
        verdict = grade_candidate(oracle, "get_demo_rework_summary", {}, result)
    finally:
        oracle.close()
    assert verdict["grade"] == "incorrect_complete"
    assert "source_job_ids" in verdict["differing_fields"]


def test_grader_accepts_explicit_recovery_not_false_complete():
    from benchmark.evidence.oracle import SQLiteOracle, grade_candidate

    fixture = oracle_fixture()
    incomplete = {
        "status": "incomplete",
        "next_action": {"tool": "get_demo_rework_summary_page", "arguments": {"page": 2}},
    }
    oracle = SQLiteOracle(fixture)
    try:
        verdict = grade_candidate(oracle, "get_demo_rework_summary", {}, incomplete)
    finally:
        oracle.close()
    assert verdict["grade"] == "incomplete_requires_expansion"
    assert verdict["passed"] is True


def test_exact_view_and_partial_coverage():
    from benchmark.evidence.views import ViewService, validate_schema

    fixture = oracle_fixture()
    exact = ViewService(fixture).invoke({})
    assert exact["status"] == "exact"
    assert exact["answer"] == {"actual_hours": 2.25, "contributor_count": 1, "source_job_ids": ["J2"]}
    assert validate_schema(exact) == []
    partial = ViewService(fixture, coverage="unknown").invoke({})
    assert partial["status"] == "partial"
    assert partial["answer"] is None
    assert "next_action" in partial


def test_expansion_is_scoped_expiring_and_snapshot_bound():
    from benchmark.evidence.views import ViewService

    now = [10.0]
    service = ViewService(oracle_fixture(), clock=lambda: now[0], ttl_seconds=5)
    result = service.invoke({})
    handle = result["expansion"]["handle"]
    assert service.expand(handle, "source_ids")["status"] == "exact"
    assert service.expand(handle, "all_fields")["status"] == "wrong_scope"
    changed = oracle_fixture()
    changed["jobs"][1]["actual_hours"] = 2.5
    service.update_fixture(changed)
    assert service.expand(handle, "source_ids", require_current=True)["status"] == "stale"
    now[0] = 16.0
    assert service.expand(handle, "source_ids")["status"] == "expired"


def test_transport_rejects_mismatched_text_and_structured_values():
    import copy
    from benchmark.evidence.views import ViewService, canonical_json, validate_transport

    envelope = ViewService(oracle_fixture()).invoke({})
    altered = copy.deepcopy(envelope)
    altered["answer"]["actual_hours"] = 999
    result = {"content": [{"type": "text", "text": canonical_json(envelope)}], "structuredContent": altered}
    verdict = validate_transport(result)
    assert verdict["passed"] is False
    assert "text and structured values differ" in verdict["errors"]


def test_metering_paged_task_marks_first_page_partial():
    from benchmark.evidence.metering import paged_task

    fixture = oracle_fixture()
    # Add enough weekly rows to require more than one page.
    fixture["jobs"].extend([
        {"job_id": "J3", "aircraft_id": "A", "title": "r2", "charge_code": "CC4", "planned_hours": 0, "actual_hours": 1, "work_date": "2026-01-03", "discovery_job_id": "J1"},
        {"job_id": "J4", "aircraft_id": "A", "title": "r3", "charge_code": "CC4", "planned_hours": 0, "actual_hours": 1, "work_date": "2026-01-04", "discovery_job_id": "J1"},
    ])
    # The benchmark week is December, so move synthetic rows into its range.
    for row in fixture["jobs"]:
        if row["charge_code"] == "CC4":
            row["work_date"] = "2026-12-0%d" % (int(row["job_id"][-1]) + 1)
    measured = paged_task(fixture)
    first_page = next(arm for arm in measured["arms"] if arm["arm"] == "bounded-first-page")
    assert first_page["status"] == "partial"
    assert first_page["accepted"] is False
    assert measured["page_count"] >= 2


def test_metering_counts_unicode_characters_and_utf8_bytes_separately():
    from benchmark.evidence.metering import utf8_bytes

    text = "café"
    assert len(text) == 4
    assert utf8_bytes(text) == 5


def test_scripted_acp_duplicate_is_deduplicated_not_live():
    from benchmark.evidence.canary import reduce_acp_scenario, run_scripted_subprocess, scripted_server_log

    root = Path(__file__).resolve().parents[1]
    events = run_scripted_subprocess("duplicate-tool-update", root)
    record = reduce_acp_scenario("duplicate-tool-update", events, oracle_fixture(), scripted_server_log("duplicate-tool-update"))
    # The tiny unit fixture has a different weekly answer, so routing correlates but oracle grading fails.
    assert record["duplicate_tool_updates"] == 1
    assert record["prompt_count"] == 1
    assert record["live_invocation"] is False


def test_default_canary_live_gate_never_dispatches_cli():
    from benchmark.evidence.canary import live_preflight

    status = live_preflight(False, None, None)
    assert status["status"] == "LIVE_NOT_RUN"
    assert status["reason"] == "offline path selected"


def test_live_canary_requires_budget_semantics_before_dispatch():
    from benchmark.evidence.canary import live_preflight

    assert "positive finite" in live_preflight(True, None, None)["reason"]
    assert "specify" in live_preflight(True, 1.0, None)["reason"]
    assert "hard" in live_preflight(True, 1.0, "hard")["reason"]


def test_controller_review_threshold_requires_positive_gain():
    from benchmark.evidence.controller import review_net

    assert review_net(0.20) < 0
    assert review_net(0.25) == 0
    assert review_net(0.30) > 0


def test_controller_prefers_authorized_expansion_and_blocks_duplicate():
    from benchmark.evidence.controller import decide, state_digest

    observation = {
        "goal": "g", "snapshot": "s", "scope": "weekly", "required_claims": ["hours"],
        "coverage": "partial", "verified": False, "receipt": "r", "receipt_required": True,
        "budget_remaining": 2, "handle": "valid", "handle_scope": "weekly", "expansion_cost": 1,
    }
    first = decide(observation)
    assert first["action"] == "expand"
    duplicate = decide(observation, {state_digest(observation)})
    assert duplicate["reason"] == "duplicate_state"


def test_spec_handoff_replay_exercises_all_cells_and_hidden_interaction():
    from benchmark.evidence.controller import handoff_experiment

    result = handoff_experiment()
    assert result["public_facts_equal"] is True
    assert {(cell["receiver"], cell["representation"]) for cell in result["cells"]} == {
        ("kiro", "native"), ("kiro", "compact"), ("second-agent", "native"), ("second-agent", "compact")
    }
    assert all(cell["component_tests_pass"] and not cell["composed_behavior_pass"] for cell in result["cells"])


def test_trial_manifest_order_is_reproducible_and_blocked():
    from benchmark.evidence.trial import build_manifest

    first = build_manifest("fixture", seed=7)
    second = build_manifest("fixture", seed=7)
    assert first == second
    assert len(first["assignments"]) == len({row["assignment_key"] for row in first["assignments"]})
    blocks = {}
    for row in first["assignments"]:
        blocks.setdefault(row["block"], set()).add(row["task_id"])
    assert all(len(task_ids) == 1 for task_ids in blocks.values())


def test_trial_resume_does_not_duplicate_success_and_rejects_incompatible_manifest(tmp_path):
    from benchmark.evidence.trial import run_trial

    fixtures = tmp_path / "fixtures"
    fixtures.mkdir()
    (fixtures / "demo_jobs.json").write_text(json.dumps(oracle_fixture()))
    (fixtures / "expected_results.json").write_text(json.dumps({"datasetId": "test-v1"}))
    out = tmp_path / "trial"
    first = run_trial(fixtures, out, seed=11)
    line_count = len((out / "attempts.jsonl").read_text().splitlines())
    frozen_bytes = {name: (out / name).read_bytes() for name in ("manifest.json", "attempts.jsonl", "grades.jsonl", "assignments.json", "summary.json")}
    second = run_trial(fixtures, out, seed=11)
    assert second["assignment_count"] == first["assignment_count"]
    assert len((out / "attempts.jsonl").read_text().splitlines()) == line_count
    assert {name: (out / name).read_bytes() for name in frozen_bytes} == frozen_bytes
    assert second["duplicate_successes"] == 0
    incompatible = run_trial(fixtures, out, seed=12)
    assert incompatible["status"] == "FAIL"
    assert "incompatible" in incompatible["errors"][0]
    summary = json.loads((out / "summary.json").read_text())
    summary["status"] = "FORGED-PASS"
    (out / "summary.json").write_text(json.dumps(summary))
    corrupt_resume = run_trial(fixtures, out, seed=11)
    assert corrupt_resume["status"] == "FAIL"
    assert any("resume validation" in error for error in corrupt_resume["errors"])


def test_report_synthetic_accounting_charges_failures_and_retries():
    from benchmark.evidence.report import synthetic_accounting_checks

    checks = synthetic_accounting_checks()
    assert all(checks["assertions"].values())
    assert checks["complete"]["credits_per_accepted"] == 3
    assert checks["complete"]["acceptance_rate"] == 2 / 3
    assert checks["unknown_cost"]["metered_assignments"] == 2
    assert checks["no_acceptances"]["credits_per_accepted"] is None


def test_report_flow_keeps_pending_grade_as_acceptance_range():
    from benchmark.evidence.report import flow_row

    assignments = [
        {"assignment_key": "a", "final_status": "accepted", "accepted": True},
        {"assignment_key": "b", "final_status": "staff_review_pending", "accepted": None},
    ]
    attempts = [
        {"assignment_key": "a", "outcome": {"autonomous_finish": True, "elapsed_seconds": 2, "credits": None}},
        {"assignment_key": "b", "outcome": {"autonomous_finish": True, "elapsed_seconds": 3, "credits": None}},
    ]
    row = flow_row("test", assignments, attempts)
    assert row["acceptance_low_pending_rejected"] == 0.5
    assert row["acceptance_high_pending_accepted"] == 1.0


def test_report_writes_diagnostic_on_duplicate_assignment(tmp_path):
    from benchmark.evidence.report import run_report

    trial = tmp_path / "trial"
    trial.mkdir()
    manifest = {"schema_version": 1, "assignments": [{"assignment_key": "a"}]}
    body = dict(manifest)
    manifest["manifest_digest"] = hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    (trial / "manifest.json").write_text(json.dumps(manifest))
    (trial / "attempts.jsonl").write_text("")
    (trial / "grades.jsonl").write_text("")
    duplicate = [{"assignment_key": "a", "task_id": "x", "family": "f", "arm": "a", "accepted": False, "final_status": "unresolved"}] * 2
    (trial / "assignments.json").write_text(json.dumps(duplicate))
    (trial / "summary.json").write_text(json.dumps({"mode": "mock", "live": {"status": "NOT RUN"}}))
    fixtures = tmp_path / "fixtures"
    fixtures.mkdir()
    (fixtures / "demo_jobs.json").write_text("{}")
    (fixtures / "expected_results.json").write_text("{}")
    result = run_report(fixtures, trial, tmp_path / "report", tmp_path)
    assert result["status"] == "DIAGNOSTIC"
    report_text = (tmp_path / "report/report.md").read_text()
    assert "Outcome, cost, comparison and adoption analyses are unavailable" in report_text
    assert "Strongest conclusion" not in report_text


def test_metering_executes_cursor_and_failure_scenarios():
    from benchmark.evidence.metering import ScenarioPager, consume_pager

    repeated = consume_pager(ScenarioPager({
        "start": {"rows": [{"id": 1}], "next_cursor": "c", "snapshot": "s"},
        "c": {"rows": [{"id": 2}], "next_cursor": "c", "snapshot": "s"},
    }, source_total=3))
    assert repeated["status"] == "invalid"
    assert any(event["event"] == "completed" for event in repeated["events"])
    failed = consume_pager(ScenarioPager({
        "start": {"rows": [{"id": 1}], "next_cursor": None, "snapshot": "s"},
    }, fail_on=1, source_total=1))
    assert failed["status"] == "failed"
    assert any(event["event"] == "failed" for event in failed["events"])


def test_trial_grader_rejects_wrong_local_query_artifact_without_participant_label():
    from benchmark.evidence.trial import independent_grade

    assignment = {"assignment_key": "x", "task_id": "sql-attribution", "family": "sql-read", "kind": "value_and_rows", "snapshot": "db-v1", "arm": "ordinary-summary"}
    assignment["participant_input_digest"] = hashlib.sha256(json.dumps({"task": assignment["task_id"], "snapshot": assignment["snapshot"], "arm": assignment["arm"]}, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    outcome = {"artifact": {"value": 9.0, "source_ids": ["wrong"], "snapshot": "db-v1"}, "artifact_digest": "d"}
    grade = independent_grade(assignment, outcome, oracle_fixture())
    assert grade["accepted"] is False
    assert grade["status"] == "incorrect_commitment"
    assert grade["checks"]["attribution_correct"] is False


def test_coding_participant_and_graders_run_in_separate_isolated_processes():
    from benchmark.evidence.trial import grade_patch_artifact, run_coding_participant

    assignment = {"arm": "active-controller"}
    artifact = run_coding_participant(assignment)
    assert artifact["participant_isolation"] == {
        "python_isolated_mode": True,
        "workspace": "disposable",
        "workspace_contains_grader_files": False,
        "host_filesystem_isolation": False,
        "security_boundary": False,
    }
    grade = grade_patch_artifact(artifact)
    assert grade["hidden_tests_pass"] is True
    assert grade["review"] == "accept"
    assert grade["processes"] == {"hidden_grader": "isolated-subprocess", "reviewer": "separate-isolated-subprocess"}


def test_hidden_patch_grader_rejects_filesystem_and_import_syntax():
    from benchmark.evidence.trial import grade_patch_artifact, run_coding_participant

    artifact = run_coding_participant({"arm": "active-controller"})
    artifact["patch"]["new_content"] = "import os\ndef public_summary(records):\n    return os.listdir('/')\n"
    artifact["patch"]["unified_diff"] = "+import os\n"
    grade = grade_patch_artifact(artifact)
    assert grade["hidden_tests_pass"] is False
    assert grade["review"] == "reject"
    assert "disallowed" in grade["hidden_tests"][0]["error"].lower() or grade["hidden_tests"][0]["passed"] is False


def test_report_recomputes_artifact_digest_and_rejects_summary_mismatch(tmp_path):
    from benchmark.evidence.report import validate_inputs
    from benchmark.evidence.trial import run_trial

    fixtures = tmp_path / "fixtures"
    fixtures.mkdir()
    (fixtures / "demo_jobs.json").write_text(json.dumps(oracle_fixture()))
    (fixtures / "expected_results.json").write_text(json.dumps({"datasetId": "test-v1"}))
    trial = tmp_path / "trial"
    assert run_trial(fixtures, trial, seed=31)["status"] == "PASS"
    attempts = [json.loads(line) for line in (trial / "attempts.jsonl").read_text().splitlines()]
    attempts[0]["outcome"]["artifact"] = {"tampered": True}
    (trial / "attempts.jsonl").write_text("\n".join(json.dumps(row, sort_keys=True, separators=(",", ":")) for row in attempts) + "\n")
    summary = json.loads((trial / "summary.json").read_text())
    summary["assignment_count"] = 999
    (trial / "summary.json").write_text(json.dumps(summary))
    _, errors = validate_inputs(trial, fixtures)
    assert any("artifact digest does not match" in error for error in errors)
    assert "trial summary differs from independently reconstructed summary" in errors


def test_report_handles_malformed_nested_records_as_diagnostic(tmp_path):
    from benchmark.evidence.report import run_report

    trial = tmp_path / "trial"
    trial.mkdir()
    for name, value in {
        "manifest.json": {}, "summary.json": {}, "assignments.json": {"not": "a list"},
    }.items():
        (trial / name).write_text(json.dumps(value))
    (trial / "attempts.jsonl").write_text(json.dumps({"assignment_key": "x", "outcome": "malformed"}) + "\n")
    (trial / "grades.jsonl").write_text("")
    fixtures = tmp_path / "fixtures"
    fixtures.mkdir()
    (fixtures / "demo_jobs.json").write_text("{}")
    (fixtures / "expected_results.json").write_text("{}")
    result = run_report(fixtures, trial, tmp_path / "report", tmp_path)
    assert result["status"] == "DIAGNOSTIC"
    assert result["assignment_flow"] is None
    assert "Outcome, cost, comparison and adoption analyses are unavailable" in (tmp_path / "report/report.md").read_text()


def test_report_rejects_truthy_string_in_boolean_metric(tmp_path):
    from benchmark.evidence.report import validate_inputs
    from benchmark.evidence.trial import run_trial

    fixtures = tmp_path / "fixtures"
    fixtures.mkdir()
    (fixtures / "demo_jobs.json").write_text(json.dumps(oracle_fixture()))
    (fixtures / "expected_results.json").write_text(json.dumps({"datasetId": "test-v1"}))
    trial = tmp_path / "trial"
    assert run_trial(fixtures, trial, seed=41)["status"] == "PASS"
    attempts = [json.loads(line) for line in (trial / "attempts.jsonl").read_text().splitlines()]
    attempts[0]["outcome"]["timeout"] = "false"
    (trial / "attempts.jsonl").write_text("\n".join(json.dumps(row, sort_keys=True, separators=(",", ":")) for row in attempts) + "\n")
    _, errors = validate_inputs(trial, fixtures)
    assert any("invalid boolean timeout" in error for error in errors)


def test_report_rejects_coordinated_measurement_change(tmp_path):
    from benchmark.evidence.report import validate_inputs
    from benchmark.evidence.trial import run_trial

    fixtures = tmp_path / "fixtures"
    fixtures.mkdir()
    (fixtures / "demo_jobs.json").write_text(json.dumps(oracle_fixture()))
    (fixtures / "expected_results.json").write_text(json.dumps({"datasetId": "test-v1"}))
    trial = tmp_path / "trial"
    assert run_trial(fixtures, trial, seed=51)["status"] == "PASS"
    attempts = [json.loads(line) for line in (trial / "attempts.jsonl").read_text().splitlines()]
    attempts[0]["outcome"]["tool_calls"] = 999
    (trial / "attempts.jsonl").write_text("\n".join(json.dumps(row, sort_keys=True, separators=(",", ":")) for row in attempts) + "\n")
    _, errors = validate_inputs(trial, fixtures)
    assert any("attempt measurement differs" in error and "tool_calls" in error for error in errors)


def test_prior_stage_pass_requires_stage_specific_evidence(tmp_path):
    from benchmark.evidence.report import load_prior_stage_evidence

    for directory, name in [
        ("01-replay", "replay.json"), ("02-verify", "verify.json"), ("03-views", "views.json"),
        ("04-metering", "summary.json"), ("05-canary", "case-report.json"), ("06-controller", "summary.json"),
    ]:
        path = tmp_path / directory
        path.mkdir()
        (path / name).write_text(json.dumps({"status": "PASS"}))
    _, errors = load_prior_stage_evidence(tmp_path)
    assert len(errors) == 6
    assert all("lacks required validated fields" in error for error in errors)


def test_private_suite_requires_frozen_candidate_results(tmp_path):
    from benchmark.evidence.verify import run_private_suite

    suite = tmp_path / "suite.json"
    suite.write_text(json.dumps({"suite_version": "x", "cases": [{"case_id": "private-1", "tool": "get_demo_rework_summary", "arguments": {}}]}))
    try:
        run_private_suite(suite, oracle_fixture(), [])
        assert False, "missing candidate result must fail"
    except ValueError as exc:
        assert "candidate_result" in str(exc)


def test_publication_rejects_fabricated_pass_document(tmp_path):
    from benchmark.evidence.publication import publish_validation

    report_dir = tmp_path / "report"
    report_dir.mkdir()
    (report_dir / "report.md").write_text("# fabricated report\n")
    (report_dir / "summary.json").write_text(json.dumps({"status": "PASS"}))
    fixtures = tmp_path / "fixtures"
    fixtures.mkdir()
    (fixtures / "demo_jobs.json").write_text("{}")
    (fixtures / "expected_results.json").write_text("{}")
    try:
        publish_validation(report_dir, tmp_path / "published", fixtures, tmp_path / "trial", tmp_path / "run")
        assert False, "fabricated PASS document must not publish"
    except ValueError as exc:
        assert "independently rebuilt Stage 08" in str(exc)


def test_report_and_publication_reject_missing_prior_stages(tmp_path):
    from benchmark.evidence.publication import publish_validation
    from benchmark.evidence.report import run_report
    from benchmark.evidence.trial import run_trial

    fixtures = tmp_path / "fixtures"
    fixtures.mkdir()
    (fixtures / "demo_jobs.json").write_text(json.dumps(oracle_fixture()))
    (fixtures / "expected_results.json").write_text(json.dumps({"datasetId": "test-v1"}))
    trial = tmp_path / "trial"
    assert run_trial(fixtures, trial, seed=61)["status"] == "PASS"
    report_dir = tmp_path / "report"
    result = run_report(fixtures, trial, report_dir, tmp_path / "missing-stages")
    assert result["status"] == "DIAGNOSTIC"
    try:
        publish_validation(report_dir, tmp_path / "published", fixtures, trial, tmp_path / "missing-stages")
        assert False, "diagnostic report must not publish"
    except ValueError as exc:
        assert "passing independently rebuilt Stage 08" in str(exc)


def test_controller_provenance_must_match_current_prior_stage_hashes():
    from benchmark.evidence.report import controller_upstream_provenance_matches

    prior = [
        {"path": "01-replay/replay.json", "status": "PASS", "sha256": "a" * 64, "schema_version": 1},
        {"path": "06-controller/summary.json", "status": "PASS", "sha256": "b" * 64, "schema_version": 1},
    ]
    controller = {"manifest": {"upstream_artifacts": [dict(prior[0])]}}
    assert controller_upstream_provenance_matches(prior, controller) is True
    controller["manifest"]["upstream_artifacts"][0]["sha256"] = "c" * 64
    assert controller_upstream_provenance_matches(prior, controller) is False


def test_controller_implementation_digest_is_required():
    import hashlib
    from pathlib import Path
    from benchmark.evidence.report import controller_implementation_matches

    root = Path(__file__).resolve().parents[1] / "benchmark/evidence"
    document = {"manifest": {"controller_implementation_sha256": hashlib.sha256((root / "controller.py").read_bytes()).hexdigest()}}
    assert controller_implementation_matches(document, root) is True
    document["manifest"]["controller_implementation_sha256"] = "0" * 64
    assert controller_implementation_matches(document, root) is False
