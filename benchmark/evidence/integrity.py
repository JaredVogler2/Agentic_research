"""Keep local execution records outside editable evidence bundles.

The trust boundary is the checkout (including its private integrity directory)
and stage execution. A run may be copied, and a writer can replace it with a
previously recorded valid output. These checks detect post-run edits under
that boundary. They do not authenticate a host, user, or live invocation.
"""

import hashlib
import json
import os
import re
from pathlib import Path
import tempfile


INDEX = Path(__file__).resolve().parents[2] / ".kiro-validation" / "integrity"
FILES = {
    "00-preflight": ("manifest.json",),
    "01-replay": ("replay.json",),
    "02-verify": ("verify.json",),
    "03-views": ("views.json",),
    "04-metering": (
        "summary.json", "events.jsonl", "proxy-events.jsonl", "concurrent-events.jsonl",
        "proxy-stats.jsonl", "fake-upstream.jsonl", "proxy-config.json",
    ),
    "05-canary": ("case-report.json",),
    "06-controller": ("summary.json", "ledger.jsonl", "manifest.json", "native-spec.json", "compact-spec.json"),
    "07-trial": ("manifest.json", "attempts.jsonl", "grades.jsonl", "assignments.json", "summary.json"),
}


def _fingerprint(stage, directory):
    directory = Path(directory).resolve()
    files = [directory / name for name in FILES[stage]]
    if stage == "00-preflight" and (directory / "appendix_a.py").exists():
        files.append(directory / "appendix_a.py")
    if stage == "03-views":
        files.extend(directory.parent / "traces" / ("stage03-%s.jsonl" % route) for route in ("direct", "proxy"))
    if stage == "05-canary":
        run = json.loads(files[0].read_text(encoding="utf-8"))["run_directory"]
        if not re.fullmatch(r"runs/(offline|live)-[0-9]+", run):
            raise ValueError("invalid canary run directory")
        files.extend(directory / run / name for name in (
            "case-report.json", "direct-mcp-server.jsonl", "meter-events.jsonl", "sanitized-events.jsonl",
        ))
    digests = {}
    for path in files:
        if path.is_symlink() or not path.is_file():
            raise ValueError("missing or linked evidence file")
        relative = os.path.relpath(path, directory)
        digests[relative] = hashlib.sha256(path.read_bytes()).hexdigest()
    encoded = json.dumps([stage, digests], sort_keys=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def record_execution(stage, directory):
    """Called after a successful fresh execution only. Never re-record on resume."""
    digest = _fingerprint(stage, directory)
    INDEX.mkdir(mode=0o700, parents=True, exist_ok=True)
    if INDEX.is_symlink() or INDEX.stat().st_mode & 0o077:
        raise ValueError("execution index must be a private directory")
    with tempfile.NamedTemporaryFile(dir=INDEX, delete=False, mode="w", encoding="ascii") as handle:
        handle.write(digest)
    os.replace(handle.name, INDEX / digest)


def execution_matches(stage, directory):
    try:
        digest = _fingerprint(stage, directory)
        record = INDEX / digest
        return (
            not INDEX.is_symlink() and not INDEX.stat().st_mode & 0o077
            and not record.is_symlink() and record.read_text(encoding="ascii") == digest
        )
    except (OSError, ValueError, KeyError, TypeError):
        return False
