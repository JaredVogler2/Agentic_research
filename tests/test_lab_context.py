"""Stage 11 context: inclusion model, reference safety, grader controls and omission variants."""

import re
from pathlib import Path

import pytest

from benchmark.lab import context
from benchmark.lab.canonical import EvidenceError, loads

ROOT = Path(__file__).resolve().parents[1]
PLAN = loads(re.search(r"^```json\n(.*?)^```", (ROOT / "docs/research/kiro-evidence-lab/plans/11-context.md")
                       .read_text(), re.M | re.S).group(1))


def test_references_stay_inside_the_fixture():
    assert set(context.resolve(context.AGENT_GLOBS)) == set(context.RESOURCES)
    for bad in (["file://../x.md"], ["file:///etc/passwd"], ["https://example.invalid/x"], ["steering/x.md"]):
        with pytest.raises(EvidenceError):
            context.resolve(bad)


def test_file_match_near_miss_skill_and_deferred_loading():
    unchanged = context.resolve(context.AGENT_GLOBS)
    near = context.model(unchanged, "near_miss")
    assert not any(p.endswith("python-style.md") for p, _ in near["first_action"])
    skill = context.model(unchanged, "skill_invocation")
    assert any("RULE:K1" in t for _, t in skill["first_action"])
    assert not any("RULE:K1" in t for _, t in skill["session_start"])
    tool = context.model(unchanged, "deferred_tool")
    assert any("RULE:T1" in t for _, t in tool["first_action"])


def test_grader_has_violating_and_alternative_outputs_and_the_inert_rule_fails():
    assert context.check_grader()
    rows = context.evaluate(context.resolve(context.AGENT_GLOBS), ["inert_rule", "pair_rule"])
    assert not rows["inert_rule"]["passed"] and rows["pair_rule"]["passed"]


def test_duplicates_counted_by_occurrence_and_distinct_content():
    stage = [("a", "same"), ("b", "same"), ("c", "other")]
    assert context.measure(stage) == {"occurrences": 3, "distinct": 2, "bytes": 13, "distinct_bytes": 9, "chars": 13}


def test_joint_omission_loses_a_rule_that_single_omissions_keep():
    unchanged = context.resolve(context.AGENT_GLOBS)
    for path in ("steering/api-guide.md", "power/evidence/resource.md"):
        assert context.evaluate([p for p in unchanged if p != path], ["pair_rule"])["pair_rule"]["passed"]
    both = [p for p in unchanged if p not in ("steering/api-guide.md", "power/evidence/resource.md")]
    assert not context.evaluate(both, ["pair_rule"])["pair_rule"]["passed"]


def test_proposal_uses_development_tasks_and_keeps_safety():
    proposed = context.propose(PLAN)
    assert set(PLAN["safety_resources"]) <= set(proposed)
    assert len(proposed) < len(context.resolve(context.AGENT_GLOBS))
