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
        edit_attempts(trial / "grades.jsonl", lambda rows: rows[0].update({"complete_commitment" if "complete_commitment" in rows[0] else "verified_commitment": False}))
    elif case == "assignment":
        edit(trial / "assignments.json", lambda rows: rows[0].update(accepted=False))
    elif case == "summary":
        edit(trial / "summary.json", lambda doc: doc.update(assignment_count=0))
    elif case == "receipt":
        receipt = next((root / "05-canary").glob("runs/*/direct-mcp-server.jsonl"))
        edit(receipt, lambda doc: doc.update(receiptId="not-observed"))
    elif case == "preflight":
        edit(root / "00-preflight/manifest.json", lambda doc: doc.update(status="FAIL"))
    elif case == "controller":
        edit(root / "06-controller/summary.json", lambda doc: doc.update(rescued_active_tasks=["invented"]))
    elif case == "coordinated_live":
        manifest = json.loads((trial / "manifest.json").read_text())
        manifest.pop("manifest_digest")
        manifest["live"] = {"requested": True, "status": "PASS", "reason": "invented"}
        manifest["manifest_digest"] = value_digest(manifest)
        (trial / "manifest.json").write_text(json.dumps(manifest))
        edit(trial / "summary.json", lambda doc: doc.update(
            live=manifest["live"], manifest_digest=manifest["manifest_digest"]))
    elif case == "coordinated_oracle":
        verify = root / "02-verify/verify.json"
        edit(verify, lambda doc: doc.update(errors=["forged"]))
        edit(root / "06-controller/summary.json", lambda doc: next(
            item for item in doc["manifest"]["upstream_artifacts"] if item["path"] == "02-verify/verify.json"
        ).update(sha256=file_sha256(verify)))
    elif case == "report_type":
        edit(root / "08-report/summary.json", lambda doc: doc.update(schema_version=True))
    elif case == "report":
        edit(root / "08-report/summary.json", lambda doc: doc.update(status="fabricated"))
    elif case != "control":
        raise ValueError(case)


def check_copies(fixtures, original):
    import tempfile

    failed = []
    for case in ("control", "manifest", "attempt", "grade", "assignment", "summary", "receipt",
                 "preflight", "controller", "coordinated_live", "coordinated_oracle", "report", "report_type"):
        with tempfile.TemporaryDirectory() as base:
            root = Path(base) / "run"
            shutil.copytree(original, root)
            trial = root / "07-trial"
            report = root / "08-report"
            mutate(root, case)
            status = run_report(fixtures, trial, report, root)["status"] if not case.startswith("report") else "EXISTING"
            try:
                publish_validation(report, Path(base) / "publication", fixtures, trial, root)
                published = True
            except ValueError:
                published = False
            print(case, status, "published" if published else "rejected")
            if published != (case == "control") or (case not in {"control", "report", "report_type"} and status != "DIAGNOSTIC"):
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


def test_stage_index_covers_traces_and_sidecars(tmp_path, monkeypatch):
    from benchmark.evidence import integrity

    monkeypatch.setattr(integrity, "INDEX", tmp_path / "index")
    for stage, files in integrity.FILES.items():
        out = tmp_path / stage
        out.mkdir()
        paths = [out / name for name in files]
        if stage == "05-canary":
            run = out / "runs/offline-0001"
            paths += [run / name for name in (
                "case-report.json", "direct-mcp-server.jsonl", "meter-events.jsonl", "sanitized-events.jsonl")]
        if stage == "03-views":
            paths += [tmp_path / "traces" / ("stage03-%s.jsonl" % route) for route in ("direct", "proxy")]
        for path in paths:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"run_directory": "runs/offline-0001"}))
        assert not integrity.execution_matches(stage, out)
        integrity.record_execution(stage, out)
        assert integrity.execution_matches(stage, out)
        for path in paths:
            saved = path.read_bytes()
            path.write_bytes(b"{}")
            assert not integrity.execution_matches(stage, out)
            path.write_bytes(saved)
        assert integrity.execution_matches(stage, out)


def test_publication_requires_canonical_summary_bytes(tmp_path, monkeypatch):
    import pytest
    from benchmark.evidence import publication

    expected = {"status": "PASS", "schema_version": 1}
    monkeypatch.setattr(publication, "build_analysis", lambda *args: expected)
    monkeypatch.setattr(publication, "render_report", lambda summary: "example")
    (tmp_path / "report.md").write_text("example")
    fake = {**expected, "schema_version": True}
    (tmp_path / "summary.json").write_text(json.dumps(fake, indent=2, sort_keys=True) + "\n")
    with pytest.raises(ValueError, match="differs"):
        publish_validation(tmp_path, tmp_path / "pub", None, None, None)
    assert not (tmp_path / "pub").exists()
