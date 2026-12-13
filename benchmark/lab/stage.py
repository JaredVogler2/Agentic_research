"""Shared stage execution: clean code, journal, bundle, completion record and resume.

A completed stage is never re-executed under the same run ID. A later
invocation verifies the bundle against the completion record kept outside the
mutable run and returns without redispatch. A started attempt without a finish
record is preserved and counted as uncertain. A failed attempt is preserved and
may be retried. Changing a measured dependency requires a new run ID.
"""

import os
import platform
import re
import subprocess
import sys
import traceback
from dataclasses import dataclass, field
from pathlib import Path

from . import summary as summary_mod
from .canonical import EvidenceError, absolute_paths, dumps, jsonl, loads, sha256
from .runroot import (append_journal, ensure_dir, list_bundle, open_run, read_journal, read_record,
                      read_regular, write_file, write_tree)

# Executables that could start a model, an agent or a paid session.
AGENT_EXECUTABLES = frozenset({
    "kiro", "kiro-cli", "kiro-cli-chat", "kiro-cli-v3", "q", "qchat", "claude", "codex", "gemini", "aider",
    "cursor-agent", "openai", "anthropic", "llm", "ollama",
})


class LiveDispatchRefused(EvidenceError):
    """A model or agent process was requested where no live dispatch is authorized."""


def python_version():
    return platform.python_version()


def live_budget(environ):
    raw = environ.get("LIVE_BUDGET_CREDITS", "0")
    try:
        value = float(raw)
    except (TypeError, ValueError):
        raise EvidenceError("LIVE_BUDGET_CREDITS must be a number")
    if value != value or value in (float("inf"), float("-inf")) or value < 0:
        raise EvidenceError("LIVE_BUDGET_CREDITS must be finite and nonnegative")
    return value


@dataclass(frozen=True)
class StageSpec:
    stage: str
    command: str
    measured: tuple
    plan: str | None = None
    requires: tuple = ()
    next_command: str | None = None
    tests: tuple = ()
    live_capable: bool = False

    def clean_paths(self):
        paths = ["benchmark/lab", *self.measured, *self.tests]
        if self.plan:
            paths.append(self.plan)
        return sorted(set(paths))


@dataclass
class Outcome:
    status: str
    evidence_type: str
    metrics: dict
    limitations: list
    evidence_md: str = ""
    inputs: dict = field(default_factory=dict)
    live_status: str = "NOT RUN"
    files: dict = field(default_factory=dict)
    private_files: dict = field(default_factory=dict)
    ledger: list = field(default_factory=list)


def git(repo_root, *args, timeout=60):
    completed = subprocess.run(
        ["git", *args], cwd=repo_root, capture_output=True, timeout=timeout,
        env={**{k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "LANG", "LC_ALL")}, "GIT_OPTIONAL_LOCKS": "0"},
    )
    return completed


def head_revision(repo_root):
    completed = git(repo_root, "rev-parse", "HEAD")
    revision = completed.stdout.decode("ascii", "replace").strip()
    if completed.returncode != 0 or not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise EvidenceError("cannot resolve the checkout revision")
    return revision


def dirty_paths(repo_root, paths):
    completed = git(repo_root, "status", "--porcelain=v1", "--untracked-files=all", "--", *paths)
    if completed.returncode != 0:
        raise EvidenceError("git status failed")
    return [line for line in completed.stdout.decode("utf-8", "replace").splitlines() if line.strip()]


def measured_files(repo_root, paths):
    """Expand directories to tracked files. Every measured path must exist and be tracked."""
    completed = git(repo_root, "ls-files", "-z", "--", *paths)
    if completed.returncode != 0:
        raise EvidenceError("git ls-files failed")
    files = sorted(p for p in completed.stdout.decode("utf-8").split("\0") if p)
    for path in paths:
        if not any(f == path or f.startswith(path.rstrip("/") + "/") for f in files):
            raise EvidenceError("measured path is not tracked: %s" % path)
    return files


def digest_files(repo_root, files):
    result = {}
    for relative in files:
        path = Path(repo_root) / relative
        try:
            result[relative] = sha256(read_regular(path))
        except (OSError, EvidenceError):
            result[relative] = None
    return result


@dataclass
class Verification:
    ok: bool
    errors: list
    summary: dict | None = None
    record: dict | None = None


def baseline_verify(stage_dir):
    """Strong simple baseline: trust the bundle's own checksums, following links."""
    import hashlib
    import json
    try:
        listed = json.loads(Path(stage_dir, "checksums.json").read_text(encoding="utf-8"))
        return all(
            hashlib.sha256(Path(stage_dir, name).read_bytes()).hexdigest() == digest for name, digest in listed.items()
        )
    except (OSError, ValueError, AttributeError, TypeError):
        return False


def verify_bundle(stage_dir, record, *, stage, run_id):
    """Check one bundle against a trusted completion record. Returns (errors, summary)."""
    errors = []
    if record.get("stage") != stage or record.get("run_id") != run_id or type(record.get("files")) is not dict:
        return ["completion record does not describe this run and stage"], None
    if os.path.islink(stage_dir):
        return ["stage directory is a link"], None
    try:
        actual = list_bundle(stage_dir)
    except (OSError, EvidenceError) as exc:
        return ["bundle unreadable: %s" % exc], None
    expected = record["files"]
    for name in sorted(set(expected) - set(actual)):
        errors.append("missing bundle file %s" % name)
    for name in sorted(set(actual) - set(expected)):
        errors.append("unexpected bundle file %s" % name)
    for name in sorted(set(actual) & set(expected)):
        if actual[name] != expected[name]:
            errors.append("bundle file changed: %s" % name)
    parsed = None
    try:
        listed = loads(read_regular(Path(stage_dir) / "checksums.json"))
        if listed != {k: v for k, v in actual.items() if k != "checksums.json"}:
            errors.append("checksums.json does not describe the bundle")
        parsed = summary_mod.parse(read_regular(Path(stage_dir) / "summary.json"), stage=stage, run_id=run_id)
        if parsed["revision"] != record.get("revision") or parsed["status"] != record.get("status"):
            errors.append("summary revision or status differs from the completion record")
        if parsed["attempts"] != record.get("attempt"):
            errors.append("summary attempt count differs from the completion record")
    except (OSError, EvidenceError) as exc:
        errors.append("summary or checksums invalid: %s" % exc)
    return errors, parsed


def is_ancestor(repo_root, revision):
    if type(revision) is not str or not re.fullmatch(r"[0-9a-f]{40}", revision):
        return False
    return git(repo_root, "merge-base", "--is-ancestor", revision, "HEAD").returncode == 0


def identity_errors(record, repo_root, *, python):
    """Resume identity: measured bytes, interpreter and history must still match."""
    errors = []
    measured = record.get("measured")
    if type(measured) is not dict or not measured:
        return ["completion record lacks measured digests"]
    current = digest_files(repo_root, sorted(measured))
    for path in sorted(measured):
        if current[path] != measured[path]:
            errors.append("measured dependency changed: %s" % path)
    if record.get("python") != python:
        errors.append("Python version differs from the completed attempt")
    if not is_ancestor(repo_root, record.get("revision")):
        errors.append("completed revision is not an ancestor of the checkout")
    return errors


def verify_stage(run, stage, *, current=True):
    try:
        record = read_record(run.records, stage)
    except (OSError, EvidenceError) as exc:
        return Verification(False, ["no trusted completion record for %s (%s)" % (stage, exc.__class__.__name__)])
    errors, parsed = verify_bundle(run.run_root / stage, record, stage=stage, run_id=run.run_id)
    if current and not errors:
        errors.extend(identity_errors(record, run.repo_root, python=python_version()))
        errors.extend(summary_mod.input_errors(parsed, run.repo_root, run.run_root))
    return Verification(not errors, errors, parsed, record)


class Context:
    """What a stage implementation may use. Commands never run through a shell."""

    def __init__(self, spec, run, revision, attempt, environ, upstream, options):
        self.spec = spec
        self.run = run
        self.repo_root = run.repo_root
        self.run_root = run.run_root
        self.run_id = run.run_id
        self.stage_dir = run.run_root / spec.stage
        self.private_dir = self.stage_dir / "private"
        self.revision = revision
        self.attempt = attempt
        self.environ = environ
        self.upstream = upstream
        self.options = options or {}
        self.budget = live_budget(environ)
        self.commands = []

    def display(self, value):
        text = str(value)
        for prefix, label in ((str(self.run_root), "$LAB_RUN"), (str(self.repo_root), "."),
                              (str(self.repo_root.parent), ".."), (sys.executable, "python3")):
            text = text.replace(prefix, label)
        return text

    def rel(self, path):
        absolute = Path(os.path.abspath(path))
        for root, prefix in ((self.run_root, "run/"), (self.repo_root, "")):
            try:
                return prefix + absolute.relative_to(root).as_posix()
            except ValueError:
                continue
        raise EvidenceError("path outside the checkout")

    def guard(self, argv):
        name = os.path.basename(argv[0])
        configured = [self.environ.get(k, "") for k in ("KIRO_BIN", "SECOND_AGENT")]
        target = os.path.abspath(argv[0]) if os.sep in argv[0] else None
        agent = name in AGENT_EXECUTABLES or any(c and (c == argv[0] or (target and os.path.abspath(c) == target))
                                                 for c in configured)
        if agent and (self.budget <= 0 or not self.spec.live_capable):
            raise LiveDispatchRefused("live dispatch refused: zero budget or stage not authorized")

    def run_command(self, argv, *, cwd=None, env=None, timeout=120, stdin=None):
        if type(argv) is not list or not argv or any(type(a) is not str for a in argv):
            raise EvidenceError("commands must be argument lists")
        self.guard(argv)
        try:
            completed = subprocess.run(argv, cwd=cwd or self.repo_root, env=env, capture_output=True,
                                       timeout=timeout, input=stdin)
            code, out, err = completed.returncode, completed.stdout, completed.stderr
        except subprocess.TimeoutExpired as exc:
            code, out, err = "timeout", exc.stdout or b"", exc.stderr or b""
        self.commands.append({
            "argv": [self.display(a) for a in argv], "cwd": self.display(cwd or self.repo_root), "exit": code,
            "stdout_sha256": sha256(out), "stderr_sha256": sha256(err), "stdout_bytes": len(out),
            "stderr_bytes": len(err),
        })
        return code, out, err

    def clean_env(self, **extra):
        """A minimal child environment. Credentials and agent settings are never inherited."""
        env = {"PATH": self.environ.get("PATH", os.defpath), "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8",
               "PYTHONPATH": str(self.repo_root), "PYTHONDONTWRITEBYTECODE": "1", "LIVE_BUDGET_CREDITS": "0",
               "KIRO_BIN": "", "SECOND_AGENT": "", "GITHUB_WRITE": "no"}
        env.update({k: str(v) for k, v in extra.items()})
        return env

    def repo_digest(self, relative):
        return sha256(read_regular(self.repo_root / relative))

    def plan_parameters(self):
        """The first fenced JSON block of the committed plan. Data only, never executed."""
        text = read_regular(self.repo_root / self.spec.plan).decode("utf-8")
        match = re.search(r"^```json\n(.*?)^```", text, re.M | re.S)
        if not match:
            raise EvidenceError("plan has no frozen JSON block")
        return loads(match.group(1))

    def upstream_file(self, stage, relative):
        verification = self.upstream[stage]
        if relative not in verification.record["files"]:
            raise EvidenceError("upstream file not recorded: %s/%s" % (stage, relative))
        data = read_regular(self.run_root / stage / relative)
        if sha256(data) != verification.record["files"][relative]:
            raise EvidenceError("upstream file changed after verification")
        return data


def _failure(exc):
    frames = traceback.extract_tb(exc.__traceback__)
    where = ["%s:%d" % (Path(f.filename).name, f.lineno) for f in frames[-3:]]
    return Outcome(
        status="FAIL", evidence_type="deterministic offline",
        metrics={"exception": exc.__class__.__name__, "location": where},
        limitations=["The stage raised %s before producing a valid result: %s" % (exc.__class__.__name__,
                                                                                  str(exc)[:300] or "no message")],
        evidence_md="The stage implementation raised an exception. The attempt is preserved as a failure.\n",
    )


def _evidence_text(spec, run, revision, outcome, attempts, failures):
    header = [
        "# %s evidence" % spec.stage, "",
        "| Field | Value |", "|---|---|",
        "| Run ID | `%s` |" % run.run_id, "| Revision | `%s` |" % revision, "| Status | %s |" % outcome.status,
        "| Evidence type | %s |" % outcome.evidence_type, "| Live status | %s |" % outcome.live_status,
        "| Attempts / failures | %d / %d |" % (attempts, failures),
        "| Command | `python3 -m benchmark.lab %s --run-root \"$LAB_RUN\"` |" % spec.command, "",
    ]
    footer = ["", "## Limitations", ""] + ["- %s" % item for item in outcome.limitations]
    footer += ["", "## Next", "", "`%s`" % spec.next_command if spec.next_command else "No further stage.", ""]
    return "\n".join(header) + outcome.evidence_md.rstrip() + "\n" + "\n".join(footer)


def run_stage(spec, execute, *, run_root, repo_root=None, environ=None, options=None, out=None, err=None):
    """Execute or verifiably resume one stage. Returns a process exit code."""
    out = out or sys.stdout
    err = err or sys.stderr
    environ = dict(os.environ if environ is None else environ)
    try:
        run = open_run(run_root, repo_root)
        live_budget(environ)
        journal = read_journal(run.records, spec.stage)
    except (OSError, EvidenceError) as exc:
        print("REFUSED: %s" % exc, file=err)
        return 2
    if os.path.lexists(run.records / ("%s.complete.json" % spec.stage)):
        verification = verify_stage(run, spec.stage)
        if verification.ok:
            print("VERIFIED: %s %s resumed without redispatch" % (spec.stage, verification.summary["status"]), file=out)
            return 0
        for message in verification.errors:
            print("ERROR: %s" % message, file=err)
        print("REFUSED: the completed stage does not verify. Use a new run ID.", file=err)
        return 1

    starts = [row["attempt"] for row in journal if row["event"] == "start"]
    finished = {row["attempt"]: row for row in journal if row["event"] == "finish"}
    uncertain = {row["attempt"] for row in journal if row["event"] == "uncertain"}
    last = max(starts, default=0)
    stage_dir = run.run_root / spec.stage
    try:
        for attempt in starts:
            if attempt not in finished and attempt not in uncertain:
                append_journal(run.records, spec.stage, {
                    "attempt": attempt, "event": "uncertain", "reason": "started without a finish record"})
                uncertain.add(attempt)
        if os.path.lexists(stage_dir):
            if os.path.islink(stage_dir):
                raise EvidenceError("stage directory is a link")
            label = "fail" if finished.get(last, {}).get("status") == "FAIL" else "uncertain"
            target = run.run_root / ("%s.attempt-%03d-%s" % (spec.stage, last, label))
            if os.path.lexists(target):
                raise EvidenceError("preserved attempt directory already exists")
            os.rename(stage_dir, target)
        dirty = dirty_paths(run.repo_root, spec.clean_paths())
        if dirty:
            raise EvidenceError("uncommitted measured code: %s" % ", ".join(line[3:] for line in dirty[:5]))
        files = measured_files(run.repo_root, list(spec.measured))
        measured = digest_files(run.repo_root, files)
        upstream = {}
        for required in spec.requires:
            verification = verify_stage(run, required)
            if not verification.ok:
                raise EvidenceError("upstream %s does not verify: %s" % (required, "; ".join(verification.errors[:3])))
            upstream[required] = verification
        revision = head_revision(run.repo_root)
    except (OSError, EvidenceError, subprocess.SubprocessError) as exc:
        print("REFUSED: %s" % exc, file=err)
        return 2

    attempt = last + 1
    append_journal(run.records, spec.stage, {
        "attempt": attempt, "event": "start", "revision": revision, "python": python_version()})
    ensure_dir(stage_dir)
    context = Context(spec, run, revision, attempt, environ, upstream, options)
    try:
        outcome = execute(context)
        if not isinstance(outcome, Outcome):
            raise EvidenceError("stage returned no outcome")
    except Exception as exc:  # noqa: BLE001 - any failure is preserved as evidence
        outcome = _failure(exc)

    prior_failures = sum(1 for a in starts if a in uncertain or finished.get(a, {}).get("status") == "FAIL")
    history = [{"attempt": a, "result": "uncertain" if a in uncertain else finished.get(a, {}).get("status", "uncertain")}
               for a in starts]
    inputs = dict(outcome.inputs)
    if spec.plan:
        inputs[spec.plan] = context.repo_digest(spec.plan)
    for required in spec.requires:
        inputs["run/%s/summary.json" % required] = upstream[required].record["files"]["summary.json"]

    def build(result):
        failures = prior_failures + (1 if result.status == "FAIL" else 0)
        document = {
            "schema_version": 1, "stage": spec.stage, "run_id": run.run_id, "revision": revision,
            "evidence_type": result.evidence_type, "status": result.status, "inputs": inputs,
            "metrics": {**result.metrics, "attempt_history": history}, "attempts": attempt, "failures": failures,
            "live_status": result.live_status, "limitations": list(result.limitations),
            "next_command": spec.next_command,
        }
        text = _evidence_text(spec, run, revision, result, attempt, failures)
        problems = summary_mod.validate(document)
        if absolute_paths(text):
            problems.append("EVIDENCE.md contains a local absolute path")
        return document, text, problems

    document, text, problems = build(outcome)
    if problems:
        outcome = Outcome(status="FAIL", evidence_type=outcome.evidence_type if outcome.evidence_type in
                          summary_mod.EVIDENCE_TYPES else "deterministic offline",
                          metrics={"invalid_summary_errors": len(problems)},
                          limitations=["The stage produced an invalid summary: %s" % "; ".join(problems[:5])],
                          evidence_md="The stage output failed the strict summary checks.\n")
        document, text, problems = build(outcome)
    bundle = {
        "summary.json": dumps(document), "EVIDENCE.md": text.encode("utf-8"),
        "private/ledger.jsonl": jsonl(outcome.ledger), "private/commands.jsonl": jsonl(context.commands),
    }
    bundle.update(outcome.files)
    bundle.update({"private/%s" % k: v for k, v in outcome.private_files.items()})
    try:
        write_tree(stage_dir, bundle)
        digests = list_bundle(stage_dir)
        digests.pop("checksums.json", None)
        write_file(stage_dir, "checksums.json", dumps(digests))
        digests = list_bundle(stage_dir)
        summary_mod.read(stage_dir / "summary.json", stage=spec.stage, run_id=run.run_id,
                         repo_root=run.repo_root, run_root=run.run_root)
    except (OSError, EvidenceError) as exc:
        append_journal(run.records, spec.stage, {
            "attempt": attempt, "event": "finish", "status": "FAIL", "reason": "bundle write or read-back failed"})
        print("FAIL: bundle write or read-back failed: %s" % exc, file=err)
        return 1
    if outcome.status != "FAIL":
        record = {
            "schema_version": 1, "run_id": run.run_id, "stage": spec.stage, "attempt": attempt,
            "revision": revision, "status": outcome.status, "python": python_version(), "files": digests,
            "measured": measured, "command": ["python3", "-m", "benchmark.lab", spec.command, "--run-root", "$LAB_RUN"],
        }
        write_file(run.records, "%s.complete.json" % spec.stage, dumps(record))
    append_journal(run.records, spec.stage, {
        "attempt": attempt, "event": "finish", "status": outcome.status, "checksums_sha256": digests["checksums.json"]})
    print("%s: $LAB_RUN/%s/summary.json" % (outcome.status, spec.stage), file=out)
    return 1 if outcome.status == "FAIL" else 0
