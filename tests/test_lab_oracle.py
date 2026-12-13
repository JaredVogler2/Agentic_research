"""Stage 01 oracle: independent answers, field-level grading, mutants and the view adapter."""

import copy
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from benchmark.lab import candidates, families, oracle
from benchmark.lab.canonical import EvidenceError, loads
from benchmark.lab.stage import StageSpec, run_stage

ROOT = Path(__file__).resolve().parents[1]
PLAN_PATH = "docs/research/kiro-evidence-lab/plans/01-oracle.md"
TEXT = (ROOT / PLAN_PATH).read_text()
PLAN = loads(re.search(r"^```json\n(.*?)^```", TEXT, re.M | re.S).group(1))
CONTRACTS = {f: oracle.Contract.from_plan(f, d) for f, d in PLAN["contracts"].items()}
CASES = list(families.all_cases())
BY_ID = {c.case_id: c for c in CASES}


def answer(case):
    return oracle.oracle_for(CONTRACTS[case.family]).answer(case)


def verdict(family, case, function):
    status, output = oracle.run_candidate(function, case.participant, PLAN["timeout_seconds"])
    return oracle.grade(CONTRACTS[family], answer(case), status, output), output


def calendar(**choices):
    """The calendar case with the given (position, hours) per order W1 to W3."""
    wanted = [choices.get(name, ("before", 0)) for name in ("W1", "W2", "W3")]
    for case in CASES:
        if case.transformation == "calendar":
            rows = case.participant["delivery"]["rows"]
            got = [(families.POSITIONS[[families.interval(p, *families.CALENDAR) for p in families.POSITIONS]
                                       .index((r["start"], r["end"]))], r["hours"]) for r in rows]
            if got == wanted:
                return case
    raise LookupError(wanted)


def test_counts_partitions_and_participant_inputs_follow_the_frozen_plan():
    errors, metrics = oracle.check_partitions(CASES, PLAN)
    assert errors == [] and metrics["duplicates"] == 0 and metrics["cross_partition_record_overlap"] == 0
    assert metrics["participant_forbidden_values"] == 0
    for case in CASES:
        assert set(case.participant) == {"query", "delivery"}
        assert case.case_id not in json.dumps(case.participant)


def test_partition_checks_reject_duplicates_overlap_and_leaks():
    duplicate = CASES + [CASES[0]]
    errors, _ = oracle.check_partitions(duplicate, PLAN)
    assert any("counts differ" in e for e in errors) and any("duplicate" in e for e in errors)
    leaked = copy.deepcopy(CASES)
    target = next(i for i, c in enumerate(leaked) if c.transformation == "paging")
    case = leaked[target]
    leaked[target] = families.Case(case.family, case.transformation, case.index,
                                   dict(case.participant, structure={"mode": "missing_last"}), case.structure)
    assert any("evaluator-only" in e for e in oracle.check_partitions(leaked, PLAN)[0])
    shared = [c for c in CASES if c.transformation != "inserted"]
    calendar_case = next(c for c in CASES if c.transformation == "calendar")
    shared.append(families.Case("workorders", "inserted", 999, copy.deepcopy(calendar_case.participant)))
    assert any("shared across partitions" in e for e in oracle.check_partitions(shared, PLAN)[0])


def test_select_evaluation_rejects_empty_duplicated_overlapping_and_unknown():
    assert oracle.select_evaluation(PLAN, ["workorders.calendar", "renames"]) == ["renames", "workorders.calendar"]
    for names in ([], ["renames", "renames"], ["renames", "renames.literal"], ["nothing.here"]):
        with pytest.raises(EvidenceError):
            oracle.select_evaluation(PLAN, names)


def test_development_interface_never_returns_withheld_inputs():
    assert len(list(oracle.development_inputs(PLAN, "workorders", "calendar"))) == 1000
    for family, transformation in (("workorders", "paging"), ("renames", "renamed"), ("workorders", "nope")):
        with pytest.raises(PermissionError):
            list(oracle.development_inputs(PLAN, family, transformation))


@pytest.mark.parametrize("family", ["warehouse", "imports", "workorders", "renames"])
def test_both_correct_alternatives_pass_every_case(family):
    for case in (c for c in CASES if c.family == family):
        for label, function in candidates.CORRECT[family].items():
            result, _ = verdict(family, case, function)
            assert result.status == "pass", (label, case.case_id, result)


def test_public_controls_match_the_paper_reference_implementations():
    sys.path.insert(0, str(ROOT / "tests/review"))
    try:
        import import_transport
        import warehouse
    finally:
        sys.path.remove(str(ROOT / "tests/review"))
    house = [c for c in CASES if c.family == "warehouse"]
    for case, rows in zip(house, warehouse.states()):
        assert answer(case) == warehouse.answer(rows)
    for case in (c for c in CASES if c.family == "imports"):
        assert answer(case)["dependents"] == import_transport.workload(case.index)[1]


def test_date_inclusivity_ordering_ties_and_allocation_fail_for_their_fields():
    touching = calendar(W1=("start_touch", 2))
    result, _ = verdict("workorders", touching, candidates.MUTANTS["workorders"]["exclusive_start"])
    assert result.status == "fail" and "ids" in result.fields
    ending = calendar(W2=("end_touch", 2))
    result, _ = verdict("workorders", ending, candidates.MUTANTS["workorders"]["exclusive_end"])
    assert result.status == "fail" and "ids" in result.fields
    tie = calendar(W1=("inside", 2), W2=("inside", 2))
    result, _ = verdict("workorders", tie, candidates.MUTANTS["workorders"]["lead_tie_last"])
    assert result == oracle.Verdict("fail", ("lead",))
    assert answer(tie)["lead"] == "A" and answer(tie)["crews"] == {"A": 2, "B": 2}
    zero = calendar(W1=("inside", 0))
    assert answer(zero) == {"ids": ["W1"], "crews": {"A": 0}, "lead": "A"}
    result, _ = verdict("workorders", zero, candidates.MUTANTS["workorders"]["zero_hours_dropped"])
    assert result.status == "fail" and {"ids", "crews"} <= set(result.fields)
    empty = calendar()
    assert answer(empty) == {"ids": [], "crews": {}, "lead": None}
    inserted = next(c for c in CASES if c.transformation == "inserted")
    result, _ = verdict("workorders", inserted, candidates.MUTANTS["workorders"]["crew_by_position"])
    assert result.status == "fail" and "crews" in result.fields


def test_continuation_revision_and_error_envelopes():
    paging = [c for c in CASES if c.transformation == "paging"]
    by_mode = {c.structure["mode"]: c for c in paging[:4]}
    assert answer(by_mode["missing_last"]) == {"error": "incomplete_coverage"}
    assert answer(by_mode["mixed_revision"]) == {"error": "mixed_revision"}
    assert answer(by_mode["repeated_cursor"]) == {"error": "repeated_cursor"}
    result, _ = verdict("workorders", by_mode["complete"], candidates.MUTANTS["workorders"]["first_page_only"])
    assert result.status == "fail" and "ids" in result.fields
    result, _ = verdict("workorders", by_mode["mixed_revision"],
                        candidates.MUTANTS["workorders"]["mixed_revision_accepted"])
    assert result.status == "fail" and "error" in result.fields
    invalid = [c for c in CASES if c.transformation == "invalid"]
    assert [answer(c)["error"] for c in invalid[::10]] == ["duplicate_identity", "invalid_interval", "negative_hours"]
    result, _ = verdict("workorders", invalid[0], candidates.MUTANTS["workorders"]["duplicate_kept"])
    assert result.status == "fail" and "error" in result.fields


def test_cancelling_mutations_are_caught_by_identity_when_totals_match():
    case = calendar(W1=("start_touch", 2), W3=("after", 2))
    required = answer(case)
    result, output = verdict("workorders", case, candidates.MUTANTS["workorders"]["cancelling_pair"])
    assert output["crews"] == required["crews"] and output["ids"] != required["ids"]
    assert result.status == "fail" and "ids" in result.fields
    assert oracle.aggregate(output) == oracle.aggregate(required)
    shelf = next(c for c in CASES if c.family == "warehouse"
                 and [r["units"] for r in c.participant["delivery"]["rows"]] == [1, 0, 1, 0])
    result, output = verdict("warehouse", shelf, candidates.MUTANTS["warehouse"]["cancelling_pair"])
    assert output["zones"] == answer(shelf)["zones"] and result == oracle.Verdict("fail", ("ids",))


def test_alias_and_rename_semantics():
    aliases = [c for c in CASES if c.transformation == "aliases"]
    trap = next(c for c in aliases if "from pkg import d as base" in c.participant["delivery"]["files"]["pkg/e.py"]
                and c.participant["delivery"]["files"]["pkg/d.py"] == "")
    assert "e" not in answer(trap)["dependents"]
    result, _ = verdict("renames", trap, candidates.MUTANTS["renames"]["alias_name_resolution"])
    assert result.status == "fail" and "dependents" in result.fields
    stale = next(c for c in CASES if c.transformation == "renamed" and c.structure["unresolved"])
    assert answer(stale)["unresolved"] == stale.structure["unresolved"]
    for name in ("old_name_is_target", "unresolved_dropped"):
        result, _ = verdict("renames", stale, candidates.MUTANTS["renames"][name])
        assert result.status == "fail" and "unresolved" in result.fields


def test_crashes_timeouts_missing_and_invalid_are_failures_not_detections():
    contract = CONTRACTS["workorders"]
    required = {"ids": [], "crews": {}, "lead": None}
    assert oracle.grade(contract, required, "crash", None) == oracle.Verdict("crash")
    assert oracle.grade(contract, required, "timeout", None) == oracle.Verdict("timeout")
    assert oracle.grade(contract, required, "ok", {"ids": [], "crews": {}}) == oracle.Verdict("missing")
    assert oracle.grade(contract, required, "ok", {"ids": {1, 2}, "crews": {}, "lead": None}).status == "invalid"
    assert oracle.grade(contract, required, "ok", [1]).status == "invalid"
    assert oracle.grade(contract, required, "ok", {"ids": [], "crews": {}, "lead": float("nan")}).status == "invalid"

    def sleeper(_):
        import time
        time.sleep(3)

    def swallow(_):
        try:
            import time
            time.sleep(3)
        except Exception:  # noqa: BLE001 - the timeout must not be swallowable
            return required
    assert oracle.run_candidate(sleeper, {}, 0.05) == ("timeout", None)
    assert oracle.run_candidate(swallow, {}, 0.05) == ("timeout", None)
    assert oracle.run_candidate(lambda _: 1 / 0, {}, 1)[0] == "crash"


def test_candidates_cannot_mutate_evaluator_inputs():
    case = calendar(W1=("inside", 2))
    before = json.dumps(case.participant, sort_keys=True)
    oracle.run_candidate(lambda inp: inp["delivery"]["rows"].clear(), case.participant, 1)
    assert json.dumps(case.participant, sort_keys=True) == before


def test_equal_views_ignore_key_order_but_not_array_order():
    contract = CONTRACTS["warehouse"]
    required = {"ids": ["0", "2"], "zones": {"east": 3}}
    assert oracle.grade(contract, required, "ok", {"zones": {"east": 3}, "ids": ["0", "2"]}).status == "pass"
    assert oracle.grade(contract, required, "ok", {"zones": {"east": 3}, "ids": ["2", "0"]}).fields == ("ids",)
    adapter = oracle.ViewAdapter()
    for view, label in (({"a": 1, "b": 2}, "x"), ({"b": 2, "a": 1}, "y"), ([1, 2], "x"), ([2, 1], "x")):
        adapter.add(view, label)
    result = adapter.result()
    assert result == {"states": 4, "views": 3, "mixed": 1, "best_correct": 3, "certain": 2, "first_witness": [0, 1]}
    pairs = [({"a": 1, "b": 2}, "x"), ({"b": 2, "a": 1}, "y"), ([1, 2], "x"), ([2, 1], "x")]
    assert {k: result[k] for k in oracle.enumerate_pairs(pairs)} == oracle.enumerate_pairs(pairs)


def test_semantic_and_wire_views_are_reported_separately():
    views = oracle.adapter_views(CASES, {c.case_id: answer(c) for c in CASES})
    semantic, wire = (oracle.enumerate_pairs(views["workorders.paging_%s" % k]) for k in ("semantic", "wire"))
    assert semantic["mixed"] > 0 and wire["mixed"] == 0
    assert oracle.enumerate_pairs(views["imports.direct_importers"])["best_correct"] == 49


def test_contracts_and_registry_are_typed_and_versioned():
    data = dict(PLAN["contracts"]["warehouse"])
    del data["coverage"]
    with pytest.raises(EvidenceError):
        oracle.Contract.from_plan("warehouse", data)
    renamed = oracle.Contract.from_plan("warehouse", dict(PLAN["contracts"]["warehouse"], version="warehouse-ready-v2"))
    with pytest.raises(EvidenceError):
        oracle.oracle_for(renamed)
    assert {o.version for o in oracle.REGISTRY.values()} == {
        "warehouse-sqlite-v1", "imports-paths-v1", "workorders-sqlite-v1", "renames-paths-v1"}


def test_stage_writes_a_passing_bundle_without_case_identities(tmp_path):
    repo = tmp_path / "repo"
    (repo / "docs/research/kiro-evidence-lab/plans").mkdir(parents=True)
    (repo / PLAN_PATH).write_text(TEXT)
    (repo / ".gitignore").write_text(".kiro-validation/\n")
    env = {**os.environ, "GIT_AUTHOR_NAME": "lab", "GIT_AUTHOR_EMAIL": "lab@example.invalid",
           "GIT_COMMITTER_NAME": "lab", "GIT_COMMITTER_EMAIL": "lab@example.invalid", "GIT_CONFIG_GLOBAL": os.devnull}
    for args in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "plan"]):
        subprocess.run(["git", *args], cwd=repo, env=env, check=True, capture_output=True)
    spec = StageSpec(stage="01-oracle", command="oracle", measured=(PLAN_PATH,), plan=PLAN_PATH)
    run_root = repo / ".kiro-validation/lab/oracle-test"
    assert run_stage(spec, oracle.execute, run_root=run_root, repo_root=repo,
                     environ={"PATH": os.environ["PATH"], "LIVE_BUDGET_CREDITS": "0"}) == 0
    summary = loads((run_root / "01-oracle/summary.json").read_bytes())
    assert summary["status"] == "PASS"
    gate = summary["metrics"]["gate"]
    assert gate["false_passes"] == 0 and gate["designated_detected"] == gate["designated_mutants"] == 24
    public = (run_root / "01-oracle/summary.json").read_text() + (run_root / "01-oracle/interface.json").read_text()
    assert not re.search(r"(warehouse|imports|workorders|renames)\.[a-z_]+\.\d{4}", public)
    assert "answer_sha256" in (run_root / "01-oracle/private/suite-manifest.json").read_text()
