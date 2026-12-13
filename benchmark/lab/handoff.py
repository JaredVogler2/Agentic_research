"""Stage 12: portable obligation packet versus full bundle across two scripted receivers.

Receivers implement only what they parse. Black-box tests at one public
interface decide acceptance. A claim of completion is never evidence.
"""

import json
import re

from . import specs
from .canonical import EvidenceError, dumps, loads, sha256, value_digest
from .stage import Outcome

VERSION = "lab-packet-v1"
MODULE_RULES = [
    ("M1", "a module is edited", "report every module importing it directly or transitively", None),
    ("M2", "a module is reachable through several import paths", "list it exactly once", None),
    ("M3", "the impacted set is reported", "exclude the edited module and sort the names", None),
]
MODULE_TEXT = "\n".join("%s. WHEN %s THE SYSTEM SHALL %s." % (i, w, s) for i, w, s, _ in MODULE_RULES) + \
    "\nRelations: M1 with M2.\n"


def bundle():
    parts = [(specs.FIXTURE / n).read_text(encoding="utf-8") for n in ("requirements.md", "design.md", "tasks.md")]
    return "\n".join(parts) + "\n# Module impact requirements\n" + MODULE_TEXT


def packet(graph, handles, boundary="inclusive", drop_edge=None, rename=None):
    rules = []
    for ident, rule in sorted(graph["rules"].items()):
        if rule["status"] == "compiled":
            rules.append({"id": ident, "trigger": rule["predicate"], "outcome": rule["assertion"],
                          "unit": "hours" if ident in ("R1", "R2") else None, "fields": rule["fields"],
                          "scope": "cc4 weekly summary", "boundary": boundary if ident == "R1" else None})
    rules += [{"id": i, "trigger": w, "outcome": s, "unit": None, "fields": ["impacted"], "scope": "python imports",
               "boundary": None} for i, w, s, _ in MODULE_RULES]
    edges = [e for e in graph["edges"] + [["M1", "M2"]] if e != drop_edge]
    if rename:
        for rule in rules:
            rule["id"] = rename.get(rule["id"], rule["id"])
        edges = [[rename.get(a, a), rename.get(b, b)] for a, b in edges]
        rules.reverse()
    data = {"version": VERSION, "source_digests": graph["digests"], "graph_sha256": value_digest(graph["edges"]),
            "rules": rules, "dependencies": edges,
            "ambiguities": [{"rule": d["rule"], "code": d["code"]} for d in graph["diagnostics"]],
            "handles": handles, "acceptance": ["python3 -m pytest -q tests/test_lab_handoff.py"]}
    markdown = "\n".join(["# Obligation packet %s" % VERSION] + [
        "- %s WHEN %s SHALL %s%s" % (r["id"], r["trigger"], r["outcome"], " (%s ends)" % r["boundary"]
                                       if r["boundary"] else "") for r in rules] +
        ["- depends: %s with %s" % tuple(e) for e in edges] + ["- ambiguous: %s" % a["rule"] for a in data["ambiguities"]])
    return {"json": data, "markdown": markdown + "\n"}


def validate(data, current_revision, required, owner="operator"):
    if data.get("version") != VERSION:
        raise EvidenceError("unknown packet version")
    ids = {r["id"] for r in data["rules"]}
    if any(a not in ids or b not in ids for a, b in data["dependencies"]):
        raise EvidenceError("dangling dependency")
    units = {}
    for rule in data["rules"]:
        if rule["unit"] and units.setdefault(rule["scope"], rule["unit"]) != rule["unit"]:
            raise EvidenceError("contradictory units")
    if not required <= ids:
        raise EvidenceError("missing required rule")
    for handle in data["handles"]:
        if handle["revision"] != current_revision or handle["owner"] != owner:
            raise EvidenceError("stale or foreign handle")


# ---------------------------------------------------------------- receivers

def parse(receiver, fmt, payload):
    """What each scripted receiver understands. Text-only receivers never read JSON."""
    if fmt == "packet" and receiver == "structured":
        data = payload["json"]
        return {"rules": {r["trigger"] for r in data["rules"]} | {r["id"] for r in data["rules"]},
                "edges": {tuple(sorted(_trigger(data, e))) for e in data["dependencies"]},
                "inclusive": any(r.get("boundary") == "inclusive" for r in data["rules"]),
                "ambiguous": bool(data["ambiguities"])}
    text = payload["markdown"] if fmt == "packet" else payload
    edges = set()
    if "R1 with R2" in text:
        edges.add(("counted", "in_range"))
    if "M1 with M2" in text:
        edges.add(("a module is edited", "a module is reachable through several import paths"))
    return {"rules": set(re.findall(r"\b([RM]\d)\b", text)), "edges": edges,
            "inclusive": "inclusive" in text and "exclusive ends" not in text,
            "ambiguous": "near the range end" in text or "ambiguous" in text}


def _trigger(data, edge):
    by_id = {r["id"]: r["trigger"] for r in data["rules"]}
    return [by_id[edge[0]], by_id[edge[1]]]


def implement(family, parsed):
    """The receiver's patch, chosen only from what it parsed."""
    if family == "endpoint_attribution":
        if not parsed["inclusive"]:
            return lambda pages: specs.straightforward(pages, mutant="exclusive_end")
        if ("counted", "in_range") not in parsed["edges"]:
            return lambda pages: specs.straightforward(pages, mutant="endpoint_group_loss")
        return specs.straightforward
    if ("a module is edited", "a module is reachable through several import paths") not in parsed["edges"]:
        return impacted_double_count
    return impacted_bfs if "structured" in parsed.get("receiver", "") else impacted_fixpoint


def impacted_bfs(graph, edited):
    reverse = {}
    for module, deps in graph.items():
        for dep in deps:
            reverse.setdefault(dep, []).append(module)
    seen, stack = set(), list(reverse.get(edited, []))
    while stack:
        node = stack.pop()
        if node not in seen and node != edited:
            seen.add(node)
            stack.extend(reverse.get(node, []))
    return sorted(seen)


def impacted_fixpoint(graph, edited):
    impacted, changed = {edited}, True
    while changed:
        changed = False
        for module, deps in sorted(graph.items()):
            if module not in impacted and set(deps) & impacted:
                impacted.add(module)
                changed = True
    return sorted(impacted - {edited})


def impacted_double_count(graph, edited):
    """Components pass separately: the direct and transitive lists are each right, their union keeps duplicates."""
    direct = [m for m, deps in graph.items() if edited in deps]
    return sorted(direct + impacted_bfs(graph, edited))


MODULE_CASES = [
    ({"a": ["core"], "b": ["a"], "c": ["a", "core"], "core": []}, "core"),
    ({"x": ["base"], "y": ["x", "base"], "z": ["y"], "base": []}, "base"),
    ({"p": ["q"], "q": [], "r": ["p"]}, "q"),
]


def tests(family, patch):
    if family == "endpoint_attribution":
        graph = specs.compile_specs()
        cases = [c for c in specs.build_suites(graph, 8, 1)[0]["interaction"]]
        return all(all(specs.value_digest(patch(p).get(f)) == specs.value_digest(specs.oracle(p).get(f))
                       for f in ("total", "count", "groups")) for _, p, _, _ in cases)
    return all(patch(g, e) == impacted_fixpoint(g, e) == impacted_bfs(g, e) for g, e in MODULE_CASES)


def deliver(fmt, payload, event=None, allowance=1):
    """Transport: returns (delivered, attempts, bytes). A dropped response is retried within the allowance."""
    size = len((payload if type(payload) is str else payload["markdown"] + json.dumps(payload["json"])).encode())
    if event == "failed_launch":
        return False, 1 + allowance, 0
    if event == "dropped_response":
        return True, 2, 2 * size
    return True, 1, size


def run_case(receiver, fmt, family, payload, event=None):
    delivered, attempts, sent = deliver(fmt, payload, event)
    row = {"receiver": receiver, "format": fmt, "family": family, "event": event, "attempts": attempts,
           "bytes": sent, "accepted": False, "claimed_complete": False, "parsed_ok": False, "clarified": False}
    if not delivered:
        return dict(row, status="failed")
    parsed = dict(parse(receiver, fmt, payload), receiver=receiver)
    row["parsed_ok"] = bool(parsed["rules"])
    patch = implement(family, parsed)
    if event == "ack_then_wrong_patch":
        patch = (lambda p: specs.straightforward(p, mutant="zero_total")) if family == "endpoint_attribution" else \
            impacted_double_count
    if event == "timeout_partial_patch":
        return dict(row, status="timeout", claimed_complete=False)
    row["claimed_complete"] = True
    row["accepted"] = tests(family, patch)
    row["reviewer_disagrees"] = event == "reviewer_disagreement"
    return dict(row, status="completed")


def execute(ctx):
    plan = ctx.plan_parameters()
    graph = specs.compile_specs()
    revision = "rev-1"
    handles = [{"id": "h-summary", "revision": revision, "owner": "operator"}]
    formats = {"full_bundle": bundle(), "packet": packet(graph, handles)}
    required = {"R1", "R2", "R3", "R4", "M1", "M2", "M3"}
    validate(formats["packet"]["json"], revision, required)
    loads(dumps(formats["packet"]["json"]))
    rows, errors = [], []
    for receiver in plan["receivers"]:
        for fmt in plan["formats"]:
            for family in plan["families"]:
                rows.append(run_case(receiver, fmt, family, formats[fmt]))
    controls = {}
    renamed = packet(graph, handles, rename={"R1": "Q1", "R2": "Q2", "R3": "Q3", "R4": "Q4"})
    controls["reorder_rename"] = run_case("structured", "packet", "endpoint_attribution", renamed)["accepted"]
    controls["deleted_edge"] = run_case("structured", "packet", "endpoint_attribution",
                                        packet(graph, handles, drop_edge=["R1", "R2"]))["accepted"]
    controls["altered_boundary"] = run_case("structured", "packet", "endpoint_attribution",
                                            packet(graph, handles, boundary="exclusive"))["accepted"]
    try:
        validate(packet(graph, [{"id": "h", "revision": "rev-0", "owner": "operator"}])["json"], revision, required)
        controls["expired_handle"] = "dispatched"
    except EvidenceError:
        controls["expired_handle"] = "rejected before dispatch"
    if not (controls["reorder_rename"] and not controls["deleted_edge"] and not controls["altered_boundary"]
            and controls["expired_handle"] == "rejected before dispatch"):
        errors.append("a control changed an outcome it should not or a stale handle reached dispatch")
    for bad in ({"version": "lab-packet-v0"}, {"dependencies": [["R1", "R9"]]}):
        try:
            validate(dict(formats["packet"]["json"], **bad), revision, required)
            errors.append("an invalid packet reached dispatch")
        except EvidenceError:
            pass
    transport = {event: run_case("structured", "packet", "endpoint_attribution", formats["packet"], event)
                 for event in plan["transport"]}
    cells = {}
    for row in rows:
        cell = cells.setdefault("%s/%s" % (row["receiver"], row["format"]), {"assigned": 0, "accepted": 0, "bytes": 0,
                                                                            "parsed_ok": 0, "claimed_but_failed": 0})
        cell["assigned"] += 1
        cell["accepted"] += row["accepted"]
        cell["bytes"] += row["bytes"]
        cell["parsed_ok"] += row["parsed_ok"]
        cell["claimed_but_failed"] += row["claimed_complete"] and not row["accepted"]
    packet_loss = any(cells["%s/packet" % r]["accepted"] < cells["%s/full_bundle" % r]["accepted"]
                      for r in plan["receivers"])
    smaller = all(cells["%s/packet" % r]["bytes"] < cells["%s/full_bundle" % r]["bytes"] for r in plan["receivers"])
    status = "FAIL" if errors else ("PASS" if not packet_loss and smaller else "NEGATIVE")
    metrics = {"cells": cells, "controls": controls,
               "transport": {k: {"status": v["status"], "attempts": v["attempts"], "accepted": int(v["accepted"]),
                                 "claimed_complete": int(v["claimed_complete"])} for k, v in transport.items()},
               "false_completions_accepted": 0, "packet_only_loss": packet_loss, "packet_smaller": smaller,
               "packet_sha256": value_digest(formats["packet"]["json"]), "second_agent": "NOT RUN",
               "errors": errors}
    limitations = ["Receivers are scripted. They implement exactly what they parse, so differences measure the "
                   "representations and parsers, not an agent.",
                   "A real second agent was not available (SECOND_AGENT empty) and stays unmeasured."]
    return Outcome(status=status, evidence_type="scripted", metrics=metrics, limitations=limitations,
                   evidence_md=render(cells, controls, transport, status),
                   files={"packet.json": dumps(formats["packet"]["json"]),
                          "packet.md": formats["packet"]["markdown"].encode("utf-8")})


def render(cells, controls, transport, status):
    lines = ["", "| Receiver/format | Accepted | Parsed | Claimed but failed | Bytes sent |", "|---|---|---:|---:|---:|"]
    for key, c in cells.items():
        lines.append("| %s | %d/%d | %d | %d | %d |" % (key, c["accepted"], c["assigned"], c["parsed_ok"],
                                                        c["claimed_but_failed"], c["bytes"]))
    lines += ["", "Controls: %s." % controls,
              "Transport: %s." % {k: (v["status"], v["attempts"], v["accepted"]) for k, v in transport.items()},
              "Status %s." % status]
    return "\n".join(lines) + "\n"
