"""Pinned-input preflight for the Kiro evidence validation series."""

import hashlib
import importlib.metadata
import json
import os
import platform
import shutil
import subprocess
from pathlib import Path

PAPER_REVISION = "7a1f4778e7804050a1893cf8daca3ade0ea257a0"
RESEARCH_REVISION = "f5124f9dfc5c8858a8d20908f3017f6c03c3027d"
ACP_REVISION = "fb6b0ed409d06ec8012edd5ab7af22f72bafbb6d"
EXPECTED_BLOBS = {
    "proxy/kiro_mcp_proxy.py": "db9666fd7512cdd23ae39f26caf37564f5a2fdb1",
    "tests/proxy/fake_upstream.py": "91b09e0874ae804d23990b12ede06d83983ad552",
    "demo_jobs.json": "be0883ec2c26d20f432fccdb504ee08052283321",
    "expected_results.json": "ef7583327b82a0461180e3c2c50e7ea37c43022a",
}


def git_blob_id(data):
    header = ("blob %d\0" % len(data)).encode("ascii")
    return hashlib.sha1(header + data).hexdigest()


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def command_output(args, cwd=None):
    try:
        completed = subprocess.run(
            args,
            cwd=str(cwd) if cwd else None,
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=20,
        )
        return completed.stdout.strip()
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        output = getattr(exc, "stdout", None)
        return output.strip() if isinstance(output, str) and output.strip() else None


def tool_versions(repository_root):
    try:
        pytest_version = importlib.metadata.version("pytest")
    except importlib.metadata.PackageNotFoundError:
        pytest_version = None
    kiro_path = shutil.which("kiro-cli")
    return {
        "python": platform.python_version(),
        "python_executable": os.path.realpath(os.sys.executable),
        "pytest": pytest_version,
        "kiro_cli": command_output([kiro_path, "--version"]) if kiro_path else None,
        "kiro_cli_path": kiro_path,
        "working_revision": command_output(["git", "rev-parse", "HEAD"], repository_root),
        "working_status": (command_output(["git", "status", "--short"], repository_root) or "").splitlines(),
    }


def inspect_file(path, expected_blob, label):
    path = Path(path).resolve()
    record = {
        "label": label,
        "path": str(path),
        "expected_git_blob": expected_blob,
        "exists": path.is_file(),
    }
    if not path.is_file():
        record.update({"actual_git_blob": None, "sha256": None, "bytes": None, "matches": False})
        return record
    data = path.read_bytes()
    actual = git_blob_id(data)
    record.update({
        "actual_git_blob": actual,
        "sha256": sha256(data),
        "bytes": len(data),
        "matches": actual == expected_blob,
    })
    return record


def dataset_inventory(fixtures):
    fixtures = Path(fixtures)
    demo = json.loads((fixtures / "demo_jobs.json").read_text(encoding="utf-8"))
    expected = json.loads((fixtures / "expected_results.json").read_text(encoding="utf-8"))
    jobs = demo.get("jobs", [])
    aircraft = demo.get("aircraft", [])
    actual_counts = {
        "aircraft": len(aircraft),
        "jobs": len(jobs),
        "cc3Jobs": sum(row.get("charge_code") == "CC3" for row in jobs),
        "cc4Jobs": sum(row.get("charge_code") == "CC4" for row in jobs),
    }
    expected_counts = expected.get("fixtureCounts", {})
    return {
        "dataset_id": demo.get("datasetId"),
        "expected_dataset_id": expected.get("datasetId"),
        "dataset_identity_matches": demo.get("datasetId") == expected.get("datasetId"),
        "data_classification": demo.get("dataClassification"),
        "actual_counts": actual_counts,
        "published_counts": expected_counts,
        "counts_match": actual_counts == expected_counts,
        "published_summary_cases": len(expected.get("summaryCases", [])),
        "published_error_cases": len(expected.get("errorCases", [])),
    }


def run_preflight(fixtures, out, research_sources, repository_root):
    fixtures = Path(fixtures).resolve()
    out = Path(out).resolve()
    research_sources = Path(research_sources).resolve()
    repository_root = Path(repository_root).resolve()
    out.mkdir(parents=True, exist_ok=True)

    file_specs = [
        (research_sources / "proxy/kiro_mcp_proxy.py", EXPECTED_BLOBS["proxy/kiro_mcp_proxy.py"], "proxy/kiro_mcp_proxy.py"),
        (research_sources / "tests/proxy/fake_upstream.py", EXPECTED_BLOBS["tests/proxy/fake_upstream.py"], "tests/proxy/fake_upstream.py"),
        (fixtures / "demo_jobs.json", EXPECTED_BLOBS["demo_jobs.json"], "reference/demo_jobs.json"),
        (fixtures / "expected_results.json", EXPECTED_BLOBS["expected_results.json"], "reference/expected_results.json"),
    ]
    files = [inspect_file(path, expected, label) for path, expected, label in file_specs]
    errors = []
    for record in files:
        if not record["exists"]:
            errors.append("missing frozen input: %s" % record["label"])
        elif not record["matches"]:
            errors.append("Git blob mismatch: %s" % record["label"])

    inventory = None
    try:
        inventory = dataset_inventory(fixtures)
        if not inventory["dataset_identity_matches"]:
            errors.append("fixture and expectation dataset IDs differ")
        if not inventory["counts_match"]:
            errors.append("fixture counts differ from published counts")
        if inventory["published_summary_cases"] != 5:
            errors.append("expected five published summary cases")
    except (OSError, ValueError, TypeError) as exc:
        errors.append("cannot parse fixture documents: %s" % exc)

    manifest = {
        "schema_version": 1,
        "status": "PASS" if not errors else "FAIL",
        "source_revisions": {
            "paper": PAPER_REVISION,
            "agentic_research_baseline": RESEARCH_REVISION,
            "acp_test": ACP_REVISION,
        },
        "resolved_paths": {
            "fixtures": str(fixtures),
            "research_sources": str(research_sources),
            "repository_root": str(repository_root),
            "output": str(out),
        },
        "files": files,
        "dataset": inventory,
        "tools": tool_versions(repository_root),
        "errors": errors,
    }
    manifest_path = out / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return manifest, manifest_path
