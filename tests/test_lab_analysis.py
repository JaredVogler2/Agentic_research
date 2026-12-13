"""Stage 14: accounting rules, reconciliation under tampering, the public schema, reader and release procedure.

Reconciliation tests run against private copies of the newest completed lab run
and are skipped when no run exists. Every tampered copy is resealed as a writer
with access to the trusted records would do, so only semantic checks can catch it.
"""

import os
import shutil
from pathlib import Path

import pytest

from benchmark.evidence.__main__ import main as evidence_main
from benchmark.lab import analysis, pilot, publish, release
from benchmark.lab.canonical import EvidenceError, dumps, loads, sha256
from benchmark.lab.runroot import Run, list_bundle, read_record, write_file

ROOT = Path(__file__).resolve().parents[1]


def _completed_run():
    base = ROOT / ".kiro-validation" / "lab"
    roots = [Path(os.environ["LAB_RUN"])] if os.environ.get("LAB_RUN") else sorted(base.glob("*")) if base.is_dir() else []
    for run_root in roots:
        records = ROOT / ".kiro-validation" / "lab-records" / run_root.name
        if (records / "13-pilot.complete.json").exists():
            return Run(ROOT, run_root, run_root.name, records)
    return None


RUN = _completed_run()
needs_run = pytest.mark.skipif(RUN is None, reason="requires a completed lab run through Stage 13")
needs_14 = pytest.mark.skipif(RUN is None or not (RUN.records / "14-analysis.complete.json").exists(),
                              reason="requires a completed Stage 14")


@pytest.fixture
def copy(tmp_path):
    os.chmod(tmp_path, 0o700)
    for name in ("lab", "records"):
        (tmp_path / name).mkdir(mode=0o700)
    run_root, records = tmp_path / "lab" / RUN.run_id, tmp_path / "records" / RUN.run_id
    shutil.copytree(RUN.run_root, run_root, symlinks=True)
    shutil.copytree(RUN.records, records, symlinks=True)
    return Run(ROOT, run_root, RUN.run_id, records)


def reseal(run, stage):
    stage_dir = run.run_root / stage
    digests = list_bundle(stage_dir)
    digests.pop("checksums.json", None)
    write_file(stage_dir, "checksums.json", dumps(digests))
    record = read_record(run.records, stage)
    record["files"] = list_bundle(stage_dir)
    write_file(run.records, "%s.complete.json" % stage, dumps(record))


def edit(path, old, new):
    data = path.read_bytes()
    assert old in data, (path.name, old)
    path.write_bytes(data.replace(old, new, 1))


# ---------------------------------------------------------------- accounting and decision rules

def test_accepted_after_retry_accounting_aggregates_by_assignment_first():
    rows = [{"cohort": "arm", "accepted": True, "credits": [2]},
            {"cohort": "arm", "accepted": False, "credits": [1]},
            {"cohort": "arm", "accepted": True, "credits": [1, 2]}]
    cell = analysis.accounting(rows)["arm"]
    assert cell["covered_credits"] / cell["covered_accepted"] == 3 and cell["credits_per_acceptance"] == 3
    assert cell["acceptance"] == {"numerator": 2, "denominator": 3} and cell["metered_assignments"] == 3
    rows[2]["credits"] = [1, None]
    cell = analysis.accounting(rows)["arm"]
    assert (cell["metered_assignments"], cell["covered_accepted"], cell["covered_credits"]) == (2, 1, 3)
    assert cell["partial_assignments"] == 1 and cell["known_credits"] == 4 and cell["credits_per_acceptance"] == 3


def test_zero_acceptances_and_unmetered_cohorts_leave_the_ratio_undefined():
    cell = analysis.accounting([{"cohort": "a", "accepted": False, "credits": [0]},
                                {"cohort": "a", "accepted": None, "credits": []}])["a"]
    assert cell["credits_per_acceptance"] is None and "credits_per_acceptance" in cell["missing_reasons"]
    real_zero = analysis.accounting([{"cohort": "z", "accepted": True, "credits": [0]}])["z"]
    assert real_zero["credits_per_acceptance"] == 0 and real_zero["missing_reasons"] == {}


PLAN, _, _ = pilot.load_plan(ROOT)
ASSIGNMENTS = pilot.build_assignments(PLAN)


def _finals(accepted, terminal="completed"):
    out = []
    for a in ASSIGNMENTS:
        value = True if a["kind"] == "control" else accepted(a)
        out.append({"assignment": a["assignment"], "order": a["order"], "kind": a["kind"], "block": a["block"],
                    "family": a["family"], "arm": a["arm"], "attempts": ["%s#1" % a["assignment"]],
                    "terminal_disposition": terminal if a["kind"] == "assigned" else "completed",
                    "first_disposition": "completed", "accepted": value, "reason": "accepted"})
    return out


def _grades(finals, **override):
    return [dict({"attempt": f["attempts"][0], "decision": "accept" if f["accepted"] else "reject",
                  "completeness_claim": True, "coverage": True, "receipts": True, "freshness": True,
                  "abstention": False, "data_receipts": 0 if f["kind"] == "control" and f["order"] == 2 else 1},
                 **(override if f["kind"] == "assigned" else {})) for f in finals]


def _attempts(finals):
    return [{"assignment": f["assignment"], "calls": 1, "full_reads": 1, "bounded_reads": 0, "images": 0,
             "scan_rows": 1, "characters": 1} for f in finals]


def test_all_abstentions_zero_acceptance_and_no_discordance():
    finals = _finals(lambda a: False)
    grades = _grades(finals, decision="reject", completeness_claim=False, abstention=True)
    result = pilot.analyse(PLAN, ASSIGNMENTS, _attempts(finals), finals, grades, None)
    assert all(f["arms"][arm]["accepted"] == 0 for f in result["families"].values() for arm in f["arms"])
    assert result["status"] == "NEGATIVE" and all(f["recommended"] == "no" for f in result["families"].values())


def test_false_completeness_fails_the_protocol():
    finals = _finals(lambda a: True)
    result = pilot.analyse(PLAN, ASSIGNMENTS, _attempts(finals), finals, _grades(finals, coverage=False), None)
    assert result["gates"]["no_false_completeness"] == "fail" and result["status"] == "FAIL"


def test_insufficient_matched_pairs_and_pending_bounds():
    finals = _finals(lambda a: a["block"] != "P01" or a["arm"] == "baseline")
    target = next(f for f in finals if f["block"] == "P01" and f["arm"] == "candidate")
    target.update(accepted=None, terminal_disposition="unstarted", attempts=[])
    result = pilot.analyse(PLAN, ASSIGNMENTS, _attempts(finals), finals, _grades([f for f in finals if f["attempts"]]),
                           None)
    family = result["families"]["bounded_collision"]
    assert family["graded_pairs"] == 1 and family["incomplete_pairs"] == 1 and family["recommended"] == "no"
    assert result["status"] == "INCONCLUSIVE"
    assert analysis.pending_bounds(finals) == {"lower": 7, "upper": 8, "pending": 1, "denominator": 8}


# ---------------------------------------------------------------- public schema and scanner

EXAMPLE = {"accepted": None, "arm": "baseline", "assignment_id": "A001", "attempts": 0, "calls": None, "complete": None,
           "credit_reason": "offline", "credits": None, "evidence_type": "scripted", "family": "projection",
           "images": None, "order": 1, "outcome": "unstarted", "pair_id": "P01", "role": "task", "schema_version": 1,
           "verified": None}


@pytest.mark.parametrize("change", [{"extra": 1}, {"assignment_id": "B001"}, {"pair_id": None}, {"order": 3},
                                    {"family": "control"}, {"credits": 1.5}, {"credits": -1, "credit_reason": None},
                                    {"outcome": "passed"}, {"attempts": True}, {"accepted": 1},
                                    {"credit_reason": "simulated"}, {"evidence_type": "guess"},
                                    {"role": "positive_control"}])
def test_public_row_schema_rejects_each_deviation(change):
    assert publish.validate_row(EXAMPLE) == []
    row = dict(EXAMPLE, **change)
    assert publish.validate_row(row)
    if "extra" not in change:
        assert publish.validate_row({k: v for k, v in EXAMPLE.items() if k != "verified"})


def test_real_credits_need_a_null_reason_and_controls_have_no_pair():
    assert publish.validate_row(dict(EXAMPLE, credits=2, credit_reason=None)) == []
    control = dict(EXAMPLE, role="invalid_control", pair_id=None, order=None, family="control", arm="control")
    assert publish.validate_row(control) == []


@pytest.mark.parametrize("text", ["/home/user/run", "receipt 0123456789abcdef0123456789abcdef", "see private/x",
                                  "gh" + "p_" + "A1b2" * 9, "AK" + "IA" + "ABCDEFGHIJKLMNOP", "[x](../y)",
                                  "password = hunter", ".kiro-validation/lab", "$LAB_RUN/13-pilot"])
def test_scanner_rejects_sensitive_public_text(text):
    assert publish.scan("report.md", (text + "\n").encode())
    assert publish.scan("report.md", b"commit 7985c4b5203828ef5cff94b9e7035e2f5bec3c18 and sha " + b"a" * 64 + b"\n") == []


def test_cli_refuses_mixed_or_incomplete_publication_modes(capsys):
    with pytest.raises(SystemExit):
        evidence_main(["publish", "--lab-run-root", "x"])
    with pytest.raises(SystemExit):
        evidence_main(["publish", "--lab-run-root", "x", "--out", "y", "--report-dir", "z"])
    with pytest.raises(SystemExit):
        evidence_main(["publish", "--lab-run-root", "x", "--out", "y", "--paper-out", "z"])
    with pytest.raises(SystemExit):
        evidence_main(["publish", "--report-dir", "a", "--fixtures", "b"])
    assert "required" in capsys.readouterr().err


# ---------------------------------------------------------------- reconciliation against tampering

@needs_run
def test_clean_copy_reconciles_and_renders_a_valid_negative_package(copy, tmp_path):
    data = analysis.build(copy)
    assert all(row["ok"] for row in data["reconciliation"]["stages"])
    assert data["pilot"]["status"] == "NEGATIVE"
    package = publish.render_package(data, run_id=copy.run_id, revision="0" * 40, attempts=1, failures=0)
    out = tmp_path / "public"
    out.mkdir()
    for name, body in package.items():
        (out / name).write_bytes(body)
    rebuilt = publish.read_public(out, copy.run_id)
    assert rebuilt["projection"]["baseline"]["accepted"] == data["pilot"]["families"]["bounded_collision"]["arms"][
        "baseline"]["accepted"]
    assert b"NEGATIVE" in package["report.md"] and b'"verified":null' in package["assignments.jsonl"]
    rows = [loads(line) for line in package["assignments.jsonl"].splitlines()]
    assert all(r["credits"] is None and r["credit_reason"] == "offline" for r in rows)


TAMPER = {
    "grade": ("13-pilot", "private/pilot/grades.jsonl", b'"decision":"accept"', b'"decision":"reject"', "grades"),
    "assignment": ("13-pilot", "private/pilot/assignments.jsonl", b'"arm":"baseline"', b'"arm":"candidate"',
                   "assignment dispositions"),
    "summary": ("13-pilot", "summary.json", b'"baseline_cost": 128', b'"baseline_cost": 127', "families"),
    "integer_to_true": ("13-pilot", "summary.json", b'"unstarted": 0', b'"unstarted": true', "boolean count"),
    "plan": ("13-pilot", "summary.json", b'"docs/research/kiro-evidence-lab/plans/13-pilot-v2.json": "7721',
             b'"docs/research/kiro-evidence-lab/plans/13-pilot-v2.json": "0721', "recorded revision"),
}


@needs_run
@pytest.mark.parametrize("name", sorted(TAMPER))
def test_resealed_tampering_is_refused_before_publication(copy, tmp_path, name):
    stage, relative, old, new, match = TAMPER[name]
    edit(copy.run_root / stage / relative, old, new)
    reseal(copy, stage)
    with pytest.raises(EvidenceError, match=match):
        analysis.build(copy)
    if (copy.records / "14-analysis.complete.json").exists():
        out = tmp_path / "out"
        assert release.publish_run(copy, out) == 1 and not (out / copy.run_id).exists()


@needs_run
def test_changed_receipt_in_a_session_trace_is_refused(copy):
    trace = next((copy.run_root / "13-pilot/private/pilot/sessions").glob("P01.*-1")) / "trace.jsonl"
    data = trace.read_bytes()
    receipt = loads(data.splitlines()[1])["receiptId"]
    trace.write_bytes(data.replace(receipt.encode(), b"0" * 32))
    reseal(copy, "13-pilot")
    with pytest.raises(EvidenceError, match="changed after it was logged"):
        analysis.build(copy)


@needs_run
def test_upstream_result_with_a_matching_downstream_hash_is_refused(copy):
    edit(copy.run_root / "12-handoff/summary.json", b'"bytes": 4842', b'"bytes": 4841')
    reseal(copy, "12-handoff")
    digest = read_record(copy.records, "12-handoff")["files"]["summary.json"]
    summary = copy.run_root / "13-pilot/summary.json"
    old = loads(summary.read_bytes())["inputs"]["run/12-handoff/summary.json"]
    edit(summary, old.encode(), digest.encode())
    reseal(copy, "13-pilot")
    with pytest.raises(EvidenceError, match="deterministic recheck"):
        analysis.build(copy)


@needs_run
def test_canaries_in_private_text_never_reach_the_public_package(copy):
    canary = "gh" + "p_" + "Zz9" * 12
    path = copy.run_root / "07-compaction/EVIDENCE.md"
    path.write_bytes(path.read_bytes() + ("\nprivate note %s /home/operator/secret\n" % canary).encode())
    reseal(copy, "07-compaction")
    package = publish.render_package(analysis.build(copy), run_id=copy.run_id, revision="0" * 40, attempts=1,
                                     failures=0)
    assert all(canary.encode() not in body and b"/home/operator" not in body for body in package.values())


# ---------------------------------------------------------------- release procedure and public reader

@needs_14
def test_release_is_idempotent_refuses_conflicts_and_unsafe_destinations(copy, tmp_path):
    out = tmp_path / "results"
    assert release.publish_run(copy, out) == 0
    published = {p.name: p.read_bytes() for p in (out / copy.run_id).iterdir()}
    assert sorted(published) == sorted(publish.ALL_FILES)
    assert release.publish_run(copy, out) == 0 and not list(out.glob(".staging-*"))
    assert publish.read_public(out / copy.run_id, copy.run_id)
    (out / copy.run_id / "report.md").write_bytes(published["report.md"] + b"edited\n")
    assert release.publish_run(copy, out) == 1
    assert (out / copy.run_id / "report.md").read_bytes() == published["report.md"] + b"edited\n"
    assert release.publish_run(copy, copy.run_root / "inside") == 1 and not (copy.run_root / "inside").exists()
    assert release.publish_run(copy, tmp_path / "a" / ".." / "b") == 1 and not (tmp_path / "b").exists()
    assert release.publish_run(copy, ROOT / ".kiro-validation" / "x") == 1


@needs_14
def test_public_reader_rejects_altered_checksums_rows_and_extra_files(copy, tmp_path):
    out = tmp_path / "results"
    assert release.publish_run(copy, out) == 0
    for change in ("checksum", "row", "extra"):
        target = tmp_path / change
        shutil.copytree(out / copy.run_id, target)
        if change == "checksum":
            checksums = loads((target / "checksums.json").read_bytes())
            checksums["report.md"] = sha256(b"other")
            (target / "checksums.json").write_bytes(dumps(checksums))
        elif change == "row":
            edit(target / "assignments.jsonl", b'"accepted":true', b'"accepted":false')
        else:
            (target / "notes.txt").write_bytes(b"x\n")
        with pytest.raises(EvidenceError):
            publish.read_public(target, copy.run_id)


@needs_14
def test_stage14_bundle_matches_a_fresh_rebuild(copy):
    record = read_record(copy.records, "14-analysis")
    data = analysis.build(copy)
    summary = loads((copy.run_root / "14-analysis/summary.json").read_bytes())
    package = publish.render_package(data, run_id=copy.run_id, revision=record["revision"], attempts=record["attempt"],
                                     failures=summary["failures"])
    for name, body in package.items():
        assert (copy.run_root / "14-analysis/public" / name).read_bytes() == body
