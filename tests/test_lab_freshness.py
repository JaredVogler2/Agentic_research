"""Stage 04 freshness: visible controls, boundaries, authorization, feeds and multi-step histories."""

import re
import sys
from pathlib import Path

import pytest

import benchmark.evidence.adaptive as frozen_adaptive
import benchmark.evidence.membership as frozen_membership
from benchmark.lab import freshness
from benchmark.lab.canonical import loads

ROOT = Path(__file__).resolve().parents[1]
PLAN = loads(re.search(r"^```json\n(.*?)^```", (ROOT / "docs/research/kiro-evidence-lab/plans/04-freshness.md")
                       .read_text(), re.M | re.S).group(1))
PARAMS = freshness._plan_block((ROOT / freshness.ADDENDUM).read_text())["parameters"]
NEW = freshness.callers_family()


def by(kind, size=96, step=None):
    return [c for c in NEW if c["kind"] == kind and c["size"] == size and c.get("step") == step]


def outcome(case, arm):
    cache = {"binding": case["previous"], "answer": freshness.refresh_answer(case, "old")}
    observed, reuse, cost = freshness.run_arm(arm, case, cache, PARAMS)
    return observed == freshness.expected_answer(case), reuse, cost


def test_helpers_are_the_frozen_paper_functions():
    assert freshness.check is frozen_membership.check and freshness.check_adaptive is frozen_adaptive.check_adaptive


def test_visible_controls_regenerate_the_paper_transitions_and_scores():
    sys.path.insert(0, str(ROOT / "tests/review"))
    try:
        import adaptive_workload
        import warehouse
    finally:
        sys.path.remove(str(ROOT / "tests/review"))
    original = list(freshness.original_transitions())
    for case, (n, kind, old, current, edits) in zip(original, warehouse.transitions()):
        assert (case["size"], case["kind"], case["old"], case["new"], list(case["changes"])) == (
            n, kind, old, current, edits)
    followup = list(freshness.followup_workload())
    for case, (n, kind, old, current, changes, evidence, feed, scan) in zip(followup, adaptive_workload.workload()):
        assert (case["kind"], case["new"], list(case["changes"]), case["evidence"], case["feed_estimate"],
                case["scan_estimate"]) == (kind, current, changes, evidence, feed, scan)
    assert (len(original), len(followup)) == (48, 54)
    names = {"summary": "refresh", "revision": "revision", "membership": "membership", "adaptive": "size_gate"}
    for family, cases in (("original", original), ("followup", followup)):
        result = freshness.evaluate_family(cases, PARAMS)
        for paper, arm in names.items():
            assert result["arms"][arm]["reads"] == PLAN["paper_controls"][family][paper]
            assert result["arms"][arm]["correct"] == len(cases) and result["arms"][arm].get("stale", 0) == 0
    assert freshness.evaluate_family(original, PARAMS)["arms"]["old_ids"]["stale"] == 6


def test_parameters_come_only_from_the_development_split():
    dev = freshness.development_split()
    assert freshness.estimate_parameters(dev, PLAN["materialization_reads_per_image"]) == PARAMS
    assert {c["size"] for c in dev}.isdisjoint({c["size"] for c in NEW})
    assert len(dev) == PLAN["development_assignments"] and len(NEW) == PLAN["new_family_assignments"]


def test_equality_boundary_missing_estimates_and_false_hints():
    boundary = by("boundary_equal")[0]
    assert boundary["feed_estimate"] == boundary["scan_estimate"] == 96
    correct, reuse, cost = outcome(boundary, "size_gate")
    assert correct and not reuse and cost["reads"] == 96 and cost["materialized"] == 0
    missing = by("missing_estimates")[0]
    for arm, expect_reuse in (("size_gate", False), ("cost_aware", False), ("membership", True)):
        correct, reuse, _ = outcome(missing, arm)
        assert correct and reuse is expect_reuse
    hint = by("false_hint")[0]
    correct, reuse, cost = outcome(hint, "size_gate")
    assert correct and not reuse and cost["reads"] > cost["scan_rows"]


def test_entrant_position_changes_cost_but_never_correctness():
    early, late = by("entrant_early")[0], by("entrant_late")[0]
    costs = []
    for case in (early, late):
        correct, reuse, cost = outcome(case, "membership")
        assert correct and not reuse
        costs.append(cost["reads"])
    assert costs[0] < costs[1]


@pytest.mark.parametrize("kind", ["authorization", "gap", "incomplete", "duplicate", "time_dependent", "non_row_local"])
def test_safe_arms_refresh_when_evidence_or_contract_does_not_admit_reuse(kind):
    case = by(kind)[0]
    for arm in ("refresh", "revision", "membership", "size_gate", "cost_aware"):
        correct, reuse, _ = outcome(case, arm)
        assert correct and not reuse, (kind, arm)


def test_authorization_change_never_serves_the_earlier_scope():
    case = by("authorization")[0]
    old = freshness.refresh_answer(case, "old")
    new = freshness.expected_answer(case)
    assert set(new) < set(old) and case["previous"].scope != case["current"].scope


def test_unsafe_old_id_control_goes_stale_on_a_new_transitive_dependent():
    correct, reuse, _ = outcome(by("non_row_local")[0], "old_ids")
    assert reuse and not correct


def test_same_count_with_changed_sources_is_detected():
    case = by("same_count_swapped")[0]
    assert len(freshness.expected_answer(case)) == len(freshness.refresh_answer(case, "old"))
    for arm in ("membership", "size_gate"):
        correct, reuse, _ = outcome(case, arm)
        assert correct and not reuse


def test_history_reuses_relative_to_the_refreshed_binding():
    result = freshness.evaluate_family([c for c in NEW if c["kind"] == "history" and c["size"] == 96], PARAMS)
    steps = result["by_kind"]["history"]
    assert steps["membership"]["correct"] == 3 and steps["membership"].get("stale", 0) == 0
    assert steps["membership"]["reuse"] == 1 and steps["revision"].get("reuse", 0) == 0


def test_new_family_has_no_stale_or_incorrect_safe_arm():
    result = freshness.evaluate_family(NEW, PARAMS)
    for arm in PLAN["safe_baselines"] + PLAN["candidates"]:
        cell = result["arms"][arm]
        assert cell["correct"] == cell["assigned"] == 54 and cell.get("stale", 0) == 0, arm
    assert result["failures"] == []
