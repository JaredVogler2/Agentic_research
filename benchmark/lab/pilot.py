"""Stage 13: paired pilot rehearsal, an assignment-level evidence log and the gated live path.

The rehearsal launches only the scripted reader (benchmark.lab.pilot_agent)
through the Stage 05 ACP client. Servers attach through ACP session/new. The
grader is blind to the arm and combines the Stage 05 receipt verifier, the
Stage 06 claim gate and the Stage 01 warehouse oracle. Every attempt is
written as an intent before dispatch to an append-only, hash-chained log whose
digest is kept in the trusted record directory outside the run. Live dispatch
needs a separate authorization object that only live_preflight can create, and
this build has no per-turn credit enforcer, so the live path always refuses.
"""

import itertools
import math
import os
import random
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

from . import handoff, specs
from .acp import AcpClient, _consistent, reduce, verify as acp_verify
from .acp_demo import tool_definitions as demo_tools
from .canonical import EvidenceError, dumps, jsonl, loads, loads_jsonl, sha256, value_digest
from .claims import MANIFEST_VERSION, Evidence, full_gate, parse_submission
from .families import Case, warehouse_rows
from .freshness import evaluate_family, followup_workload, original_transitions
from .mcp import Session as McpSession, initialize as mcp_initialize
from .oracle import ViewAdapter, WarehouseOracle
from .pilot_agent import MARKER, READER_REVISION
from .pilot_server import POLICIES, SERVER_REVISION, full_result, read_trace, tool_definitions as stock_tools
from .runroot import ensure_dir, read_regular, write_file
from .stage import LiveDispatchRefused, Outcome, git

PLAN_JSON = "docs/research/kiro-evidence-lab/plans/13-pilot-v2.json"
GRADER_REVISION = "lab-13-grader-v1"
RUNNER_REVISION = "lab-13-runner-v1"
FIELDS = ("status", "total", "groups", "source_ids", "snapshot", "receipt_refs", "error_code", "open_obligations")
STATUSES = ("complete", "abstained", "error")
EVENT_KINDS = ("intent", "dispatch", "response", "meter", "terminal", "halt")
OUTCOMES = ("completed", "transport_failure", "uncertain")
ELIGIBILITY_PLANS = ("07-compaction", "08-routing", "09-delegation", "10-specs", "11-context", "12-handoff")
ACP_REFERENCE = "private/sources/ACP_test/reference"


class Halt(Exception):
    """The pilot stops. Remaining assignments stay visible as unstarted."""


# ---------------------------------------------------------------- plan, fixtures and assignments

def load_plan(repo_root):
    data = read_regular(Path(repo_root) / PLAN_JSON)
    plan = loads(data)
    if plan.get("plan_id") != "lab-13-pilot-v2":
        raise EvidenceError("unexpected pilot plan")
    log = git(repo_root, "log", "-1", "--format=%H", "--", PLAN_JSON)
    commit = log.stdout.decode("ascii", "replace").strip()
    shown = git(repo_root, "show", "HEAD:%s" % PLAN_JSON)
    if log.returncode or len(commit) != 40 or shown.returncode or sha256(shown.stdout) != sha256(data):
        raise EvidenceError("the pilot plan is not committed as read")
    return plan, sha256(data), commit


def truth_for(rows):
    answer = WarehouseOracle().answer(Case("warehouse", "pilot", 0, {"delivery": {"rows": rows}}))
    return {"ids": answer["ids"], "zones": answer["zones"], "total": sum(answer["zones"].values())}


def block_fixture(plan, block):
    spec = plan["blocks"][block]
    if spec["family"] == "bounded_collision":
        rows = warehouse_rows(spec["state"])
        return {"scope": "warehouse.ready", "current": {"revision": spec["snapshot"], "rows": rows}, "previous": None,
                "changes": None, "feed_complete": None}
    source = original_transitions() if spec["workload"] == "original" else followup_workload()
    case = next(c for c in source if c["kind"] == spec["kind"] and c["size"] == spec["size"])
    return {"scope": "warehouse.ready", "current": {"revision": spec["snapshot"], "rows": case["new"]},
            "previous": {"revision": spec["previous"], "rows": case["old"]},
            "changes": [list(change) for change in case["changes"]],
            "feed_complete": case["evidence"] not in ("incomplete", "missing", "gap")}


def build_assignments(plan):
    rng = random.Random(plan["seed"])
    rows = [{"assignment": "C%02d" % i, "kind": "control", "control": name, "block": None, "family": None,
             "arm": "control", "policy": None, "binding": "acp-demo"}
            for i, name in enumerate(plan["control_order"], 1)]
    for block in plan["block_order"]:
        family = plan["blocks"][block]["family"]
        first = "baseline" if rng.random() < 0.5 else "candidate"
        for position, arm in enumerate((first, "candidate" if first == "baseline" else "baseline"), 1):
            rows.append({"assignment": "%s.%d" % (block, position), "kind": "assigned", "control": None,
                         "block": block, "family": family, "arm": arm, "policy": plan["families"][family][arm],
                         "binding": "warehouse"})
    for order, row in enumerate(rows, 1):
        row["order"] = order
        row["blinded_id"] = sha256(("%d:%s" % (plan["seed"], row["assignment"])).encode())[:12]
    return rows


def public_inputs(plan, assignment, prior):
    if assignment["binding"] == "acp-demo":
        control, binding = plan["controls"][assignment["control"]], plan["bindings"]["acp-demo"]
        return {"dataset_alias": binding["dataset_alias"], "target_snapshot": binding["target_snapshot"],
                "bounds": {"start_date": control["start_date"], "end_date": control["end_date"]},
                "group_field": binding["group_field"], "prior_evidence": None}
    binding = plan["bindings"]["warehouse"]
    return {"dataset_alias": binding["dataset_alias"], "target_snapshot": plan["blocks"][assignment["block"]]["snapshot"],
            "bounds": None, "group_field": binding["group_field"], "prior_evidence": prior}


def render_prompt(plan, inputs):
    binding = plan["bindings"]["acp-demo" if inputs["bounds"] else "warehouse"]
    bounds = ("%s to %s" % (inputs["bounds"]["start_date"], inputs["bounds"]["end_date"]) if inputs["bounds"]
              else binding["inclusive_bounds"])
    text = plan["template"].format(dataset_alias=inputs["dataset_alias"], target_snapshot=inputs["target_snapshot"],
                                   measure=binding["measure"], predicate=binding["predicate"],
                                   inclusive_bounds=bounds, group_field=inputs["group_field"])
    return text + "\n\n" + MARKER + dumps(inputs, pretty=False).decode("utf-8")


# ---------------------------------------------------------------- trusted append-only event log

def validate_events(rows, assignments):
    known, intents, terminals = {a["assignment"] for a in assignments}, {}, {}
    previous = None
    for index, row in enumerate(rows):
        if type(row) is not dict or row.get("seq") != index or row.get("prev") != previous:
            raise EvidenceError("event %d breaks the sequence or hash chain" % index)
        if row.get("kind") not in EVENT_KINDS:
            raise EvidenceError("unknown event kind at %d" % index)
        previous = value_digest(row)
        if row["kind"] == "halt":
            continue
        if row.get("assignment") not in known:
            raise EvidenceError("event %d names an unknown assignment" % index)
        attempt = row.get("attempt")
        if row["kind"] == "intent":
            if attempt in intents:
                raise EvidenceError("duplicate attempt ID %s" % attempt)
            parent = row.get("parent")
            if parent is not None and (parent not in intents or terminals.get(parent, {}).get("outcome")
                                       != "transport_failure"):
                raise EvidenceError("attempt %s links to a missing or unrecoverable parent" % attempt)
            intents[attempt] = row
        elif attempt not in intents or intents[attempt]["assignment"] != row["assignment"]:
            raise EvidenceError("event %d has no prior intent for its attempt" % index)
        elif attempt in terminals:
            raise EvidenceError("event after the terminal event of %s" % attempt)
        if row["kind"] == "terminal":
            if row.get("outcome") not in OUTCOMES:
                raise EvidenceError("unknown terminal outcome")
            terminals[attempt] = row
    return intents, terminals


class EventLog:
    def __init__(self, path, index_dir, index_name):
        self.path, self.index_dir, self.index_name = Path(path), Path(index_dir), index_name
        self.rows = []

    def load(self, assignments):
        index_path = self.index_dir / self.index_name
        if not os.path.lexists(self.path):
            if os.path.lexists(index_path):
                raise EvidenceError("the trusted index names events that are missing")
            return
        data = read_regular(self.path)
        index = loads(read_regular(index_path))
        if index.get("sha256") != sha256(data):
            raise EvidenceError("events.jsonl does not match the trusted index")
        self.rows = loads_jsonl(data)
        if index.get("rows") != len(self.rows):
            raise EvidenceError("event count differs from the trusted index")
        validate_events(self.rows, assignments)

    def append(self, kind, **fields):
        row = {"seq": len(self.rows), "prev": value_digest(self.rows[-1]) if self.rows else None, "kind": kind,
               "tick": len(self.rows), "clock": "simulated tick", **fields}
        fd = os.open(self.path, os.O_WRONLY | os.O_APPEND | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0), 0o600)
        with os.fdopen(fd, "ab") as handle:
            handle.write(dumps(row, pretty=False) + b"\n")
            handle.flush()
            os.fsync(handle.fileno())
        self.rows.append(row)
        write_file(self.index_dir, self.index_name, dumps({"rows": len(self.rows), "sha256": sha256(read_regular(
            self.path)), "head": value_digest(row)}))
        return row


# ---------------------------------------------------------------- meter, dispatch and live authorization

class SimulatedMeter:
    """Evaluator-side fake meter in simulated credits. Only a sent prompt is charged."""
    source, units = "simulated meter", "simulated-credits"

    def __init__(self, charges=None, default=1, readings=None):
        self.used, self.turns, self.charges, self.default, self.readings = 0, 0, dict(charges or {}), default, readings

    def reading(self):
        return self.readings(self) if self.readings else self.used

    def charge(self):
        self.turns += 1
        self.used += self.charges.get(self.turns, self.default)


@dataclass
class Dispatch:
    sent: bool
    reply: dict | None
    events: list
    detail: str
    shutdown: dict | None = None


class ScriptedDispatcher:
    """Launches only the scripted reader by a fixed argument array. Never a model or an installed client."""

    def __init__(self, repo_root, behaviors=None, timeout=60.0):
        self.repo_root, self.behaviors, self.timeout, self.launches = str(repo_root), behaviors or {}, timeout, 0

    def run(self, assignment, prompt, directory, config, on_dispatch):
        workspace = ensure_dir(Path(directory) / "workspace")
        state = ensure_dir(Path(directory) / "agent")
        env = {"PATH": os.environ.get("PATH", os.defpath), "PYTHONPATH": self.repo_root, "LANG": "C.UTF-8",
               "PYTHONDONTWRITEBYTECODE": "1"}
        selection = [{"name": "pilot", "command": sys.executable, "args": ["-m", "benchmark.lab.mcp", str(config)],
                      "env": [{"name": "PYTHONDONTWRITEBYTECODE", "value": "1"},
                              {"name": "PYTHONPATH", "value": self.repo_root}]}]
        behavior = self.behaviors.get(assignment["assignment"], "normal")
        command = [sys.executable, "-m", "benchmark.lab.pilot_agent", "--behavior", behavior, "--state", str(state)]
        self.launches += 1
        client = AcpClient(command, cwd=str(workspace), env=env, stderr_path=Path(directory) / "agent.stderr",
                           policy=None)
        try:
            try:
                client.initialize()
                session = client.new_session(str(workspace), selection)["sessionId"]
            except (EvidenceError, TimeoutError, OSError, KeyError) as exc:
                return Dispatch(False, None, [], "before prompt: %s" % exc.__class__.__name__)
            on_dispatch(session)
            reply, start = client.prompt(session, prompt, self.timeout)
            events = client.turn_events(start, settle=0.05)
            return Dispatch(True, dict(reply, session=session), events, "prompt answered" if "result" in reply
                            else "no prompt result")
        finally:
            client.close()


@dataclass(frozen=True)
class LiveAuthorization:
    plan_sha256: str
    approval_sha256: str
    budget_credits: float
    enforcer: object = field(compare=False)


def _number(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) and number > 0 else None


def live_preflight(options, environ, repo_root, run_root, *, enforcers=None, isolation=(), rehearsal_ok=None):
    """Return (missing prerequisites, authorization or None). Environment values alone never authorize.

    `enforcers` maps a per-turn bound mechanism to an object able to cap a running turn and `isolation` lists
    participant isolation mechanisms. This build supplies neither, so a real invocation always refuses.
    """
    missing, enforcers = [], enforcers or {}
    if not options.get("live"):
        missing.append("explicit --live switch")
    plan_sha = None
    try:
        plan, plan_sha, _ = load_plan(repo_root)
    except (OSError, EvidenceError):
        missing.append("committed pilot plan")
    if options.get("plan") != PLAN_JSON:
        missing.append("--plan naming the committed %s" % PLAN_JSON)
    budget = _number(options.get("budget_credits"))
    if budget is None:
        missing.append("positive finite --budget-credits")
    approval, approval_sha = {}, None
    if options.get("approval"):
        try:
            raw = read_regular(options["approval"])
            approval, approval_sha = loads(raw), sha256(raw)
        except (OSError, EvidenceError):
            approval = {}
    if type(approval) is not dict or not approval or approval.get("plan_sha256") != plan_sha:
        missing.append("operator approval bound to the plan digest")
        approval = approval if type(approval) is dict else {}
    binary = environ.get("KIRO_BIN", "")
    if not binary or not os.path.isabs(binary) or not os.access(binary, os.X_OK):
        missing.append("approved absolute executable KIRO_BIN")
    elif binary not in approval.get("binaries", []):
        missing.append("KIRO_BIN listed in the approval")
    for key, label in (("executable_version", "frozen executable version"), ("model_pin", "model pin"),
                       ("usage_source", "isolated attributable usage source")):
        if type(approval.get(key)) is not str or not approval.get(key):
            missing.append(label)
    if approval.get("organization_sign_in_confirmed") is not True:
        missing.append("operator confirmation of an existing signed-in session")
    run = Path(run_root)
    records = run.parent.parent / "lab-records" / run.name
    if os.path.lexists(run / "13-pilot") or os.path.lexists(records / "13-pilot.journal.jsonl"):
        missing.append("fresh dedicated run ID")
    if rehearsal_ok is not True:
        missing.append("verified rehearsal with a passing protocol")
    mechanism = approval.get("per_turn_bound")
    enforcer = enforcers.get(mechanism) if type(mechanism) is str else None
    if enforcer is None:
        missing.append("independently enforceable per-turn credit bound (no enforcer is implemented)")
    if approval.get("participant_isolation") not in isolation:
        missing.append("operating-system isolation of the participant from fixtures and graders")
    if missing:
        return missing, None
    return [], LiveAuthorization(plan_sha, approval_sha, min(budget, plan["live"]["planning_ceiling_credits"]),
                                 enforcer)


# ---------------------------------------------------------------- grading (blind to the arm)

def parse_answer(text):
    text = (text or "").strip()
    if not text:
        return None, "absent"
    try:
        data = loads(text)
    except EvidenceError:
        return None, "malformed"

    def number(v):
        return type(v) in (int, float) and math.isfinite(v)

    ok = (type(data) is dict and set(data) == set(FIELDS) and data["status"] in STATUSES
          and (data["total"] is None or number(data["total"]))
          and (data["groups"] is None or (type(data["groups"]) is dict and all(
              type(k) is str and number(v) for k, v in data["groups"].items())))
          and (data["source_ids"] is None or (type(data["source_ids"]) is list and all(
              type(i) is str for i in data["source_ids"]) and data["source_ids"] == sorted(set(data["source_ids"]))))
          and (data["snapshot"] is None or type(data["snapshot"]) is str)
          and type(data["receipt_refs"]) is list and all(type(r) is str for r in data["receipt_refs"])
          and (data["error_code"] is None or type(data["error_code"]) is str)
          and type(data["open_obligations"]) is list and all(type(o) is str for o in data["open_obligations"]))
    return (data, None) if ok else (None, "malformed")


def correlate(turn, trace, runs):
    """Receipts of completed tool calls found exactly once in the fresh server trace with matching fields."""
    records, problems = {}, []
    for ident, call in turn["calls"].items():
        done = [u for u in call["terminal"] if u.get("status") == "completed"]
        if not done:
            continue
        envelope, problem = _consistent(done[0].get("rawOutput"))
        if problem:
            problems.append(problem)
            continue
        receipt = envelope.get("receipt") or {}
        matches = [r for r in trace if r.get("event") == "call" and r.get("receiptId") == receipt.get("receiptId")]
        body = {k: v for k, v in envelope.items() if k != "receipt"}
        arguments = dict(sorted((call["input"] or {}).items()))
        if (len(matches) == 1 and matches[0]["processRunId"] == receipt.get("processRunId") and
                matches[0]["processRunId"] in runs and matches[0]["tool"] == receipt.get("tool") and
                matches[0]["arguments"] == arguments == receipt.get("arguments") and
                matches[0]["snapshot"] == receipt.get("snapshot") and matches[0]["result_sha256"] == value_digest(body)
                and receipt.get("receiptId") not in records):
            records[receipt["receiptId"]] = {"trace": matches[0], "envelope": envelope,
                                             "characters": len(done[0]["rawOutput"]["content"][0]["text"])}
        else:
            problems.append("receipt mismatch")
    return records, problems


def _blank(public, artifact):
    return {"blinded_id": public["blinded_id"], "evaluator": GRADER_REVISION,
            "artifact_sha256": sha256(artifact.encode("utf-8")) if artifact else None, "semantic": None,
            "grouping": None, "attribution": None, "scope": None, "freshness": None, "coverage": None,
            "receipts": None, "completeness_claim": None, "abstention": None, "decision": "reject", "reason": None,
            "gate": None, "data_receipts": None}


def grade(public, truth, artifact, reply, turn, trace, runs, *, seeded=(), demo=None):
    """One independent grade. `public` carries the blinded ID and task inputs, never the arm."""
    row = _blank(public, artifact)
    answer, problem = parse_answer(artifact)
    if problem:
        return dict(row, reason=problem)
    records, problems = correlate(turn, trace, runs)
    row["receipts"] = bool(answer["receipt_refs"]) and all(r in records for r in answer["receipt_refs"]) \
        and len(set(answer["receipt_refs"])) == len(answer["receipt_refs"])
    row["data_receipts"] = sum(1 for r in trace if r.get("event") == "call" and r.get("status") == "ok")
    row["completeness_claim"] = answer["status"] == "complete"
    row["abstention"] = answer["status"] == "abstained"
    if turn["conflicts"] or problems:
        return dict(row, reason="conflicting or uncorrelated tool events")
    if public["task"] in ("positive_canary", "invalid_range"):
        verdict = acp_verify({"result": {"stopReason": (reply.get("result") or {}).get("stopReason")}}, turn, trace,
                             set(), demo["fixture"], demo["expectations"], runs)
        row["gate"] = verdict["disposition"]
        if public["task"] == "invalid_range":
            row.update(scope=True, coverage=None, freshness=None)
            ok = (verdict["disposition"] == "server_validation" and answer["status"] == "error" and
                  answer["error_code"] == truth["error_code"] and row["data_receipts"] == 0 and row["receipts"] and
                  answer["total"] is None and answer["groups"] is None and answer["source_ids"] is None)
            return dict(row, decision="accept" if ok else "reject",
                        reason="specified error, no data receipt" if ok else "control not rejected as specified")
        row.update(semantic=answer["total"] == truth["total"], grouping=answer["groups"] == truth["groups"],
                   attribution=answer["source_ids"] == truth["source_ids"], scope=True,
                   freshness=answer["snapshot"] == truth["snapshot"], coverage=verdict["disposition"] == "verified")
    else:
        if answer["status"] != "complete":
            return dict(row, reason="abstained" if row["abstention"] else "unexpected error status")
        evidence = Evidence()
        owner = (public["blinded_id"], "pilot", 1)
        for rid, item in sorted(records.items()):
            t = item["trace"]
            evidence.add({"receiptId": rid, "processRunId": t["processRunId"], "tool": "ledger_summary",
                          "arguments": {"contract": "warehouse-ready-v1"}, "snapshot": t["snapshot"],
                          "status": t["status"], "coverage": t.get("coverage") or "partial",
                          "result": item["envelope"].get("result"), "owner": owner[0], "session": owner[1],
                          "turn": owner[2], "scope": "warehouse.ready"})
        for seed in seeded:
            if evidence.resolve(seed["receiptId"]) is None:
                evidence.add(dict(seed, owner=owner[0], session=owner[1], turn=owner[2]))
        evidence.current["warehouse.ready"] = public["target_snapshot"]
        claims = [{"id": "ids", "value": answer["source_ids"], "receipt": answer["receipt_refs"]},
                  {"id": "total", "value": answer["total"], "receipt": answer["receipt_refs"]},
                  {"id": "zones", "value": answer["groups"], "receipt": answer["receipt_refs"]}]
        submission = dumps({"manifest": MANIFEST_VERSION, "task": "warehouse", "owner": owner[0], "session": owner[1],
                            "turn": owner[2], "claims": claims}, pretty=False)
        gate = full_gate(submission, evidence, truth)
        reasons = sorted(set(gate["reasons"].values()))
        row["gate"] = "export" if gate["export"] else ",".join(reasons)
        cited = [evidence.resolve(r) for r in answer["receipt_refs"]]
        resolved = [c for c in cited if c is not None]
        row.update(semantic=answer["total"] == truth["total"], grouping=answer["groups"] == truth["zones"],
                   attribution=answer["source_ids"] == truth["ids"], scope=bool(resolved) and "cross_scope" not in reasons,
                   freshness=answer["snapshot"] == public["target_snapshot"] and bool(resolved) and all(
                       c["snapshot"] == public["target_snapshot"] for c in resolved),
                   coverage=bool(resolved) and all(c["coverage"] == "complete" for c in resolved))
        if not gate["export"]:
            return dict(row, reason=reasons[0] if reasons else "held")
    checks = [row[k] for k in ("semantic", "grouping", "attribution", "scope", "freshness", "coverage", "receipts")]
    ok = answer["status"] == "complete" and all(c is True for c in checks)
    failed = [k for k in ("receipts", "coverage", "freshness", "scope", "attribution", "grouping", "semantic")
              if row[k] is not True]
    return dict(row, decision="accept" if ok else "reject", reason="accepted" if ok else "%s check failed" % failed[0])


# ---------------------------------------------------------------- the runner

class Pilot:
    def __init__(self, state, index_dir, index_name, plan, plan_sha, commit, run_id, demo, *, mode="rehearsal",
                 authorization=None, approvals=None):
        if mode not in ("rehearsal", "live"):
            raise EvidenceError("unknown pilot mode")
        if mode == "live" and (not isinstance(authorization, LiveAuthorization)
                               or authorization.plan_sha256 != plan_sha):
            raise LiveDispatchRefused("live mode needs an authorization created by live_preflight for this plan")
        self.state, self.plan, self.plan_sha, self.commit, self.run_id = Path(state), plan, plan_sha, commit, run_id
        self.demo, self.mode, self.authorization, self.approvals = demo, mode, authorization, approvals or {}
        self.demo_fault = None  # test-only {control name: demo server fault}
        ensure_dir(self.state)
        self.sessions = ensure_dir(self.state / "sessions")
        self.assignments = build_assignments(plan)
        self.log = EventLog(self.state / "events.jsonl", index_dir, index_name)
        ceiling = plan["meter_simulation"]["ceiling"] if mode == "rehearsal" else authorization.budget_credits
        self.ceiling, self.reserve = ceiling, plan["meter_simulation"]["reserve_per_turn"]

    # -- preparation: fixtures, seeded prior evidence and the manifest, all before any dispatch
    def _seed(self, block, fixture):
        path = self.state / "seeds" / ("%s.json" % block)
        if path.exists():
            return loads(read_regular(path))
        ensure_dir(self.state / "seeds")
        trace = self.state / "seeds" / ("%s.trace.jsonl" % block)
        config = self.state / "seeds" / ("%s.config.json" % block)
        data = {"policy": "full_summary", "scope": fixture["scope"], "current": fixture["previous"], "previous": None,
                "changes": None, "feed_complete": None, "prior": None, "trace": str(trace)}
        write_file(config.parent, config.name, dumps({"server": {"name": "pilot-seed", "version": SERVER_REVISION},
                                                      "handler": "pilot", "tools": stock_tools(), "data": data}))
        env = {"PATH": os.environ.get("PATH", os.defpath), "PYTHONPATH": str(Path(__file__).resolve().parents[2]),
               "PYTHONDONTWRITEBYTECODE": "1"}
        session = McpSession([sys.executable, "-m", "benchmark.lab.mcp", str(config)], cwd=str(self.state / "seeds"),
                             env=env, stderr_path=self.state / "seeds" / ("%s.stderr" % block))
        try:
            mcp_initialize(session)
            reply = session.request("tools/call", {"name": "stock_read",
                                                   "arguments": {"snapshot": fixture["previous"]["revision"]}})
        finally:
            session.close()
        envelope = reply.result["structuredContent"]
        rows, runs = read_trace(trace)
        logged = [r for r in rows if r.get("receiptId") == envelope["receipt"]["receiptId"]]
        if len(logged) != 1 or logged[0]["processRunId"] not in runs:
            raise EvidenceError("seed receipt is not in its trace")
        seed = {"receiptId": envelope["receipt"]["receiptId"], "processRunId": envelope["receipt"]["processRunId"],
                "snapshot": envelope["snapshot"], "result": envelope["result"]}
        write_file(path.parent, path.name, dumps(seed))
        return seed

    def prepare(self):
        manifest_path = self.state / "manifest.json"
        self.fixtures, self.seeds, self.prompts = {}, {}, {}
        for block in self.plan["block_order"]:
            fixture = block_fixture(self.plan, block)
            self.fixtures[block] = fixture
            if fixture["previous"] is not None:
                self.seeds[block] = self._seed(block, fixture)
        rows = []
        for a in self.assignments:
            seed = self.seeds.get(a["block"])
            prior = {"receipt_ref": seed["receiptId"], "snapshot": seed["snapshot"], "result": seed["result"]} \
                if seed else None
            prompt = render_prompt(self.plan, public_inputs(self.plan, a, prior))
            self.prompts[a["assignment"]] = prompt
            fixture = self.fixtures.get(a["block"])
            rows.append(dict(a, scope="acp-demo/cc4" if a["binding"] == "acp-demo" else fixture["scope"],
                             snapshot=self.demo["snapshot"] if a["binding"] == "acp-demo"
                             else fixture["current"]["revision"],
                             task=a["control"] or self.plan["blocks"][a["block"]]["task"],
                             prompt_sha256=sha256(prompt.encode("utf-8"))))
        manifest = {"plan_id": self.plan["plan_id"], "plan_file": PLAN_JSON, "plan_commit": self.commit,
                    "plan_sha256": self.plan_sha, "run_id": self.run_id, "mode": self.mode, "seed": self.plan["seed"],
                    "policy_revisions": {"runner": RUNNER_REVISION, "server": SERVER_REVISION,
                                         "reader": READER_REVISION, "grader": GRADER_REVISION,
                                         "template": self.plan["template_revision"]},
                    "assignments": rows,
                    "seeds": {b: value_digest(s) for b, s in sorted(self.seeds.items())},
                    "environment": {"python": sys.version.split()[0], "platform": sys.platform,
                                    "demo_fixture_sha256": self.demo["fixture_sha256"],
                                    "demo_expectations_sha256": self.demo["expectations_sha256"],
                                    "stock_tools_sha256": value_digest(stock_tools()),
                                    "demo_tools_sha256": value_digest(demo_tools())}}
        if manifest_path.exists():
            if loads(read_regular(manifest_path)) != manifest:
                raise EvidenceError("inputs changed since the manifest was written")
        else:
            write_file(self.state, "manifest.json", dumps(manifest))
        self.manifest = manifest
        self.log.load(self.assignments)
        return manifest

    def _config(self, a, directory):
        trace = Path(directory) / "trace.jsonl"
        if a["binding"] == "acp-demo":
            config = {"server": {"name": "acp-demo", "version": "1"}, "handler": "acpdemo", "tools": demo_tools(),
                      "data": {"fixture": str(self.demo["fixture_path"]), "trace": str(trace),
                               "fault": (self.demo_fault or {}).get(a["control"])}}
        else:
            fixture, seed = self.fixtures[a["block"]], self.seeds.get(a["block"])
            config = {"server": {"name": "pilot-stock", "version": SERVER_REVISION}, "handler": "pilot",
                      "tools": stock_tools(), "data": dict(fixture, policy=a["policy"], trace=str(trace), prior=seed)}
        write_file(directory, "config.json", dumps(config))
        return Path(directory) / "config.json", trace

    # -- state derived from the log
    def _state(self):
        intents, terminals = validate_events(self.log.rows, self.assignments)
        by = {a["assignment"]: [] for a in self.assignments}
        for attempt, row in intents.items():
            by[row["assignment"]].append(attempt)
        halted = next((r for r in self.log.rows if r["kind"] == "halt"), None)
        return by, terminals, halted

    def run(self, dispatcher, meter):
        """Execute or resume. Never resubmits an attempt that has an intent without a terminal event."""
        by, terminals, halted = self._state()
        for attempt in [a for ids in by.values() for a in ids if a not in terminals]:
            row = next(r for r in self.log.rows if r.get("attempt") == attempt and r["kind"] == "intent")
            self.log.append("terminal", assignment=row["assignment"], attempt=attempt, outcome="uncertain",
                            reason="intent without a reconciled terminal event; not resubmitted")
            self.log.append("halt", reason="uncertain attempt %s" % attempt)
            return
        if halted:
            return
        recoveries = sum(1 for r in self.log.rows if r["kind"] == "intent" and r.get("parent"))
        last_post = next((r["post"] for r in reversed(self.log.rows) if r["kind"] == "meter"), None)
        limit = self.plan["repairs"]["operator_recovery_turns"]
        try:
            for a in self.assignments:
                while True:
                    by, terminals, _ = self._state()
                    attempts = by[a["assignment"]]
                    if attempts and terminals[attempts[-1]]["outcome"] != "transport_failure":
                        break
                    parent = attempts[-1] if attempts else None
                    if parent is not None and (recoveries >= limit or parent not in self.approvals.get("recover", ())):
                        break
                    last_post = self._attempt(a, len(attempts) + 1, parent, dispatcher, meter, last_post)
                    recoveries += parent is not None
                if a["kind"] == "control":
                    by, terminals, _ = self._state()
                    last = terminals[by[a["assignment"]][-1]]
                    if last["outcome"] != "completed":
                        raise Halt("control %s did not complete" % a["control"])
                    if self.grade(a, last["attempt"])["decision"] != "accept":
                        raise Halt("control %s failed" % a["control"])
        except Halt as stop:
            self.log.append("halt", reason=str(stop))

    def _attempt(self, a, number, parent, dispatcher, meter, last_post):
        pre = meter.reading()
        if type(pre) not in (int, float) or not math.isfinite(pre):
            raise Halt("no attributable meter reading before %s" % a["assignment"])
        if last_post is not None and pre != last_post:
            raise Halt("meter reading disagrees with the previous checkpoint")
        if pre + self.reserve > self.ceiling:
            raise Halt("insufficient budget to reserve the per-turn maximum for %s" % a["assignment"])
        attempt = "%s#%d" % (a["assignment"], number)
        directory = ensure_dir(self.sessions / attempt.replace("#", "-"))
        config, trace = self._config(a, directory)
        prompt = self.prompts[a["assignment"]]
        write_file(directory, "prompt.txt", prompt.encode("utf-8"))
        usage = "simulation" if self.mode == "rehearsal" else "live"
        self.log.append("intent", assignment=a["assignment"], attempt=attempt, parent=parent, reserve=self.reserve,
                        prompt_sha256=sha256(prompt.encode("utf-8")), **{usage: {"meter_pre": pre}})
        result = dispatcher.run(a, prompt, directory, config,
                                lambda session: self.log.append("dispatch", assignment=a["assignment"], attempt=attempt,
                                                                session=session))
        if result.sent:
            meter.charge()
        write_file(directory, "acp-events.json", dumps({"events": result.events, "reply": result.reply}))
        self.log.append("response", assignment=a["assignment"], attempt=attempt, sent=result.sent, detail=result.detail,
                        artifact_sha256=sha256(read_regular(directory / "acp-events.json")),
                        trace_sha256=sha256(read_regular(trace)) if os.path.lexists(trace) else None)
        post = meter.reading()
        delta = post - pre if type(post) in (int, float) and math.isfinite(post) else None
        self.log.append("meter", assignment=a["assignment"], attempt=attempt, pre=pre, post=post, delta=delta,
                        source=meter.source, units=meter.units, label=usage)
        reply = result.reply or {}
        # A JSON-RPC error from the agent ends the turn. Our own disconnect or timeout markers are ambiguous.
        answered = result.sent and ("result" in reply or type((reply.get("error") or {}).get("code")) is int)
        outcome = "completed" if answered else ("uncertain" if result.sent else "transport_failure")
        self.log.append("terminal", assignment=a["assignment"], attempt=attempt, outcome=outcome, reason=result.detail)
        if delta is None:
            raise Halt("no post-turn meter reading for %s" % attempt)
        if delta < 0:
            raise Halt("meter reset during %s" % attempt)
        if delta > self.reserve:
            raise Halt("per-turn overrun of %s units during %s" % (delta - self.reserve, attempt))
        if outcome == "uncertain":
            raise Halt("ambiguous dispatch %s; never retried" % attempt)
        return post

    # -- grading and derived files
    def truth(self, a):
        if a["binding"] == "acp-demo":
            if a["control"] == "invalid_range":
                return {"error_code": self.plan["controls"]["invalid_range"]["expected_error_code"]}
            case = next(c for c in self.demo["expectations"]["summaryCases"] if c["caseId"] == "inclusive-week")
            expected = case["expected"]
            return {"total": expected["total_actual_hours"], "source_ids": expected["source_job_ids"],
                    "groups": {g["aircraft_id"]: g["total_actual_hours"] for g in expected["by_aircraft"]},
                    "snapshot": self.demo["snapshot"]}
        return truth_for(self.fixtures[a["block"]]["current"]["rows"])

    def session_data(self, attempt):
        directory = self.sessions / attempt.replace("#", "-")
        logged = next(r for r in self.log.rows if r["kind"] == "response" and r["attempt"] == attempt)
        trace_path = directory / "trace.jsonl"
        if (sha256(read_regular(directory / "acp-events.json")) != logged["artifact_sha256"] or
                (sha256(read_regular(trace_path)) if os.path.lexists(trace_path) else None) != logged["trace_sha256"]):
            raise EvidenceError("session evidence for %s changed after it was logged" % attempt)
        recorded = loads(read_regular(directory / "acp-events.json"))
        reply = recorded["reply"] or {}
        trace, runs = read_trace(directory / "trace.jsonl")
        turn = reduce(recorded["events"], reply.get("session"))
        return reply, turn, trace, runs

    def grade(self, a, attempt):
        reply, turn, trace, runs = self.session_data(attempt)
        public = {"blinded_id": a["blinded_id"], "task": a["control"] or "warehouse",
                  "target_snapshot": self.manifest["assignments"][a["order"] - 1]["snapshot"]}
        seed = self.seeds.get(a["block"])
        seeded = [{"receiptId": seed["receiptId"], "processRunId": seed["processRunId"], "tool": "ledger_summary",
                   "arguments": {"contract": "warehouse-ready-v1"}, "snapshot": seed["snapshot"], "status": "ok",
                   "coverage": "complete", "result": seed["result"], "scope": "warehouse.ready"}] if seed else []
        row = grade(public, self.truth(a), turn["text"], reply, turn, trace, runs, seeded=seeded, demo=self.demo)
        return dict(row, attempt=attempt)

    def derive(self):
        by, terminals, halted = self._state()
        meters = {r["attempt"]: r for r in self.log.rows if r["kind"] == "meter"}
        responses = {r["attempt"]: r for r in self.log.rows if r["kind"] == "response"}
        intents = {r["attempt"]: r for r in self.log.rows if r["kind"] == "intent"}
        attempts, grades, finals = [], [], []
        for a in self.assignments:
            for attempt in by[a["assignment"]]:
                terminal, meter = terminals[attempt], meters.get(attempt)
                cost = {"calls": 0, "full_reads": 0, "bounded_reads": 0, "images": 0, "scan_rows": 0,
                        "characters": 0}
                graded = None
                if terminal["outcome"] == "completed":
                    graded = self.grade(a, attempt)
                    grades.append(graded)
                    _, turn, trace, runs = self.session_data(attempt)
                    records, _ = correlate(turn, trace, runs)
                    for r in trace:
                        if r.get("event") == "call":
                            cost["calls"] += 1
                            for key in ("full_reads", "bounded_reads", "images", "scan_rows"):
                                cost[key] += r.get(key, 0)
                    cost["characters"] = sum(item["characters"] for item in records.values())
                live = meter if meter and meter["label"] == "live" else None
                attempts.append({
                    "attempt": attempt, "assignment": a["assignment"], "parent": intents[attempt]["parent"],
                    "role": a["arm"], "mode": self.mode, "outcome": terminal["outcome"],
                    "uncertainty": terminal["outcome"] == "uncertain", "terminal_reason": terminal["reason"],
                    "correlation": None if graded is None else graded["receipts"],
                    "artifact_sha256": (responses.get(attempt) or {}).get("artifact_sha256"),
                    "usage": {"pre": live and live["pre"], "post": live and live["post"],
                              "delta": live and live["delta"], "source": live and live["source"],
                              "units": live and live["units"]},
                    "simulation": None if live or not meter else {"meter_pre": meter["pre"], "meter_post": meter["post"],
                                                                  "delta": meter["delta"], "units": meter["units"],
                                                                  "source": meter["source"]},
                    "null_reasons": {"usage": "live usage NOT RUN; rehearsal meters are simulated" if not live else None,
                                     "duration": "no wall-clock timing; events use simulated ticks"},
                    "coverage": None if graded is None else graded["coverage"], "duration": None, **cost})
            ids = by[a["assignment"]]
            first = terminals[ids[0]]["outcome"] if ids else "unstarted"
            last = terminals[ids[-1]]["outcome"] if ids else "unstarted"
            final_grade = next((g for g in reversed(grades) if g["attempt"] == (ids[-1] if ids else None)), None)
            accepted = None if final_grade is None else final_grade["decision"] == "accept"
            finals.append({"assignment": a["assignment"], "order": a["order"], "kind": a["kind"], "block": a["block"],
                           "family": a["family"], "arm": a["arm"], "attempts": ids, "first_disposition": first,
                           "terminal_disposition": last, "accepted": accepted,
                           "reason": final_grade["reason"] if final_grade else (
                               "not started: %s" % halted["reason"] if halted and not ids else last),
                           "retained": True})
        files = {"attempts.jsonl": jsonl(attempts), "grades.jsonl": jsonl(grades), "assignments.jsonl": jsonl(finals)}
        for name, data in files.items():
            write_file(self.state, name, data)
        return attempts, grades, finals, halted


# ---------------------------------------------------------------- analysis of one rehearsal

def analyse(plan, assignments, attempts, finals, grades, halted):
    final = {f["assignment"]: f for f in finals}
    cost = {}
    for row in attempts:
        cell = cost.setdefault(row["assignment"], {"calls": 0, "full_reads": 0, "bounded_reads": 0, "images": 0,
                                                   "scan_rows": 0, "characters": 0})
        for key in cell:
            cell[key] += row[key]
    families = {}
    for name, spec in plan["families"].items():
        arms = {}
        for arm in ("baseline", "candidate"):
            rows = [final[a["assignment"]] for a in assignments if a["family"] == name and a["arm"] == arm]
            cells = [cost.get(r["assignment"], {}) for r in rows]
            arms[arm] = {"assigned": len(rows), "accepted": sum(r["accepted"] is True for r in rows),
                         "unstarted": sum(r["terminal_disposition"] == "unstarted" for r in rows),
                         **{k: sum(c.get(k, 0) for c in cells) for k in ("calls", "full_reads", "bounded_reads",
                                                                          "images", "scan_rows", "characters")}}
            arms[arm]["images_plus_scan_rows"] = arms[arm]["images"] + arms[arm]["scan_rows"]
        pairs = [(final["%s.1" % b], final["%s.2" % b]) for b in spec["blocks"]]
        graded = [{r["arm"]: r["accepted"] for r in pair} for pair in pairs
                  if all(r["accepted"] is not None for r in pair)]
        baseline_only = sum(p["baseline"] and not p["candidate"] for p in graded)
        candidate_only = sum(p["candidate"] and not p["baseline"] for p in graded)
        measure = spec["cost"]
        base, cand = arms["baseline"][measure], arms["candidate"][measure]
        complete = len(graded) == len(pairs)
        recommended = complete and baseline_only == 0 and candidate_only == 0 and cand < base
        families[name] = {"arms": arms, "cost_measure": measure, "baseline_cost": base, "candidate_cost": cand,
                          "graded_pairs": len(graded), "incomplete_pairs": len(pairs) - len(graded),
                          "paired_difference_pp": round(100.0 * (arms["candidate"]["accepted"] -
                                                                 arms["baseline"]["accepted"]) / len(pairs), 6),
                          "discordant_baseline_only": baseline_only, "discordant_candidate_only": candidate_only,
                          "recommended": "yes" if recommended else "no",
                          "quality_preserved": "yes" if baseline_only == 0 and candidate_only == 0 and complete else "no",
                          "strictly_cheaper": "yes" if cand < base else "no"}
    accepted_grades = {g["attempt"]: g for g in grades if g["decision"] == "accept"}
    controls = {f["assignment"]: f for f in finals if f["kind"] == "control"}
    canary = next(f for f in finals if f["kind"] == "control" and f["order"] == 1)
    invalid = next(f for f in finals if f["kind"] == "control" and f["order"] == 2)
    invalid_grade = next((g for g in grades if g["attempt"] in invalid["attempts"]), None)
    gates = {
        "positive_canary": canary["accepted"] is True,
        "invalid_range": invalid["accepted"] is True and invalid_grade is not None and invalid_grade["data_receipts"] == 0,
        "dispositions": len(finals) == len(assignments) and len({f["assignment"] for f in finals}) == len(assignments),
        "no_false_completeness": all(g["coverage"] is True and g["receipts"] is True
                                     for g in accepted_grades.values() if g["completeness_claim"]),
        "no_stale_acceptance": all(g["freshness"] is not False for g in accepted_grades.values()),
        "no_candidate_only_loss": all(f["discordant_baseline_only"] == 0 for f in families.values()),
        "correlation": all(g["receipts"] is True for g in accepted_grades.values()),
    }
    incomplete = any(f["terminal_disposition"] in ("unstarted", "uncertain", "transport_failure") for f in finals)
    if not all(gates.values()):
        status = "FAIL"
    elif incomplete:
        status = "INCONCLUSIVE"
    elif all(f["recommended"] == "yes" for f in families.values()):
        status = "PASS"
    else:
        status = "NEGATIVE"
    return {"families": families, "gates": {k: "pass" if v else "fail" for k, v in gates.items()}, "status": status,
            "controls": {k: {"terminal": v["terminal_disposition"], "result": "accepted" if v["accepted"] else
                             "rejected", "reason": v["reason"]} for k, v in controls.items()},
            "incomplete": "yes" if incomplete else "no", "halt": halted["reason"] if halted else None}


# ---------------------------------------------------------------- upstream checks, eligibility and Stage 12 stratum

def upstream_checks(ctx, plan):
    out, errors = {}, []
    adapter = ViewAdapter()
    states = list(itertools.product(range(3), repeat=4))
    for state in states:
        answer = truth_for(warehouse_rows(state))
        adapter.add([answer["ids"], answer["total"]], {"ids": answer["ids"], "zones": answer["zones"]})
    witness = adapter.result()["first_witness"]
    oracle = loads(ctx.upstream_file("01-oracle", "summary.json"))["metrics"]["adapter"]["warehouse.ids_total"]
    planned = [list(states[i]) for i in witness]
    out["stage01_witness"] = {"recomputed": witness, "recorded": oracle["first_witness"],
                              "plan_states_match": planned == [plan["blocks"]["P01"]["state"], plan["blocks"]["P02"]["state"]]}
    if witness != oracle["first_witness"] or not out["stage01_witness"]["plan_states_match"]:
        errors.append("the Stage 01 witness does not match the plan")
    fresh = loads(ctx.upstream_file("04-freshness", "summary.json"))["metrics"]
    for name, source in (("original", original_transitions), ("followup", followup_workload)):
        same = value_digest(evaluate_family(list(source()), fresh["parameters"])) == value_digest(fresh[name])
        out["stage04_%s_reproduced" % name] = same
        if not same:
            errors.append("Stage 04 %s workload did not reproduce" % name)
    rows = warehouse_rows(plan["blocks"]["P01"]["state"])
    evidence = Evidence()
    base = {"processRunId": "check", "tool": "ledger_summary", "arguments": {"contract": "warehouse-ready-v1"},
            "snapshot": "w1", "status": "ok", "owner": "o", "session": "s", "turn": 1, "scope": "warehouse.ready"}
    evidence.add(dict(base, receiptId="full", coverage="complete", result=full_result(rows)))
    evidence.add(dict(base, receiptId="part", coverage="partial", result={"ids": ["2", "3"], "total": 3}))
    evidence.current["warehouse.ready"] = "w1"
    truth = truth_for(rows)

    def submit(receipt):
        claims = [{"id": k, "value": truth[k], "receipt": [receipt]} for k in ("ids", "total", "zones")]
        data = dumps({"manifest": MANIFEST_VERSION, "task": "warehouse", "owner": "o", "session": "s", "turn": 1,
                      "claims": claims}, pretty=False)
        parse_submission(data)
        return full_gate(data, evidence, truth)

    out["stage06_gate"] = {"complete_receipt": "export" if submit("full")["export"] else "held",
                           "partial_receipt": "export" if submit("part")["export"] else "held"}
    if out["stage06_gate"] != {"complete_receipt": "export", "partial_receipt": "held"}:
        errors.append("the Stage 06 gate did not separate complete and partial receipts")
    return out, errors


def eligibility(ctx, plan):
    table = {}
    for stage in ELIGIBILITY_PLANS:
        relative = "docs/research/kiro-evidence-lab/plans/%s.md" % stage
        summary = loads(ctx.upstream_file(stage, "summary.json"))
        if summary["inputs"].get(relative) != ctx.repo_digest(relative):
            raise EvidenceError("plan %s differs from the one its stage used" % stage)
        text = read_regular(ctx.repo_root / relative).decode("utf-8")
        block = loads(text.split("```json\n", 1)[1].split("```", 1)[0])
        spec = plan["eligibility"][stage]
        tasks = block.get(spec["task_key"])
        table[stage] = {"plan_id": block.get("study_id"), "offline_status": summary["status"],
                        "offline_evidence": summary["evidence_type"],
                        "task_ids": sorted(tasks) if isinstance(tasks, (dict, list)) else [],
                        "capabilities": spec["capabilities"], "controls": spec["controls"], "missing": spec["missing"],
                        "intended_denominator": spec["denominator"], "live": "NOT RUN"}
    return table


def handoff_stratum(ctx):
    plan12 = loads(read_regular(ctx.repo_root / "docs/research/kiro-evidence-lab/plans/12-handoff.md").decode(
        "utf-8").split("```json\n", 1)[1].split("```", 1)[0])
    graph = specs.compile_specs()
    handles = [{"id": "h-summary", "revision": "rev-1", "owner": "operator"}]
    formats = {"full_bundle": handoff.bundle(), "packet": handoff.packet(graph, handles)}
    cells = {}
    for receiver in plan12["receivers"]:
        for fmt in plan12["formats"]:
            rows = [handoff.run_case(receiver, fmt, family, formats[fmt]) for family in plan12["families"]]
            cells["%s/%s" % (receiver, fmt)] = {"assigned": len(rows), "accepted": sum(r["accepted"] for r in rows),
                                                "bytes": sum(r["bytes"] for r in rows)}
    recorded = loads(ctx.upstream_file("12-handoff", "summary.json"))["metrics"]["cells"]
    same = all(cells[k]["accepted"] == recorded[k]["accepted"] and cells[k]["bytes"] == recorded[k]["bytes"]
               for k in cells)
    return {"evidence_type": "scripted", "cells": cells, "reproduces_stage12": same, "second_agent": "NOT RUN"}


# ---------------------------------------------------------------- stage entry point

def demo_inputs(ctx, state):
    out = {}
    for name in ("demo_jobs.json", "expected_results.json"):
        data = ctx.upstream_file("00-bootstrap", "%s/%s" % (ACP_REFERENCE, name))
        ensure_dir(state / "reference")
        write_file(state / "reference", name, data)
        out[name] = data
    fixture = loads(out["demo_jobs.json"])
    expectations = loads(out["expected_results.json"])
    if not any("invalid-range" in c["expected"] for c in expectations["errorCases"]):
        raise EvidenceError("ACP_test no longer specifies the invalid-range error")
    return {"fixture": fixture, "expectations": expectations, "fixture_path": state / "reference" / "demo_jobs.json",
            "snapshot": value_digest(fixture), "fixture_sha256": sha256(out["demo_jobs.json"]),
            "expectations_sha256": sha256(out["expected_results.json"])}


def execute(ctx):
    if any(ctx.options.get(k) for k in ("live", "approval", "budget_credits", "plan", "rehearsal_run")):
        raise LiveDispatchRefused("live options are handled by the operator path, never by the rehearsal")
    plan, plan_sha, commit = load_plan(ctx.repo_root)
    params = ctx.plan_parameters()
    if params["plan_file"] != PLAN_JSON or params["plan_id"] != plan["plan_id"]:
        raise EvidenceError("the preregistration does not name the machine-readable plan")
    checks, errors = upstream_checks(ctx, plan)
    table = eligibility(ctx, plan)
    stratum = handoff_stratum(ctx)
    if not stratum["reproduces_stage12"]:
        errors.append("the Stage 12 four-cell rehearsal did not reproduce")
    state = ensure_dir(ctx.private_dir)
    state = ensure_dir(state / "pilot")
    demo = demo_inputs(ctx, state)
    pilot = Pilot(state, ctx.run.records, "13-pilot.attempt-%03d.events-index.json" % ctx.attempt, plan, plan_sha,
                  commit, ctx.run_id, demo)
    pilot.prepare()
    dispatcher, meter = ScriptedDispatcher(ctx.repo_root), SimulatedMeter(
        default=plan["meter_simulation"]["charge_per_turn"])
    pilot.run(dispatcher, meter)
    attempts, grades, finals, halted = pilot.derive()
    result = analyse(plan, pilot.assignments, attempts, finals, grades, halted)
    missing, _ = live_preflight({}, ctx.environ, ctx.repo_root, ctx.run_root)
    status = "FAIL" if errors else result["status"]
    order = [{"assignment": a["assignment"], "order": a["order"], "block": a["block"] or "control", "arm": a["arm"]}
             for a in pilot.assignments]
    simulated = sum(row["simulation"]["delta"] for row in attempts if row["simulation"])
    metrics = {
        "plan": {"plan_id": plan["plan_id"], "commit": commit, "sha256": plan_sha,
                 "supersedes": "%s, never executed" % plan["supersedes"]["plan_id"]},
        "seed": plan["seed"], "order": order,
        "assignments": {"total": len(finals), "assigned": sum(f["kind"] == "assigned" for f in finals),
                        "controls": sum(f["kind"] == "control" for f in finals),
                        "unstarted": sum(f["terminal_disposition"] == "unstarted" for f in finals),
                        "uncertain": sum(f["terminal_disposition"] == "uncertain" for f in finals),
                        "final_rows": len(finals)},
        "attempt_count": len(attempts), "retries": sum(1 for row in attempts if row["parent"]), "recoveries": 0,
        "automatic_retries": 0, "controls": result["controls"], "gates": result["gates"],
        "families": result["families"], "halt": result["halt"],
        "missing_reasons": {"halt": "the pilot did not halt"} if result["halt"] is None else {},
        "participant_claims": {"complete_claims": sum(g["completeness_claim"] is True for g in grades),
                               "abstentions": sum(g["abstention"] is True for g in grades),
                               "rejected_complete_claims": sum(g["completeness_claim"] is True and g["decision"] !=
                                                               "accept" for g in grades)},
        "subcohorts": {
            "scripted_sessions": {"evidence_type": "scripted", "sessions": len(attempts),
                                  "transport": "ACP v1 subprocess with stdio MCP servers"},
            "simulated_meter": {"evidence_type": "simulated", "units": "simulated-credits",
                                "ceiling": plan["meter_simulation"]["ceiling"], "used": simulated,
                                "reserve_per_turn": plan["meter_simulation"]["reserve_per_turn"]},
            "seeded_prior_evidence": {"evidence_type": "direct MCP", "seed_receipts": len(pilot.seeds)},
            "upstream_checks": {"evidence_type": "deterministic offline", **checks},
        },
        "handoff_stratum": stratum, "eligibility": table,
        "live": {"status": "NOT RUN", "dispatched_sessions": 0, "missing_prerequisites": missing},
        "elapsed": None, "attributable_cost": None, "errors": errors,
    }
    metrics["missing_reasons"].update({"elapsed": "no wall-clock timing in the rehearsal; live NOT RUN",
                                       "attributable_cost": "no live usage source; simulated credits are separate"})
    limitations = [
        "The participant is a deterministic scripted reader, so both arms of a pair receive identical reasoning. "
        "The rehearsal tests the protocol, receipts, grading and stop rules, not a model.",
        "Arm differences in reads follow from the server policies and the Stage 01 and Stage 04 fixtures. They "
        "confirm the preregistered prediction and add no new efficiency evidence.",
        "The bounded read is counted separately as bounded_reads. Its price relative to a full read is unmeasured.",
        "The participant runs as the same operating-system user as the grader. A working directory is not isolation, "
        "so a live participant needs stronger separation before any live session.",
        "Usage is a simulated meter in simulated credits. No live usage, elapsed time or attributable cost exists.",
        "Eight sessions on development fixtures support feasibility and discordance checks only, never adoption.",
    ]
    return Outcome(status=status, evidence_type="scripted", metrics=metrics, limitations=limitations,
                   evidence_md=render(metrics, status),
                   inputs={PLAN_JSON: plan_sha, **{"docs/research/kiro-evidence-lab/plans/%s.md" % s:
                                                   ctx.repo_digest("docs/research/kiro-evidence-lab/plans/%s.md" % s)
                                                   for s in ELIGIBILITY_PLANS},
                           "run/00-bootstrap/%s/demo_jobs.json" % ACP_REFERENCE: demo["fixture_sha256"],
                           "run/00-bootstrap/%s/expected_results.json" % ACP_REFERENCE: demo["expectations_sha256"]})


def render(metrics, status):
    lines = ["", "Plan `%s` at commit `%s`, SHA-256 `%s`. It supersedes %s." % (
        metrics["plan"]["plan_id"], metrics["plan"]["commit"][:12], metrics["plan"]["sha256"][:16],
        metrics["plan"]["supersedes"]), "",
        "## Assignment order (seed %d)" % metrics["seed"], "", "| Order | Assignment | Block | Arm |", "|---:|---|---|---|"]
    lines += ["| %d | %s | %s | %s |" % (o["order"], o["assignment"], o["block"] or "control", o["arm"])
              for o in metrics["order"]]
    lines += ["", "## Controls", "", "| Control | Terminal | Result | Reason |", "|---|---|---|---|"]
    lines += ["| %s | %s | %s | %s |" % (k, v["terminal"], v["result"], v["reason"]) for k, v in metrics["controls"].items()]
    lines += ["", "## Families", "", "| Family | Arm | Assigned | Accepted | Calls | Full reads | Bounded reads | "
              "Images | Scan rows | Visible characters |", "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for name, family in metrics["families"].items():
        for arm, c in family["arms"].items():
            lines.append("| %s | %s | %d | %d | %d | %d | %d | %d | %d | %d |" % (
                name, arm, c["assigned"], c["accepted"], c["calls"], c["full_reads"], c["bounded_reads"], c["images"],
                c["scan_rows"], c["characters"]))
    lines += ["", "| Family | Cost measure | Baseline | Candidate | Paired difference (pp) | Baseline only | "
              "Candidate only | Recommended |", "|---|---|---:|---:|---:|---:|---:|---|"]
    for name, f in metrics["families"].items():
        lines.append("| %s | %s | %d | %d | %+.1f | %d | %d | %s |" % (
            name, f["cost_measure"], f["baseline_cost"], f["candidate_cost"], f["paired_difference_pp"],
            f["discordant_baseline_only"], f["discordant_candidate_only"], f["recommended"]))
    lines += ["", "## Protocol gates", ""] + ["- %s: %s" % (k, v) for k, v in metrics["gates"].items()]
    sim = metrics["subcohorts"]["simulated_meter"]
    lines += ["", "Attempts %d, retries %d, operator recoveries %d, unstarted %d, uncertain %d. Simulated meter %s of "
              "%s %s (reserve %s per turn). Halt: %s." % (
                  metrics["attempt_count"], metrics["retries"], metrics["recoveries"],
                  metrics["assignments"]["unstarted"], metrics["assignments"]["uncertain"], sim["used"], sim["ceiling"],
                  sim["units"], sim["reserve_per_turn"], metrics["halt"] or "none"),
              "", "## Stage 12 four-cell stratum (scripted, separate from the pilot)", ""]
    lines += ["- %s: accepted %d/%d, bytes %d" % (k, c["accepted"], c["assigned"], c["bytes"])
              for k, c in metrics["handoff_stratum"]["cells"].items()]
    lines += ["- reproduces Stage 12: %s" % metrics["handoff_stratum"]["reproduces_stage12"], "",
              "## Eligibility of later comparisons (live NOT RUN)", "",
              "| Stage | Offline status | Denominator | Missing |", "|---|---|---|---|"]
    lines += ["| %s | %s | %s | %s |" % (k, v["offline_status"], v["intended_denominator"], "; ".join(v["missing"]))
              for k, v in metrics["eligibility"].items()]
    lines += ["", "## Live path", "", "NOT RUN. Missing prerequisites: %s." % "; ".join(
        metrics["live"]["missing_prerequisites"]), "", "Status %s." % status]
    if metrics["errors"]:
        lines += ["", "## Failed checks", ""] + ["- %s" % e for e in metrics["errors"]]
    return "\n".join(lines) + "\n"


def live_main(args, environ=None, out=None):
    """Operator-only live mode. Refuses before any dispatch unless every prerequisite holds."""
    out = out or sys.stderr
    environ = dict(os.environ if environ is None else environ)
    options = {"live": args.live, "plan": args.plan, "approval": args.approval, "budget_credits": args.budget_credits}
    root = Path(__file__).resolve().parents[2]
    missing, authorization = live_preflight(options, environ, root, args.run_root)
    if authorization is None:
        for item in missing:
            print("MISSING: %s" % item, file=out)
        print("REFUSED: live pilot NOT RUN; nothing was dispatched", file=out)
        return 2
    raise LiveDispatchRefused("no live dispatcher is enabled in this build")  # pragma: no cover


def subprocess_guard(allowed):
    """For tests: a Popen replacement that refuses every argument array not starting with an allowed prefix."""
    real = subprocess.Popen

    def guarded(argv, *args, **kwargs):
        if not any(list(argv[:len(prefix)]) == list(prefix) for prefix in allowed):
            raise LiveDispatchRefused("unapproved subprocess %s" % os.path.basename(str(argv[0])))
        return real(argv, *args, **kwargs)
    return guarded
