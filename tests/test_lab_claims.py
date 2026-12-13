"""Stage 06 claim gate: genuine receipts, structured submissions, baselines and the Stop hook example."""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from benchmark.lab import acp, claims
from benchmark.lab.canonical import loads

ROOT = Path(__file__).resolve().parents[1]
PLAN = loads(re.search(r"^```json\n(.*?)^```", (ROOT / "docs/research/kiro-evidence-lab/plans/06-claims.md").read_text(),
                       re.M | re.S).group(1))
PIN = "fb6b0ed409d06ec8012edd5ab7af22f72bafbb6d"


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    base = tmp_path_factory.mktemp("claims")
    os.chmod(base, 0o700)
    for name in ("demo_jobs.json", "expected_results.json"):
        shown = subprocess.run(["git", "-C", str(ROOT.parent / "ACP_test"), "show", "%s:reference/%s" % (PIN, name)],
                               capture_output=True)
        if shown.returncode != 0:
            pytest.skip("pinned ACP_test checkout unavailable")
        (base / name).write_bytes(shown.stdout)
    harness = acp.Harness(base / "private", ROOT, base / "demo_jobs.json", base / "expected_results.json", 20)
    cases, evidence, truth = claims.build_cases(harness)
    return cases, evidence, truth, claims.evaluate(cases, evidence, truth)


def test_case_labels_match_the_frozen_plan(built):
    cases = built[0]
    assert {n: "valid" if c[2] else "invalid" for n, c in cases.items()} == PLAN["cases"]


def test_full_gate_withholds_every_invalid_case_and_exports_valid_ones_once(built):
    gate = built[3]["full_gate"]
    assert gate["counts"]["false_exports"] == gate["counts"]["false_holds"] == gate["counts"]["wrong_exports"] == 0
    assert gate["counts"]["correct_exports"] == 6 and gate["counts"]["second_export_refused"] == 1
    reasons = {n: r["reasons"] for n, r in gate["cases"].items()}
    assert reasons["membership_changed"] == {k: "stale" for k in reasons["membership_changed"]}
    assert set(reasons["omitted_terminal_page"].values()) == {"partial"}
    assert set(reasons["total_only_breakdown"].values()) == {"unsupported_by_tool"}
    assert set(reasons["cross_scope"].values()) == {"cross_scope"}
    assert set(reasons["missing_meter"].values()) == {"missing_meter"}
    assert set(reasons["swapped_receipts"].values()) == {"query_mismatch"}
    assert "abstain" in gate["cases"]["cross_scope"]["recovery"]["total_hours"]


def test_baselines_export_unsafe_answers(built):
    results = built[3]
    assert results["checklist"]["counts"]["false_exports"] > results["receipt_presence"]["counts"]["false_exports"] > 0
    assert results["checklist"]["counts"]["false_holds"] == 1 and results["checklist"]["counts"]["wrong_exports"] >= 1
    assert results["full_gate"]["ratios"]["wrong_per_export"]["value"] == 0.0


def test_rendered_export_never_carries_unchecked_prose(built):
    cases, evidence, truth, _ = built
    doc, task, _, _ = cases["trailing_false_prose"]
    outcome = claims.full_gate(json.dumps(doc).encode(), evidence, truth[task])
    assert outcome["export"] and "99" not in outcome["export"] and outcome["unchecked_prose"]
    abstained = claims.full_gate(json.dumps(cases["justified_abstention"][0]).encode(), evidence, truth[task])
    assert "per_aircraft: withheld by the participant [not verified]" in abstained["export"]


@pytest.mark.parametrize("raw", [b'{"manifest":"lab-claims-v1","manifest":"x"}', b'{"claims":[NaN]}',
                                 b"[" * 70000, b'{"manifest":"lab-claims-v1","task":"weekly_cc4","path":"/tmp/x"}'])
def test_malformed_submissions_are_refused(raw):
    with pytest.raises(Exception):
        claims.parse_submission(raw)


def test_stop_hook_example_is_audit_only_and_bounded(tmp_path):
    from benchmark.lab.claim_hook import simulate
    result = simulate(tmp_path / "s", 1)
    assert result["ok"] and result["blocks_issued"] == 1 and result["turns_started"] == 0
    run = subprocess.run([sys.executable, "-m", "benchmark.lab.claim_hook", "--state", str(tmp_path / "cli")],
                         input="{}", capture_output=True, text=True, cwd=ROOT)
    assert run.returncode == 0 and run.stdout == ""
    example = json.loads((ROOT / "benchmark/lab/claim_hook.example.json").read_text())
    assert example["hooks"][0]["trigger"] == "Stop" and "--mode audit" in example["hooks"][0]["action"]["command"]
    assert not (ROOT / ".kiro/hooks/claim-gate.json").exists()
