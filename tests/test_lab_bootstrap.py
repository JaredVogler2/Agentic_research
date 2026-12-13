"""Stage 00 bootstrap: strict summaries, private runs, trusted records and resume.

Every test builds temporary Git repositories. The user's checkout is only read.
"""

import json
import os
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest

from benchmark.evidence.preflight import git_blob_id
from benchmark.lab import bootstrap, stage, summary
from benchmark.lab.canonical import EvidenceError, dumps, loads, sha256
from benchmark.lab.runroot import open_run, write_file
from benchmark.lab.stage import Context, LiveDispatchRefused, StageSpec, run_stage, verify_stage

ROOT = Path(__file__).resolve().parents[1]
PLAN = "docs/research/kiro-evidence-lab/plans/00-bootstrap.md"
STUDY = {"schema_version": 1, "warehouse": {"states": 81, "selected": ["east", "ids", "west"]}}
GIT_ENV = {"GIT_AUTHOR_NAME": "lab", "GIT_AUTHOR_EMAIL": "lab@example.invalid", "GIT_COMMITTER_NAME": "lab",
           "GIT_COMMITTER_EMAIL": "lab@example.invalid", "GIT_CONFIG_GLOBAL": os.devnull,
           "GIT_CONFIG_SYSTEM": os.devnull}


def git(cwd, *args):
    env = {**os.environ, **GIT_ENV}
    return subprocess.run(["git", *args], cwd=cwd, env=env, check=True, capture_output=True).stdout


def commit_all(repo, message):
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD").decode().strip()


class Lab:
    """A temporary checkout with pinned objects, a fake paper script and a sibling ACP repository."""

    def __init__(self, tmp_path):
        self.tmp = tmp_path
        self.repo = tmp_path / "Agentic_research"
        self.acp = tmp_path / "ACP_test"
        self.counter = tmp_path / "paper-invocations"
        for path in (self.repo, self.acp):
            path.mkdir()
            git(path, "init", "-q")
        files = {
            "proxy/kiro_mcp_proxy.py": b"print('proxy')\n",
            "tests/proxy/fake_upstream.py": b"print('upstream')\n",
            "docs/research/when-can-a-coding-agent-stop-reading.md":
                b"# Paper\n\n### Appendix A\n\n~~~python\nprint('appendix')\n~~~\n",
        }
        for name, data in files.items():
            (self.repo / name).parent.mkdir(parents=True, exist_ok=True)
            (self.repo / name).write_bytes(data)
        self.pinned = commit_all(self.repo, "pinned sources")
        fixtures = {"reference/demo_jobs.json": b'{"jobs": []}\n', "reference/expected_results.json": b'{"ok": 1}\n'}
        for name, data in fixtures.items():
            (self.acp / name).parent.mkdir(parents=True, exist_ok=True)
            (self.acp / name).write_bytes(data)
        self.acp_commit = commit_all(self.acp, "fixtures")
        (self.repo / ".gitignore").write_text(".kiro-validation/\n__pycache__/\n")
        paper = self.repo / "tests/review/paper.py"
        paper.parent.mkdir(parents=True)
        paper.write_text(
            "import json\nwith open(%r, 'a') as h:\n    h.write('x')\nprint(json.dumps(%r, sort_keys=True))\n"
            % (str(self.counter), STUDY))
        out = self.repo / "docs/research/kiro-evidence-lab/paper/paper.json"
        out.parent.mkdir(parents=True)
        out.write_bytes(bootstrap.publication_bytes(STUDY))
        self.write_plan({"warehouse.states": 81, "warehouse.selected": ["east", "ids", "west"]})
        self.head = commit_all(self.repo, "lab inputs")
        self.config = bootstrap.Config(
            commits={"research_sources": self.pinned}, acp_commit=self.acp_commit,
            sources=tuple((label, repo, self.pinned if repo == "research" else self.acp_commit, path,
                           git_blob_id(data), target)
                          for label, repo, path, data, target in (
                              ("proxy", "research", "proxy/kiro_mcp_proxy.py", files["proxy/kiro_mcp_proxy.py"],
                               "sources/Agentic_research/proxy/kiro_mcp_proxy.py"),
                              ("upstream", "research", "tests/proxy/fake_upstream.py",
                               files["tests/proxy/fake_upstream.py"], "sources/Agentic_research/tests/fake_upstream.py"),
                              ("jobs", "acp", "reference/demo_jobs.json", fixtures["reference/demo_jobs.json"],
                               "sources/ACP_test/reference/demo_jobs.json"),
                              ("expected", "acp", "reference/expected_results.json",
                               fixtures["reference/expected_results.json"],
                               "sources/ACP_test/reference/expected_results.json"))),
            appendix=(self.pinned, "docs/research/when-can-a-coding-agent-stop-reading.md"),
        )
        self.spec = StageSpec(stage="00-bootstrap", command="bootstrap",
                              measured=("tests/review/paper.py", "docs/research/kiro-evidence-lab/paper/paper.json"),
                              plan=PLAN, next_command='python3 -m benchmark.lab oracle --run-root "$LAB_RUN"')

    def write_plan(self, claims):
        parameters = {
            "study_id": "test", "hash_seeds": ["0", "739"], "expected_pdf_pages": 8, "pdf_claims": claims,
            "summary_mutations": list(bootstrap.SUMMARY_MUTATIONS),
            "bundle_mutations": list(bootstrap.BUNDLE_MUTATIONS),
            "resume_mutations": list(bootstrap.RESUME_MUTATIONS),
        }
        path = self.repo / PLAN
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("# Plan\n\n```json\n%s\n```\n" % json.dumps(parameters, indent=2))

    def run_root(self, run_id="test-run"):
        return self.repo / ".kiro-validation" / "lab" / run_id

    def environ(self, **extra):
        return {"PATH": os.environ["PATH"], "LIVE_BUDGET_CREDITS": "0", "KIRO_BIN": "", "SECOND_AGENT": "",
                "GITHUB_WRITE": "no", **extra}

    def run(self, run_id="test-run", config=None, execute=None, environ=None, options=None, capsys=None):
        config = config or self.config
        execute = execute or (lambda ctx: bootstrap.execute(ctx, config))
        return run_stage(self.spec, execute, run_root=self.run_root(run_id), repo_root=self.repo,
                         environ=environ or self.environ(), options={"acp_test": str(self.acp), **(options or {})})

    def summary(self, run_id="test-run"):
        return loads((self.run_root(run_id) / "00-bootstrap/summary.json").read_bytes())

    def verify(self, run_id="test-run"):
        return verify_stage(open_run(self.run_root(run_id), self.repo), "00-bootstrap")

    def invocations(self):
        return len(self.counter.read_text()) if self.counter.exists() else 0


@pytest.fixture
def lab(tmp_path):
    return Lab(tmp_path)


@pytest.fixture(autouse=True)
def user_workspace_unchanged():
    before = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True).stdout
    yield
    assert subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True).stdout == before


def rehash(stage_dir):
    from benchmark.lab.runroot import list_bundle
    digests = list_bundle(stage_dir)
    digests.pop("checksums.json")
    (stage_dir / "checksums.json").write_bytes(dumps(digests))


# ---------------------------------------------------------------- strict summary reader

@pytest.mark.parametrize("case", bootstrap.SUMMARY_MUTATIONS)
def test_every_registered_summary_mutation_is_refused(case, tmp_path):
    (tmp_path / "input.txt").write_bytes(b"control\n")
    assert not bootstrap._treatment_accepts_summary(bootstrap._summary_variant(case), tmp_path)


def test_valid_summaries_round_trip_and_baseline_is_weaker(tmp_path):
    (tmp_path / "input.txt").write_bytes(b"control\n")
    for case in ("valid", "valid_subcohorts"):
        assert bootstrap._treatment_accepts_summary(bootstrap._summary_variant(case), tmp_path)
    document = loads(bootstrap._summary_variant("valid"))
    assert summary.parse(summary.encode(document)) == document
    weak = [c for c in bootstrap.SUMMARY_MUTATIONS if bootstrap._baseline_accepts_summary(bootstrap._summary_variant(c))]
    assert len(weak) >= 15 and "unknown_status" not in weak


def test_strict_json_rejects_bom_invalid_utf8_and_blank_jsonl():
    from benchmark.lab.canonical import loads_jsonl
    for data in (b"\xef\xbb\xbf{}", b'{"a":"\xff"}', b'{"a":1,"a":1}', b"[NaN]", b"[-Infinity]", b"[1e400]"):
        with pytest.raises(EvidenceError):
            loads(data)
    with pytest.raises(EvidenceError):
        loads_jsonl(b'{"a":1}\n\n')
    with pytest.raises(EvidenceError):
        dumps({1: "non-string key"})


# ---------------------------------------------------------------- clean run and resume

def test_clean_bootstrap_passes_then_resumes_without_redispatch(lab, capsys):
    assert lab.run() == 0
    first = lab.summary()
    assert first["status"] == "PASS" and first["attempts"] == 1 and first["failures"] == 0
    assert first["metrics"]["replay"] == {**first["metrics"]["replay"], "seeds": 2, "identical": 2}
    assert first["metrics"]["controls"]["zero_budget"]["processes_started"] == 0
    assert first["next_command"] == 'python3 -m benchmark.lab oracle --run-root "$LAB_RUN"'
    assert lab.invocations() == 2
    before = (lab.run_root() / "00-bootstrap/summary.json").read_bytes()
    for _ in range(2):
        assert lab.run() == 0
    assert "resumed without redispatch" in capsys.readouterr().out
    assert lab.invocations() == 2
    assert (lab.run_root() / "00-bootstrap/summary.json").read_bytes() == before
    journal = (lab.repo / ".kiro-validation/lab-records/test-run/00-bootstrap.journal.jsonl").read_text()
    assert [json.loads(line)["event"] for line in journal.splitlines()] == ["start", "finish"]
    text = (lab.run_root() / "00-bootstrap/EVIDENCE.md").read_text()
    assert str(lab.tmp) not in text and "Per-study reproduction" in text
    manifest = (lab.run_root() / "00-bootstrap/manifest.json").read_text()
    assert str(lab.tmp) not in manifest and lab.acp_commit in manifest


def test_missing_pins_are_not_run_and_name_the_object(lab):
    absent = "0" * 40
    config = replace(lab.config, commits={**lab.config.commits, "paper_appendix": absent})
    assert lab.run(config=config) == 0
    result = lab.summary()
    assert result["status"] == "NOT RUN"
    assert any(absent in item for item in result["metrics"]["pins"]["missing"])
    assert lab.run("no-acp", options={"acp_test": str(lab.tmp / "absent")}) == 0
    assert lab.summary("no-acp")["status"] == "NOT RUN"


def test_changed_fixture_bytes_fail(lab):
    (lab.acp / "reference/demo_jobs.json").write_bytes(b'{"jobs": [1]}\n')
    commit_all(lab.acp, "changed fixture")
    config = replace(lab.config, acp_commit=git(lab.acp, "rev-parse", "HEAD").decode().strip())
    config = replace(config, sources=tuple(s[:2] + ((config.acp_commit,) if s[1] == "acp" else (s[2],)) + s[3:]
                                           for s in config.sources))
    assert lab.run(config=config) == 1
    result = lab.summary()
    assert result["status"] == "FAIL" and result["failures"] == 1
    assert "jobs" in result["metrics"]["pins"]["mismatched"]


def test_changed_paper_result_fails_against_frozen_claims(lab):
    lab.write_plan({"warehouse.states": 80})
    commit_all(lab.repo, "a different frozen claim")
    assert lab.run() == 1
    assert lab.summary()["metrics"]["pdf_claims"]["differences"] == ["warehouse.states"]


def test_different_python_version_refuses_resume(lab, monkeypatch, capsys):
    assert lab.run() == 0
    monkeypatch.setattr(stage, "python_version", lambda: "3.0.0")
    assert lab.run() == 1
    assert "Python version differs" in capsys.readouterr().err
    assert lab.invocations() == 2


def test_changed_measured_code_after_completion_refuses_resume(lab, capsys):
    assert lab.run() == 0
    (lab.repo / "tests/review/paper.py").write_text((lab.repo / "tests/review/paper.py").read_text() + "\n")
    commit_all(lab.repo, "edit measured code")
    assert lab.run() == 1
    assert "measured dependency changed: tests/review/paper.py" in capsys.readouterr().err


def test_dirty_measured_code_is_refused_before_any_attempt(lab):
    (lab.repo / "tests/review/paper.py").write_text("print('{}')\n")
    assert lab.run() == 2
    assert not (lab.repo / ".kiro-validation/lab-records/test-run/00-bootstrap.journal.jsonl").exists()
    assert lab.invocations() == 0


def test_interrupted_attempt_is_preserved_as_uncertain(lab):
    def interrupted(ctx):
        (ctx.stage_dir / "partial.txt").write_text("may have executed")
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        lab.run(execute=interrupted)
    assert lab.run() == 0
    result = lab.summary()
    assert (result["attempts"], result["failures"]) == (2, 1)
    assert result["metrics"]["attempt_history"] == [{"attempt": 1, "result": "uncertain"}]
    assert (lab.run_root() / "00-bootstrap.attempt-001-uncertain/partial.txt").exists()


def test_failed_attempt_is_preserved_then_retried(lab):
    def broken(ctx):
        raise RuntimeError("deliberate control failure")

    assert lab.run(execute=broken) == 1
    failed = lab.summary()
    assert failed["status"] == "FAIL" and (failed["attempts"], failed["failures"]) == (1, 1)
    assert not lab.verify().ok
    assert lab.run() == 0
    result = lab.summary()
    assert result["status"] == "PASS" and (result["attempts"], result["failures"]) == (2, 1)
    assert loads((lab.run_root() / "00-bootstrap.attempt-001-fail/summary.json").read_bytes())["status"] == "FAIL"


# ---------------------------------------------------------------- tampering

def test_coordinated_summary_and_hash_edit_is_refused(lab, capsys):
    assert lab.run() == 0
    stage_dir = lab.run_root() / "00-bootstrap"
    document = lab.summary()
    document["metrics"]["controls"]["summary"]["treatment_refused"] = 0
    (stage_dir / "summary.json").write_bytes(summary.encode(document))
    rehash(stage_dir)
    assert bootstrap.baseline_verify(stage_dir)
    assert not lab.verify().ok
    assert lab.run() == 1
    assert "REFUSED" in capsys.readouterr().err


def test_swapped_ledger_is_refused(lab):
    assert lab.run("run-a") == 0
    assert lab.run("run-b", config=replace(lab.config, commits={**lab.config.commits, "extra": "0" * 40})) == 0
    target = lab.run_root("run-a") / "00-bootstrap/private/ledger.jsonl"
    target.write_bytes((lab.run_root("run-b") / "00-bootstrap/private/ledger.jsonl").read_bytes())
    rehash(lab.run_root("run-a") / "00-bootstrap")
    result = lab.verify("run-a")
    assert not result.ok and "bundle file changed: private/ledger.jsonl" in result.errors


def test_replayed_genuine_bundle_from_another_run_is_refused(lab):
    import shutil
    assert lab.run("run-a") == 0
    assert lab.run("run-b") == 0
    shutil.rmtree(lab.run_root("run-a") / "00-bootstrap")
    shutil.copytree(lab.run_root("run-b") / "00-bootstrap", lab.run_root("run-a") / "00-bootstrap", symlinks=True)
    assert not lab.verify("run-a").ok


def test_maliciously_linked_destinations_are_refused(lab, tmp_path):
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir(mode=0o700)
    lab.run_root().mkdir(parents=True, mode=0o700)
    os.chmod(lab.repo / ".kiro-validation/lab", 0o700)
    os.chmod(lab.repo / ".kiro-validation", 0o700)
    os.symlink(elsewhere, lab.run_root() / "00-bootstrap", target_is_directory=True)
    assert lab.run() == 2
    assert list(elsewhere.iterdir()) == []
    os.unlink(lab.run_root() / "00-bootstrap")
    assert lab.run("other") == 0
    stage_dir = lab.run_root("other") / "00-bootstrap"
    victim = tmp_path / "victim.txt"
    victim.write_text("keep")
    os.unlink(stage_dir / "EVIDENCE.md")
    os.symlink(victim, stage_dir / "EVIDENCE.md")
    with pytest.raises(EvidenceError):
        write_file(stage_dir, "EVIDENCE.md", b"overwrite")
    assert victim.read_text() == "keep"
    assert not lab.verify("other").ok


def test_symlinked_lab_parent_is_refused(lab, tmp_path):
    target = tmp_path / "redirected"
    target.mkdir(mode=0o700)
    base = lab.repo / ".kiro-validation"
    base.mkdir(mode=0o700)
    os.symlink(target, base / "lab", target_is_directory=True)
    assert lab.run() == 2
    assert list(target.iterdir()) == []


def test_run_root_must_be_private_ignored_and_well_named(lab, tmp_path):
    with pytest.raises(EvidenceError):
        open_run(tmp_path / "outside" / "run", lab.repo)
    with pytest.raises(EvidenceError):
        open_run(lab.repo / ".kiro-validation/lab/Bad-ID", lab.repo)
    run = open_run(lab.run_root(), lab.repo)
    os.chmod(run.run_root, 0o755)
    with pytest.raises(EvidenceError):
        open_run(lab.run_root(), lab.repo)
    (lab.repo / ".gitignore").write_text("")
    os.chmod(run.run_root, 0o700)
    with pytest.raises(EvidenceError):
        open_run(lab.run_root(), lab.repo)


def test_bundle_controls_discriminate_from_the_checksum_baseline(tmp_path):
    scratch = tmp_path / "scratch"
    scratch.mkdir(mode=0o700)
    rows = bootstrap.bundle_controls(scratch)
    assert [r["case"] for r in rows] == ["untouched", *bootstrap.BUNDLE_MUTATIONS]
    assert all(r["treatment_accepts"] == r["valid"] for r in rows)
    assert sum(r["baseline_accepts"] for r in rows if not r["valid"]) == len(bootstrap.BUNDLE_MUTATIONS) - 1


# ---------------------------------------------------------------- zero budget

def test_zero_budget_never_starts_a_model(lab, tmp_path):
    sentinel = tmp_path / "started"
    fake = tmp_path / "kiro-cli"
    fake.write_text("#!/bin/sh\ntouch '%s'\n" % sentinel)
    fake.chmod(0o700)
    assert lab.run(environ=lab.environ(KIRO_BIN=str(fake), SECOND_AGENT=str(fake))) == 0
    assert not sentinel.exists()
    controls = lab.summary()["metrics"]["controls"]["zero_budget"]
    assert controls == {"requests": 3, "refused": 3, "processes_started": 0}
    run = open_run(lab.run_root(), lab.repo)
    probe = Context(lab.spec, run, lab.head, 1, lab.environ(KIRO_BIN=str(fake)), {}, {})
    for argv in ([str(fake)], ["kiro-cli", "chat"], ["claude"]):
        with pytest.raises(LiveDispatchRefused):
            probe.run_command(argv)
    authorized = replace(lab.spec, live_capable=True)
    with pytest.raises(LiveDispatchRefused):
        Context(authorized, run, lab.head, 1, lab.environ(KIRO_BIN=str(fake)), {}, {}).run_command([str(fake)])
    assert not sentinel.exists()


def test_invalid_budget_values_are_refused(lab):
    for value in ("-1", "nan", "inf", "five"):
        assert lab.run(environ=lab.environ(LIVE_BUDGET_CREDITS=value)) == 2
    assert lab.invocations() == 0


def test_pdf_page_parser_reads_compressed_object_streams():
    import zlib
    plain = b"%PDF-1.5\n1 0 obj << /Type /Pages /Kids [2 0 R] /Count 3 >> endobj\n"
    assert bootstrap.pdf_page_count(plain) == (3, None)
    packed = zlib.compress(b"<< /Type /Pages /Count 8 /Kids [] >>")
    data = b"%PDF-1.5\n5 0 obj << /Type /ObjStm /Filter /FlateDecode >>\nstream\n" + packed + b"\nendstream\n"
    assert bootstrap.pdf_page_count(data) == (8, None)
    assert bootstrap.pdf_page_count(b"not a pdf")[0] is None


def test_registry_commands_are_explicit():
    from benchmark.lab import registry
    assert {spec.stage for spec in registry.SPECS.values()} >= {"00-bootstrap"}
    for command, spec in registry.SPECS.items():
        assert callable(registry.implementation(command)) and spec.command == command
        # Every experimental stage freezes a plan. The Stage 14 analysis has no arms: it applies the frozen
        # Stage 00 to 13 plans, and its rules are code at its recorded revision. It ran without a plan file.
        assert (spec.plan and (ROOT / spec.plan).is_file()) or spec.stage == "14-analysis"
        for path in spec.measured:
            assert (ROOT / path).exists(), path
    with pytest.raises(KeyError):
        registry.implementation("os.system")
