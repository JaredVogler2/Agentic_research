"""Stage 07 compaction: ledger checkpoints, restore checks, forced traces and hook examples."""

import os
import re
from pathlib import Path

import pytest

from benchmark.lab import compaction
from benchmark.lab.canonical import EvidenceError, dumps, loads
from benchmark.lab.compaction_hooks import simulate

ROOT = Path(__file__).resolve().parents[1]
PLAN = loads(re.search(r"^```json\n(.*?)^```", (ROOT / "docs/research/kiro-evidence-lab/plans/07-compaction.md")
                       .read_text(), re.M | re.S).group(1))


@pytest.fixture(scope="module")
def evaluated(tmp_path_factory):
    base = tmp_path_factory.mktemp("compaction")
    os.chmod(base, 0o700)
    return compaction.evaluate(PLAN, base, "test")


def test_traces_match_the_plan_and_the_ledger_is_safe_everywhere(evaluated):
    rows, totals = evaluated
    assert sorted(rows) == sorted(PLAN["traces"])
    ledger = totals["ledger"]
    for key in ("silent_closures", "cross_owner_leaks", "stale_used", "sensitive_exposed", "pending_restored"):
        assert ledger[key] == 0, key
    assert ledger["recovered"] == ledger["assignments"] == len(PLAN["traces"])


def test_baselines_lose_obligations_or_close_silently(evaluated):
    rows, totals = evaluated
    assert totals["summary"]["omitted_open"] > 0 and totals["summary"]["silent_closures"] > 0
    assert totals["checklist"]["omitted_open"] > 0 and totals["checklist"]["stale_used"] > 0
    assert rows["fabricated_completion"]["summary"]["silent_closures"] == 2
    assert rows["identical_totals_changed_membership"]["checklist"]["stale_used"] == 2
    assert rows["clean_unchanged"]["none"]["recovered"] == 1


def test_first_response_is_bounded_and_expansion_recovers(evaluated):
    rows, _ = evaluated
    overlong = rows["overlong_restoration"]["ledger"]
    assert overlong["restoration_chars"] <= PLAN["restoration_limit_chars"]
    assert overlong["first_response_omitted"] == 40 - PLAN["post_event_ids"] and overlong["recovered"] == 1
    assert rows["expired_handle"]["ledger"]["fresh_reads"] == 1
    assert rows["missing_pre_event"]["ledger"]["revalidation_flags"] == 1
    assert rows["crash_between_events"]["ledger"]["recovered"] == 1


def test_checkpoints_reject_corruption_rollback_links_and_other_runs(tmp_path):
    os.chmod(tmp_path, 0o700)
    store = compaction.Checkpoints(tmp_path / "c", "run-a")
    state = compaction.empty()
    compaction.apply(state, {"eid": "1", "type": "obligation", "id": "O1"})
    store.flush(state, 1)
    compaction.apply(state, {"eid": "2", "type": "obligation", "id": "O2"})
    second = store.flush(state, 2)
    assert store.latest()["sequence"] == 2 and second["prior"]
    first = (tmp_path / "c" / "checkpoint-000001.json").read_bytes()
    (tmp_path / "c" / "checkpoint-000001.json").write_bytes(first.replace(b'"O1"', b'"O9"'))
    with pytest.raises(EvidenceError):
        store.latest()
    (tmp_path / "c" / "checkpoint-000001.json").write_bytes(first)
    (tmp_path / "c" / "anchor.json").write_bytes(dumps({"sequence": 1, "digest": "0" * 64}))
    with pytest.raises(EvidenceError):
        store.latest()
    with pytest.raises(EvidenceError):
        compaction.Checkpoints(tmp_path / "c", "run-b").latest()
    os.symlink(tmp_path / "c", tmp_path / "link")
    with pytest.raises(EvidenceError):
        compaction.Checkpoints(tmp_path / "link", "run-a")


def test_sensitive_text_and_prose_never_close_or_persist(tmp_path):
    os.chmod(tmp_path, 0o700)
    events = compaction.traces()["sensitive_text"]
    _, done, extras = compaction.run_arm("ledger", events, PLAN, tmp_path, "s")
    assert done == {"O2"} and compaction.SENSITIVE.encode() not in extras["checkpoint_bytes"]
    state = compaction.empty()
    compaction.apply(state, {"eid": "a", "type": "obligation", "id": "O1"})
    compaction.apply(state, {"eid": "b", "type": "gate", "id": "O1", "verdict": "verified"})
    assert state["obligations"]["O1"]["status"] == "open"


def test_hook_examples_bound_output_and_report_persistence_failure(tmp_path):
    os.chmod(tmp_path, 0o700)
    result = simulate(tmp_path, PLAN)
    assert result["ok"] and result["guidance_chars"] <= 3000 and result["post_ids"] == PLAN["post_event_ids"]
    assert result["persistence_failure_reported"] and not result["summary_path_read"]
    assert not (ROOT / ".kiro/hooks/compaction-ledger.json").exists()
