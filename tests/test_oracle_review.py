"""Independent probes for the local behavior evaluator and public mock boundary."""

import hashlib
import json
import subprocess
import sys
from collections import defaultdict
from contextlib import closing
from datetime import date
from itertools import groupby
from operator import itemgetter
from pathlib import Path

import pytest

from benchmark.evidence import hidden_patch_grader
from benchmark.evidence.oracle import LocalCandidate, SQLiteOracle, grade_candidate
from benchmark.evidence.trial import grade_patch_artifact, isolated_environment, run_coding_participant
from benchmark.evidence.verify import run_private_suite

TOOL = "get_demo_rework_summary"
WEEK = {"start_date": "2026-12-01", "end_date": "2026-12-07"}


def dataset():
    jobs = []
    for name, tail, charge, day, actual, planned in [
        ("r5", "B", "CC4", 8, 3, 0),
        ("r4", "A", "CC3", 4, 7, 1),
        ("r3", "B", "CC4", 1, 1, 0),
        ("r2", "A", "CC4", 5, 1.5, 1),
        ("r1", "B", "CC4", 7, 2.25, 0),
    ]:
        jobs.append(dict(job_id=name, aircraft_id=tail, charge_code=charge, title=name,
                         work_date="2026-12-%02d" % day, actual_hours=actual,
                         planned_hours=planned, discovery_job_id=None))
    return {
        "datasetId": "independent-public-check",
        "dataClassification": "synthetic-demo",
        "aircraft": [dict(aircraft_id=a, label=a) for a in "AB"],
        "jobs": jobs,
    }


def by_sorted_groups(jobs, args):
    """Filter ISO strings, then aggregate by contiguous aircraft groups."""
    rows = [r for r in jobs
            if r["charge_code"] == "CC4"
            and args.get("aircraft_id", r["aircraft_id"]) == r["aircraft_id"]
            and args.get("start_date", "") <= r["work_date"] <= args.get("end_date", "9999")]
    key = itemgetter("aircraft_id")
    groups = []
    for tail, group in groupby(sorted(rows, key=key), key):
        values = [j["actual_hours"] for j in group]
        groups.append(dict(aircraft_id=tail, total_actual_hours=sum(values), job_count=len(values)))
    return dict(total_actual_hours=sum(r["actual_hours"] for r in rows),
                job_count=len(rows), by_aircraft=groups,
                source_job_ids=sorted(r["job_id"] for r in rows),
                normalized_filters={"aircraft_id": None, "start_date": None, "end_date": None, **args})


def by_pages(jobs, args, defect=None):
    """Stream pages using calendar arithmetic and integer quarter-hour counters."""
    filters = {field: args.get(field) for field in ("aircraft_id", "start_date", "end_date")}
    low = date.fromisoformat(filters["start_date"]) if filters["start_date"] else date.min
    high = date.fromisoformat(filters["end_date"]) if filters["end_date"] else date.max
    counts = defaultdict(int)
    totals = defaultdict(int)
    ids = []
    for offset in range(0, len(jobs), 4):
        if defect == "pagination" and offset:
            break
        for job in jobs[offset:offset + 4]:
            day = date.fromisoformat(job["work_date"])
            if not low <= day <= high:
                continue
            if (defect == "lower" and day == low) or (defect == "upper" and day == high):
                continue
            tail = job["aircraft_id"]
            if filters["aircraft_id"] and filters["aircraft_id"] != tail:
                continue
            if defect == "predicate":
                if job["planned_hours"] != 0:
                    continue
            elif job["charge_code"] != "CC4":
                continue
            counts[tail] += 1
            totals[tail] += int(job["actual_hours"] * 4)
            ids.append(job["title"] if defect == "attribution" else job["job_id"])
    if defect == "grouping":
        totals["A"] += 1
        totals["B"] -= 1
    return dict(total_actual_hours=sum(totals.values()) / 4, job_count=len(ids),
                normalized_filters=filters, source_job_ids=sorted(ids),
                by_aircraft=[dict(aircraft_id=k, total_actual_hours=totals[k] / 4,
                                  job_count=counts[k]) for k in sorted(counts)])


def verdict(data, args, content):
    response = dict(tool=TOOL, arguments=args, status="complete", content=content,
                    dataset_id=data["datasetId"], data_classification=data["dataClassification"],
                    receipt=dict(receipt_id="r", process_run_id="local", externally_correlated=False))
    with closing(SQLiteOracle(data)) as oracle:
        return grade_candidate(oracle, TOOL, args, response)


@pytest.mark.parametrize("implementation", [by_sorted_groups, by_pages])
@pytest.mark.parametrize("args", [{}, WEEK, dict(WEEK, aircraft_id="A"),
                                  {"start_date": "2026-12-09"}, {"end_date": "2026-12-01"}])
def test_valid_alternatives(implementation, args):
    data = dataset()
    result = verdict(data, args, implementation(data["jobs"], args))
    assert result["grade"] == "complete_correct"


@pytest.mark.parametrize("defect", ["predicate", "lower", "upper", "pagination",
                                    "freshness", "grouping", "attribution"])
def test_mutants_rejected_for_intended_fields(defect):
    data = dataset()
    data["jobs"][-1]["title"] = "wrong-id"
    output = by_pages(data["jobs"], WEEK, defect)
    if defect == "freshness":
        data["jobs"][0]["work_date"] = "2026-12-03"
    result = verdict(data, WEEK, output)
    assert result["grade"] == "incorrect_complete"
    fields = {"grouping": ["by_aircraft"], "attribution": ["source_job_ids"]}
    assert result["differing_fields"] == fields.get(
        defect, ["by_aircraft", "job_count", "source_job_ids", "total_actual_hours"]
    )


@pytest.mark.parametrize("change", ["tool", "arguments", "receipt_id", "receipt_type", "correlation",
                                    "count", "group_count", "total"])
def test_rejects_bad_envelopes_and_type_confusion(change):
    data = dataset()
    args = {"end_date": "2026-12-01"}
    response = LocalCandidate(data).call(TOOL, args)
    if change == "tool":
        response["tool"] = "get_demo_job"
    elif change == "arguments":
        response["arguments"] = {}
    elif change == "receipt_id":
        response["receipt"]["receipt_id"] = ""
    elif change == "receipt_type":
        response["receipt"] = None
    elif change == "correlation":
        response["receipt"]["externally_correlated"] = "true"
    elif change == "count":
        response["content"]["job_count"] = True
    elif change == "group_count":
        response["content"]["by_aircraft"][0]["job_count"] = True
    elif change == "total":
        response["content"]["total_actual_hours"] = True
    with closing(SQLiteOracle(data)) as oracle:
        result = grade_candidate(oracle, TOOL, args, response)
    assert result["grade"] == "incorrect_complete"


@pytest.mark.parametrize("action", [{"tool": "", "arguments": {}},
                                    {"tool": TOOL + "_page", "arguments": {"page": 1}}])
def test_unusable_recovery(action):
    with closing(SQLiteOracle(dataset())) as oracle:
        decision = {"status": "incomplete", "next_action": action}
        assert not grade_candidate(oracle, TOOL, WEEK, decision)["passed"]


def test_error_code_alone_is_insufficient():
    with closing(SQLiteOracle(dataset())) as oracle:
        error = {"status": "error", "error": {"code": "unknown-aircraft"}}
        assert not grade_candidate(oracle, TOOL, {"aircraft_id": "missing"}, error)["passed"]


@pytest.mark.parametrize("expression", ["open('hidden_patch_grader.py')", "__import__('sys')",
                                        "records.__class__", "globals()", "sum.__self__"])
def test_restricted_patch_rejects_filesystem_and_introspection(expression):
    with pytest.raises(ValueError, match="disallowed"):
        hidden_patch_grader.validate_tree("def public_summary(records):\n    return " + expression)


def test_participant_process_can_read_public_grader_by_path(tmp_path):
    path = Path(hidden_patch_grader.__file__).resolve()
    script = tmp_path / "probe.py"
    script.write_text("import hashlib, sys\nprint(hashlib.sha256(open(sys.argv[1], 'rb').read()).hexdigest())\n")
    digest = subprocess.check_output([sys.executable, "-I", str(script), str(path)],
                                     cwd=tmp_path, env=isolated_environment(), text=True)
    assert digest.strip() == hashlib.sha256(path.read_bytes()).hexdigest()


def test_pinned_alternative_implementations():
    fixtures = Path(".kiro-validation/sources/ACP_test/reference")
    if not fixtures.exists():
        pytest.skip("materialize the pinned Stage 00 inputs for the five original cases")
    data = json.loads((fixtures / "demo_jobs.json").read_bytes())
    cases = json.loads((fixtures / "expected_results.json").read_bytes())["summaryCases"]
    for case in cases:
        args = case["arguments"]
        for implementation in (by_sorted_groups, by_pages):
            result = verdict(data, args, implementation(data["jobs"], args))
            assert result["grade"] == "complete_correct"


def test_reviewer_and_hidden_tests_must_see_same_patch():
    artifact = run_coding_participant({"arm": "active-controller"})
    artifact["patch"]["unified_diff"] = "+# public_summary source_ids\n"
    grade = grade_patch_artifact(artifact)
    assert not (grade["hidden_tests_pass"] and grade["review"] == "accept")


def test_private_suite_rejects_empty_case_list(tmp_path):
    path = tmp_path / "private.json"
    path.write_text(json.dumps({"suite_version": "v1", "generator_version": "v1", "cases": []}))
    with pytest.raises(ValueError, match="nonempty"):
        run_private_suite(path, dataset(), [])


def test_private_suite_binding_and_recovery_accounting(tmp_path):
    data = dataset()
    path = tmp_path / "private.json"
    private = {"case_id": "opaque", "tool": TOOL, "candidate_result": LocalCandidate(data).call(TOOL, {})}
    suite = {"suite_version": "s", "generator_version": "g", "cases": [private]}
    path.write_text(json.dumps(suite))
    with pytest.raises(ValueError, match="duplicate"):
        run_private_suite(path, data, ["opaque"])
    good = run_private_suite(path, data, [])
    assert good["suite_sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert good["status"] == "PASS"
    assert "opaque" not in json.dumps(good)
    private["candidate_result"] = {
        "status": "incomplete", "next_action": {"tool": TOOL + "_page", "arguments": {"page": 2}},
    }
    path.write_text(json.dumps(suite))
    recovery = run_private_suite(path, data, [])
    assert recovery["published"]["passed"] == 0
    assert recovery["published"]["categories"] == {"incomplete_requires_expansion": 1}
    assert recovery["status"] == "FAIL"
    assert recovery["suite_sha256"] != good["suite_sha256"]
    del suite["generator_version"]
    path.write_text(json.dumps(suite))
    with pytest.raises(ValueError, match="generator_version"):
        run_private_suite(path, data, [])


def test_candidate_does_not_use_evaluator_normalization(monkeypatch):
    def shared(*args):
        pytest.fail("the candidate invoked the evaluator's normalizer")
    monkeypatch.setattr(SQLiteOracle, "normalize_summary_arguments", shared)
    candidate = LocalCandidate(dataset())
    assert candidate.call(TOOL, WEEK)["status"] == "complete"
    assert candidate.call(TOOL, {"start_date": "2026-02-30"})["error"]["code"] == "invalid-date"
    assert candidate.call(TOOL, {"aircraft_id": "missing"})["error"]["code"] == "unknown-aircraft"


def test_missing_observation_does_not_count_as_mutant_detection(monkeypatch):
    from benchmark.evidence.verify import run_verify

    fixtures = Path(".kiro-validation/sources/ACP_test/reference")
    if not fixtures.exists():
        pytest.skip("materialize the pinned Stage 00 inputs for sensitivity tests")
    call = LocalCandidate.call

    def observation(candidate, tool, args):
        if candidate.predicate == "planned_zero" and any(
            j["charge_code"] == "CC4" and j["planned_hours"] != 0 for j in candidate.fixture["jobs"]
        ):
            return None
        return call(candidate, tool, args)

    monkeypatch.setattr(LocalCandidate, "call", observation)
    result = run_verify(fixtures)
    assert result["status"] == "FAIL"
    assert result["counts"]["missing_observations"] == 1
