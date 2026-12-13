"""Stage 05 ACP instrument: scripted agent scenarios, catalog, live gating, redaction and shutdown."""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from benchmark.lab import acp
from benchmark.lab.canonical import EvidenceError, loads

ROOT = Path(__file__).resolve().parents[1]
PLAN = loads(re.search(r"^```json\n(.*?)^```", (ROOT / "docs/research/kiro-evidence-lab/plans/05-acp.md").read_text(),
                       re.M | re.S).group(1))
ACP_TEST = ROOT.parent / "ACP_test"
PIN = "fb6b0ed409d06ec8012edd5ab7af22f72bafbb6d"


@pytest.fixture(scope="module")
def harness(tmp_path_factory):
    base = tmp_path_factory.mktemp("acp")
    os.chmod(base, 0o700)
    reference = base / "reference"
    reference.mkdir()
    for name in ("demo_jobs.json", "expected_results.json"):
        shown = subprocess.run(["git", "-C", str(ACP_TEST), "show", "%s:reference/%s" % (PIN, name)],
                               capture_output=True)
        if shown.returncode != 0:
            pytest.skip("pinned ACP_test checkout unavailable")
        (reference / name).write_bytes(shown.stdout)
    h = acp.Harness(base / "private", ROOT, reference / "demo_jobs.json", reference / "expected_results.json", 20)
    h.direct_result = h.direct_control()
    return h


def test_direct_mcp_control_verifies_three_receipts(harness):
    result = harness.direct_result
    assert result["disposition"] == "verified" and result["process_runs"] == 1
    assert [t["invocation"] and t["oracle"] for t in result["turns"]] == [True, True, True]


@pytest.mark.parametrize("name", sorted(acp.SCENARIOS))
def test_scripted_scenarios_reach_their_frozen_disposition(harness, name):
    result = harness.scenario(name)
    assert result["disposition"] == PLAN["scenarios"][name], result["turns"]
    planned = {"budget_exhaustion": 1}.get(name, len(acp.SCENARIOS[name][2]))
    assert result["prompts"] == planned and result["shutdown"]["bounded"]
    sent = json.dumps(result["sent"])
    assert harness.secret not in sent and str(ROOT) not in sent
    prompts = [m for m in result["sent"] if m.get("method") == "session/prompt"]
    assert all("12.25" not in json.dumps(m) and "J102-01" not in json.dumps(m) for m in prompts)


def test_scores_are_separate_and_the_canary_baseline_is_weaker(harness):
    disagreement = harness.scenario("oracle_disagreement")["turns"][0]
    assert disagreement["invocation"] and not disagreement["oracle"]
    for name in ("wrong_receipt", "expired_receipt", "conflicting_events"):
        turn = harness.scenario(name)["turns"][0]
        assert turn["disposition"] == "rejected" and turn["baseline_accepts"]
    forged = harness.scenario("forged_prose")["turns"][0]
    assert not forged["invocation"] and forged["disposition"] == "rejected"


def test_permission_callback_versus_automatic_policy(harness):
    allowed = harness.scenario("permission_allowed")
    automatic = harness.scenario("automatic_policy")
    assert allowed["policy_calls"] == 1 and automatic["policy_calls"] == 0
    assert any(r["method"] == "session/request_permission" for r in allowed["agent_requests"])


def test_unsupported_callback_gets_an_explicit_error(harness):
    result = harness.scenario("unsupported_callback")
    assert result["disposition"] == "verified"
    assert [r["method"] for r in result["agent_requests"]] == ["fs/read_text_file"]


def test_v3_usage_and_session_info_are_decoded_and_v2_usage_stays_unknown(harness):
    v3, v2 = harness.scenario("three_turn_v3"), harness.scenario("three_turn_v2")
    assert all(u["before"] is not None and u["after"] is not None for u in v3["usage"])
    assert {i.get("kind") for i in v3["info"]} >= {"context_usage", "turn_completion"}
    assert all(u["before"] is None for u in v2["usage"]) and {"v2_metadata": 3.5} in v2["info"]


def test_session_load_replay_and_selection_change(harness):
    load = harness.session_load_replay()
    assert load["turns"][0]["disposition"] == "verified" and load["disposition"] == "rejected" and load["load_ok"]
    selection = harness.selection_change()
    assert selection["disposition"] == "verified" and selection["policy_calls"] == 2


def test_catalog_refuses_missing_shell_url_and_browser_supplied_fields(harness):
    controls = harness.catalog_controls()
    assert set(controls.values()) == {"invalid_catalog", "unavailable"}
    catalog, _ = harness.catalog("example")
    servers, unavailable = acp.validate_catalog(catalog)
    assert acp.resolve_selection(servers, {"servers": ["demo"]})[0]["env"][0]["name"] == "DEMO_TOKEN"
    assert unavailable == {}
    example = json.loads((ROOT / "benchmark/lab/acp_catalog.example.json").read_text())
    with pytest.raises(EvidenceError):
        acp.validate_catalog(example)


def test_default_and_invalid_live_invocations_never_launch(tmp_path):
    os.chmod(tmp_path, 0o700)
    live, launched, missing = acp.live_controls(tmp_path, {"PATH": os.environ["PATH"]})
    assert set(live) == set(PLAN["live_controls"]) and all(v["refused"] for v in live.values())
    assert launched is False and "explicit --live switch" in missing


def test_live_adapter_is_a_real_launch_path_when_every_prerequisite_is_supplied(harness, tmp_path):
    wrapper = tmp_path / "approved-agent"
    wrapper.write_text("#!/bin/sh\nexec env PYTHONPATH=%s %s -m benchmark.lab.scripted_agent --engine v3 --behavior "
                       "normal --state %s\n" % (ROOT, sys.executable, tmp_path), encoding="utf-8")
    wrapper.chmod(0o700)
    approvals = {"binaries": [str(wrapper)], "organization_sign_in_confirmed": True, "pilot_plan_sha256": "1" * 64,
                 "args": []}
    ledger = []
    environ = {"PATH": os.environ["PATH"], "KIRO_BIN": str(wrapper), "LIVE_BUDGET_CREDITS": "2"}
    adapter = acp.LiveAdapter({"live": True}, environ, approvals, ledger)
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    client, missing = adapter.start(["demo"], str(workspace), tmp_path / "live.stderr", None)
    assert missing == [] and ledger == [{"event": "live_attempt", "missing": [], "dispatched": True}]
    try:
        catalog, trace = harness.catalog("live-path")
        servers, _ = acp.validate_catalog(catalog)
        client.initialize()
        session = client.new_session(str(workspace), acp.resolve_selection(servers, {"servers": ["demo"]}))["sessionId"]
        reply, start = client.prompt(session, acp.PROMPTS["weekly_cc4"], 20)
        rows, runs = harness._trace(trace)
        result = acp.verify(reply, acp.reduce(client.turn_events(start), session), rows, set(), harness.fixture,
                            harness.expectations, runs)
        assert result["disposition"] == "verified" and result["invocation"] and result["oracle"] and result["final"]
    finally:
        assert client.close()["bounded"]


def test_client_bounds_lines_and_shutdown(tmp_path):
    flood = tmp_path / "flood.py"
    flood.write_text("import sys\nsys.stdout.write('x' * 5000 + '\\n')\nsys.stdout.flush()\nimport time\ntime.sleep(30)\n")
    client = acp.AcpClient([sys.executable, str(flood)], cwd=str(tmp_path), env={"PATH": os.environ["PATH"]},
                           stderr_path=tmp_path / "err", policy=None, max_line=1024)
    client.reader.join(timeout=5)
    assert client.errors == ["oversized or unterminated line"] and client.disconnected
    stopped = client.close(timeout=1)
    assert stopped["bounded"] and stopped["exit"] != 0
    with pytest.raises(EvidenceError):
        acp.AcpClient("kiro-cli acp", cwd=str(tmp_path), env={}, stderr_path=tmp_path / "e", policy=None)


def test_unadvertised_options_are_refused(harness, tmp_path):
    client = acp.AcpClient([sys.executable, "-m", "benchmark.lab.scripted_agent", "--engine", "v3", "--state",
                            str(tmp_path)], cwd=str(tmp_path), env=harness.env, stderr_path=tmp_path / "e", policy=None)
    try:
        client.initialize()
        created = client.new_session(str(tmp_path), [])
        with pytest.raises(EvidenceError):
            client.set_option(created["sessionId"], created["configOptions"], "model", "unlisted-model")
        assert "result" in client.set_option(created["sessionId"], created["configOptions"], "model", "scripted-large")
        with pytest.raises(EvidenceError):
            client.new_session("relative/path", [])
    finally:
        assert client.close()["bounded"]
