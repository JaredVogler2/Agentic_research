"""Release a reconciled lab run into a new public directory.

The procedure rebuilds the complete analysis from original inputs, compares
canonical bytes with the Stage 14 bundle, validates the package with the public
reader inside a private staging directory and renames it atomically into a new
destination. A byte-identical repeat is a no-op. A conflicting destination, an
output under the private input root or any reconciliation failure is refused
with no destination change. Nothing is transmitted anywhere.
"""

import os
import secrets
import shutil
import sys
from pathlib import Path

from . import analysis
from .canonical import EvidenceError, dumps
from .publish import read_public, render_package
from .runroot import open_run, read_record
from .stage import verify_bundle


def _inside(path, root):
    try:
        Path(path).resolve().relative_to(Path(root).resolve())
        return True
    except ValueError:
        return False


def publish_lab(lab_run_root, out, *, stream=None):
    """Open the private run root, then publish it. Returns a process exit code."""
    stream = stream or sys.stderr
    try:
        if ".." in Path(out).parts or ".." in Path(lab_run_root).parts:
            raise EvidenceError("path traversal refused")
        run = open_run(lab_run_root)
    except (OSError, EvidenceError) as exc:
        print("REFUSED: %s" % exc, file=stream)
        return 1
    return publish_run(run, out, stream=stream)


def publish_run(run, out, *, stream=None):
    """Rebuild, compare with Stage 14, validate, stage and rename. Returns a process exit code."""
    stream = stream or sys.stderr
    try:
        if ".." in Path(out).parts:
            raise EvidenceError("path traversal refused")
        if _inside(out, run.run_root) or _inside(out, run.repo_root / ".kiro-validation"):
            raise EvidenceError("output under the private input root refused")
        record = read_record(run.records, "14-analysis")
        problems, summary = verify_bundle(run.run_root / "14-analysis", record, stage="14-analysis", run_id=run.run_id)
        if problems:
            raise EvidenceError("Stage 14 bundle does not verify: %s" % problems[0])
        _, problems, _, _ = analysis.reconcile_stage(run, "14-analysis", {})
        if problems:
            raise EvidenceError(problems[0])
        data = analysis.build(run)
        package = render_package(data, run_id=record["run_id"], revision=record["revision"],
                                 attempts=record["attempt"], failures=summary["failures"])
        stage_dir = run.run_root / "14-analysis"
        for name, body in package.items():
            if (stage_dir / "public" / name).read_bytes() != body:
                raise EvidenceError("rebuilt %s differs from Stage 14" % name)
        for name, body in (("reconciliation.json", dumps(data["reconciliation"])), ("cohorts.json", dumps(data["cohorts"])),
                           ("report.md", data["private_report"].encode("utf-8"))):
            if (stage_dir / "private" / name).read_bytes() != body:
                raise EvidenceError("rebuilt private %s differs from Stage 14" % name)
    except (OSError, EvidenceError) as exc:
        print("REFUSED: %s" % exc, file=stream)
        return 1
    out = Path(out)
    destination = out / record["run_id"]
    if os.path.lexists(destination):
        try:
            existing = {name: (destination / name).read_bytes() for name in sorted(os.listdir(destination))}
        except OSError:
            existing = None
        if existing == package and not destination.is_symlink():
            print("UNCHANGED: %s/%s" % (out.as_posix().rstrip("/"), record["run_id"]), file=stream)
            return 0
        print("REFUSED: a different publication already exists for %s" % record["run_id"], file=stream)
        return 1
    if not out.exists():
        out.mkdir(parents=True)
        os.chmod(out, 0o755)
    staging = out / (".staging-%s" % secrets.token_hex(6))
    os.mkdir(staging, 0o700)
    try:
        for name, body in package.items():
            fd = os.open(staging / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o644)
            with os.fdopen(fd, "wb") as handle:
                handle.write(body)
            os.chmod(staging / name, 0o644)
        read_public(staging, record["run_id"])
        os.chmod(staging, 0o755)
        os.rename(staging, destination)
    except (OSError, EvidenceError) as exc:
        shutil.rmtree(staging, ignore_errors=True)
        print("REFUSED: staged package failed validation: %s" % exc, file=stream)
        return 1
    print("PUBLISHED: %s/%s" % (out.as_posix().rstrip("/"), record["run_id"]), file=stream)
    return 0
