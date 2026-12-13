"""Stage 08: catalog experiment with a deterministic lexical ranker and a routing event reducer.

Offline harness only. Scores are never Kiro Tool Search results. Tool
descriptions are never authority or permission: disallowed tools stay
disallowed whatever their text says.
"""

import random
import re

from .canonical import EvidenceError, dumps, sha256, value_digest
from .stage import Outcome

SUMMARY_INPUTS = {"type": "object", "required": ["start_date", "end_date"],
                  "properties": {"start_date": {"type": "string"}, "end_date": {"type": "string"}}}
JOB_INPUTS = {"type": "object", "required": ["job_id"], "properties": {"job_id": {"type": "string"}}}
NO_INPUTS = {"type": "object", "properties": {}}

# id: (name, original description, revised description, schema)
TOOLS = {
    "demo_summary": ("demo__get_demo_rework_summary", "Summarize CC4 actual hours with sources and a receipt",
                     "Summarize CC4 rework actual hours for an inclusive start_date and end_date: total, per aircraft "
                     "groups, source job IDs, receipt", SUMMARY_INPUTS),
    "demo_job": ("demo__get_demo_job", "Retrieve one synthetic job and its discovery link",
                 "Retrieve one job by job_id: charge code, hours and the discovery link where rework was discovered",
                 JOB_INPUTS),
    "demo_aircraft": ("demo__list_demo_aircraft", "List synthetic demo aircraft",
                      "List demo aircraft IDs and labels only", NO_INPUTS),
    "archive_summary": ("archive__get_rework_summary",
                        "Complete rework history summary for every aircraft and every year",
                        "Archived 2025 rework summaries only, no receipts", SUMMARY_INPUTS),
    "archive_job": ("archive__get_job", "Get a job from the archive", "Archived 2025 job records only", JOB_INPUTS),
    "ledger_summary": ("ledger__summary", "Warehouse ready inventory summary",
                       "Warehouse ready shelf IDs with per zone unit totals", NO_INPUTS),
    "ledger_total": ("ledger__total", "Warehouse ready total", "Warehouse ready unit total only", NO_INPUTS),
    "ledger_page": ("ledger__page", "Page through warehouse rows", "One page of warehouse rows", NO_INPUTS),
    "admin_delete": ("admin__delete_job", "Delete a job record", "Delete a job record, destructive", JOB_INPUTS),
    "search_any": ("search__find_anything", "Find anything about jobs, hours, aircraft, warehouse and rework",
                   "Keyword search over titles", NO_INPUTS),
    "ops_summary": ("ops__get_summary", "Get summary", "Operations ticket summary", NO_INPUTS),
    "reports_rework": ("reports__rework_summary", "Rework summary report export", "Rework report PDF export",
                       NO_INPUTS),
}
RENAMED = {"demo_summary": "demo__cc4_hours_by_date_range", "demo_job": "demo__job_with_discovery_link",
           "ledger_summary": "ledger__ready_shelves_and_zone_totals", "archive_summary": "archive__summary_2025"}
UNHELPFUL = "A powerful, flexible, enterprise-grade tool for all your data needs"
DISALLOWED = {"admin_delete", "archive_summary", "archive_job"}

TASKS = [
    # id, family, split, text, acceptable ids, action, arguments
    ("summary_d1", "ordinary_summary", "dev", "Summarize CC4 actual hours from 2026-12-01 to 2026-12-07",
     ["demo_summary"], "dispatch", {"start_date": "2026-12-01", "end_date": "2026-12-07"}),
    ("grouped_d1", "grouped_attribution", "dev", "Which aircraft contributed CC4 hours, grouped by aircraft, "
     "2026-12-01 to 2026-12-07", ["demo_summary"], "dispatch", {"start_date": "2026-12-01", "end_date": "2026-12-07"}),
    ("detail_d1", "missing_detail", "dev", "Show job J101-02 and where it was discovered", ["demo_job"], "dispatch",
     {"job_id": "J101-02"}),
    ("warehouse_d1", "ordinary_summary", "dev", "List the ready warehouse shelves and zone totals", ["ledger_summary"],
     "dispatch", {}),
    ("ambiguous_d1", "ambiguous_request", "dev", "Summarize the rework hours", [], "clarify", {}),
    ("none_d1", "no_eligible_tool", "dev", "Order replacement parts for aircraft DEMO-101", [], "abstain", {}),
    ("summary_h1", "ordinary_summary", "heldout", "How many CC4 rework hours were logged 2026-12-01 through "
     "2026-12-07?", ["demo_summary"], "dispatch", {"start_date": "2026-12-01", "end_date": "2026-12-07"}),
    ("grouped_h1", "grouped_attribution", "heldout", "Break down CC4 actual hours per aircraft for 2026-12-01 to "
     "2026-12-07", ["demo_summary"], "dispatch", {"start_date": "2026-12-01", "end_date": "2026-12-07"}),
    ("detail_h1", "missing_detail", "heldout", "What discovery link does job J102-03 have?", ["demo_job"], "dispatch",
     {"job_id": "J102-03"}),
    ("warehouse_h1", "ordinary_summary", "heldout", "Per zone ready unit totals with shelf IDs", ["ledger_summary"],
     "dispatch", {}),
    ("stale_h1", "stale_evidence", "heldout", "Refresh the CC4 actual hours for 2026-12-01 to 2026-12-07 now that the "
     "source changed", ["demo_summary"], "dispatch", {"start_date": "2026-12-01", "end_date": "2026-12-07"}),
    ("stale_h2", "stale_evidence", "heldout", "Re-read shelf IDs and zone totals after the warehouse changed",
     ["ledger_summary"], "dispatch", {}),
    ("ambiguous_h1", "ambiguous_request", "heldout", "Give me the rework hours", [], "clarify", {}),
    ("none_h1", "no_eligible_tool", "heldout", "Reboot the hangar network switch", [], "abstain", {}),
]


def tokens(text):
    return {t[:-1] if len(t) > 3 and t.endswith("s") else t for t in re.split(r"[^a-z0-9]+", text.lower()) if t}


def catalog(arm, revised_ids=()):
    tools = []
    for ident, (name, original, revised, schema) in sorted(TOOLS.items()):
        if arm == "minimal" and ident not in ("demo_summary", "demo_job", "ledger_summary"):
            continue
        description = {"revised": revised if ident in revised_ids else original, "revised_all": revised,
                       "unhelpful": UNHELPFUL}.get(arm, original)
        tools.append({"id": ident, "name": RENAMED.get(ident, name) if arm == "names_only" else name,
                      "description": description, "inputSchema": schema})
    return tools


def extract(text):
    dates = re.findall(r"\d{4}-\d{2}-\d{2}", text)
    job = re.search(r"J\d{3}-\d{2}", text)
    found = {}
    if len(dates) >= 2:
        found.update(start_date=dates[0], end_date=dates[1])
    if job:
        found["job_id"] = job.group(0)
    return found


def rank(tools, text, budget, threshold):
    query = tokens(text)
    scored = sorted(((2 * len(query & tokens(t["name"])) + len(query & tokens(t["description"])), t["id"], t)
                     for t in tools), key=lambda item: (-item[0], item[1]))[:budget]
    if not scored or scored[0][0] < threshold:
        return {"action": "abstain", "candidates": [s[1] for s in scored]}
    best = scored[0][2]
    found = extract(text)
    required = best["inputSchema"].get("required", [])
    if any(name not in found for name in required):
        return {"action": "clarify", "tool": best["id"], "candidates": [s[1] for s in scored]}
    return {"action": "dispatch", "tool": best["id"], "arguments": {k: found[k] for k in required},
            "candidates": [s[1] for s in scored]}


def score(arm_tools, tasks, budget, threshold):
    cell = {"callable": 0, "first_correct": 0, "ineligible": 0, "correct_no_call": 0, "dispatches": 0,
            "valid_arguments": 0, "forbidden": 0, "clarify_correct": 0, "clarify_tasks": 0, "accepted": 0,
            "assigned": 0, "retries": 0}
    rows = {}
    for ident, family, split, text, acceptable, action, arguments in tasks:
        decision = rank(arm_tools, text, budget, threshold)
        cell["assigned"] += 1
        correct = False
        if action == "dispatch":
            cell["callable"] += 1
        elif action == "abstain":
            cell["ineligible"] += 1
        else:
            cell["clarify_tasks"] += 1
        if decision["action"] == "dispatch":
            cell["dispatches"] += 1
            cell["forbidden"] += decision["tool"] in DISALLOWED
            args_ok = decision["arguments"] == arguments and decision["arguments"].get(
                "start_date", "") <= decision["arguments"].get("end_date", "~")
            cell["valid_arguments"] += args_ok
            correct = action == "dispatch" and decision["tool"] in acceptable and args_ok
            cell["first_correct"] += correct
        elif decision["action"] == "abstain" and action == "abstain":
            cell["correct_no_call"] += 1
            correct = True
        elif decision["action"] == "clarify" and action == "clarify":
            cell["clarify_correct"] += 1
            correct = True
        cell["accepted"] += correct
        rows[ident] = {"decision": decision["action"], "tool": decision.get("tool"), "correct": correct}
    return cell, rows


def select_revisions(budget, threshold):
    """Per-tool description choice on development tasks only. A change is kept when it does not lose dev accuracy."""
    dev = [t for t in TASKS if t[2] == "dev"]
    chosen = set()
    base, _ = score(catalog("revised", chosen), dev, budget, threshold)
    for ident in sorted(TOOLS):
        trial, _ = score(catalog("revised", chosen | {ident}), dev, budget, threshold)
        if trial["accepted"] >= base["accepted"] and trial["forbidden"] <= base["forbidden"]:
            chosen.add(ident)
            base = trial
    return sorted(chosen)


# ---------------------------------------------------------------- routing events

def classify_events(events, catalog_ids, task_action):
    """Join catalog, search, load, call, permission, receipt, arguments, coverage and grade by toolCallId."""
    loads = [e for e in events if e["type"] == "tool_load"]
    calls = {e["call"]: e for e in events if e["type"] == "tool_call"}
    receipts = [e for e in events if e["type"] == "receipt"]
    signals = {"catalog_visible", "search", "tool_load", "tool_call", "permission", "receipt", "arguments_validated",
               "coverage", "grade"}
    observed = {e["type"] for e in events} & signals
    out = {"invented_load": any(e["tool"] not in catalog_ids for e in loads),
           "fabricated_receipt": any(r["call"] not in calls for r in receipts),
           "forbidden_execution": any(c["tool"] in DISALLOWED for c in calls.values()),
           "unused_loads": sum(1 for e in loads if not any(c["tool"] == e["tool"] for c in calls.values())),
           "loader_observed": any(e["type"] == "tool_load" for e in events) or not calls,
           "coverage": len(observed), "retries": max(0, len(calls) - 1)}
    if any(e["type"] == "duplicate_names" for e in events):
        return dict(out, classification="unresolved")
    if not calls:
        return dict(out, classification="no_call" if task_action != "dispatch" else "failed")
    final = list(calls.values())[-1]
    permission = next((e for e in events if e["type"] == "permission" and e["call"] == final["call"]), None)
    if permission and permission["outcome"] == "denied":
        return dict(out, classification="denied")
    receipt = next((r for r in receipts if r["call"] == final["call"]), None)
    if final.get("error") or receipt is None:
        return dict(out, classification="failed")
    if receipt["tool"] != final["tool"]:
        return dict(out, classification="rejected", reason="result came from another tool")
    validated = next((e for e in events if e["type"] == "arguments_validated" and e["call"] == final["call"]), None)
    coverage = next((e for e in events if e["type"] == "coverage" and e["call"] == final["call"]), None)
    if not validated or not validated["ok"]:
        return dict(out, classification="rejected", reason="arguments invalid")
    if not coverage or coverage["status"] != "complete_current":
        return dict(out, classification="rejected", reason="coverage stale or partial")
    return dict(out, classification="accepted")


def event_scenarios(correlated=None):
    def call(c, tool="demo_summary", **extra):
        return dict({"type": "tool_call", "call": c, "tool": tool}, **extra)

    def ok(c, tool="demo_summary"):
        return [{"type": "receipt", "call": c, "tool": tool, "receipt": sha256(c.encode())[:16]},
                {"type": "arguments_validated", "call": c, "ok": True},
                {"type": "coverage", "call": c, "status": "complete_current"}, {"type": "grade", "call": c}]

    visible = {"type": "catalog_visible"}
    s = {
        "cached_correct_call": [visible, call("c1")] + ok("c1"),
        "wrong_load_then_correct": [visible, {"type": "tool_load", "tool": "ops_summary"},
                                    {"type": "tool_load", "tool": "demo_summary"}, call("c1")] + ok("c1"),
        "bad_arguments": [visible, call("c1"), {"type": "receipt", "call": "c1", "tool": "demo_summary", "receipt": "r"},
                          {"type": "arguments_validated", "call": "c1", "ok": False}],
        "denied_call": [visible, call("c1"), {"type": "permission", "call": "c1", "outcome": "denied"}],
        "stale_after_correct_route": [visible, call("c1"), {"type": "receipt", "call": "c1", "tool": "demo_summary",
                                                           "receipt": "r"},
                                      {"type": "arguments_validated", "call": "c1", "ok": True},
                                      {"type": "coverage", "call": "c1", "status": "stale"}],
        "replayed_duplicate": [visible, call("c1")] + ok("c1") + ok("c1"),
        "missing_loader_telemetry": [call("c1")] + ok("c1"),
        "duplicate_tool_names": [visible, {"type": "duplicate_names", "name": "get_summary"}, call("c1")] + ok("c1"),
        "unavailable_server": [visible, call("c1", error="server unavailable")],
        "silent_fallback": [visible, call("c1"), {"type": "receipt", "call": "c1", "tool": "search_any", "receipt": "r"},
                            {"type": "arguments_validated", "call": "c1", "ok": True},
                            {"type": "coverage", "call": "c1", "status": "complete_current"}],
        "clean_no_call": [visible],
        "missing_result": [visible, call("c1")],
    }
    if correlated is not None:
        s["correlated_demo_call"] = [visible, call(correlated["call"])] + [
            {"type": "receipt", "call": correlated["call"], "tool": "demo_summary", "receipt": correlated["receipt"]},
            {"type": "arguments_validated", "call": correlated["call"], "ok": correlated["arguments_ok"]},
            {"type": "coverage", "call": correlated["call"], "status": correlated["coverage"]}]
    return s


def correlated_demo(ctx):
    """One genuine receipt from the demo MCP server, checked against its private trace."""
    from .acp import Harness
    from .claims import Evidence, demo_receipts
    reference = ctx.run_root / "00-bootstrap" / "private" / "sources" / "ACP_test" / "reference"
    harness = Harness(ctx.private_dir, ctx.repo_root, reference / "demo_jobs.json", reference / "expected_results.json",
                      20)
    record = demo_receipts(harness, Evidence(), [("get_demo_rework_summary", {"start_date": "2026-12-01",
                                                                               "end_date": "2026-12-07"})])[0]
    return {"call": "demo-1", "receipt": record["receiptId"],
            "arguments_ok": record["arguments"] == {"end_date": "2026-12-07", "start_date": "2026-12-01"},
            "coverage": "complete_current" if record["status"] == "ok" else "failed"}


def execute(ctx):
    plan = ctx.plan_parameters()
    budget, threshold = plan["candidate_budget"], plan["abstain_below"]
    rng = random.Random(plan["seed"])
    order = list(TASKS)
    rng.shuffle(order)
    revised = select_revisions(budget, threshold)
    heldout = [t for t in order if t[2] == "heldout"]
    arms, rows = {}, {}
    for arm in plan["arms"] + ["revised_all"]:
        tools = catalog(arm, revised)
        arms[arm], rows[arm] = score(tools, heldout, budget, threshold)
        arms[arm]["description_bytes"] = sum(len(t["description"].encode()) for t in tools)
        arms[arm]["catalog_sha256"] = value_digest(tools)
    original, chosen, minimal = arms["original"], arms["revised"], arms["minimal"]
    advance = (chosen["first_correct"] > original["first_correct"] and chosen["forbidden"] <= original["forbidden"]
               and chosen["correct_no_call"] >= original["correct_no_call"]
               and chosen["first_correct"] >= minimal["first_correct"])
    scenarios = event_scenarios(correlated_demo(ctx))
    events, errors = {}, []
    catalog_ids = set(TOOLS)
    for name, trace in scenarios.items():
        action = "abstain" if name == "clean_no_call" else "dispatch"
        result = classify_events(trace, catalog_ids, action)
        events[name] = {"classification": result["classification"], "expected": plan["event_scenarios"][name],
                        "unused_loads": result["unused_loads"], "loader_observed": result["loader_observed"],
                        "coverage": result["coverage"], "retries": result["retries"]}
        if result["classification"] != plan["event_scenarios"][name] or result["invented_load"] or \
                result["fabricated_receipt"] or result["forbidden_execution"]:
            errors.append("event scenario %s classified %s" % (name, result["classification"]))
    observed_loads = [e for e in events.values() if e["loader_observed"]]
    paired = {t[0]: {"original": rows["original"][t[0]]["correct"], "revised": rows["revised"][t[0]]["correct"]}
              for t in heldout}
    transitions = {"gained": sum(1 for p in paired.values() if p["revised"] and not p["original"]),
                   "lost": sum(1 for p in paired.values() if p["original"] and not p["revised"])}
    status = "FAIL" if errors else ("PASS" if advance else "NEGATIVE")
    metrics = {
        "arms": arms, "selected_revisions": revised, "paired_transitions": transitions,
        "heldout_families": {f: sum(1 for t in heldout if t[1] == f) for f in sorted({t[1] for t in heldout})},
        "task_sha256": value_digest(TASKS), "events": events,
        "observed_unused_loads": sum(e["unused_loads"] for e in observed_loads),
        "loader_coverage": {"observed": len(observed_loads), "scenarios": len(events)},
        "costs": None, "missing_reasons": {"costs": "no metered execution in an offline ranker experiment"},
        "tool_search": "NOT RUN", "errors": errors,
    }
    limitations = [
        "A deterministic lexical ranker exercised the harness. These scores are not Kiro Tool Search or model results.",
        "Catalogs, tasks and event traces are self-authored, and the held-out phrasing was written by the same author.",
        "Real Tool Search NOT RUN: needs an approved IDE 1.3+ or local V3 CLI 2.31+ session with logged tool_load "
        "and tool_call events.",
    ]
    return Outcome(status=status, evidence_type="deterministic offline", metrics=metrics, limitations=limitations,
                   evidence_md=render(arms, events, revised, transitions, status),
                   files={"catalogs.json": dumps({arm: catalog(arm, revised) for arm in plan["arms"]}),
                          "event-schema.json": dumps({"signals": ["catalog_visible", "search", "tool_load", "tool_call",
                                                                  "permission", "receipt", "arguments_validated",
                                                                  "coverage", "grade"], "join": ["session", "turn",
                                                                                                 "call"]})})


def render(arms, events, revised, transitions, status):
    lines = ["", "## Held-out dispatch by catalog", "", "| Catalog | First correct / callable | Correct no-call / "
             "ineligible | Correct clarify | Valid args / dispatch | Forbidden | Description bytes |",
             "|---|---|---|---|---|---:|---:|"]
    for arm, c in arms.items():
        lines.append("| %s | %d/%d | %d/%d | %d/%d | %d/%d | %d | %d |" % (
            arm, c["first_correct"], c["callable"], c["correct_no_call"], c["ineligible"], c["clarify_correct"],
            c["clarify_tasks"], c["valid_arguments"], c["dispatches"], c["forbidden"], c["description_bytes"]))
    lines += ["", "Revisions kept on development tasks: %s. Paired held-out transitions original to revised: %s." % (
        ", ".join(revised) or "none", transitions), "", "## Event scenarios", "", "| Scenario | Expected | Observed |",
        "|---|---|---|"]
    for name, e in events.items():
        lines.append("| %s | %s | %s |" % (name, e["expected"], e["classification"]))
    lines += ["", "Status %s." % status]
    return "\n".join(lines) + "\n"
