"""Stage 01 black-box controls requiring the manually prepared pinned sources."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest


def test_replay_fresh_roots_and_diagnostics(tmp_path):
    source = Path(".kiro-validation/sources")
    if not source.exists():
        pytest.skip("materialize the pinned Stage 00 sources for replay controls")
    fixtures = source / "ACP_test/reference"
    research = tmp_path / "research"
    for relative in ("proxy/kiro_mcp_proxy.py", "tests/proxy/fake_upstream.py"):
        path = research / relative
        path.parent.mkdir(parents=True)
        shutil.copyfile(source / "Agentic_research" / relative, path)

    def invoke(name, status, *options, inputs=fixtures):
        out = tmp_path / name
        command = [sys.executable, "-m", "benchmark.evidence", "replay",
                   "--fixtures", inputs, "--research-sources", research, "--out", out]
        run = subprocess.run([*command, *options], capture_output=True, text=True)
        assert run.returncode == status, run.stderr
        result = json.loads((out / "replay.json").read_bytes())
        assert result["status"] == ("FAIL" if status else "PASS")
        return result

    assert invoke("first", 0) == invoke("second", 0)
    assert invoke("wrong", 1, "--wrong-expectation")["assertion_summary"]["failed"] == 1
    assert "missing input" in invoke("missing", 1, inputs=tmp_path)["errors"][0]
    path.write_text("raise AssertionError('must never import mismatched source')\n")
    assert "source fingerprint mismatch" in invoke("changed", 1)["errors"][0]
