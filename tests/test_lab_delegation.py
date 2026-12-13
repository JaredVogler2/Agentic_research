"""Stage 09 delegation: eligibility, forced actions, revalidation, ledger and reproducibility."""

import re
from pathlib import Path

import pytest

from benchmark.lab import delegation
from benchmark.lab.canonical import EvidenceError, loads

ROOT = Path(__file__).resolve().parents[1]
PLAN = loads(re.search(r"^```json\n(.*?)^```", (ROOT / "docs/research/kiro-evidence-lab/plans/09-delegation.md")
                       .read_text(), re.M | re.S).group(1))
TASKS = {t["family"]: t for t in delegation.tasks(PLAN)}


def test_families_split_disjointly_and_eligibility_is_conservative():
    assert not set(PLAN["development_families"]) & set(PLAN["holdout_families"])
    assert len(delegation.tasks(PLAN)) == 8 * PLAN["instances_per_family"]
    assert delegation.eligible(TASKS["exhausted_limits"]) == ["stop"]
    assert delegation.eligible(TASKS["complete_answer"]) == ["stop"]
    assert delegation.eligible(TASKS["missed_interaction"]) == ["stop", "delegate"]


@pytest.mark.parametrize("family,expected", [
    ("missing_final_page", {"stop": False, "expand": True, "delegate": True}),
    ("plausible_wrong_suggestion", {"stop": False, "expand": True, "delegate": False}),
    ("stale_reviewer_source", {"stop": False, "expand": True, "delegate": False}),
    ("missed_interaction", {"stop": False, "delegate": True})])
def test_each_eligible_action_is_forced_through_the_same_input(family, expected):
    task = TASKS[family]
    for action in delegation.eligible(task):
        resolved, work = delegation.execute_action(task, action, PLAN["limits"])
        assert resolved is expected[action], (family, action)
        assert work["calls"] == {"stop": 0, "expand": 1, "delegate": 2}[action]


def test_noop_reviewer_consumes_work_and_resolves_nothing():
    resolved, work = delegation.execute_action(TASKS["missing_final_page"], "delegate", PLAN["limits"], noop=True)
    assert not resolved and work["calls"] == 1 and work["handoff_bytes"] > 0
    with pytest.raises(EvidenceError):
        delegation.packet(TASKS["missing_final_page"], {"calls": 2, "handoff_bytes": 10})


def test_ledger_reproduces_refuses_duplicates_and_keeps_crashes_uncertain():
    first, results = delegation.run(PLAN)
    second, again = delegation.run(PLAN)
    assert results == again and [r["assigned"] for r in first.rows] == [r["assigned"] for r in second.rows]
    assert all(r["action"] in r["eligible"] for r in results["exploration"])
    ledger = delegation.Ledger()
    index = ledger.record({"task": "t"})
    ledger.dispatch(index, "d1")
    with pytest.raises(EvidenceError):
        ledger.dispatch(ledger.record({"task": "t"}), "d1")
    crashed, _ = delegation.run(PLAN, crash_at=(delegation.tasks(PLAN)[0]["id"], "single_worker"))
    assert [r["status"] for r in crashed.resume()] == ["uncertain"]


def test_holdout_comparison_and_required_zeros():
    _, results = delegation.run(PLAN)
    holdout = {arm: delegation.summarize([r for r in rows if r["split"] == "holdout"]) for arm, rows in results.items()}
    assert all(c["unsupported_certifications"] == 0 for c in holdout.values())
    assert holdout["evidence_conditioned"]["accepted"] > holdout["single_worker"]["accepted"]
    assert holdout["fixed_review"]["accepted"] < holdout["evidence_conditioned"]["accepted"]
    assert holdout["shadow"]["accepted"] == holdout["single_worker"]["accepted"]
