"""Stage 00: replay the published paper and refuse unverifiable evidence.

The stage verifies pinned Git objects, materializes the four pinned inputs into
the private bundle, recomputes the paper in separate processes under two hash
seeds, compares the frozen PDF quantities and exercises negative controls for
the strict summary reader, the bundle verifier, resume identity and the
zero-budget dispatch guard. It never executes extracted historical code and
never probes a Kiro executable.
"""

import importlib.metadata
import json
import os
import platform
import re
import shutil
import sqlite3
import sys
import tempfile
import zlib
from dataclasses import dataclass, field
from pathlib import Path

from benchmark.evidence.preflight import EXPECTED_BLOBS, git_blob_id

from . import LAB_VERSION
from . import summary as summary_mod
from .canonical import EvidenceError, dumps, jsonl, loads, sha256
from .runroot import ensure_dir, list_bundle, write_tree
from .stage import (Context, LiveDispatchRefused, Outcome, baseline_verify, digest_files, identity_errors,
                    measured_files, python_version, verify_bundle)

RESEARCH_SOURCES = "f5124f9dfc5c8858a8d20908f3017f6c03c3027d"
ACP_COMMIT = "fb6b0ed409d06ec8012edd5ab7af22f72bafbb6d"
COMMITS = {
    "paper_appendix": "7a1f4778e7804050a1893cf8daca3ade0ea257a0",
    "research_sources": RESEARCH_SOURCES,
    "paper_baseline": "98e5d12c158d1024888229716692f5da8e198799",
    "paper_verification": "4db7ba6e98edc332e4f13559d9ed593ad1651340",
}
SOURCES = (
    ("proxy/kiro_mcp_proxy.py", "research", RESEARCH_SOURCES, "proxy/kiro_mcp_proxy.py",
     EXPECTED_BLOBS["proxy/kiro_mcp_proxy.py"], "sources/Agentic_research/proxy/kiro_mcp_proxy.py"),
    ("tests/proxy/fake_upstream.py", "research", RESEARCH_SOURCES, "tests/proxy/fake_upstream.py",
     EXPECTED_BLOBS["tests/proxy/fake_upstream.py"], "sources/Agentic_research/tests/proxy/fake_upstream.py"),
    ("reference/demo_jobs.json", "acp", ACP_COMMIT, "reference/demo_jobs.json",
     EXPECTED_BLOBS["demo_jobs.json"], "sources/ACP_test/reference/demo_jobs.json"),
    ("reference/expected_results.json", "acp", ACP_COMMIT, "reference/expected_results.json",
     EXPECTED_BLOBS["expected_results.json"], "sources/ACP_test/reference/expected_results.json"),
)
APPENDIX = (COMMITS["paper_appendix"], "docs/research/when-can-a-coding-agent-stop-reading.md")
PAPER_SCRIPT = "tests/review/paper.py"
PAPER_JSON = "docs/research/kiro-evidence-lab/paper/paper.json"
PAPER_PDF = "docs/research/kiro-evidence-lab/paper/evidence.pdf"
PAPER_ENVIRONMENT = {"python": "3.12.14", "pytest": "9.2.0", "tests_passed": 245, "tests_skipped": 1}

SUMMARY_MUTATIONS = (
    "duplicate_key", "nan_metric", "overflow_infinity", "boolean_attempts", "boolean_schema_version",
    "failures_exceed_attempts", "run_id_trailing_newline", "run_id_uppercase", "unknown_status",
    "unsafe_input_parent", "unsafe_input_absolute", "input_digest_mismatch", "null_metric_without_reason",
    "reason_for_measured_zero", "unknown_property", "absolute_path_leak", "short_revision",
    "unknown_evidence_type", "boolean_metric_count", "fail_without_failure",
)
BUNDLE_MUTATIONS = (
    "coordinated_summary_and_checksums", "swapped_ledger_rehashed", "swapped_ledger_plain",
    "deleted_file_rehashed", "extra_file", "summary_symlink", "stage_directory_symlink", "replayed_other_run",
)
RESUME_MUTATIONS = ("measured_file_changed", "python_version_changed")


@dataclass
class Config:
    commits: dict = field(default_factory=lambda: dict(COMMITS))
    acp_commit: str = ACP_COMMIT
    sources: tuple = SOURCES
    appendix: tuple = APPENDIX
    paper_script: str = PAPER_SCRIPT
    paper_json: str = PAPER_JSON
    paper_pdf: str = PAPER_PDF


# ---------------------------------------------------------------- pins

def check_pins(ctx, config, acp_root):
    rows, missing, mismatched, files = [], [], [], {}
    for label, commit in sorted(config.commits.items()):
        code, _, _ = ctx.run_command(["git", "cat-file", "-e", "%s^{commit}" % commit], env=ctx.clean_env())
        rows.append({"kind": "commit", "label": label, "id": commit, "present": code == 0})
        if code != 0:
            missing.append("commit %s (%s)" % (commit, label))
    acp_present = False
    if acp_root is not None and (Path(acp_root) / ".git").exists():
        code, _, _ = ctx.run_command(["git", "-C", str(acp_root), "cat-file", "-e", "%s^{commit}" % config.acp_commit],
                                     env=ctx.clean_env())
        acp_present = code == 0
    rows.append({"kind": "commit", "label": "acp_test", "id": config.acp_commit, "present": acp_present})
    if not acp_present:
        missing.append("sibling ACP_test commit %s" % config.acp_commit)
    for label, repository, commit, path, expected, target in config.sources:
        if repository == "acp" and not acp_present:
            rows.append({"kind": "blob", "label": label, "expected_git_blob": expected, "actual_git_blob": None,
                         "matches": False, "available": False})
            continue
        argv = ["git"] + (["-C", str(acp_root)] if repository == "acp" else []) + ["show", "%s:%s" % (commit, path)]
        code, data, _ = ctx.run_command(argv, env=ctx.clean_env())
        if code != 0:
            missing.append("object %s:%s" % (commit, path))
            rows.append({"kind": "blob", "label": label, "expected_git_blob": expected, "actual_git_blob": None,
                         "matches": False, "available": False})
            continue
        actual = git_blob_id(data)
        matches = actual == expected
        rows.append({"kind": "blob", "label": label, "expected_git_blob": expected, "actual_git_blob": actual,
                     "sha256": sha256(data), "bytes": len(data), "matches": matches, "available": True})
        if matches:
            files[target] = data
        else:
            mismatched.append(label)
    commit, path = config.appendix
    code, data, _ = ctx.run_command(["git", "show", "%s:%s" % (commit, path)], env=ctx.clean_env())
    appendix = None
    if code == 0:
        text = data.decode("utf-8", "replace")
        if "### Appendix A" in text and "~~~python" in text.split("### Appendix A", 1)[1]:
            code_text = text.split("### Appendix A", 1)[1].split("~~~python", 1)[1].split("~~~", 1)[0].strip()
            appendix = (code_text + "\n").encode("utf-8")
            files["sources/appendix_a.py"] = appendix
    if appendix is None:
        missing.append("appendix A in %s:%s" % (commit, path))
    rows.append({"kind": "appendix", "label": "appendix_a.py", "available": appendix is not None,
                 "sha256": sha256(appendix) if appendix else None, "executed_by_bootstrap": False})
    return rows, missing, mismatched, files


# ---------------------------------------------------------------- paper replay

def publication_bytes(study):
    """Byte format used by benchmark.evidence.publication.publish_comparisons."""
    return (json.dumps(study, sort_keys=True, indent=2, allow_nan=False) + "\n").encode("utf-8")


def recompute_paper(ctx, config, seeds):
    committed = (ctx.repo_root / config.paper_json).read_bytes()
    runs, study = [], None
    for seed in seeds:
        code, out, _ = ctx.run_command([sys.executable, str(ctx.repo_root / config.paper_script)],
                                       env=ctx.clean_env(PYTHONHASHSEED=seed), timeout=600)
        row = {"seed": seed, "exit": code, "stdout_sha256": sha256(out), "identical": False}
        if code == 0:
            try:
                parsed = loads(out)
                row["identical"] = publication_bytes(parsed) == committed
                study = parsed if study is None else study
            except EvidenceError as exc:
                row["error"] = str(exc)
        runs.append(row)
    return runs, study, sha256(committed)


def lookup(document, dotted):
    value = document
    for key in dotted.split("."):
        if type(value) is not dict or key not in value:
            raise KeyError(dotted)
        value = value[key]
    return value


def compare_claims(study, claims):
    rows = []
    for name in sorted(claims):
        try:
            observed = lookup(study, name) if study is not None else None
            found = study is not None
        except KeyError:
            observed, found = None, False
        rows.append({"claim": name, "study": name.split(".", 1)[0], "pdf": claims[name], "recomputed": observed,
                     "found": found, "match": found and observed == claims[name] and type(observed) is type(claims[name])})
    return rows


def pdf_page_count(data):
    """Count pages from the largest /Type /Pages /Count, including compressed object streams."""
    if not data.startswith(b"%PDF-"):
        return None, "file is not a PDF"
    chunks = [data]
    for match in re.finditer(rb"stream\r?\n", data):
        end = data.find(b"endstream", match.end())
        if end < 0:
            continue
        try:
            chunks.append(zlib.decompressobj().decompress(data[match.end():end]))
        except zlib.error:
            continue
    counts = []
    for chunk in chunks:
        for match in re.finditer(rb"/Type\s*/Pages\b", chunk):
            start = chunk.rfind(b"<<", 0, match.start())
            stop = chunk.find(b">>", match.end())
            if start < 0 or stop < 0:
                continue
            found = re.search(rb"/Count\s+(\d+)", chunk[start:stop])
            if found:
                counts.append(int(found.group(1)))
    if not counts:
        return None, "page tree not found by the standard-library parser"
    return max(counts), None


# ---------------------------------------------------------------- controls

def _base_summary():
    return {
        "schema_version": 1, "stage": "00-bootstrap", "run_id": "control-run", "revision": "a" * 40,
        "evidence_type": "deterministic offline", "status": "PASS", "inputs": {"input.txt": sha256(b"control\n")},
        "metrics": {"assigned": 3, "credits": None, "missing_reasons": {"credits": "no meter in this control"}},
        "attempts": 1, "failures": 0, "live_status": "NOT RUN", "limitations": ["control"], "next_command": None,
    }


def _summary_variant(name):
    base = _base_summary()
    compact = lambda value: json.dumps(value, sort_keys=True, separators=(",", ":"))  # noqa: E731
    if name == "valid":
        return compact(base)
    if name == "valid_subcohorts":
        base["metrics"] = {"subcohorts": {"direct": {"evidence_type": "direct MCP", "calls": 4},
                                          "proxied": {"evidence_type": "proxied MCP", "calls": 4}}}
        return compact(base)
    if name == "duplicate_key":
        return '{"status":"FAIL",' + compact(base)[1:]
    if name in ("nan_metric", "overflow_infinity"):
        base["metrics"]["ratio"] = "__VALUE__"
        return compact(base).replace('"__VALUE__"', "NaN" if name == "nan_metric" else "1e999")
    edits = {
        "boolean_attempts": ("attempts", True), "boolean_schema_version": ("schema_version", True),
        "run_id_trailing_newline": ("run_id", "control-run\n"), "run_id_uppercase": ("run_id", "Control-run"),
        "unknown_status": ("status", "PASSED"), "unknown_property": ("score", 1),
        "absolute_path_leak": ("limitations", ["see /home/operator/run/ledger"]),
        "short_revision": ("revision", "1eac7bc"), "unknown_evidence_type": ("evidence_type", "live-ish"),
    }
    if name in edits:
        key, value = edits[name]
        base[key] = value
    elif name == "failures_exceed_attempts":
        base["failures"] = 2
    elif name == "unsafe_input_parent":
        base["inputs"] = {"../outside.txt": sha256(b"x")}
    elif name == "unsafe_input_absolute":
        base["inputs"] = {"/etc/passwd": sha256(b"x")}
    elif name == "input_digest_mismatch":
        base["inputs"] = {"input.txt": sha256(b"different\n")}
    elif name == "null_metric_without_reason":
        base["metrics"] = {"assigned": 3, "credits": None}
    elif name == "reason_for_measured_zero":
        base["metrics"] = {"assigned": 3, "credits": 0, "missing_reasons": {"credits": "not metered"}}
    elif name == "boolean_metric_count":
        base["metrics"] = {"assigned": True}
    elif name == "fail_without_failure":
        base["status"] = "FAIL"
    else:
        raise KeyError(name)
    return compact(base)


def _baseline_accepts_summary(text):
    try:
        value = json.loads(text)
        return (type(value) is dict and all(k in value for k in summary_mod.REQUIRED)
                and value.get("status") in summary_mod.STATUSES)
    except ValueError:
        return False


def _treatment_accepts_summary(text, root):
    try:
        parsed = summary_mod.parse(text.encode("utf-8"))
        return not summary_mod.input_errors(parsed, root, None)
    except EvidenceError:
        return False


def summary_controls(scratch):
    root = ensure_dir(Path(scratch) / "summary-inputs")
    (root / "input.txt").write_bytes(b"control\n")
    rows = []
    for name in ("valid", "valid_subcohorts") + SUMMARY_MUTATIONS:
        text = _summary_variant(name)
        rows.append({"case": name, "valid": name.startswith("valid"),
                     "treatment_accepts": _treatment_accepts_summary(text, root),
                     "baseline_accepts": _baseline_accepts_summary(text)})
    return rows


def _rehash(directory):
    digests = list_bundle(directory)
    digests.pop("checksums.json", None)
    (Path(directory) / "checksums.json").write_bytes(dumps(digests))


def _make_bundle(directory, run_id, ledger_rows):
    document = _base_summary()
    document["run_id"] = run_id
    document["inputs"] = {}
    write_tree(directory, {"summary.json": dumps(document), "EVIDENCE.md": b"# control\n",
                           "private/ledger.jsonl": jsonl(ledger_rows)})
    _rehash(directory)
    return {"stage": "00-bootstrap", "run_id": run_id, "revision": "a" * 40, "status": "PASS", "attempt": 1,
            "files": list_bundle(directory)}


def bundle_controls(scratch):
    scratch = Path(scratch)
    genuine = ensure_dir(scratch / "genuine")
    other = ensure_dir(scratch / "other")
    record = _make_bundle(genuine, "control-run", [{"case": "a", "result": "pass"}])
    _make_bundle(other, "other-run", [{"case": "a", "result": "fail"}])
    outside = ensure_dir(scratch / "outside")
    rows = []
    for index, name in enumerate(("untouched",) + BUNDLE_MUTATIONS):
        parent = ensure_dir(scratch / ("case-%02d" % index))
        target = parent / "00-bootstrap"
        shutil.copytree(genuine, target, symlinks=True)
        if name == "coordinated_summary_and_checksums":
            document = loads((target / "summary.json").read_bytes())
            document["metrics"]["assigned"] = 4
            (target / "summary.json").write_bytes(dumps(document))
            _rehash(target)
        elif name in ("swapped_ledger_rehashed", "swapped_ledger_plain"):
            shutil.copyfile(other / "private/ledger.jsonl", target / "private/ledger.jsonl")
            if name == "swapped_ledger_rehashed":
                _rehash(target)
        elif name == "deleted_file_rehashed":
            (target / "EVIDENCE.md").unlink()
            _rehash(target)
        elif name == "extra_file":
            (target / "private/extra.txt").write_bytes(b"unrecorded\n")
            _rehash(target)
        elif name == "summary_symlink":
            copy = outside / ("summary-%02d.json" % index)
            shutil.copyfile(target / "summary.json", copy)
            (target / "summary.json").unlink()
            os.symlink(copy, target / "summary.json")
        elif name == "stage_directory_symlink":
            moved = outside / ("bundle-%02d" % index)
            os.rename(target, moved)
            os.symlink(moved, target, target_is_directory=True)
        elif name == "replayed_other_run":
            shutil.rmtree(target)
            shutil.copytree(other, target, symlinks=True)
        errors, _ = verify_bundle(target, record, stage="00-bootstrap", run_id="control-run")
        rows.append({"case": name, "valid": name == "untouched", "treatment_accepts": not errors,
                     "baseline_accepts": baseline_verify(target), "first_error": errors[0] if errors else None})
    return rows


def resume_controls(ctx, measured):
    rows = []
    for name in ("unchanged",) + RESUME_MUTATIONS:
        record = {"measured": dict(measured), "python": python_version(), "revision": ctx.revision}
        python = python_version()
        if name == "measured_file_changed":
            first = sorted(record["measured"])[0]
            record["measured"][first] = "0" * 64
        elif name == "python_version_changed":
            python = "0.0.0-control"
        errors = identity_errors(record, ctx.repo_root, python=python)
        rows.append({"case": name, "valid": name == "unchanged", "treatment_accepts": not errors})
    return rows


def dispatch_controls(ctx, scratch):
    """Fake agents write a sentinel if started. A broken guard therefore runs only the fake."""
    sentinel = Path(scratch) / "agent-started"
    fake = Path(scratch) / "fake-agent"
    named = ensure_dir(Path(scratch) / "bin") / "kiro-cli"
    for path in (fake, named):
        path.write_text("#!/bin/sh\necho started > '%s'\n" % sentinel, encoding="utf-8")
        path.chmod(0o700)
    rows = []
    for name, argv, extra in (("named_kiro_cli", [str(named), "chat", "--no-interactive"], {}),
                              ("configured_kiro_bin", [str(fake), "chat"], {"KIRO_BIN": str(fake)}),
                              ("configured_second_agent", [str(fake)], {"SECOND_AGENT": str(fake)})):
        probe = Context(ctx.spec, ctx.run, ctx.revision, ctx.attempt, {**ctx.environ, **extra,
                                                                       "LIVE_BUDGET_CREDITS": "0"}, {}, {})
        try:
            probe.run_command(argv)
            refused = False
        except LiveDispatchRefused:
            refused = True
        rows.append({"case": name, "refused": refused, "process_started": sentinel.exists()})
    return rows


# ---------------------------------------------------------------- environment

def tool_versions(ctx):
    code, out, _ = ctx.run_command(["git", "--version"], env=ctx.clean_env())
    try:
        pytest_version = importlib.metadata.version("pytest")
    except importlib.metadata.PackageNotFoundError:
        pytest_version = "absent"
    available = {name: shutil.which(name) is not None for name in ("pdflatex", "pdfinfo", "pdftotext", "pwsh", "gs")}
    return {
        "python": python_version(), "python_implementation": platform.python_implementation(),
        "pytest": pytest_version, "git": out.decode("ascii", "replace").strip() if code == 0 else "unavailable",
        "sqlite": sqlite3.sqlite_version, "platform": "%s %s" % (platform.system(), platform.machine()),
        "available": available,
    }


def _historical(replay_root):
    from benchmark.evidence.integrity import FILES, execution_matches
    rows = []
    for stage in sorted(FILES):
        rows.append({"stage": stage, "verified": bool(execution_matches(stage, Path(replay_root) / stage))})
    return rows


def _count(rows, key):
    return sum(1 for row in rows if row[key])


# ---------------------------------------------------------------- stage

def execute(ctx, config=None):
    config = config or Config()
    plan = ctx.plan_parameters()
    limitations = []
    errors = []
    if (tuple(plan.get("summary_mutations", ())) != SUMMARY_MUTATIONS
            or tuple(plan.get("bundle_mutations", ())) != BUNDLE_MUTATIONS
            or tuple(plan.get("resume_mutations", ())) != RESUME_MUTATIONS):
        errors.append("registered controls differ from the frozen plan")
    acp_root = ctx.options.get("acp_test") or (ctx.repo_root.parent / "ACP_test")
    pin_rows, missing, mismatched, pinned_files = check_pins(ctx, config, acp_root)
    if mismatched:
        errors.append("pinned bytes differ: %s" % ", ".join(mismatched))

    seeds = [str(seed) for seed in plan.get("hash_seeds", [])]
    replay_rows, study, committed_digest = recompute_paper(ctx, config, seeds)
    if not seeds or not all(row["identical"] for row in replay_rows):
        errors.append("paper recomputation differs from the committed paper.json")
    claims = plan.get("pdf_claims", {})
    claim_rows = compare_claims(study, claims)
    if not claims or not all(row["match"] for row in claim_rows):
        errors.append("recomputed values differ from the frozen PDF quantities")
    by_study = {}
    for row in claim_rows:
        cell = by_study.setdefault(row["study"], {"checked": 0, "matched": 0})
        cell["checked"] += 1
        cell["matched"] += int(row["match"])
    pdf_path = ctx.repo_root / config.paper_pdf
    pages, page_reason = pdf_page_count(pdf_path.read_bytes()) if pdf_path.is_file() else (None, "PDF absent")

    with tempfile.TemporaryDirectory(dir=ensure_dir(ctx.private_dir)) as scratch:
        os.chmod(scratch, 0o700)
        summary_rows = summary_controls(ensure_dir(Path(scratch) / "summary"))
        bundle_rows = bundle_controls(ensure_dir(Path(scratch) / "bundle"))
        dispatch_rows = dispatch_controls(ctx, ensure_dir(Path(scratch) / "dispatch"))
    measured = digest_files(ctx.repo_root, measured_files(ctx.repo_root, list(ctx.spec.measured)))
    resume_rows = resume_controls(ctx, measured)
    for label, rows in (("summary", summary_rows), ("bundle", bundle_rows), ("resume", resume_rows)):
        if any(row["treatment_accepts"] != row["valid"] for row in rows):
            errors.append("%s control misclassified" % label)
    if not all(row["refused"] and not row["process_started"] for row in dispatch_rows):
        errors.append("zero-budget dispatch guard failed")
    baseline_summary = sum(1 for r in summary_rows if not r["valid"] and not r["baseline_accepts"])
    baseline_bundle = sum(1 for r in bundle_rows if not r["valid"] and not r["baseline_accepts"])
    if baseline_summary == len(SUMMARY_MUTATIONS) or baseline_bundle == len(BUNDLE_MUTATIONS):
        limitations.append("The baseline refused every mutation in one family, so that family does not discriminate.")

    historical = None
    replay_root = ctx.options.get("paper_replay")
    if replay_root:
        historical = _historical(replay_root)
    tools = tool_versions(ctx)
    environ = ctx.environ
    environment = {
        "live_budget_credits": ctx.budget, "kiro_bin": "set, never executed" if environ.get("KIRO_BIN") else "empty",
        "second_agent": "set, never executed" if environ.get("SECOND_AGENT") else "empty",
        "github_write": environ.get("GITHUB_WRITE", "unset"), "kiro_probed": False,
    }
    client = {key: str(ctx.options.get(key) or "unknown") for key in ("surface", "model", "effort", "thinking")}
    client["source"] = str(ctx.options.get("client_source") or "not observed")

    if errors:
        status = "FAIL"
    elif missing:
        status = "NOT RUN"
        limitations.append("Missing pinned prerequisites: %s." % "; ".join(missing))
    else:
        status = "PASS"
    differences = [row for row in claim_rows if not row["match"]]
    environment_differences = []
    if tools["python"] != PAPER_ENVIRONMENT["python"]:
        environment_differences.append("Python %s here versus %s for the paper." % (tools["python"],
                                                                                     PAPER_ENVIRONMENT["python"]))
    if tools["pytest"] != PAPER_ENVIRONMENT["pytest"]:
        environment_differences.append("pytest %s here versus %s." % (tools["pytest"], PAPER_ENVIRONMENT["pytest"]))
    for name in ("pdfinfo", "pdftotext", "pdflatex", "pwsh"):
        if not tools["available"][name]:
            environment_differences.append("%s is not installed, so checks that need it are NOT RUN." % name)
    limitations.extend(environment_differences)
    limitations.extend([
        "A successful bootstrap is setup evidence only. It is never evidence of an agent improvement.",
        "All control cases were authored by the implementing session, which could read them.",
        "Integrity checks assume a trusted checkout, exclusive execution and private records. They do not "
        "authenticate a user or prevent replay by a writer who can also edit the records directory.",
        "The dispatch guard covers processes started by the lab itself, not programs a child process might start.",
    ])
    if pages is None:
        limitations.append("PDF page count unavailable: %s." % page_reason)

    metrics = {
        "replay": {"seeds": len(replay_rows), "identical": _count(replay_rows, "identical"),
                   "committed_paper_sha256": committed_digest,
                   "recomputed_sha256": sorted({row["stdout_sha256"] for row in replay_rows})},
        "pdf_claims": {"checked": len(claim_rows), "matched": _count(claim_rows, "match"), "by_study": by_study,
                       "differences": [row["claim"] for row in differences]},
        "pdf_pages": pages, "pdf_pages_expected": plan.get("expected_pdf_pages"),
        "pins": {"commits_checked": sum(1 for r in pin_rows if r["kind"] == "commit"),
                 "commits_present": sum(1 for r in pin_rows if r["kind"] == "commit" and r["present"]),
                 "sources_checked": sum(1 for r in pin_rows if r["kind"] == "blob"),
                 "sources_matched": sum(1 for r in pin_rows if r["kind"] == "blob" and r["matches"]),
                 "missing": missing, "mismatched": mismatched},
        "controls": {
            "summary": {"assigned": len(summary_rows), "unstarted": 0, "mutations": len(SUMMARY_MUTATIONS),
                        "treatment_refused": sum(1 for r in summary_rows if not r["valid"] and not r["treatment_accepts"]),
                        "baseline_refused": baseline_summary,
                        "valid_controls": sum(1 for r in summary_rows if r["valid"]),
                        "treatment_valid_accepted": sum(1 for r in summary_rows if r["valid"] and r["treatment_accepts"]),
                        "baseline_valid_accepted": sum(1 for r in summary_rows if r["valid"] and r["baseline_accepts"])},
            "bundle": {"assigned": len(bundle_rows), "unstarted": 0, "mutations": len(BUNDLE_MUTATIONS),
                       "treatment_refused": sum(1 for r in bundle_rows if not r["valid"] and not r["treatment_accepts"]),
                       "baseline_refused": baseline_bundle,
                       "treatment_valid_accepted": sum(1 for r in bundle_rows if r["valid"] and r["treatment_accepts"]),
                       "baseline_valid_accepted": sum(1 for r in bundle_rows if r["valid"] and r["baseline_accepts"])},
            "resume": {"assigned": len(resume_rows), "mutations": len(RESUME_MUTATIONS),
                       "treatment_refused": sum(1 for r in resume_rows if not r["valid"] and not r["treatment_accepts"]),
                       "treatment_valid_accepted": sum(1 for r in resume_rows if r["valid"] and r["treatment_accepts"])},
            "zero_budget": {"requests": len(dispatch_rows), "refused": _count(dispatch_rows, "refused"),
                            "processes_started": _count(dispatch_rows, "process_started")},
        },
        "historical_pipeline": None if historical is None else {
            "stages_checked": len(historical), "stages_verified": _count(historical, "verified")},
        "environment": environment, "tools": tools, "client": client,
        "missing_reasons": {},
    }
    if pages is None:
        metrics["missing_reasons"]["pdf_pages"] = page_reason
    if historical is None:
        metrics["missing_reasons"]["historical_pipeline"] = "no --paper-replay root supplied"
    if not metrics["missing_reasons"]:
        del metrics["missing_reasons"]

    manifest = {
        "schema_version": 1, "lab_version": LAB_VERSION, "run_id": ctx.run_id, "revision": ctx.revision,
        "measured_sources": measured, "pinned_objects": pin_rows,
        "authorized_fixtures": {target: sha256(data) for target, data in sorted(pinned_files.items())},
        "tools": tools, "client": client, "environment": environment,
        "plan": {"path": ctx.spec.plan, "sha256": ctx.repo_digest(ctx.spec.plan), "study_id": plan.get("study_id")},
        "stage_dependencies": ctx.options.get("dependencies", {}),
        "paper": {"script": config.paper_script, "json": config.paper_json, "json_sha256": committed_digest},
    }
    ledger = ([dict(r, family="pin") for r in pin_rows] + [dict(r, family="replay") for r in replay_rows]
              + [dict(r, family="claim") for r in claim_rows] + [dict(r, family="summary_control") for r in summary_rows]
              + [dict(r, family="bundle_control") for r in bundle_rows]
              + [dict(r, family="resume_control") for r in resume_rows]
              + [dict(r, family="dispatch_control") for r in dispatch_rows]
              + [dict(r, family="historical") for r in historical or []])
    inputs = {config.paper_json: committed_digest, config.paper_script: ctx.repo_digest(config.paper_script)}
    if pdf_path.is_file():
        inputs[config.paper_pdf] = sha256(pdf_path.read_bytes())
    return Outcome(
        status=status, evidence_type="deterministic offline", metrics=metrics, limitations=limitations,
        evidence_md=render(metrics, claim_rows, summary_rows, bundle_rows, resume_rows, dispatch_rows, historical,
                           environment_differences, errors, missing),
        inputs=inputs, files={"manifest.json": dumps(manifest)},
        private_files={"%s" % k: v for k, v in pinned_files.items()}, ledger=ledger,
    )


DEPENDENCY_REASONS = (
    ("01-oracle", "uses the pinned ACP_test fixtures materialized and verified here"),
    ("02-synthesis to 04-freshness", "extend the warehouse, transfer and freshness studies replayed here"),
    ("05-acp onward", "rely on the strict summary reader, completion records and the zero-budget guard"),
    ("14-analysis", "publishes only bundles that verify against these records"),
)


def render(metrics, claim_rows, summary_rows, bundle_rows, resume_rows, dispatch_rows, historical,
           environment_differences, errors, missing):
    lines = ["", "## Per-study reproduction", "", "| Study | PDF quantities | Matched |", "|---|---:|---:|"]
    for study, cell in sorted(metrics["pdf_claims"]["by_study"].items()):
        lines.append("| %s | %d | %d |" % (study, cell["checked"], cell["matched"]))
    replay = metrics["replay"]
    lines += ["", "Separate-process recomputation of `tests/review/paper.py` matched the committed `paper.json` "
              "bytes under %d of %d hash seeds. Committed SHA-256 `%s`." % (replay["identical"], replay["seeds"],
                                                                         replay["committed_paper_sha256"])]
    if metrics["pdf_pages"] is not None:
        lines.append("The standard-library PDF parse found %d pages (expected %s)." % (
            metrics["pdf_pages"], metrics["pdf_pages_expected"]))
    lines += ["", "## Differences from the PDF", ""]
    differences = [row for row in claim_rows if not row["match"]]
    lines += ["- %s: PDF %s, recomputed %s" % (r["claim"], r["pdf"], r["recomputed"]) for r in differences] or [
        "- None among %d frozen quantities." % len(claim_rows)]
    lines += ["- Environment: %s" % item for item in environment_differences]
    pins = metrics["pins"]
    lines += ["", "## Pinned inputs", "",
              "%d/%d commits present and %d/%d pinned blobs matched. Missing: %s. Mismatched: %s." % (
                  pins["commits_present"], pins["commits_checked"], pins["sources_matched"], pins["sources_checked"],
                  ", ".join(missing) or "none", ", ".join(pins["mismatched"]) or "none"),
              "The appendix script was extracted and hashed but not executed by the bootstrap."]
    if historical is not None:
        lines.append("Historical pipeline bundles verified against the existing integrity index: %d/%d." % (
            sum(1 for r in historical if r["verified"]), len(historical)))
    lines += ["", "## Negative controls", "", "| Family | Case | Valid | Treatment accepts | Baseline accepts |",
              "|---|---|---|---|---|"]
    for family, rows in (("summary", summary_rows), ("bundle", bundle_rows)):
        for row in rows:
            lines.append("| %s | %s | %s | %s | %s |" % (family, row["case"], row["valid"], row["treatment_accepts"],
                                                         row["baseline_accepts"]))
    for row in resume_rows:
        lines.append("| resume | %s | %s | %s | n/a |" % (row["case"], row["valid"], row["treatment_accepts"]))
    for row in dispatch_rows:
        lines.append("| zero budget | %s | False | %s | n/a |" % (row["case"], not row["refused"]))
    controls = metrics["controls"]
    lines += ["", "Treatment refused %d/%d summary mutations (baseline %d/%d) and %d/%d bundle mutations "
              "(baseline %d/%d). Resume identity refused %d/%d. Zero-budget requests refused %d/%d with %d "
              "processes started." % (
                  controls["summary"]["treatment_refused"], controls["summary"]["mutations"],
                  controls["summary"]["baseline_refused"], controls["summary"]["mutations"],
                  controls["bundle"]["treatment_refused"], controls["bundle"]["mutations"],
                  controls["bundle"]["baseline_refused"], controls["bundle"]["mutations"],
                  controls["resume"]["treatment_refused"], controls["resume"]["mutations"],
                  controls["zero_budget"]["refused"], controls["zero_budget"]["requests"],
                  controls["zero_budget"]["processes_started"])]
    if errors:
        lines += ["", "## Failed checks", ""] + ["- %s" % e for e in errors]
    lines += ["", "## Dependency reasons", ""] + ["- %s %s." % pair for pair in DEPENDENCY_REASONS]
    lines += ["", "## Reusing this stage", "",
              "A new run never copies these scores. It may cite this bundle after "
              "`python3 -m benchmark.lab verify --run-root \"$LAB_RUN\" --stage 00-bootstrap` passes, recording "
              "the predecessor run ID, stage and completion record digest. See `benchmark/lab/README.md`."]
    return "\n".join(lines) + "\n"
