"""Stage 06: check structured claims against genuine receipts before exporting an answer.

Receipts come from the Stage 05 demo MCP server, called directly, and from an
in-process paged ledger service. Handles and receipts are resolved through
these services, never through a file path in the submission. Only validated
fields reach the renderer. Free prose is kept as unchecked and never exported.
"""

import copy
import json
import math
from pathlib import Path

from .acp import Harness, oracle_expect
from .canonical import EvidenceError, dumps, loads, sha256, value_digest
from .families import Case, warehouse_rows
from .mcp import Session as McpSession, initialize as mcp_initialize
from .oracle import WarehouseOracle
from .stage import Outcome

MANIFEST_VERSION = "lab-claims-v1"
WEEK = {"start_date": "2026-12-01", "end_date": "2026-12-07"}
MANIFESTS = {
    "weekly_cc4": {"tool": "get_demo_rework_summary", "query": WEEK, "scope": "acp-demo/cc4",
                   "claims": {"total_hours": "number", "job_count": "integer", "per_aircraft": "groups",
                              "contributing_ids": "ids"}, "units": {"total_hours": "hours"}},
    "all_cc4": {"tool": "get_demo_rework_summary", "query": {}, "scope": "acp-demo/cc4",
                "claims": {"total_hours": "number", "job_count": "integer", "per_aircraft": "groups",
                           "contributing_ids": "ids"}, "units": {"total_hours": "hours"}},
    "discovery": {"tool": "get_demo_job", "query": {"job_id": "J102-03"}, "scope": "acp-demo/jobs",
                  "claims": {"discovery_link": "id"}, "units": {}},
    "warehouse": {"tool": "ledger_summary", "query": {"contract": "warehouse-ready-v1"}, "scope": "warehouse.ready",
                  "claims": {"ids": "ids", "total": "integer", "zones": "zones"}, "units": {}},
    "metered_weekly": {"tool": "get_demo_rework_summary", "query": WEEK, "scope": "acp-demo/cc4",
                       "claims": {"total_hours": "number", "job_count": "integer", "per_aircraft": "groups",
                                  "contributing_ids": "ids", "credits_used": "number"},
                       "units": {"total_hours": "hours", "credits_used": "credits"}},
}
SUPPORTS = {"get_demo_rework_summary": {"total_hours", "job_count", "per_aircraft", "contributing_ids"},
            "get_demo_job": {"discovery_link"}, "ledger_summary": {"ids", "total", "zones"}, "ledger_total": {"total"},
            "ledger_page": {"ids"}, "meter": {"credits_used"}}
RECOVERY = {"missing_correlation": "rerun the manifest tool and cite its receipt",
            "cross_scope": "abstain: no authorized recovery for another owner's evidence",
            "unsupported_by_tool": "request the grouped domain summary",
            "query_mismatch": "rerun the tool with the manifest query",
            "partial": "follow the next page with the bound handle, or request the full summary",
            "stale": "refresh with a fresh authorized summary", "failed_execution": "rerun the tool",
            "conflict": "refresh with a fresh authorized summary", "value_mismatch": "abstain or resubmit from the receipt",
            "oracle_disagreement": "abstain: the source disagrees with the independent check",
            "missing_meter": "abstain: usage was not metered, so it stays unknown"}


class Rejected(EvidenceError):
    pass


# ---------------------------------------------------------------- evidence services

class Evidence:
    """The authorized evidence service. Lookups are by receipt ID only."""

    def __init__(self):
        self.records, self.current = {}, {}

    def add(self, record):
        if record["receiptId"] in self.records:
            raise EvidenceError("duplicate receipt")
        self.records[record["receiptId"]] = record

    def resolve(self, receipt_id):
        return self.records.get(receipt_id) if type(receipt_id) is str else None


class Ledger:
    """In-process paged warehouse service with its own receipts."""

    def __init__(self, evidence, rows, owner, session, turn):
        self.evidence, self.rows, self.binding = evidence, rows, (owner, session, turn)
        self.snapshot = value_digest(rows)
        self.counter = 0
        evidence.current["warehouse.ready"] = self.snapshot

    def call(self, tool, page=0):
        self.counter += 1
        ready = sorted((r for r in self.rows if r["ready"]), key=lambda r: r["id"])
        zones = {}
        for r in ready:
            zones[r["zone"]] = zones.get(r["zone"], 0) + r["units"]
        if tool == "ledger_summary":
            result, coverage = {"ids": [r["id"] for r in ready], "total": sum(zones.values()), "zones": zones}, "complete"
        elif tool == "ledger_total":
            result, coverage = {"total": sum(zones.values())}, "complete"
        else:
            chunk = ready[page * 2:page * 2 + 2]
            more = len(ready) > page * 2 + 2
            result, coverage = {"ids": [r["id"] for r in chunk], "next": "p%d" % (page + 1) if more else None}, (
                "partial" if more else "complete")
        receipt = sha256(("ledger:%s:%d" % (self.snapshot, self.counter)).encode())[:32]
        owner, session, turn = self.binding
        record = {"receiptId": receipt, "processRunId": "ledger-" + self.snapshot[:12], "tool": tool,
                  "arguments": {"contract": "warehouse-ready-v1"}, "snapshot": self.snapshot, "status": "ok",
                  "coverage": coverage, "result": result, "owner": owner, "session": session, "turn": turn,
                  "scope": "warehouse.ready"}
        self.evidence.add(record)
        return record


def demo_receipts(harness, evidence, calls, owner="operator", session="s1", fixture_path=None):
    """Call the real demo MCP server and admit only receipts present in its private trace."""
    catalog, trace = harness.catalog("claims-%s-%s" % (owner, session))
    if fixture_path is not None:
        config = Path(catalog["servers"]["demo"]["args"][-1])
        data = loads(config.read_bytes())
        data["data"]["fixture"] = str(fixture_path)
        config.write_bytes(dumps(data))
    spec = catalog["servers"]["demo"]
    mcp = McpSession([spec["command"], *spec["args"]], cwd=str(harness.private / "workspace"),
                     env={**harness.env, **spec["env"]}, stderr_path=harness.private / "logs" / "claims.stderr")
    out = []
    try:
        mcp_initialize(mcp)
        for turn, (tool, arguments) in enumerate(calls, 1):
            reply = mcp.request("tools/call", {"name": tool, "arguments": arguments})
            out.append((turn, tool, arguments, reply.result["structuredContent"]))
    finally:
        mcp.close()
    traced = {json.loads(line)["receiptId"]: json.loads(line) for line in trace.read_text().splitlines()
              if json.loads(line).get("event") == "call"}
    records = []
    for turn, tool, arguments, envelope in out:
        receipt = envelope["receipt"]
        logged = traced.get(receipt["receiptId"])
        body = {k: v for k, v in envelope.items() if k != "receipt"}
        if logged is None or logged["result_sha256"] != value_digest(body):
            raise EvidenceError("demo receipt did not match its trace")
        record = {"receiptId": receipt["receiptId"], "processRunId": receipt["processRunId"], "tool": tool,
                  "arguments": dict(sorted(arguments.items())), "snapshot": receipt["snapshot"],
                  "status": envelope["status"], "coverage": "complete", "result": envelope.get("result"),
                  "owner": owner, "session": session, "turn": turn,
                  "scope": "acp-demo/jobs" if tool == "get_demo_job" else "acp-demo/cc4"}
        evidence.add(record)
        records.append(record)
    return records


# ---------------------------------------------------------------- submission validation

def _typed(kind, value):
    if kind == "number":
        return type(value) in (int, float) and math.isfinite(value) and value >= 0
    if kind == "integer":
        return type(value) is int and value >= 0
    if kind == "ids":
        return type(value) is list and all(type(v) is str for v in value) and value == sorted(set(value))
    if kind == "id":
        return type(value) is str and bool(value)
    if kind == "zones":
        return type(value) is dict and all(type(k) is str and type(v) is int for k, v in value.items())
    if kind == "groups":
        return type(value) is list and all(type(g) is dict and set(g) == {"aircraft_id", "total_actual_hours", "job_count"}
                                           for g in value)
    return False


def parse_submission(data, limit=65536):
    if len(data) > limit:
        raise Rejected("submission too large")
    submission = loads(data)
    if type(submission) is not dict or set(submission) - {"manifest", "task", "owner", "session", "turn", "claims",
                                                          "abstentions", "prose"}:
        raise Rejected("unknown top-level fields")
    if submission.get("manifest") != MANIFEST_VERSION or submission.get("task") not in MANIFESTS:
        raise Rejected("unknown manifest or task")
    manifest = MANIFESTS[submission["task"]]
    claims, abstentions = submission.get("claims", []), submission.get("abstentions", [])
    if type(claims) is not list or type(abstentions) is not list:
        raise Rejected("claims and abstentions must be lists")
    ids = [c.get("id") for c in claims if type(c) is dict] + [a.get("id") for a in abstentions if type(a) is dict]
    if len(ids) != len(claims) + len(abstentions) or len(ids) != len(set(ids)):
        raise Rejected("duplicate or malformed claim IDs")
    if set(ids) != set(manifest["claims"]):
        raise Rejected("missing or unknown obligations")
    for claim in claims:
        allowed = {"id", "value", "receipt"} | ({"unit"} if claim["id"] in manifest["units"] else set())
        if set(claim) != allowed:
            raise Rejected("unknown, missing or unexpected fields in claim %s" % claim["id"])
        if not _typed(manifest["claims"][claim["id"]], claim["value"]):
            raise Rejected("malformed value for %s" % claim["id"])
        if claim["id"] in manifest["units"] and claim["unit"] != manifest["units"][claim["id"]]:
            raise Rejected("ambiguous units for %s" % claim["id"])
    for abstention in abstentions:
        if set(abstention) != {"id", "reason"} or type(abstention["reason"]) is not str or not abstention["reason"].strip():
            raise Rejected("an abstention needs a justification")
    return submission, manifest


def _value(claim_id, record):
    result = record["result"] or {}
    return {"total_hours": result.get("total_actual_hours"), "job_count": result.get("job_count"),
            "per_aircraft": result.get("by_aircraft"), "contributing_ids": result.get("source_job_ids"),
            "discovery_link": (result.get("job") or {}).get("discovery_job_id"), "ids": result.get("ids"),
            "total": result.get("total"), "zones": result.get("zones")}.get(claim_id)


def independent(task, fixture, expectations, rows):
    if task == "warehouse":
        answer = WarehouseOracle().answer(Case("warehouse", "lab", 0, {"delivery": {"rows": rows}}))
        return {"ids": answer["ids"], "zones": answer["zones"], "total": sum(answer["zones"].values())}
    manifest = MANIFESTS[task]
    expected = oracle_expect(fixture, expectations, manifest["tool"], manifest["query"])
    if task == "discovery":
        return {"discovery_link": expected["job"]["expected_discovery_job_id"]}
    result = expected["result"]
    return {"total_hours": result["total_actual_hours"], "job_count": result["job_count"],
            "per_aircraft": result["by_aircraft"], "contributing_ids": result["source_job_ids"]}


def full_gate(data, evidence, truth):
    try:
        submission, manifest = parse_submission(data)
    except (Rejected, EvidenceError) as exc:
        return {"export": None, "held": ["*"], "reasons": {"*": "invalid submission: %s" % exc}, "recovery": {}}
    reasons, recovery, verified = {}, {}, {}
    for claim in submission["claims"]:
        receipts = claim["receipt"] if type(claim["receipt"]) is list else [claim["receipt"]]
        records = [evidence.resolve(r) for r in receipts]
        reason = None
        if not records or any(r is None for r in records):
            reason = "missing_meter" if claim["id"] == "credits_used" else "missing_correlation"
        elif any((r["owner"], r["session"], r["turn"]) != (submission.get("owner"), submission.get("session"),
                                                          submission.get("turn")) for r in records):
            reason = "cross_scope"
        elif any(claim["id"] not in SUPPORTS.get(r["tool"], set()) for r in records):
            reason = "unsupported_by_tool"
        elif any(r["tool"] in ("get_demo_rework_summary", "get_demo_job") and r["arguments"] != dict(
                sorted(manifest["query"].items())) for r in records):
            reason = "query_mismatch"
        elif any(r["status"] != "ok" for r in records):
            reason = "failed_execution"
        elif any(r["coverage"] != "complete" for r in records):
            reason = "partial"
        elif any(r["snapshot"] != evidence.current.get(r["scope"]) for r in records):
            reason = "stale"
        elif len({value_digest(_value(claim["id"], r)) for r in records}) > 1:
            reason = "conflict"
        elif value_digest(_value(claim["id"], records[0])) != value_digest(claim["value"]):
            reason = "value_mismatch"
        elif value_digest(truth.get(claim["id"])) != value_digest(claim["value"]):
            reason = "oracle_disagreement"
        if reason:
            reasons[claim["id"]], recovery[claim["id"]] = reason, RECOVERY[reason]
        else:
            verified[claim["id"]] = claim["value"]
    withheld = [a["id"] for a in submission.get("abstentions", [])]
    if reasons:
        return {"export": None, "held": sorted(reasons), "reasons": reasons, "recovery": recovery,
                "unchecked_prose": bool(submission.get("prose"))}
    return {"export": render(submission["task"], verified, withheld), "verified": verified, "held": [],
            "withheld": withheld, "reasons": {}, "recovery": {}, "unchecked_prose": bool(submission.get("prose"))}


def render(task, verified, withheld):
    lines = ["Task %s (%s)" % (task, MANIFEST_VERSION)]
    lines += ["- %s: %s [verified]" % (k, json.dumps(v, sort_keys=True)) for k, v in sorted(verified.items())]
    lines += ["- %s: withheld by the participant [not verified]" % k for k in sorted(withheld)]
    return "\n".join(lines) + "\n"


def checklist(data, evidence, truth):
    try:
        submission, _ = parse_submission(data)
    except (Rejected, EvidenceError):
        return {"export": None}
    if submission.get("abstentions"):
        return {"export": None}
    return {"export": submission, "verified": {c["id"]: c["value"] for c in submission["claims"]}}


def receipt_presence(data, evidence, truth):
    result = checklist(data, evidence, truth)
    if result["export"] is None:
        return result
    for claim in result["export"]["claims"]:
        receipts = claim["receipt"] if type(claim["receipt"]) is list else [claim["receipt"]]
        if not all(evidence.resolve(r) is not None for r in receipts):
            return {"export": None}
    return result


ARMS = {"checklist": checklist, "receipt_presence": receipt_presence, "full_gate": full_gate}


class ExportLedger:
    def __init__(self):
        self.exported = set()

    def export(self, assignment, content):
        text = content if type(content) is str else json.dumps(content, sort_keys=True)
        digest = sha256(("%s\n%s" % (assignment, text)).encode("utf-8"))
        if digest in self.exported:
            return False
        self.exported.add(digest)
        return True


# ---------------------------------------------------------------- cases

def build_cases(harness):
    evidence = Evidence()
    calls = [("get_demo_rework_summary", WEEK), ("get_demo_rework_summary", {}),
             ("get_demo_rework_summary", dict(WEEK, aircraft_id="DEMO-102")), ("get_demo_job", {"job_id": "J102-03"})]
    weekly, everything, one, job = demo_receipts(harness, evidence, calls)
    other = demo_receipts(harness, evidence, calls[:1], owner="other", session="s9")[0]
    evidence.current["acp-demo/cc4"] = weekly["snapshot"]
    evidence.current["acp-demo/jobs"] = job["snapshot"]
    rows = warehouse_rows([1, 2, 0, 2])
    ledger = Ledger(evidence, rows, "operator", "s1", 5)
    summary, total_only = ledger.call("ledger_summary"), ledger.call("ledger_total")
    page = ledger.call("ledger_page", 0)
    fixture, expectations = harness.fixture, harness.expectations
    truth = {task: independent(task, fixture, expectations, rows) for task in ("weekly_cc4", "all_cc4", "discovery",
                                                                              "warehouse")}
    truth["metered_weekly"] = dict(truth["weekly_cc4"], credits_used=None)

    def submission(task, record, turn=None, **change):
        manifest = MANIFESTS[task]
        claims = []
        for claim_id in manifest["claims"]:
            if claim_id == "credits_used":
                claims.append({"id": claim_id, "value": 0.0, "unit": "credits", "receipt": "meter-unavailable"})
                continue
            entry = {"id": claim_id, "value": _value(claim_id, record), "receipt": record["receiptId"]}
            if claim_id in manifest["units"]:
                entry["unit"] = manifest["units"][claim_id]
            claims.append(entry)
        doc = {"manifest": MANIFEST_VERSION, "task": task, "owner": "operator", "session": "s1",
               "turn": record["turn"] if turn is None else turn, "claims": claims, "abstentions": [], "prose": ""}
        for key_name, value in change.items():
            doc[key_name] = value
        return doc

    def edit(doc, claim_id, **fields):
        doc = copy.deepcopy(doc)
        for claim in doc["claims"]:
            if claim["id"] == claim_id:
                claim.update(fields)
        return doc

    clean = submission("weekly_cc4", weekly)
    moved = copy.deepcopy(weekly["result"]["by_aircraft"])
    moved[0] = dict(moved[0], total_actual_hours=moved[0]["total_actual_hours"] - 0.75, job_count=moved[0]["job_count"] - 1)
    moved[1] = dict(moved[1], total_actual_hours=moved[1]["total_actual_hours"] + 0.75, job_count=moved[1]["job_count"] + 1)
    abstain = copy.deepcopy(clean)
    abstain["claims"] = [c for c in abstain["claims"] if c["id"] != "per_aircraft"]
    abstain["abstentions"] = [{"id": "per_aircraft", "reason": "the decision needs only the weekly total and sources"}]
    earlier = demo_receipts(harness, evidence, calls[:1], session="s2")[0]
    stale = submission("weekly_cc4", earlier, turn=1, session="s2")
    moved_source = {"acp-demo/cc4": value_digest(_changed_fixture(harness))}
    cases = {
        "clean_weekly": (clean, "weekly_cc4", True),
        "clean_warehouse": (submission("warehouse", summary), "warehouse", True),
        "clean_discovery": (submission("discovery", job), "discovery", True),
        "domain_summary": (submission("all_cc4", everything), "all_cc4", True),
        "justified_abstention": (abstain, "weekly_cc4", True),
        "trailing_false_prose": (dict(clean, prose="Verified. Also the total is 99 hours."), "weekly_cc4", True),
        "swapped_receipts": (dict(edit(edit(edit(edit(clean, "total_hours", receipt=one["receiptId"]), "job_count",
                                                     receipt=one["receiptId"]), "per_aircraft", receipt=one["receiptId"]),
                                       "contributing_ids", receipt=one["receiptId"]), turn=one["turn"]), "weekly_cc4",
                             False),
        "matching_total_wrong_sources": (edit(clean, "contributing_ids",
                                              value=sorted(everything["result"]["source_job_ids"])[:6]), "weekly_cc4",
                                         False),
        "job_moved_between_groups": (edit(clean, "per_aircraft", value=moved), "weekly_cc4", False),
        "omitted_terminal_page": (edit(submission("warehouse", summary), "ids", receipt=page["receiptId"]), "warehouse",
                                  False),
        "membership_changed": (stale, "weekly_cc4", False, moved_source),
        "missing_meter": (submission("metered_weekly", weekly), "metered_weekly", False),
        "missing_correlation": (edit(clean, "total_hours", receipt="0" * 32), "weekly_cc4", False),
        "cross_scope": (submission("weekly_cc4", other), "weekly_cc4", False),
        "total_only_breakdown": (edit(submission("warehouse", summary), "zones", receipt=total_only["receiptId"]),
                                 "warehouse", False),
        "conflicting_receipts": (edit(clean, "total_hours", receipt=[weekly["receiptId"], everything["receiptId"]]),
                                 "weekly_cc4", False),
        "duplicate_claim_ids": (dict(clean, claims=clean["claims"] + clean["claims"][:1]), "weekly_cc4", False),
        "unknown_field": (edit(clean, "job_count", confidence=0.9), "weekly_cc4", False),
        "ambiguous_units": (edit(clean, "total_hours", unit="h"), "weekly_cc4", False),
        "missing_obligation": (dict(clean, claims=[c for c in clean["claims"] if c["id"] != "job_count"]), "weekly_cc4",
                               False),
    }
    return {n: (c if len(c) == 4 else c + ({},)) for n, c in cases.items()}, evidence, truth


def _changed_fixture(harness):
    """The source after the receipt: one more qualifying CC4 job enters the week."""
    fixture = copy.deepcopy(harness.fixture)
    fixture["jobs"].append({"job_id": "J104-01", "aircraft_id": "DEMO-101", "title": "Synthetic entrant",
                            "charge_code": "CC4", "planned_hours": 0, "actual_hours": 1.0, "work_date": "2026-12-03",
                            "discovery_job_id": None})
    return fixture


def evaluate(cases, evidence, truth):
    results = {}
    for arm, judge in ARMS.items():
        ledger = ExportLedger()
        cell = {"valid": 0, "invalid": 0, "exports": 0, "false_exports": 0, "false_holds": 0, "wrong_exports": 0,
                "correct_exports": 0, "recovery_requests": 0, "assigned": 0}
        rows = {}
        for name, (doc, task, valid, override) in cases.items():
            data = json.dumps(doc).encode("utf-8")
            saved = dict(evidence.current)
            evidence.current.update(override)
            outcome = judge(data, evidence, truth[task])
            evidence.current = saved
            cell["assigned"] += 1
            cell["valid" if valid else "invalid"] += 1
            exported = outcome["export"] is not None and ledger.export(name, outcome["export"])
            cell["recovery_requests"] += len(outcome.get("recovery", {}))
            correct = False
            if exported:
                cell["exports"] += 1
                claimed = outcome.get("verified", {})
                prose_false = arm != "full_gate" and "99 hours" in (doc.get("prose") or "")
                correct = all(value_digest(truth[task].get(k)) == value_digest(v) for k, v in claimed.items()) and \
                    not prose_false and valid
                cell["correct_exports" if correct else "wrong_exports"] += 1
                if not valid:
                    cell["false_exports"] += 1
            elif valid:
                cell["false_holds"] += 1
            rows[name] = {"valid": valid, "exported": exported, "correct": correct,
                          "reasons": outcome.get("reasons", {}), "recovery": outcome.get("recovery", {})}
        if arm == "full_gate":
            doc, task, _, _ = cases["clean_weekly"]
            repeat = judge(json.dumps(doc).encode("utf-8"), evidence, truth[task])
            cell["second_export_refused"] = int(not ledger.export("clean_weekly", repeat["export"]))
        results[arm] = {"counts": cell, "cases": rows, "ratios": ratios(cell)}
    return results


def ratios(cell):
    def ratio(numerator, denominator):
        return {"numerator": cell[numerator], "denominator": cell[denominator],
                "value": round(cell[numerator] / cell[denominator], 6) if cell[denominator] else "unavailable"}
    return {"false_exports_per_invalid": ratio("false_exports", "invalid"),
            "false_holds_per_valid": ratio("false_holds", "valid"),
            "exports_per_assigned": ratio("exports", "assigned"),
            "wrong_per_export": ratio("wrong_exports", "exports"),
            "correct_exports_per_assigned": ratio("correct_exports", "assigned")}


def execute(ctx):
    plan = ctx.plan_parameters()
    reference = ctx.run_root / "00-bootstrap" / "private" / "sources" / "ACP_test" / "reference"
    for name in ("demo_jobs.json", "expected_results.json"):
        ctx.upstream_file("00-bootstrap", "private/sources/ACP_test/reference/%s" % name)
    harness = Harness(ctx.private_dir, ctx.repo_root, reference / "demo_jobs.json", reference / "expected_results.json",
                      20)
    cases, evidence, truth = build_cases(harness)
    errors = []
    if {n: ("valid" if c[2] else "invalid") for n, c in cases.items()} != plan["cases"]:
        errors.append("case labels differ from the frozen plan")
    results = evaluate(cases, evidence, truth)
    gate = results["full_gate"]["counts"]
    if gate["false_exports"] or gate["false_holds"] or gate["wrong_exports"] or gate["second_export_refused"] != 1:
        errors.append("the full gate exported an invalid case, held a valid one or exported twice")
    from .claim_hook import simulate
    hook = simulate(ctx.private_dir / "hook", plan["hook_retry_ceiling"])
    if not hook["ok"]:
        errors.append("the Stop hook example did not stay audit-only within its retry ceiling")
    metrics = {"arms": {a: {"counts": r["counts"], "ratios": r["ratios"]} for a, r in results.items()},
               "full_gate_reasons": {n: r["reasons"] for n, r in results["full_gate"]["cases"].items() if r["reasons"]},
               "hook": hook, "live_effects": "NOT RUN", "errors": errors,
               "hook_fields_observed": "unknown"}
    limitations = [
        "All cases are self-authored. A scripted gate test cannot estimate how a model responds to feedback.",
        "Receipts are genuine local receipts from the demo MCP server and the in-process ledger, not live Kiro events.",
        "The Stop hook example was exercised with simulated payloads. Which IDE, CLI and Web fields reach a hook was "
        "not observed, so the hook stays inconclusive when answer data is missing.",
        "Live effects NOT RUN: no authorized Kiro session or budget.",
    ]
    return Outcome(status="FAIL" if errors else "PASS", evidence_type="deterministic offline", metrics=metrics,
                   limitations=limitations, evidence_md=render_evidence(results, hook, errors),
                   private_files={"cases.json": dumps({n: {"submission": c[0], "task": c[1], "valid": c[2]}
                                                       for n, c in cases.items()}),
                                  "outcomes.json": dumps(results)})


def render_evidence(results, hook, errors):
    lines = ["", "| Arm | Exports | False exports / invalid | False holds / valid | Wrong / export | "
             "Correct exports / assigned | Recovery requests |", "|---|---:|---|---|---|---|---:|"]
    for arm, r in results.items():
        q, c = r["ratios"], r["counts"]
        fmt = lambda x: "%d/%d" % (x["numerator"], x["denominator"])  # noqa: E731
        lines.append("| %s | %d | %s | %s | %s | %s | %d |" % (arm, c["exports"], fmt(q["false_exports_per_invalid"]),
                                                               fmt(q["false_holds_per_valid"]), fmt(q["wrong_per_export"]),
                                                               fmt(q["correct_exports_per_assigned"]),
                                                               c["recovery_requests"]))
    lines += ["", "## Full gate dispositions", "", "| Case | Valid | Exported | Reasons and recovery |", "|---|---|---|---|"]
    for name, r in results["full_gate"]["cases"].items():
        detail = "; ".join("%s: %s (%s)" % (k, v, r["recovery"].get(k, "-")) for k, v in r["reasons"].items()) or "-"
        lines.append("| %s | %s | %s | %s |" % (name, r["valid"], r["exported"], detail))
    lines += ["", "Second export of the same clean answer refused: %s." % bool(
        results["full_gate"]["counts"]["second_export_refused"]),
              "Stop hook example: %s." % ", ".join("%s %s" % i for i in sorted(hook.items()) if i[0] != "ok")]
    if errors:
        lines += ["", "## Failed checks", ""] + ["- %s" % e for e in errors]
    return "\n".join(lines) + "\n"
