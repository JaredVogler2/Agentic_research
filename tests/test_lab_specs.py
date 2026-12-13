"""Stage 10 specs: EARS subset diagnostics, freshness, suites and mutant detection."""

import re
import shutil
from pathlib import Path

import pytest

from benchmark.lab import specs
from benchmark.lab.canonical import EvidenceError, loads

ROOT = Path(__file__).resolve().parents[1]
PLAN = loads(re.search(r"^```json\n(.*?)^```", (ROOT / "docs/research/kiro-evidence-lab/plans/10-specs.md").read_text(),
                       re.M | re.S).group(1))


def copy_fixture(tmp_path):
    target = tmp_path / "spec"
    shutil.copytree(specs.FIXTURE, target)
    return target


def test_compiler_diagnoses_ambiguity_and_keeps_sources():
    graph = specs.compile_specs()
    assert [d["code"] for d in graph["diagnostics"]] == ["requires_clarification"]
    assert graph["rules"]["R1"]["line"] == 3 and graph["rules"]["R5"]["status"] == "unresolved"
    assert graph["edges"] == [["R1", "R2"], ["R3", "R4"]]


@pytest.mark.parametrize("edit,code", [
    (lambda t: t.replace("R2. WHEN", "R1. WHEN"), "duplicate_id"),
    (lambda t: t.replace("R3. WHEN results arrive", "R3. results arrive"), "unsupported_prose"),
    (lambda t: t.replace("in hours to the total", "to the total hours"), "requires_clarification"),
    (lambda t: t.replace("R3 with R4", "R3 with R9"), "unresolved_reference")])
def test_malformed_specs_produce_diagnostics(tmp_path, edit, code):
    directory = copy_fixture(tmp_path)
    path = directory / "requirements.md"
    path.write_text(edit(path.read_text()))
    assert code in [d["code"] for d in specs.compile_specs(directory)["diagnostics"]]
    (directory / "requirements.md").write_text("no rules here\n")
    assert "malformed_spec" in [d["code"] for d in specs.compile_specs(directory)["diagnostics"]]


def test_stale_digest_and_duplicate_test_ids_are_refused(tmp_path):
    directory = copy_fixture(tmp_path)
    graph = specs.compile_specs(directory)
    (directory / "design.md").write_text((directory / "design.md").read_text() + "\n")
    with pytest.raises(EvidenceError):
        specs.check_fresh(graph, directory)
    with pytest.raises(EvidenceError):
        specs.check_unique_ids([("a", [[]], ("total",), "x"), ("a", [[specs.job("J", "A", "2026-12-02", 1.0)]],
                                                                     ("total",), "x")])


def test_interaction_suite_detects_composed_defects_that_single_rules_pass():
    graph = specs.compile_specs()
    suites, covered, edges = specs.build_suites(graph, PLAN["budget"], PLAN["seed"])
    progs = specs.programs(PLAN)
    run = {s: {n: specs.run_suite(c, p) for n, p in progs.items()} for s, c in suites.items()}
    interaction = [m for f, ms in PLAN["mutants"].items() for m, k in ms.items() if k == "interaction"]
    assert all(run["interaction"][m]["detected"] and run["interaction"][m]["witness"] for m in interaction)
    assert not any(run["single_rule"][m]["detected"] for m in interaction)
    assert not any(run["public_examples"][m]["detected"] for m in interaction)
    assert all(not run[s][p]["detected"] for s in suites for p in PLAN["correct_programs"])
    assert all(run[s]["zero_total"]["detected"] for s in suites)
    assert not any(run[s]["quarter_rounding"]["detected"] for s in suites)
    assert covered["interaction"] == ["R1+R2", "R3+R4"] and covered["shuffled_edges"] == []
    assert all(len(cases) == PLAN["budget"] for cases in suites.values())


def test_crash_is_reported_apart_from_disagreement():
    def broken(pages):
        raise RuntimeError("boom")
    result = specs.run_suite([("c", [[specs.job("J1", "A", "2026-12-02", 1.0)]], ("total",), "x")], broken)
    assert result == {"executions": 1, "failures": 0, "crashes": 1, "detected": False, "witness": None}
