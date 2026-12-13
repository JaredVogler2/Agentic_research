"""Stage 13 pilot: ordering, grading faults, stop rules, resume, tampering and the blocked live path.

Every test runs with a Popen guard that refuses any argument array other than
the scripted reader, the lab MCP server and git. No model, installed client or
network endpoint can start.
"""

import json
import os
import random
import subprocess
import sys
from pathlib import Path

import pytest

from benchmark.lab import pilot
from benchmark.lab.canonical import EvidenceError, dumps, loads, sha256, value_digest
from benchmark.lab.runroot import ensure_dir, read_regular, write_file
from benchmark.lab.stage import LiveDispatchRefused

ROOT = Path(__file__).resolve().parents[1]
ACP_TEST = ROOT.parent / "ACP_test"
PIN = "fb6b0ed409d06ec8012edd5ab7af22f72bafbb6d"
ALLOWED = ([sys.executable, "-m", "benchmark.lab.pilot_agent"], [sys.executable, "-m", "benchmark.lab.mcp"], ["git"])
PLAN, PLAN_SHA, COMMIT = pilot.load_plan(ROOT)


@pytest.fixture(scope="module")
def demo(tmp_path_factory):
    base = tmp_path_factory.mktemp("pilot-reference")
    os.chmod(base, 0o700)
    data = {}
    for name in ("demo_jobs.json", "expected_results.json"):
        shown = subprocess.run(["git", "-C", str(ACP_TEST), "show", "%s:reference/%s" % (PIN, name)],
                               capture_output=True)
        if shown.returncode != 0:
            pytest.skip("pinned ACP_test checkout unavailable")
        (base / name).write_bytes(shown.stdout)
        data[name] = shown.stdout
    fixture = loads(data["demo_jobs.json"])
    return {"fixture": fixture, "expectations": loads(data["expected_results.json"]),
            "fixture_path": base / "demo_jobs.json", "snapshot": value_digest(fixture),
            "fixture_sha256": sha256(data["demo_jobs.json"]), "expectations_sha256": sha256(data["expected_results.json"])}


@pytest.fixture(autouse=True)
def guarded(monkeypatch):
    monkeypatch.setattr(subprocess, "Popen", pilot.subprocess_guard(ALLOWED))


def test_the_guard_refuses_unapproved_processes(tmp_path):
    fake = tmp_path / "kiro-cli"
    fake.write_text("#!/bin/sh\ntouch '%s'\n" % (tmp_path / "launched"), encoding="utf-8")
    fake.chmod(0o700)
    for argv in ([str(fake), "acp"], ["sh", "-c", "true"], [sys.executable, "-c", "print(1)"]):
        with pytest.raises(LiveDispatchRefused):
            subprocess.run(argv, capture_output=True)
    assert not (tmp_path / "launched").exists()


def make(tmp_path, demo, **kw):
    os.chmod(tmp_path, 0o700)
    p = pilot.Pilot(ensure_dir(tmp_path / "state"), ensure_dir(tmp_path / "index"), "index.json", PLAN, PLAN_SHA,
                    COMMIT, "test", demo, **kw)
    p.prepare()
    return p


def ident(p, block, arm):
    return next(a["assignment"] for a in p.assignments if a["block"] == block and a["arm"] == arm)


def execute(p, behaviors=None, meter=None, dispatcher=None):
    dispatcher = dispatcher or pilot.ScriptedDispatcher(ROOT, behaviors, timeout=20)
    meter = meter or pilot.SimulatedMeter()
    p.run(dispatcher, meter)
    attempts, grades, finals, halted = p.derive()
    result = pilot.analyse(PLAN, p.assignments, attempts, finals, grades, halted)
    return dispatcher, meter, attempts, {f["assignment"]: f for f in finals}, result


class Crash(BaseException):
    pass


class Wrapped:
    """Delegates to the scripted dispatcher, with one injected fault per attempt number."""

    def __init__(self, faults):
        self.inner, self.faults, self.seen = pilot.ScriptedDispatcher(ROOT, timeout=20), faults, {}

    @property
    def launches(self):
        return self.inner.launches

    def run(self, a, prompt, directory, config, on_dispatch):
        self.seen[a["assignment"]] = self.seen.get(a["assignment"], 0) + 1
        fault = self.faults.get((a["assignment"], self.seen[a["assignment"]]))
        if fault == "before_prompt":
            return pilot.Dispatch(False, None, [], "before prompt: simulated launch failure")
        if fault == "crash_after_intent":
            on_dispatch("sess-crash")
            raise Crash()
        return self.inner.run(a, prompt, directory, config, on_dispatch)


# ---------------------------------------------------------------- ordering, matching and the full rehearsal

def test_order_is_seeded_reproducible_and_frozen_before_dispatch(tmp_path, demo):
    rng = random.Random(1301)
    expected = ["baseline" if rng.random() < 0.5 else "candidate" for _ in PLAN["block_order"]]
    rows = pilot.build_assignments(PLAN)
    assert rows == pilot.build_assignments(PLAN)
    assert [r["control"] for r in rows[:2]] == ["positive_canary", "invalid_range"]
    assert [r["arm"] for r in rows[2::2]] == expected and len(rows) == 10
    p = make(tmp_path, demo)
    manifest = loads(read_regular(tmp_path / "state" / "manifest.json"))
    assert not (tmp_path / "state" / "events.jsonl").exists()
    assert manifest["plan_sha256"] == PLAN_SHA and manifest["plan_commit"] == COMMIT and manifest["seed"] == 1301
    by = {r["assignment"]: r for r in manifest["assignments"]}
    for block in PLAN["block_order"]:
        assert by["%s.1" % block]["prompt_sha256"] == by["%s.2" % block]["prompt_sha256"]
    for prompt in p.prompts.values():
        assert not any(label in prompt for label in ("baseline", "candidate", "bounded_with_fallback", "membership",
                                                     "refresh_on_revision", "P01", "expected"))


def test_rehearsal_matches_the_preregistered_prediction_and_resumes_without_dispatch(tmp_path, demo):
    p = make(tmp_path, demo)
    dispatcher, meter, attempts, finals, result = execute(p)
    assert dispatcher.launches == 10 and meter.used == 10
    assert all(f["accepted"] is True for f in finals.values())
    assert set(result["gates"].values()) == {"pass"} and result["status"] == "NEGATIVE"
    bounded, member = result["families"]["bounded_collision"], result["families"]["membership"]
    assert (bounded["baseline_cost"], bounded["candidate_cost"]) == (2, 2)
    assert (member["baseline_cost"], member["candidate_cost"]) == (32 + 96, 34 + 144)
    rows = {a["assignment"]: a for a in attempts}
    assert (rows[ident(p, "P04", "candidate")]["images"], rows[ident(p, "P04", "candidate")]["scan_rows"]) == (144, 0)
    assert rows[ident(p, "P04", "baseline")]["scan_rows"] == 96
    assert rows[ident(p, "P01", "candidate")]["calls"] == 2 and rows[ident(p, "P01", "baseline")]["calls"] == 1
    assert all(a["simulation"]["units"] == "simulated-credits" and a["usage"]["pre"] is None for a in attempts)
    again = make(tmp_path, demo)
    second = pilot.ScriptedDispatcher(ROOT)
    again.run(second, pilot.SimulatedMeter())
    assert second.launches == 0 and again.derive()[2] == list(finals.values())


# ---------------------------------------------------------------- grading faults

def test_equal_view_guess_forged_receipt_stale_prior_and_invented_zero_are_rejected(tmp_path, demo):
    p = make(tmp_path, demo)
    faults = {ident(p, "P01", "candidate"): "bounded_only", ident(p, "P02", "candidate"): "bounded_only",
              ident(p, "P01", "baseline"): "forge_receipt", ident(p, "P03", "baseline"): "cite_prior"}
    _, _, _, finals, result = execute(p, faults)
    assert finals[ident(p, "P01", "candidate")]["reason"] == "partial"
    assert finals[ident(p, "P02", "candidate")]["reason"] == "partial"
    assert finals[ident(p, "P01", "baseline")]["reason"] == "missing_correlation"
    assert finals[ident(p, "P03", "baseline")]["reason"] == "stale"
    assert all(finals[k]["accepted"] is False for k in faults)
    assert result["status"] == "FAIL" and result["gates"]["no_candidate_only_loss"] == "fail"
    public = {"blinded_id": "x", "task": "warehouse", "target_snapshot": "w1"}
    # The P01 answer, cited against P02's own complete receipt, is wrong for P02: same view, different zones.
    p02 = ident(p, "P02", "baseline")
    reply, turn, trace, runs = p.session_data(p02 + "#1")
    truth = p.truth(next(a for a in p.assignments if a["assignment"] == p02))
    wrong = dict(loads(turn["text"]), groups={"east": 1, "west": 2})
    row = pilot.grade(public, truth, json.dumps(wrong), reply, turn, trace, runs)
    assert row["decision"] == "reject" and row["reason"] == "value_mismatch" and row["grouping"] is False
    # An unknown amount filled with zero is rejected whichever receipt it cites.
    invented = dict(loads(turn["text"]), groups={})
    assert pilot.grade(public, truth, json.dumps(invented), reply, turn, trace, runs)["decision"] == "reject"


def test_reader_names_missing_groups_and_stale_snapshots():
    from benchmark.lab.pilot_agent import normalize
    envelope = {"status": "ok", "result": {"ids": ["2", "3"], "total": 3},
                "coverage": {"state": "partial", "missing": ["groups"]}, "snapshot": "w1"}
    fields, missing = normalize(envelope, "w1")
    assert missing == ["groups"] and fields["groups"] is None
    stale = dict(envelope, coverage={"state": "complete", "missing": []}, snapshot="r0",
                 result={"ids": ["2"], "total": 1, "zones": {"east": 1}})
    assert normalize(stale, "r1")[1] == ["current snapshot"]
    inconsistent = dict(stale, snapshot="r1", result={"ids": ["2"], "total": 2, "zones": {"east": 1}})
    assert normalize(inconsistent, "r1")[1] == ["consistent total"]


@pytest.mark.parametrize("policy,reason,calls", [("old_ids_unsafe", "oracle_disagreement", 1),
                                                 ("stale_label_unsafe", "accepted", 2)])
def test_entrant_stale_reuse_is_exposed_and_a_stale_label_triggers_recovery(tmp_path, demo, policy, reason, calls):
    p = make(tmp_path, demo)
    target = ident(p, "P03", "candidate")
    next(a for a in p.assignments if a["assignment"] == target)["policy"] = policy
    _, _, attempts, finals, _ = execute(p)
    assert finals[target]["reason"] == reason
    assert next(a for a in attempts if a["assignment"] == target)["calls"] == calls


# ---------------------------------------------------------------- dispatch faults, resume and retries

def test_dropped_response_is_uncertain_halts_and_is_never_retried(tmp_path, demo):
    p = make(tmp_path, demo)
    dropped = ident(p, "P02", "baseline")
    p.approvals = {"recover": [dropped + "#1"]}
    dispatcher, _, _, finals, result = execute(p, {dropped: "drop_response"})
    assert finals[dropped]["terminal_disposition"] == "uncertain" and finals[dropped]["attempts"] == [dropped + "#1"]
    later = [a["assignment"] for a in p.assignments if a["order"] > finals[dropped]["order"]]
    assert all(finals[k]["terminal_disposition"] == "unstarted" for k in later)
    assert "ambiguous" in result["halt"] and result["status"] == "INCONCLUSIVE"
    resumed = make(tmp_path, demo)
    second = pilot.ScriptedDispatcher(ROOT)
    resumed.run(second, pilot.SimulatedMeter())
    assert second.launches == 0


def test_crash_after_intent_is_recorded_as_uncertain_on_resume_without_resubmission(tmp_path, demo):
    p = make(tmp_path, demo)
    target = ident(p, "P01", "baseline")
    with pytest.raises(Crash):
        p.run(Wrapped({(target, 1): "crash_after_intent"}), pilot.SimulatedMeter())
    kinds = [(r["kind"], r.get("attempt")) for r in p.log.rows[-2:]]
    assert kinds == [("intent", target + "#1"), ("dispatch", target + "#1")]
    resumed = make(tmp_path, demo)
    second = pilot.ScriptedDispatcher(ROOT)
    resumed.run(second, pilot.SimulatedMeter())
    assert second.launches == 0
    finals = {f["assignment"]: f for f in resumed.derive()[2]}
    assert finals[target]["terminal_disposition"] == "uncertain"
    assert resumed.log.rows[-1]["kind"] == "halt" and "uncertain" in resumed.log.rows[-1]["reason"]


def test_operator_recovery_is_linked_billed_and_counted_once(tmp_path, demo):
    p = make(tmp_path, demo)
    target = ident(p, "P01", "candidate")
    p.approvals = {"recover": [target + "#1"]}
    dispatcher = Wrapped({(target, 1): "before_prompt"})
    _, meter, attempts, finals, result = execute(p, dispatcher=dispatcher)
    rows = [a for a in attempts if a["assignment"] == target]
    assert [r["attempt"] for r in rows] == [target + "#1", target + "#2"] and rows[1]["parent"] == target + "#1"
    assert [r["simulation"]["delta"] for r in rows] == [0, 1] and meter.used == 10
    assert sum(1 for r in p.log.rows if r["kind"] == "intent" and r["assignment"] == target) == 2
    assert finals[target]["first_disposition"] == "transport_failure" and finals[target]["accepted"] is True
    assert len(finals) == 10 and result["status"] == "NEGATIVE"


def test_unapproved_transport_failure_is_kept_and_makes_the_family_incomplete(tmp_path, demo):
    p = make(tmp_path, demo)
    target = ident(p, "P03", "baseline")
    _, _, attempts, finals, result = execute(p, dispatcher=Wrapped({(target, 1): "before_prompt"}))
    assert finals[target]["terminal_disposition"] == "transport_failure" and finals[target]["accepted"] is None
    assert result["families"]["membership"]["incomplete_pairs"] == 1 and result["status"] == "INCONCLUSIVE"
    assert len([a for a in attempts if a["assignment"] == target]) == 1


@pytest.mark.parametrize("fault,halt", [({"positive_canary": "wrong_hours"}, "control positive_canary failed"),
                                        ({"invalid_range": "tool_error"}, "control invalid_range failed")])
def test_failed_controls_stop_the_pilot(tmp_path, demo, fault, halt):
    p = make(tmp_path, demo)
    p.demo_fault = fault
    dispatcher, _, _, finals, result = execute(p)
    assert result["halt"] == halt and result["status"] == "FAIL"
    assert dispatcher.launches == (1 if "positive_canary" in fault else 2)
    assert sum(f["terminal_disposition"] == "unstarted" for f in finals.values()) == 10 - dispatcher.launches


# ---------------------------------------------------------------- meter stop rules

def test_final_checkpoint_exactly_at_the_limit_completes(tmp_path, demo):
    p = make(tmp_path, demo)
    p.ceiling = 10
    dispatcher, meter, _, finals, result = execute(p)
    assert dispatcher.launches == 10 and meter.used == 10 and result["halt"] is None


def test_one_unit_overrun_stops_with_no_further_dispatch(tmp_path, demo):
    p = make(tmp_path, demo)
    dispatcher, meter, _, finals, result = execute(p, meter=pilot.SimulatedMeter(charges={3: 2}))
    assert dispatcher.launches == 3 and "overrun of 1" in result["halt"]
    assert sum(f["terminal_disposition"] == "unstarted" for f in finals.values()) == 7
    assert [r["kind"] for r in p.log.rows if r["kind"] == "intent"].count("intent") == 3


def _drifting():
    calls = []

    def read(meter):
        calls.append(1)
        return meter.used + (5 if len(calls) == 3 else 0)  # the second pre-turn checkpoint jumps
    return read


@pytest.mark.parametrize("readings,halt,launches", [(lambda m: None, "no attributable meter reading", 0),
                                                    (_drifting(), "disagrees", 1)])
def test_missing_or_drifting_meter_stops_before_dispatch(tmp_path, demo, readings, halt, launches):
    p = make(tmp_path, demo)
    dispatcher, _, _, _, result = execute(p, meter=pilot.SimulatedMeter(readings=readings))
    assert halt in result["halt"] and dispatcher.launches == launches


# ---------------------------------------------------------------- tampering and log integrity

def test_tampered_events_manifest_and_session_evidence_are_refused(tmp_path, demo):
    p = make(tmp_path, demo)
    execute(p)
    state = tmp_path / "state"
    events = read_regular(state / "events.jsonl")
    (state / "events.jsonl").write_bytes(events.replace(b'"outcome":"completed"', b'"outcome":"completed" ', 1))
    with pytest.raises(EvidenceError, match="trusted index"):
        make(tmp_path, demo)
    (state / "events.jsonl").write_bytes(events)
    manifest = read_regular(state / "manifest.json")
    (state / "manifest.json").write_bytes(manifest.replace(b'"rehearsal"', b'"live"'))
    with pytest.raises(EvidenceError, match="inputs changed"):
        make(tmp_path, demo)
    (state / "manifest.json").write_bytes(manifest)
    session = state / "sessions" / ("%s-1" % ident(p, "P02", "baseline")) / "acp-events.json"
    session.write_bytes(session.read_bytes().replace(b'\\"total\\":3', b'\\"total\\":4'))
    with pytest.raises(EvidenceError, match="changed after it was logged"):
        make(tmp_path, demo).derive()


def _rewrite(tmp_path, rows):
    data = b"".join(dumps(r, pretty=False) + b"\n" for r in rows)
    (tmp_path / "state" / "events.jsonl").write_bytes(data)
    write_file(tmp_path / "index", "index.json", dumps({"rows": len(rows), "sha256": sha256(data), "head": "x"}))


def _chain(rows):
    out, previous = [], None
    for i, row in enumerate(rows):
        row = dict(row, seq=i, prev=previous)
        previous = value_digest(row)
        out.append(row)
    return out


@pytest.mark.parametrize("edit,match", [("duplicate_terminal", "after the terminal"),
                                        ("duplicate_attempt", "duplicate attempt"),
                                        ("dangling_parent", "missing or unrecoverable parent"),
                                        ("orphan_event", "no prior intent")])
def test_log_shape_errors_are_refused_even_with_a_matching_index(tmp_path, demo, edit, match):
    p = make(tmp_path, demo)
    execute(p, meter=pilot.SimulatedMeter(charges={3: 2}))
    rows = [dict(r) for r in p.log.rows]
    terminal = next(r for r in rows if r["kind"] == "terminal")
    intent = next(r for r in rows if r["kind"] == "intent")
    if edit == "duplicate_terminal":
        rows.insert(rows.index(terminal) + 1, dict(terminal))
    elif edit == "duplicate_attempt":
        rows.append(dict(intent))
    elif edit == "dangling_parent":
        rows.append(dict(intent, attempt="P04.1#9", assignment="P04.1", parent="P04.1#8"))
    else:
        rows.append(dict(terminal, attempt="P04.2#1", assignment="P04.2"))
    _rewrite(tmp_path, _chain(rows))
    with pytest.raises(EvidenceError, match=match):
        make(tmp_path, demo)


def test_nonfinite_and_duplicate_keys_are_rejected_by_the_log_reader(tmp_path, demo):
    p = make(tmp_path, demo)
    execute(p, meter=pilot.SimulatedMeter(charges={3: 2}))
    data = read_regular(tmp_path / "state" / "events.jsonl")
    for bad in (data.replace(b'"delta":1', b'"delta":NaN', 1), data.replace(b'{"assignment"', b'{"kind":"x","assignment"', 1)):
        (tmp_path / "state" / "events.jsonl").write_bytes(bad)
        write_file(tmp_path / "index", "index.json", dumps({"rows": data.count(b"\n"), "sha256": sha256(bad), "head": "x"}))
        with pytest.raises(EvidenceError):
            make(tmp_path, demo)


# ---------------------------------------------------------------- live gate

def _fake_operator(tmp_path, sentinel):
    os.chmod(tmp_path, 0o700)
    fake = tmp_path / "fake-kiro"
    fake.write_text("#!/bin/sh\ntouch '%s'\n" % sentinel, encoding="utf-8")
    fake.chmod(0o700)
    approval = {"plan_sha256": PLAN_SHA, "binaries": [str(fake)], "executable_version": "fake 0.0",
                "model_pin": "fake-model", "usage_source": "fake isolated meter", "organization_sign_in_confirmed": True,
                "per_turn_bound": "fake-bound", "participant_isolation": "fake-isolation"}
    path = tmp_path / "approval.json"
    path.write_bytes(dumps(approval))
    run = tmp_path / ".kiro-validation" / "lab" / "live-001"
    run.mkdir(parents=True)
    options = {"live": True, "plan": pilot.PLAN_JSON, "approval": str(path), "budget_credits": "12"}
    environ = {"KIRO_BIN": str(fake), "LIVE_BUDGET_CREDITS": "12", "PATH": os.defpath}
    fakes = {"enforcers": {"fake-bound": object()}, "isolation": ("fake-isolation",), "rehearsal_ok": True}
    return options, environ, run, approval, path, fakes


def test_live_preflight_authorizes_only_the_complete_fake_configuration(tmp_path):
    sentinel = tmp_path / "launched"
    options, environ, run, _, _, fakes = _fake_operator(tmp_path, sentinel)
    missing, authorization = pilot.live_preflight(options, environ, ROOT, run, **fakes)
    assert missing == [] and authorization.plan_sha256 == PLAN_SHA and authorization.budget_credits == 12
    missing, authorization = pilot.live_preflight(options, environ, ROOT, run)
    assert authorization is None and any("per-turn credit bound" in m for m in missing)
    assert any("isolation" in m for m in missing) and not sentinel.exists()


@pytest.mark.parametrize("budget", ["-1", "0", "nan", "inf", "-inf", None, "", "twelve"])
def test_live_preflight_refuses_every_invalid_budget(tmp_path, budget):
    sentinel = tmp_path / "launched"
    options, environ, run, _, _, fakes = _fake_operator(tmp_path, sentinel)
    missing, authorization = pilot.live_preflight(dict(options, budget_credits=budget), environ, ROOT, run, **fakes)
    assert authorization is None and missing == ["positive finite --budget-credits"] and not sentinel.exists()


@pytest.mark.parametrize("change,expected", [
    ("no_live", "explicit --live switch"), ("env_only", "explicit --live switch"),
    ("wrong_plan", "--plan naming"), ("unbound_approval", "operator approval bound"),
    ("relative_bin", "approved absolute executable KIRO_BIN"), ("unlisted_bin", "KIRO_BIN listed"),
    ("no_model_pin", "model pin"), ("no_sign_in", "signed-in"), ("reused_run", "fresh dedicated run ID"),
    ("no_rehearsal", "verified rehearsal"), ("no_enforcer", "per-turn credit bound")])
def test_live_preflight_blocks_each_missing_prerequisite(tmp_path, change, expected):
    sentinel = tmp_path / "launched"
    options, environ, run, approval, path, fakes = _fake_operator(tmp_path, sentinel)
    if change == "no_live":
        options["live"] = False
    elif change == "env_only":
        options = {}
    elif change == "wrong_plan":
        options["plan"] = "docs/research/kiro-evidence-lab/plans/13-pilot.json"
    elif change in ("unbound_approval", "unlisted_bin", "no_model_pin", "no_sign_in"):
        edits = {"unbound_approval": {"plan_sha256": "0" * 64}, "unlisted_bin": {"binaries": []},
                 "no_model_pin": {"model_pin": ""}, "no_sign_in": {"organization_sign_in_confirmed": False}}[change]
        path.write_bytes(dumps(dict(approval, **edits)))
    elif change == "relative_bin":
        environ["KIRO_BIN"] = "kiro-cli"
    elif change == "reused_run":
        (run / "13-pilot").mkdir()
    elif change == "no_rehearsal":
        fakes["rehearsal_ok"] = None
    else:
        fakes["enforcers"] = {}
    missing, authorization = pilot.live_preflight(options, environ, ROOT, run, **fakes)
    assert authorization is None and any(expected in m for m in missing) and not sentinel.exists()


def test_a_fabricated_live_flag_cannot_promote_a_rehearsal(tmp_path, demo, monkeypatch, capsys):
    with pytest.raises(LiveDispatchRefused):
        pilot.Pilot(ensure_dir(tmp_path / "s"), ensure_dir(tmp_path / "i"), "x.json", PLAN, PLAN_SHA, COMMIT, "t", demo,
                    mode="live")
    forged = pilot.LiveAuthorization("0" * 64, "0" * 64, 12.0, object())
    with pytest.raises(LiveDispatchRefused):
        pilot.Pilot(tmp_path / "s", tmp_path / "i", "x.json", PLAN, PLAN_SHA, COMMIT, "t", demo, mode="live",
                    authorization=forged)

    class Ctx:
        options = {"live": True}
    with pytest.raises(LiveDispatchRefused):
        pilot.execute(Ctx())
    (tmp_path / "op").mkdir()
    sentinel = tmp_path / "op" / "launched"
    options, environ, run, _, _, _ = _fake_operator(tmp_path / "op", sentinel)
    monkeypatch.setenv("KIRO_BIN", environ["KIRO_BIN"])
    monkeypatch.setenv("LIVE_BUDGET_CREDITS", "12")
    from benchmark.lab.__main__ import main
    code = main(["pilot", "--run-root", str(run), "--live", "--plan", pilot.PLAN_JSON, "--approval",
                 options["approval"], "--budget-credits", "12"])
    assert code == 2 and "REFUSED" in capsys.readouterr().err and not sentinel.exists()


def test_live_mode_against_fakes_uses_live_meter_fields_and_the_authorized_ceiling(tmp_path, demo):
    sentinel = tmp_path / "op" / "launched"
    (tmp_path / "op").mkdir()
    options, environ, run, _, _, fakes = _fake_operator(tmp_path / "op", sentinel)
    _, authorization = pilot.live_preflight(dict(options, budget_credits="3"), environ, ROOT, run, **fakes)
    os.chmod(tmp_path, 0o700)
    p = pilot.Pilot(ensure_dir(tmp_path / "state"), ensure_dir(tmp_path / "index"), "index.json", PLAN, PLAN_SHA,
                    COMMIT, "live-001", demo, mode="live", authorization=authorization)
    p.prepare()

    class FakeAccountMeter(pilot.SimulatedMeter):
        source, units = "fake account meter", "credits"

    dispatcher, meter, attempts, finals, result = execute(p, meter=FakeAccountMeter())
    assert dispatcher.launches == 3 and "insufficient budget" in result["halt"] and not sentinel.exists()
    assert all(a["usage"]["units"] == "credits" and a["simulation"] is None for a in attempts)
