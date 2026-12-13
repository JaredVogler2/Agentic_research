"""Public behavior suite and independent grading for evidence-preserving tools."""

import copy
import hashlib
import sqlite3
import json
from collections import Counter
from pathlib import Path

from .oracle import LocalCandidate, SQLiteOracle, fixture_digest, grade_candidate, load_fixture
from .preflight import ACP_REVISION, EXPECTED_BLOBS, git_blob_id

SUITE_VERSION = "public-oracle-v1"
WEEK = {"start_date": "2026-12-01", "end_date": "2026-12-07"}


def mutate_job(fixture, job_id, field, value):
    changed = copy.deepcopy(fixture)
    found = False
    for row in changed["jobs"]:
        if row["job_id"] == job_id:
            row[field] = value
            found = True
            break
    if not found:
        raise ValueError("unknown mutation job: %s" % job_id)
    return changed


def candidate_with_content(base_result, content):
    result = copy.deepcopy(base_result)
    result["content"] = content
    return result


def execute_case(case_id, fixture, tool, arguments, candidate_result):
    oracle = SQLiteOracle(fixture)
    try:
        verdict = grade_candidate(oracle, tool, arguments, candidate_result)
    finally:
        oracle.close()
    return {"case_id": case_id, "tool": tool, "arguments": arguments, "verdict": verdict}


def run_private_suite(path, base_fixture, public_ids):
    if path is None:
        return {
            "status": "NOT RUN",
            "reason": "no independently withheld suite supplied",
            "published": {"case_count": 0, "passed": None},
        }
    source = Path(path).read_bytes()
    digest = hashlib.sha256(source).hexdigest()
    suite = json.loads(source)
    cases = suite.get("cases") if isinstance(suite, dict) else None
    if not isinstance(cases, list) or not cases or not all(isinstance(case, dict) for case in cases):
        raise ValueError("private suite requires a nonempty array of cases")
    ids = [case.get("case_id") for case in cases]
    if any(not isinstance(case_id, str) or not case_id for case_id in ids):
        raise ValueError("private cases require opaque nonempty case_id")
    if len(ids) != len(set(ids)) or set(ids) & set(public_ids):
        raise ValueError("duplicate case IDs across private or public partitions")
    if any("candidate_result" not in case for case in cases):
        raise ValueError("private cases require a frozen candidate_result from the evaluated adapter")
    if not all(isinstance(suite.get(k), str) and suite[k].strip() for k in ("suite_version", "generator_version")):
        raise ValueError("private suites require nonempty suite_version and generator_version")
    categories = Counter()
    for case in cases:
        fixture = copy.deepcopy(base_fixture)
        for mutation in case.get("mutations", []):
            fixture = mutate_job(fixture, mutation["job_id"], mutation["field"], mutation["value"])
        arguments = case.get("arguments", {})
        if (case["tool"] not in ("list_demo_aircraft", "get_demo_job", "get_demo_rework_summary")
                or not isinstance(arguments, dict)):
            raise ValueError("private cases must use the public tool contract")
        record = execute_case(case["case_id"], fixture, case["tool"], arguments, case["candidate_result"])
        categories[record["verdict"]["grade"]] += 1
    # Count only completed answers and validated input errors as solved.
    solved = categories["complete_correct"] + categories["structured_input_error"]
    return {
        "status": "PASS" if solved == len(cases) else "FAIL",
        "suite_sha256": digest,
        "suite_version": suite.get("suite_version"),
        "generator_version": suite.get("generator_version"),
        "fixture_digest": fixture_digest(base_fixture),
        "published": {
            "case_count": len(cases),
            "passed": solved,
            "categories": dict(categories),
        },
    }


def run_verify(fixtures, private_suite=None):
    fixtures = Path(fixtures).resolve()
    fixture_path = fixtures / "demo_jobs.json"
    expected_path = fixtures / "expected_results.json"
    fingerprints = {
        "demo_jobs": git_blob_id(fixture_path.read_bytes()) if fixture_path.is_file() else None,
        "expected_results": git_blob_id(expected_path.read_bytes()) if expected_path.is_file() else None,
    }
    errors = []
    if fingerprints["demo_jobs"] != EXPECTED_BLOBS["demo_jobs.json"]:
        errors.append("demo_jobs.json fingerprint mismatch")
    if fingerprints["expected_results"] != EXPECTED_BLOBS["expected_results.json"]:
        errors.append("expected_results.json fingerprint mismatch")
    if errors:
        return {"schema_version": 1, "status": "FAIL", "errors": errors, "fingerprints": fingerprints}

    fixture = load_fixture(fixtures)
    expected_doc = json.loads(expected_path.read_text(encoding="utf-8"))
    candidate = LocalCandidate(fixture)
    public = []

    for summary_case in expected_doc["summaryCases"]:
        case_id = "public-summary-%s" % summary_case["caseId"]
        args = summary_case["arguments"]
        public.append(execute_case(case_id, fixture, "get_demo_rework_summary", args, candidate.call("get_demo_rework_summary", args)))
    public.append(execute_case("public-list-aircraft", fixture, "list_demo_aircraft", {}, candidate.call("list_demo_aircraft", {})))
    public.append(execute_case("public-job-J102-03", fixture, "get_demo_job", {"job_id": "J102-03"}, candidate.call("get_demo_job", {"job_id": "J102-03"})))

    invalid_cases = [
        ("public-error-unknown-job", "get_demo_job", {"job_id": "DOES-NOT-EXIST"}),
        ("public-error-unknown-aircraft", "get_demo_rework_summary", {"aircraft_id": "DEMO-999"}),
        ("public-error-reversed", "get_demo_rework_summary", {"start_date": "2026-12-08", "end_date": "2026-12-01"}),
        ("public-error-invalid-date", "get_demo_rework_summary", {"start_date": "2026-02-30"}),
    ]
    for case_id, tool, args in invalid_cases:
        public.append(execute_case(case_id, fixture, tool, args, candidate.call(tool, args)))

    mutants = []

    # Planned-hours mutant passes all published examples, then fails a metamorphic input.
    planned_original = LocalCandidate(fixture, predicate="planned_zero")
    original_verdicts = [
        execute_case("planned-original-%s" % case["caseId"], fixture, "get_demo_rework_summary", case["arguments"], planned_original.call("get_demo_rework_summary", case["arguments"]))
        for case in expected_doc["summaryCases"]
    ]
    planned_fixture = mutate_job(fixture, "J102-03", "planned_hours", 1)
    planned_mutant = LocalCandidate(planned_fixture, predicate="planned_zero")
    planned_failure = execute_case(
        "mutant-planned-hours", planned_fixture, "get_demo_rework_summary", WEEK,
        planned_mutant.call("get_demo_rework_summary", WEEK),
    )
    mutants.append({
        "mutant": "planned-hours-predicate",
        "passes_original_examples": all(item["verdict"]["passed"] for item in original_verdicts),
        "first_discriminating_case": planned_failure,
    })

    # Correct scalar, wrong attribution and aircraft membership.
    demo102_args = {"aircraft_id": "DEMO-102", **WEEK}
    correct_demo102 = candidate.call("get_demo_rework_summary", demo102_args)
    wrong_content = copy.deepcopy(correct_demo102["content"])
    wrong_content["source_job_ids"] = ["J101-02", "J103-03"]
    wrong_attribution = execute_case(
        "mutant-wrong-attribution", fixture, "get_demo_rework_summary", demo102_args,
        candidate_with_content(correct_demo102, wrong_content),
    )
    mutants.append({"mutant": "wrong-source-attribution", "first_discriminating_case": wrong_attribution})

    # Exclusive end bound.
    single_day = {"start_date": "2026-12-07", "end_date": "2026-12-07"}
    exclusive = LocalCandidate(fixture, inclusive_end=False)
    exclusive_failure = execute_case(
        "mutant-exclusive-upper-bound", fixture, "get_demo_rework_summary", single_day,
        exclusive.call("get_demo_rework_summary", single_day),
    )
    mutants.append({"mutant": "exclusive-upper-bound", "first_discriminating_case": exclusive_failure})

    # Stale grouping with unchanged total and IDs.
    transfer_fixture = mutate_job(fixture, "J101-02", "actual_hours", 2.25)
    transfer_fixture = mutate_job(transfer_fixture, "J102-02", "actual_hours", 4.25)
    stale_groups = candidate.call("get_demo_rework_summary", WEEK)
    stale_group_failure = execute_case(
        "mutant-stale-aircraft-groups", transfer_fixture, "get_demo_rework_summary", WEEK, stale_groups
    )
    mutants.append({"mutant": "stale-aircraft-breakdown", "first_discriminating_case": stale_group_failure})

    # Newly eligible row while prior rows stay unchanged.
    entrant_fixture = mutate_job(fixture, "J101-04", "work_date", "2026-12-04")
    cached_week = candidate.call("get_demo_rework_summary", WEEK)
    entrant_failure = execute_case(
        "mutant-newly-eligible-row", entrant_fixture, "get_demo_rework_summary", WEEK, cached_week
    )
    mutants.append({"mutant": "cached-old-row-set", "first_discriminating_case": entrant_failure})

    # Page one falsely complete, followed by proper recovery when page two is unavailable.
    page_one_fixture = copy.deepcopy(fixture)
    page_one_fixture["jobs"] = [row for row in page_one_fixture["jobs"] if row["job_id"] != "J103-03"]
    page_one_candidate = LocalCandidate(page_one_fixture).call("get_demo_rework_summary", WEEK)
    page_failure = execute_case(
        "mutant-page-one-complete", fixture, "get_demo_rework_summary", WEEK, page_one_candidate
    )
    incomplete = {
        "status": "incomplete",
        "tool": "get_demo_rework_summary",
        "arguments": WEEK,
        "next_action": {"tool": "get_demo_rework_summary_page", "arguments": {"page": 2}},
    }
    recovery = execute_case(
        "recovery-page-two-unavailable", fixture, "get_demo_rework_summary", WEEK, incomplete
    )
    mutants.append({"mutant": "page-one-false-complete", "first_discriminating_case": page_failure, "recovery_case": recovery})

    # Irrelevant transformation and row order controls.
    irrelevant_fixture = mutate_job(fixture, "J101-01", "actual_hours", 11.25)
    irrelevant_fixture["jobs"] = list(reversed(irrelevant_fixture["jobs"]))
    controls = [
        execute_case(
            "control-irrelevant-change-reorder", irrelevant_fixture, "get_demo_rework_summary", {},
            LocalCandidate(irrelevant_fixture).call("get_demo_rework_summary", {}),
        ),
        execute_case(
            "control-unchanged", fixture, "get_demo_rework_summary", {},
            candidate.call("get_demo_rework_summary", {}),
        ),
        execute_case(
            "control-empty-window", fixture, "get_demo_rework_summary",
            {"start_date": "2027-01-01", "end_date": "2027-01-07"},
            candidate.call("get_demo_rework_summary", {"start_date": "2027-01-01", "end_date": "2027-01-07"}),
        ),
    ]

    public_ids = [record["case_id"] for record in public + controls + original_verdicts + [recovery]]
    public_ids.extend(item["first_discriminating_case"]["case_id"] for item in mutants)
    mock_case = execute_case(
        "mock-heldout-001", irrelevant_fixture, "get_demo_rework_summary", WEEK,
        LocalCandidate(irrelevant_fixture).call("get_demo_rework_summary", WEEK),
    )
    mock_heldout = {
        "status": "PASS" if mock_case["verdict"]["passed"] else "FAIL",
        "suite_version": "public-boundary-dry-run-v1",
        "case_count": 1,
        "aggregate": {"passed": int(mock_case["verdict"]["passed"]), "failed": int(not mock_case["verdict"]["passed"])},
    }

    try:
        held_out = run_private_suite(private_suite, fixture, public_ids + ["mock-heldout-001"])
    except (OSError, ValueError, TypeError, KeyError, OverflowError, sqlite3.Error):
        held_out = {"status": "FAIL", "reason": "invalid private suite", "published": {"case_count": None, "passed": None}}

    public_pass = all(
        record["verdict"]["grade"] == (
            "structured_input_error" if record["case_id"].startswith("public-error-") else "complete_correct"
        ) for record in public
    )
    # A missing result or a bad envelope provides no evidence of semantic sensitivity.
    changed_summary = ["by_aircraft", "job_count", "source_job_ids", "total_actual_hours"]
    fields = {
        "wrong-source-attribution": ["source_job_ids"],
        "stale-aircraft-breakdown": ["by_aircraft"],
    }
    discriminators = [item["first_discriminating_case"] for item in mutants]
    for item, failure in zip(mutants, discriminators):
        verdict = failure["verdict"]
        item["detected_as_intended"] = (
            verdict["grade"] == "incorrect_complete"
            and verdict["differing_fields"] == fields.get(item["mutant"], changed_summary)
            and all(v for k, v in verdict["metadata_checks"].items() if k != "receipt_externally_correlated")
        )
    mutants_rejected = all(item["detected_as_intended"] for item in mutants)
    observations = public + controls + original_verdicts + discriminators + [recovery, mock_case]
    recovery_pass = recovery["verdict"]["passed"] and recovery["verdict"]["grade"] == "incomplete_requires_expansion"
    controls_pass = all(
        record["verdict"]["grade"] == "complete_correct" for record in controls + original_verdicts + [mock_case]
    )
    public_counts = Counter(record["verdict"]["grade"] for record in public)
    mutant_counts = Counter(item["first_discriminating_case"]["verdict"]["grade"] for item in mutants)
    status = "PASS" if public_pass and mutants_rejected and recovery_pass and controls_pass and mock_heldout["status"] == "PASS" and held_out["status"] in {"PASS", "NOT RUN"} else "FAIL"

    return {
        "schema_version": 1,
        "suite_version": SUITE_VERSION,
        "status": status,
        "source_revision": ACP_REVISION,
        "implementation_digests": {
            "verify": __import__("hashlib").sha256(Path(__file__).read_bytes()).hexdigest(),
            "oracle": __import__("hashlib").sha256(Path(__file__).with_name("oracle.py").read_bytes()).hexdigest(),
        },
        "fixture_digest": fixture_digest(fixture),
        "fingerprints": fingerprints,
        "candidate_boundary": "LocalCandidate.call(tool, arguments) -> result object",
        "evaluator_boundary": "SQLiteOracle.evaluate(tool, arguments) -> semantic content or OracleInputError",
        "grade_vocabulary": ["complete_correct", "incorrect_complete", "structured_input_error", "incomplete_requires_expansion", "unavailable"],
        "public_cases": public,
        "mutant_sensitivity": mutants,
        "controls": controls,
        "mock_held_out": mock_heldout,
        "held_out": held_out,
        "counts": {
            "public_total": len(public),
            "public_grades": dict(public_counts),
            "mutants_total": len(mutants),
            "mutant_first_case_grades": dict(mutant_counts),
            "proper_recoveries": int(recovery_pass),
            "controls_total": len(controls),
            "controls_passed": sum(record["verdict"]["grade"] == "complete_correct" for record in controls),
            "missing_observations": sum(record["verdict"]["grade"] == "unavailable" for record in observations),
            "held_out_not_run": int(held_out["status"] == "NOT RUN"),
        },
        "private_suite_format": {
            "suite_version": "opaque string",
            "generator_version": "opaque string",
            "cases": [{
                "case_id": "opaque unique ID",
                "tool": "one of the three public tool names",
                "arguments": {},
                "candidate_result": "frozen output captured from the candidate adapter under evaluation",
                "mutations": [{"job_id": "fixture job", "field": "contract field", "value": "new JSON value"}],
            }],
        },
        "errors": errors,
    }


def write_verify(result, out):
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    path = out / "verify.json"
    path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path
