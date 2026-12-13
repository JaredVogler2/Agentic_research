"""Tamper each independent copy of an offline run, preserving the original."""

import json
from pathlib import Path
import shutil

from benchmark.evidence.publication import publish_validation
from benchmark.evidence.report import run_report, file_sha256, value_digest


def mutate(root, case):
    trial = root / "07-trial"

    def edit(path, changes):
        data = json.loads(path.read_text())
        changes(data)
        path.write_text(json.dumps(data))

    def edit_attempts(path, changes):
        rows = [json.loads(line) for line in path.read_text().splitlines()]
        changes(rows)
        path.write_text("".join(json.dumps(row) + "\n" for row in rows))

    if case == "manifest":
        edit(trial / "manifest.json", lambda doc: doc.update(seed=0))
    elif case == "attempt":
        edit_attempts(trial / "attempts.jsonl", lambda rows: rows[0].update(receipt_correlation="verified_live"))
    elif case == "grade":
        edit_attempts(trial / "grades.jsonl", lambda rows: rows[0].update(verified_commitment=False))
    elif case == "assignment":
        edit(trial / "assignments.json", lambda rows: rows[0].update(accepted=False))
    elif case == "summary":
        edit(trial / "summary.json", lambda doc: doc.update(assignment_count=0))
    elif case == "coordinated_live":
        manifest = json.loads((trial / "manifest.json").read_text())
        manifest.pop("manifest_digest")
        manifest["live"] = {"requested": True, "status": "PASS", "reason": "invented"}
        manifest["manifest_digest"] = value_digest(manifest)
        (trial / "manifest.json").write_text(json.dumps(manifest))
        edit(trial / "summary.json", lambda doc: doc.update(
            live=manifest["live"], manifest_digest=manifest["manifest_digest"]))
    elif case == "report":
        edit(root / "08-report/summary.json", lambda doc: doc.update(status="fabricated"))
    elif case != "control":
        raise ValueError(case)


def check_copies(fixtures, original):
    import tempfile

    failed = []
    for case in ("control", "manifest", "attempt", "grade", "assignment", "summary",
                 "coordinated_live", "report"):
        with tempfile.TemporaryDirectory() as base:
            root = Path(base) / "run"
            shutil.copytree(original, root)
            trial = root / "07-trial"
            report = root / "08-report"
            mutate(root, case)
            status = run_report(fixtures, trial, report, root)["status"] if case != "report" else "EXISTING"
            try:
                publish_validation(report, Path(base) / "publication", fixtures, trial, root)
                published = True
            except ValueError:
                published = False
            print(case, status, "published" if published else "rejected")
            if published != (case == "control") or (case not in {"control", "report"} and status != "DIAGNOSTIC"):
                failed.append(case)
    assert not failed, failed


if __name__ == "__main__":
    import sys

    check_copies(*sys.argv[1:])


def test_trial_rejects_coordinated_live_or_receipt_edit(tmp_path, monkeypatch):
    from benchmark.evidence import integrity
    from benchmark.evidence.report import validate_inputs
    from benchmark.evidence.trial import run_trial

    monkeypatch.setattr(integrity, "INDEX", tmp_path / "index")
    data = {"datasetId": "test", "dataClassification": "synthetic-demo", "jobs": [], "aircraft": []}
    fixtures = tmp_path / "fixtures"
    fixtures.mkdir()
    (fixtures / "demo_jobs.json").write_text(json.dumps(data))
    (fixtures / "expected_results.json").write_text("{}")
    trial = tmp_path / "07-trial"
    assert run_trial(fixtures, trial)["status"] == "PASS"
    assert not validate_inputs(trial, fixtures)[1]
    for case in ("attempt", "coordinated_live"):
        root = tmp_path / case
        copy = root / "07-trial"
        shutil.copytree(trial, copy)
        mutate(root, case)
        errors = validate_inputs(copy, fixtures)[1]
        assert any("execution record" in error for error in errors)
        if case == "coordinated_live":
            assert "offline trial cannot claim a live invocation" in errors
        assert run_trial(fixtures, copy, live=case == "coordinated_live")["status"] == "FAIL"
