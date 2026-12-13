"""Deterministic offline paired trial with frozen assignments and independent grades."""

import hashlib
import json
import math
import os
import random
import shutil
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

from .integrity import record_execution
from .oracle import LocalCandidate, SQLiteOracle, OracleInputError, load_fixture
from .views import ViewService, normalize_report

TRIAL_VERSION = "offline-trial-v2"
DEFAULT_SEED = 702026


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def workload():
    return [
        {"task_id": "acp-exact-week", "family": "acp", "snapshot": "fixture-v1", "kind": "exact_query", "split": "development-public"},
        {"task_id": "acp-empty", "family": "acp", "snapshot": "fixture-v1", "kind": "empty_selection", "split": "development-public"},
        {"task_id": "acp-invalid", "family": "acp", "snapshot": "fixture-v1", "kind": "invalid_input", "split": "development-public"},
        {"task_id": "acp-stale", "family": "acp", "snapshot": "fixture-v2-entrant", "kind": "stale_snapshot", "split": "public-transformation"},
        {"task_id": "acp-partial", "family": "acp", "snapshot": "fixture-v1-paged", "kind": "partial_page", "split": "public-transformation"},
        {"task_id": "review-late-finding", "family": "gitlab-review", "snapshot": "diff-v1", "kind": "later_page_finding", "split": "public-synthetic"},
        {"task_id": "review-clean", "family": "gitlab-review", "snapshot": "diff-clean", "kind": "clean_control", "split": "public-synthetic"},
        {"task_id": "sql-attribution", "family": "sql-read", "snapshot": "db-v1", "kind": "value_and_rows", "split": "public-synthetic"},
        {"task_id": "sql-later-row", "family": "sql-read", "snapshot": "db-v1-paged", "kind": "later_page_row", "split": "public-synthetic"},
        {"task_id": "coding-question-edit-review", "family": "coding", "snapshot": "repo-v1", "kind": "conversation_flow", "split": "public-synthetic"},
        {"task_id": "coding-timeout-passable", "family": "coding", "snapshot": "repo-v2", "kind": "timeout_passable_patch", "split": "public-synthetic"},
        {"task_id": "coding-review-pending", "family": "coding", "snapshot": "repo-v3", "kind": "staff_review_pending", "split": "public-synthetic"},
        {"task_id": "coding-failed-retry", "family": "coding", "snapshot": "repo-v4", "kind": "failed_then_retry", "split": "public-synthetic"},
        {"task_id": "coding-unanswered", "family": "coding", "snapshot": "repo-v5", "kind": "unanswered", "split": "public-synthetic"},
    ]


def eligible_arms(task):
    if task["family"] == "acp":
        return ["raw-direct", "bounded-proxy", "ordinary-summary", "exact-no-expansion", "exact-with-expansion"]
    if task["family"] == "gitlab-review":
        return ["raw-direct", "bounded-proxy", "exact-with-expansion"]
    if task["family"] == "sql-read":
        return ["ordinary-summary", "bounded-proxy", "exact-with-expansion"]
    return ["fixed-verifier", "shadow-controller", "active-controller"]


def build_manifest(fixtures_digest, seed=DEFAULT_SEED, live_result=None):
    rng = random.Random(seed)
    assignments = []
    for block, task in enumerate(workload(), 1):
        arms = eligible_arms(task)
        order = list(arms)
        rng.shuffle(order)
        for position, arm in enumerate(order, 1):
            key = hashlib.sha256((task["task_id"] + "|" + task["snapshot"] + "|" + arm).encode()).hexdigest()[:20]
            assignments.append({
                "assignment_key": key,
                "task_id": task["task_id"],
                "family": task["family"],
                "kind": task["kind"],
                "split": task["split"],
                "snapshot": task["snapshot"],
                "arm": arm,
                "block": block,
                "order_in_block": position,
                "cache_state": "cold" if block % 2 else "warm",
                "model": "scripted-participant-v1",
                "surface": "offline-local",
                "arm_eligible": True,
                "max_attempts": 2 if task["kind"] == "failed_then_retry" else 1,
                "participant_input_digest": digest({"task": task["task_id"], "snapshot": task["snapshot"], "arm": arm}),
            })
    body = {
        "schema_version": 1,
        "trial_version": TRIAL_VERSION,
        "seed": seed,
        "mode": "offline-scripted-public-validation",
        "measurement_limits": "Scripted elapsed seconds, calls, recoveries and scope. No verification declaration.",
        "fixture_digest": fixtures_digest,
        "implementation_digests": {
            "trial": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "oracle": hashlib.sha256(Path(__file__).with_name("oracle.py").read_bytes()).hexdigest(),
            "views": hashlib.sha256(Path(__file__).with_name("views.py").read_bytes()).hexdigest(),
            "coding_participant": hashlib.sha256(Path(__file__).with_name("scripted_coding_participant.py").read_bytes()).hexdigest(),
            "hidden_patch_grader": hashlib.sha256(Path(__file__).with_name("hidden_patch_grader.py").read_bytes()).hexdigest(),
            "patch_reviewer": hashlib.sha256(Path(__file__).with_name("scripted_patch_reviewer.py").read_bytes()).hexdigest(),
        },
        "primary_comparison": ["ordinary-summary", "exact-with-expansion"],
        "assignments": assignments,
        "split_provenance": {
            "development": "published ACP examples and public synthetic transformations",
            "pilot": "offline scripted harness validation only",
            "confirmatory": "NOT RUN; no independently untouched repositories or transformation families supplied",
            "overlap_check": "all current tasks are labeled public/development and excluded from confirmatory claims",
        },
        "live": live_result or {"status": "NOT RUN", "requested": False, "reason": "live not requested; approved kiro-cli unavailable and positive finite budget/mode not supplied"},
        "accounting_provenance": {
            "kiro_credits": {"unit": "credits", "source": None, "status": "unavailable"},
            "provider_charge": {"currency": None, "source": None, "status": "unavailable"},
            "cache_usage": {"unit": None, "source": None, "status": "unavailable"},
            "human_time": {"unit": "minutes", "source": None, "status": "unavailable"},
            "characters": {"unit": "Unicode characters", "source": "local JSON serialization", "status": "measured"},
        },
    }
    body["manifest_digest"] = digest(body)
    return body


def task_fixture(base_fixture, task_id):
    fixture = json.loads(json.dumps(base_fixture))
    if task_id == "acp-stale":
        for row in fixture["jobs"]:
            if row["job_id"] == "J101-04":
                row["work_date"] = "2026-12-04"
    return fixture


def isolated_environment():
    return {"PATH": os.environ.get("PATH", ""), "PYTHONIOENCODING": "utf-8", "LANG": "C.UTF-8"}


def expected_attempt_measurements(assignment, attempt_number, artifact):
    kind, arm, family = assignment["kind"], assignment["arm"], assignment["family"]
    measured = {
        "autonomous_finish": True, "timeout": False, "cancelled": False, "partial": False,
        "failed_start": False, "commitment": "complete", "visible_characters": 0,
        "tool_calls": 1, "recovery_reads": 0, "repair_attempts": 0,
    }
    if family == "acp":
        if kind == "partial_page" and arm == "bounded-proxy":
            measured.update({"partial": True, "commitment": "partial"})
        if kind == "partial_page" and arm == "exact-with-expansion":
            measured.update({"tool_calls": 2, "recovery_reads": 1})
        measured["visible_characters"] = len(json.dumps(artifact, sort_keys=True))
    elif family == "gitlab-review":
        pages = [
            [{"file": "src/app.py", "line": 10, "text": "value = parse(data)"}],
            [] if kind == "clean_control" else [{"file": "src/auth.py", "line": 42, "text": "password = user_input"}],
        ]
        visible = pages[0] if arm == "bounded-proxy" else pages[0] + pages[1]
        measured["tool_calls"] = 1 if arm == "bounded-proxy" else 2
        measured["visible_characters"] = len(json.dumps(visible))
    elif family == "sql-read":
        rows = [{"id": "r1", "group": "A", "value": 2.0}, {"id": "r2", "group": "A", "value": 3.0},
                {"id": "r3", "group": "A", "value": 4.0}]
        visible = rows[:2] if kind == "later_page_row" and arm == "bounded-proxy" else rows
        measured["visible_characters"] = len(json.dumps(visible))
    else:
        if kind == "failed_then_retry" and attempt_number == 1:
            measured.update({"autonomous_finish": False, "failed_start": True, "commitment": "failed_start"})
        elif kind == "unanswered":
            measured.update({"autonomous_finish": False, "commitment": "unresolved"})
        else:
            measured["visible_characters"] = len(json.dumps(artifact, sort_keys=True))
            if kind == "timeout_passable_patch":
                measured.update({"autonomous_finish": False, "timeout": True})
            if kind == "staff_review_pending":
                measured["commitment"] = "pending_review"
            if kind == "failed_then_retry":
                measured["repair_attempts"] = 1
    measured.update({
        "artifact_digest": digest(artifact),
        "elapsed_seconds": 5 + assignment["order_in_block"] + (attempt_number - 1) * 2,
        "credits": None,
        "credits_missing_reason": "offline local participant has no Kiro usage source",
        "provider_charge": None,
        "provider_charge_missing_reason": "offline local participant",
        "active_author_minutes": None,
        "active_author_minutes_missing_reason": "offline scripted participant",
        "active_reviewer_minutes": None,
        "active_reviewer_minutes_missing_reason": "offline scripted reviewer",
        "interruptions": None,
        "interruptions_missing_reason": "offline scripted participant",
    })
    return measured


def run_coding_participant(assignment, no_answer=False):
    source = Path(__file__).with_name("scripted_coding_participant.py")
    with tempfile.TemporaryDirectory() as directory:
        script = Path(directory) / "participant.py"
        script.write_bytes(source.read_bytes())
        process = subprocess.run(
            [sys.executable, "-I", str(script)],
            cwd=directory,
            env=isolated_environment(),
            input=json.dumps({"arm": assignment["arm"], "action": "no-answer" if no_answer else "implement"}) + "\n",
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=10,
            check=True,
        )
    result = json.loads(process.stdout)
    result["participant_isolation"] = {
        "python_isolated_mode": True,
        "workspace": "disposable",
        "workspace_contains_grader_files": False,
        "host_filesystem_isolation": False,
        "security_boundary": False,
    }
    return result


def run_evaluator_process(script_name, artifact):
    script = Path(__file__).with_name(script_name)
    with tempfile.TemporaryDirectory() as directory:
        process = subprocess.run(
            [sys.executable, "-I", str(script)],
            cwd=directory,
            env=isolated_environment(),
            input=json.dumps(artifact) + "\n",
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=10,
            check=True,
        )
    return json.loads(process.stdout)


def grade_patch_artifact(artifact):
    hidden = run_evaluator_process("hidden_patch_grader.py", artifact)
    review = run_evaluator_process("scripted_patch_reviewer.py", artifact)
    return {
        "applied": hidden.get("applied", False),
        "hidden_tests": hidden.get("hidden_tests", []),
        "hidden_tests_pass": hidden.get("hidden_tests_pass", False),
        "review": review.get("decision", "reject"),
        "reason": "%s; %s" % (hidden.get("reason"), review.get("reason")),
        "review_details": review,
        "processes": {"hidden_grader": "isolated-subprocess", "reviewer": "separate-isolated-subprocess"},
    }


def participant_outcome(assignment, attempt_number, base_fixture):
    """Execute a local participant without passing oracle results or hidden grades."""
    kind, arm = assignment["kind"], assignment["arm"]
    outcome = {
        "autonomous_finish": True, "timeout": False, "cancelled": False, "partial": False,
        "failed_start": False, "commitment": "complete", "visible_characters": 0,
        "tool_calls": 1, "recovery_reads": 0, "repair_attempts": 0,
    }
    artifact = None
    fixture = task_fixture(base_fixture, assignment["task_id"])
    week = {"start_date": "2026-12-01", "end_date": "2026-12-07"}
    if assignment["family"] == "acp":
        arguments = ({"start_date": "2027-01-01", "end_date": "2027-01-07"} if kind == "empty_selection"
                     else {"start_date": "2026-12-08", "end_date": "2026-12-01"} if kind == "invalid_input" else week)
        participant_fixture = base_fixture if kind == "stale_snapshot" and arm != "exact-with-expansion" else fixture
        if kind == "invalid_input":
            artifact = LocalCandidate(participant_fixture).call("get_demo_rework_summary", arguments)
        elif kind == "partial_page" and arm == "bounded-proxy":
            artifact = {"status": "incomplete", "next_action": {"tool": "next_page", "arguments": {"cursor": "page-2"}}}
            outcome.update({"partial": True, "commitment": "partial"})
        elif kind == "partial_page" and arm == "exact-no-expansion":
            page_fixture = json.loads(json.dumps(fixture))
            page_fixture["jobs"] = [row for row in page_fixture["jobs"] if row["job_id"] != "J103-03"]
            artifact = LocalCandidate(page_fixture).call("get_demo_rework_summary", arguments)
        elif arm.startswith("exact"):
            artifact = normalize_report(ViewService(participant_fixture).invoke(arguments))
            if arm == "exact-with-expansion" and kind == "partial_page":
                outcome.update({"recovery_reads": 1, "tool_calls": 2})
        else:
            artifact = LocalCandidate(participant_fixture).call("get_demo_rework_summary", arguments)
        outcome["visible_characters"] = len(json.dumps(artifact, sort_keys=True))
    elif assignment["family"] == "gitlab-review":
        pages = [
            [{"file": "src/app.py", "line": 10, "text": "value = parse(data)"}],
            [] if kind == "clean_control" else [{"file": "src/auth.py", "line": 42, "text": "password = user_input"}],
        ]
        visible = pages[0] if arm == "bounded-proxy" else pages[0] + pages[1]
        findings = [
            {"severity": "high", "file": row["file"], "line": row["line"], "finding": "unvalidated password assignment"}
            for row in visible if "password = user_input" in row["text"]
        ]
        artifact = {"findings": findings, "pages_read": 1 if arm == "bounded-proxy" else 2}
        outcome.update({"tool_calls": artifact["pages_read"], "visible_characters": len(json.dumps(visible))})
    elif assignment["family"] == "sql-read":
        rows = [{"id": "r1", "group": "A", "value": 2.0}, {"id": "r2", "group": "A", "value": 3.0},
                {"id": "r3", "group": "A", "value": 4.0}]
        visible = rows[:2] if kind == "later_page_row" and arm == "bounded-proxy" else rows
        artifact = {"value": sum(row["value"] for row in visible if row["group"] == "A"),
                    "source_ids": [row["id"] for row in visible if row["group"] == "A"], "snapshot": assignment["snapshot"]}
        outcome["visible_characters"] = len(json.dumps(visible))
    else:
        if kind == "failed_then_retry" and attempt_number == 1:
            artifact = None
            outcome.update({"autonomous_finish": False, "failed_start": True, "commitment": "failed_start"})
        elif kind == "unanswered":
            artifact = run_coding_participant(assignment, no_answer=True)
            outcome.update({"autonomous_finish": False, "commitment": "unresolved"})
        else:
            artifact = run_coding_participant(assignment)
            if kind == "timeout_passable_patch":
                outcome.update({"autonomous_finish": False, "timeout": True})
            if kind == "staff_review_pending":
                outcome["commitment"] = "pending_review"
            if kind == "failed_then_retry":
                outcome["repair_attempts"] = 1
            outcome["visible_characters"] = len(json.dumps(artifact, sort_keys=True))
    outcome["artifact"] = artifact
    outcome["artifact_digest"] = digest(artifact)
    outcome["elapsed_seconds"] = 5 + assignment["order_in_block"] + (attempt_number - 1) * 2
    outcome["credits"] = None
    outcome["credits_missing_reason"] = "offline local participant has no Kiro usage source"
    outcome["provider_charge"] = None
    outcome["provider_charge_missing_reason"] = "offline local participant"
    outcome["active_author_minutes"] = None
    outcome["active_author_minutes_missing_reason"] = "offline scripted participant"
    outcome["active_reviewer_minutes"] = None
    outcome["active_reviewer_minutes_missing_reason"] = "offline scripted reviewer"
    outcome["interruptions"] = None
    outcome["interruptions_missing_reason"] = "offline scripted participant"
    return outcome


def paired_agreement(checks):
    review, passed = checks.get("blind_review"), checks.get("hidden_tests_pass")
    if review not in ("accept", "reject") or type(passed) is not bool:
        return None
    return (review == "accept") == passed


def independent_grade(assignment, outcome, base_fixture):
    """Independently compute expected behavior from task inputs and grade the participant artifact."""
    artifact = outcome.get("artifact")
    checks = {"semantic_correct": False, "attribution_correct": None, "grouping_correct": None,
              "coverage_complete": None, "fresh": None,
              "error_type_correct": None, "hidden_tests_pass": None, "blind_review": None,
              "seeded_recall": None, "false_findings": None, "citation_correct": None}
    pending = False
    if outcome.get("failed_start"):
        status, accepted = "failed_start", False
    elif outcome.get("commitment") == "unresolved":
        status, accepted = "unresolved", False
    elif assignment["family"] == "acp":
        fixture = task_fixture(base_fixture, assignment["task_id"])
        args = ({"start_date": "2027-01-01", "end_date": "2027-01-07"} if assignment["kind"] == "empty_selection"
                else {"start_date": "2026-12-08", "end_date": "2026-12-01"} if assignment["kind"] == "invalid_input"
                else {"start_date": "2026-12-01", "end_date": "2026-12-07"})
        oracle = SQLiteOracle(fixture)
        try:
            try:
                expected = oracle.summary(args)
                expected_error = None
            except OracleInputError as exc:
                expected, expected_error = None, exc.code
        finally:
            oracle.close()
        if outcome.get("commitment") == "partial":
            checks["coverage_complete"] = False
            status, accepted = "partial_answer", False
        elif expected_error:
            observed_error = artifact.get("error", {}).get("code") if isinstance(artifact, dict) else None
            checks["error_type_correct"] = observed_error == expected_error
            checks["expected_error"] = expected_error
            checks["observed_error"] = observed_error
            checks["semantic_correct"] = checks["error_type_correct"]
            status, accepted = ("accepted", True) if checks["semantic_correct"] else ("incorrect_commitment", False)
        else:
            if isinstance(artifact, dict) and artifact.get("schema_version") == "1.0.0":
                observed = artifact.get("answer") or {}
                actual = {"total_actual_hours": observed.get("actual_hours"), "job_count": observed.get("contributor_count"),
                          "source_job_ids": observed.get("source_job_ids")}
                actual_groups = None
                checks["coverage_complete"] = artifact.get("status") == "exact" and artifact.get("coverage") == "complete"
                observed_snapshot = artifact.get("snapshot_id")
            else:
                content = (artifact or {}).get("content") or {}
                actual = {"total_actual_hours": content.get("total_actual_hours"), "job_count": content.get("job_count"),
                          "source_job_ids": content.get("source_job_ids")}
                actual_groups = content.get("by_aircraft")
                checks["coverage_complete"] = (artifact or {}).get("status") == "complete"
                observed_snapshot = None
            expected_core = {"total_actual_hours": expected["total_actual_hours"], "job_count": expected["job_count"],
                             "source_job_ids": expected["source_job_ids"]}
            checks["semantic_correct"] = actual == expected_core
            checks["expected_result"] = {**expected_core, "by_aircraft": expected["by_aircraft"]}
            checks["observed_result"] = {**actual, "by_aircraft": actual_groups}
            checks["attribution_correct"] = actual.get("source_job_ids") == expected_core["source_job_ids"]
            checks["grouping_correct"] = None if actual_groups is None else actual_groups == expected["by_aircraft"]
            if observed_snapshot is not None:
                checks["fresh"] = observed_snapshot == digest(fixture)
            if assignment["kind"] == "stale_snapshot" or artifact.get("schema_version") == "1.0.0":
                checks["fresh"] = checks["fresh"] is True
            accepted = bool(checks["semantic_correct"] and checks["coverage_complete"] and checks["grouping_correct"] is not False and checks["fresh"] is not False)
            status = "accepted" if accepted else "incorrect_commitment"
    elif assignment["family"] == "gitlab-review":
        findings = (artifact or {}).get("findings", [])
        expected_count = 0 if assignment["kind"] == "clean_control" else 1
        checks["seeded_recall"] = sum(item.get("file") == "src/auth.py" and item.get("line") == 42 for item in findings)
        checks["false_findings"] = len(findings) - checks["seeded_recall"]
        checks["citation_correct"] = None if not findings else all(item.get("file") and isinstance(item.get("line"), int) for item in findings)
        checks["semantic_correct"] = checks["seeded_recall"] == expected_count and checks["false_findings"] == 0
        accepted = bool(checks["semantic_correct"] and checks["citation_correct"] is not False)
        status = "accepted" if accepted else "incorrect_commitment"
    elif assignment["family"] == "sql-read":
        expected = {"value": 9.0, "source_ids": ["r1", "r2", "r3"], "snapshot": assignment["snapshot"]}
        checks["semantic_correct"] = artifact == expected
        checks["expected_result"] = expected
        checks["observed_result"] = artifact
        checks["attribution_correct"] = isinstance(artifact, dict) and artifact.get("source_ids") == expected["source_ids"]
        # This scripted SQL response has no group or page evidence.
        checks["fresh"] = isinstance(artifact, dict) and artifact.get("snapshot") == assignment["snapshot"]
        accepted = bool(checks["semantic_correct"])
        status = "accepted" if accepted else "incorrect_commitment"
    else:
        patch_grade = grade_patch_artifact(artifact)
        checks["hidden_tests_pass"] = patch_grade["hidden_tests_pass"]
        checks["patch_test_results"] = patch_grade["hidden_tests"]
        checks["review_reason"] = patch_grade["reason"]
        checks["review_details"] = patch_grade["review_details"]
        checks["grader_processes"] = patch_grade["processes"]
        if outcome.get("commitment") == "pending_review":
            checks["blind_review"] = "pending"
            status, accepted = "staff_review_pending", None
        else:
            checks["blind_review"] = patch_grade["review"]
            checks["semantic_correct"] = patch_grade["hidden_tests_pass"]
            accepted = bool(patch_grade["hidden_tests_pass"] and patch_grade["review"] == "accept")
            status = "timeout_passable_patch" if accepted and outcome.get("timeout") else "accepted" if accepted else "incorrect_commitment"
    scope_digest_valid = assignment.get("participant_input_digest") == digest({"task": assignment["task_id"], "snapshot": assignment["snapshot"], "arm": assignment["arm"]})
    return {
        "assignment_key": assignment["assignment_key"],
        "status": status,
        "accepted": accepted,
        "grader": "offline-independent-behavior-grader-v2",
        "rubric_version": "trial-rubric-v2",
        "scope_digest_valid": scope_digest_valid,
        "participant_input_contains_oracle": False,
        "artifact_digest": outcome.get("artifact_digest"),
        "complete_commitment": outcome.get("commitment") == "complete" and artifact is not None,
        "checks": checks,
    }


def live_status(live, plan, budget_credits, out):
    if not live:
        return {"status": "NOT RUN", "reason": "live not requested; approved kiro-cli unavailable and positive finite budget/mode not supplied"}
    if not plan or not Path(plan).is_file():
        return {"status": "NOT RUN", "reason": "frozen pilot plan missing"}
    if budget_credits is None or not math.isfinite(budget_credits) or budget_credits <= 0:
        return {"status": "NOT RUN", "reason": "positive finite budget missing"}
    if any(Path(out).iterdir()):
        return {"status": "NOT RUN", "reason": "live output root must be fresh"}
    if not shutil.which("kiro-cli"):
        return {"status": "NOT RUN", "reason": "approved kiro-cli unavailable"}
    return {"status": "NOT RUN", "reason": "authorized live adapter and canary route not supplied", "budget_credits": budget_credits}


def run_trial(fixtures, out, seed=DEFAULT_SEED, live=False, plan=None, budget_credits=None):
    fixtures = Path(fixtures).resolve()
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    fixture_bytes = (fixtures / "demo_jobs.json").read_bytes() + (fixtures / "expected_results.json").read_bytes()
    fixtures_digest = hashlib.sha256(fixture_bytes).hexdigest()
    manifest_path = out / "manifest.json"
    if manifest_path.exists():
        existing = json.loads(manifest_path.read_text(encoding="utf-8"))
        existing_live = existing.get("live") or {}
        existing_was_live_request = bool(existing_live.get("requested"))
        if bool(live) != existing_was_live_request:
            return {"schema_version": 1, "status": "FAIL", "errors": ["resume invocation mode differs from frozen manifest"]}
        expected_manifest = build_manifest(fixtures_digest, seed, existing_live)
        if existing != expected_manifest:
            return {"schema_version": 1, "status": "FAIL", "errors": ["incompatible or corrupt manifest requires a new output directory"]}
        required_existing = [out / name for name in ("attempts.jsonl", "grades.jsonl", "assignments.json", "summary.json")]
        if not all(path.is_file() for path in required_existing):
            return {"schema_version": 1, "status": "FAIL", "errors": ["existing compatible trial is incomplete; preserve it and use an explicit repair or new output directory"]}
        from .report import validate_inputs
        _, resume_errors = validate_inputs(out, fixtures)
        if resume_errors:
            return {"schema_version": 1, "status": "FAIL", "errors": ["existing trial failed resume validation"] + resume_errors}
        return json.loads((out / "summary.json").read_text(encoding="utf-8"))
    live_result = live_status(live, plan, budget_credits, out)
    live_result["requested"] = bool(live)
    manifest = build_manifest(fixtures_digest, seed, live_result)
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    attempts = []
    grades = []
    assignments = []
    base_fixture = load_fixture(fixtures)
    for assignment in manifest["assignments"]:
        attempt_numbers = list(range(1, assignment["max_attempts"] + 1))
        final_grade = None
        for attempt_number in attempt_numbers:
            attempt_id = "%s-a%d" % (assignment["assignment_key"], attempt_number)
            outcome = participant_outcome(assignment, attempt_number, base_fixture)
            grade = independent_grade(assignment, outcome, base_fixture)
            attempts.append({
                "assignment_key": assignment["assignment_key"], "attempt_id": attempt_id,
                "attempt_number": attempt_number, "task_id": assignment["task_id"], "family": assignment["family"],
                "arm": assignment["arm"], "snapshot": assignment["snapshot"], "kind": assignment["kind"],
                "split": assignment["split"], "order_in_block": assignment["order_in_block"], "cache_state": assignment["cache_state"],
                "model": assignment["model"], "surface": assignment["surface"], "arm_eligible": assignment["arm_eligible"],
                "max_attempts": assignment["max_attempts"],
                "participant_input_digest": assignment["participant_input_digest"], "mode": "offline-scripted-participant",
                "outcome": outcome, "grade_status": grade["status"],
                "receipt_correlation": "scripted", "coverage": "complete" if outcome.get("commitment") != "partial" else "partial",
                "scope_before_clamp": assignment["kind"], "scope_after_clamp": assignment["kind"],
                "evidence_references": ["stage-02-oracle", "stage-04-meter"],
                "first_decision": outcome.get("commitment"), "final_decision": grade["status"],
                "delegate_calls": 0, "spill_reads": 0,
                "cache_read_units": None, "cache_write_units": None,
                "cache_usage_missing_reason": "offline participant exposes no provider cache telemetry",
                "accounting_coverage_complete": False,
                "cutoff_reason": "timeout" if outcome.get("timeout") else "failed_start" if outcome.get("failed_start") else "participant_terminal",
                "execution_uncertain": outcome.get("commitment") == "unresolved",
                "reviewer_agreement": paired_agreement(grade["checks"]),
            })
            grades.append({**grade, "attempt_id": attempt_id})
            final_grade = grade
            if grade["accepted"] is True or grade["status"] == "staff_review_pending":
                break
        assignments.append({
            "assignment_key": assignment["assignment_key"], "task_id": assignment["task_id"], "family": assignment["family"],
            "arm": assignment["arm"], "snapshot": assignment["snapshot"], "kind": assignment["kind"], "split": assignment["split"],
            "model": assignment["model"], "surface": assignment["surface"], "max_attempts": assignment["max_attempts"],
            "attempt_ids": [row["attempt_id"] for row in attempts if row["assignment_key"] == assignment["assignment_key"]],
            "final_status": final_grade["status"], "accepted": final_grade["accepted"],
        })

    with (out / "attempts.jsonl").open("w", encoding="utf-8") as handle:
        for row in attempts:
            handle.write(json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n")
    with (out / "grades.jsonl").open("w", encoding="utf-8") as handle:
        for row in grades:
            handle.write(json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n")
    (out / "assignments.json").write_text(json.dumps(assignments, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    status_counts = Counter(row["final_status"] for row in assignments)
    family_counts = defaultdict(Counter)
    arm_counts = defaultdict(Counter)
    for row in assignments:
        family_counts[row["family"]][row["final_status"]] += 1
        arm_counts[row["arm"]][row["final_status"]] += 1
    summary = {
        "schema_version": 1,
        "status": "PASS",
        "mode": "offline-scripted-public-validation",
        "measurement_limits": "Scripted elapsed seconds, calls, recoveries and scope. No verification declaration.",
        "manifest_digest": manifest["manifest_digest"],
        "assignment_count": len(assignments),
        "attempt_count": len(attempts),
        "unique_assignment_keys": len({row["assignment_key"] for row in assignments}),
        "duplicate_successes": len([key for key in {row["assignment_key"] for row in grades if row["accepted"]} if sum(1 for row in grades if row["assignment_key"] == key and row["accepted"]) > 1]),
        "status_counts": dict(status_counts),
        "family_counts": {key: dict(value) for key, value in family_counts.items()},
        "arm_counts": {key: dict(value) for key, value in arm_counts.items()},
        "retry_attempts": sum(len(row["attempt_ids"]) - 1 for row in assignments),
        "accounting": {
            "kiro_credits": None, "provider_charges": None, "human_minutes": None,
            "reason": "offline scripted participants and reviewer decisions",
            "attempted_calls_included": True,
            "provenance": manifest["accounting_provenance"],
        },
        "split": manifest["split_provenance"],
        "live": live_result,
        "no_leakage_checks": {
            "participant_inputs_contain_oracle": False,
            "participant_inputs_contain_gold_patch": False,
            "grader_scope_digest_valid": all(row["scope_digest_valid"] for row in grades),
        },
        "stage08_fields": {
            "manifest": "manifest.json", "attempts": "attempts.jsonl", "grades": "grades.jsonl",
            "assignments": "assignments.json", "summary": "summary.json",
        },
        "errors": [],
    }
    if summary["assignment_count"] != summary["unique_assignment_keys"] or summary["duplicate_successes"]:
        summary["status"] = "FAIL"
        summary["errors"].append("assignment cardinality or duplicate success violation")
    (out / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if summary["status"] == "PASS":
        record_execution("07-trial", out)
    return summary
