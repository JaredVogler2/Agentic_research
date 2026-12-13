"""Stage 02: compile a minimal tested projection with a certificate, typed decoder and local MCP tools.

Fields are computed server-side from authorized source records by code that
is separate from the Stage 01 oracle. The optimizer sees development inputs
only. Decoders use the fixed rule registry below, never a table of known
answers and never generated code. Correctness is always judged by the Stage 01
oracle.
"""

import ast
import copy
import datetime as dt
import itertools
import json
import os
from collections import Counter, defaultdict
from pathlib import Path

from benchmark.evidence.view_audit import key

from . import candidates
from .canonical import EvidenceError, dumps, loads, value_digest
from .families import all_cases
from .mcp import Session, initialize, proxy_command, server_command
from .oracle import Contract, ViewAdapter, oracle_for
from .stage import Outcome

SYNTHESIS_VERSION = "lab-synthesis-v1"
CONTRACT = "workorders-open-overlap-v1"
AUTHORIZATION = "workorders.read"
PRINCIPAL = ("workorders.read",)
SOURCE_SCHEMA = ("crew", "end", "hours", "id", "start", "status")
ARMS = ("rows", "summary", "truncated", "compiled")
REQUIRED = {"warehouse": ("ids", "zones"), "imports": ("dependents",), "workorders": ("ids", "crews", "lead")}
META_KEYS = {"arm", "authorization", "certificate", "contract", "coverage", "error", "payload", "snapshot", "status"}
ABSTAIN = "abstain"


class ServerError(EvidenceError):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


class Rejected(EvidenceError):
    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


# ---------------------------------------------------------------- server-side field computers

def warehouse_fields(rows):
    zones = {}
    for row in rows:
        if row["ready"]:
            zones[row["zone"]] = zones.get(row["zone"], 0) + row["units"]
    ids = sorted(row["id"] for row in rows if row["ready"])
    return {"ids": ids, "zones": zones, "count": len(ids), "total": sum(zones.values()),
            "east": zones.get("east", 0), "west": zones.get("west", 0)}


def import_fields(files, target="m0"):
    graph = {name[:-3]: sorted({alias.name for node in ast.parse(code).body if isinstance(node, ast.Import)
                                for alias in node.names}) for name, code in files.items()}
    return {"direct_importers": sorted(m for m, deps in graph.items() if target in deps),
            "edge_count": sum(len(deps) for deps in graph.values()), "graph": graph,
            "dependents": _closure(graph, target)}


def _closure(graph, target="m0"):
    reverse = defaultdict(set)
    for module, deps in graph.items():
        for dep in deps:
            reverse[dep].add(module)
    seen, stack = set(), list(reverse[target])
    while stack:
        node = stack.pop()
        if node not in seen:
            seen.add(node)
            stack.extend(reverse[node])
    return sorted(seen)


def _date(text, code):
    try:
        return dt.date.fromisoformat(text)
    except (TypeError, ValueError):
        raise ServerError(code) from None


def authorized_rows(participant, principal):
    """Validate authorization, scope, coverage, schema and identity before any projection."""
    if AUTHORIZATION not in principal:
        raise ServerError("unauthorized")
    query = participant["query"]
    if query.get("contract") != CONTRACT:
        raise ServerError("out_of_scope")
    lo, hi = _date(query.get("range_start"), "out_of_scope"), _date(query.get("range_end"), "out_of_scope")
    if hi < lo:
        raise ServerError("out_of_scope")
    delivery = participant["delivery"]
    if delivery["mode"] == "rows":
        rows, snapshot = delivery["rows"], delivery["revision"]
    elif delivery["mode"] == "pages":
        pages = delivery["pages"]
        if len({p["cursor"] for p in pages}) != len(pages):
            raise ServerError("repeated_cursor")
        rows, expected = [], "start"
        for page in pages:
            if page["cursor"] != expected:
                raise ServerError("incomplete_coverage")
            rows.extend(page["rows"])
            expected = page["next"]
        if expected is not None:
            raise ServerError("incomplete_coverage")
        revisions = {p["revision"] for p in pages}
        if len(revisions) != 1:
            raise ServerError("mixed_revision")
        snapshot = revisions.pop()
    else:
        raise ServerError("out_of_scope")
    if any(tuple(sorted(row)) != SOURCE_SCHEMA for row in rows):
        raise ServerError("source_schema_changed")
    if len({row["id"] for row in rows}) != len(rows):
        raise ServerError("duplicate_identity")
    for row in rows:
        if _date(row["end"], "invalid_interval") < _date(row["start"], "invalid_interval"):
            raise ServerError("invalid_interval")
    if any(type(row["hours"]) is not int or row["hours"] < 0 for row in rows):
        raise ServerError("negative_hours")
    return rows, snapshot, (lo, hi)


def workorder_fields(rows, bounds):
    lo, hi = bounds
    chosen = [r for r in rows if r["status"] == "open" and dt.date.fromisoformat(r["start"]) <= hi
              and dt.date.fromisoformat(r["end"]) >= lo]
    crews, members = {}, defaultdict(list)
    for row in chosen:
        crews[row["crew"]] = crews.get(row["crew"], 0) + row["hours"]
        members[row["crew"]].append(row["id"])
    lead = min(crews.items(), key=lambda item: (-item[1], item[0]))[0] if crews else None
    ids = sorted(row["id"] for row in chosen)
    return {"ids": ids, "count": len(ids), "total": sum(crews.values()), "crews": crews,
            "crew_counts": {c: len(v) for c, v in members.items()}, "crew_ids": {c: sorted(v) for c, v in members.items()},
            "lead": lead, "a_total": crews.get("A", 0), "b_total": crews.get("B", 0)}


# ---------------------------------------------------------------- fixed decoder registry

def _scalar(payload, members):
    if set(members) - {"A", "B"}:
        raise Rejected("precondition")
    return {crew: payload["%s_total" % crew.lower()] for crew in sorted(members)}


RULES = {
    "ids": (("ids",), lambda p, d: list(p["ids"])),
    "flatten_crew_ids": (("crew_ids",), lambda p, d: sorted(i for v in p["crew_ids"].values() for i in v)),
    "crews": (("crews",), lambda p, d: dict(p["crews"])),
    "scalar_totals_by_member_ids": (("a_total", "b_total", "crew_ids"), lambda p, d: _scalar(p, p["crew_ids"])),
    "scalar_totals_by_member_counts": (("a_total", "b_total", "crew_counts"),
                                       lambda p, d: _scalar(p, p["crew_counts"])),
    "lead": (("lead",), lambda p, d: p["lead"]),
    "argmax_crews": ((), lambda p, d: min(d["crews"].items(), key=lambda i: (-i[1], i[0]))[0] if d["crews"] else None),
    "zones": (("zones",), lambda p, d: dict(p["zones"])),
    "east_west_positive": (("east", "west"), lambda p, d: {z: v for z, v in (("east", p["east"]),
                                                                              ("west", p["west"])) if v}),
    "east_total_positive": (("east", "total"), lambda p, d: {z: v for z, v in (("east", p["east"]),
                                                                                ("west", p["total"] - p["east"])) if v}),
    "west_total_positive": (("total", "west"), lambda p, d: {z: v for z, v in (("east", p["total"] - p["west"]),
                                                                                ("west", p["west"])) if v}),
    "dependents": (("dependents",), lambda p, d: list(p["dependents"])),
    "graph_closure": (("graph",), lambda p, d: _closure(p["graph"])),
}


def check_rules(plan):
    errors = []
    for family, fields in plan["decoder_rules"].items():
        for target, rules in fields.items():
            for name, inputs in rules:
                if name not in RULES or tuple(sorted(inputs)) != tuple(sorted(RULES[name][0])):
                    errors.append("decoder rule %s.%s.%s differs from the registry" % (family, target, name))
    return errors


def plan_decoder(plan, family, subset):
    decoder = []
    for target in REQUIRED[family]:
        rule = next((name for name, inputs in plan["decoder_rules"][family][target] if set(inputs) <= set(subset)),
                    None)
        if rule is None:
            return None
        decoder.append([target, rule])
    return decoder


def apply_decoder(decoder, payload):
    decoded = {}
    for target, rule in decoder:
        decoded[target] = RULES[rule][1](payload, decoded)
    return decoded


def _sorted_strings(value, nonempty=False):
    return (type(value) is list and all(type(v) is str for v in value) and value == sorted(set(value))
            and (value or not nonempty))


def _count(value, minimum=0):
    return type(value) is int and value >= minimum


TYPE_CHECKS = {
    "ids": _sorted_strings, "count": _count, "total": _count, "a_total": _count, "b_total": _count,
    "crews": lambda v: type(v) is dict and all(type(k) is str and _count(n) for k, n in v.items()),
    "crew_counts": lambda v: type(v) is dict and all(type(k) is str and _count(n, 1) for k, n in v.items()),
    "crew_ids": lambda v: type(v) is dict and all(type(k) is str and _sorted_strings(n, True) for k, n in v.items()),
    "lead": lambda v: v is None or type(v) is str,
}
FIELD_SCHEMAS = {
    "ids": {"type": "array", "items": {"type": "string"}, "uniqueItems": True},
    "count": {"type": "integer", "minimum": 0}, "total": {"type": "integer", "minimum": 0},
    "a_total": {"type": "integer", "minimum": 0}, "b_total": {"type": "integer", "minimum": 0},
    "crews": {"type": "object", "additionalProperties": {"type": "integer", "minimum": 0}},
    "crew_counts": {"type": "object", "additionalProperties": {"type": "integer", "minimum": 1}},
    "crew_ids": {"type": "object", "additionalProperties": {"type": "array", "items": {"type": "string"},
                                                            "minItems": 1, "uniqueItems": True}},
    "lead": {"type": ["string", "null"]},
}


def check_payload(payload, fields):
    """Typed checks plus the redundancy checks a client can perform without the source."""
    if type(payload) is not dict or set(payload) != set(fields):
        raise Rejected("malformed")
    for name in fields:
        if not TYPE_CHECKS[name](payload[name]):
            raise Rejected("malformed")
    if "ids" in payload and "crews" in payload and bool(payload["ids"]) != bool(payload["crews"]):
        raise Rejected("inconsistent")
    if "count" in payload and "ids" in payload and payload["count"] != len(payload["ids"]):
        raise Rejected("inconsistent")
    if "total" in payload and "crews" in payload and payload["total"] != sum(payload["crews"].values()):
        raise Rejected("inconsistent")
    if "crew_counts" in payload and "ids" in payload and sum(payload["crew_counts"].values()) != len(payload["ids"]):
        raise Rejected("inconsistent")


# ---------------------------------------------------------------- search

def _unresolved(view_keys, labels):
    classes = defaultdict(Counter)
    for view, label in zip(view_keys, labels):
        classes[view][label] += 1
    return sum((sum(c.values()) ** 2 - sum(n * n for n in c.values())) // 2 for c in classes.values())


def screen(plan, family, records, vocabulary, budget):
    """Exhaustive subset search with collisions, witnesses, bytes and registered decodability."""
    names = sorted(vocabulary)
    if len(names) > budget:
        return None
    labels = [key(answer) for _, answer in records]
    rows = []
    for size in range(len(names) + 1):
        for subset in itertools.combinations(names, size):
            adapter, nbytes, views = ViewAdapter(), 0, []
            for (fields, _), label in zip(records, labels):
                view = {name: fields[name] for name in subset}
                text = key(view)
                nbytes += len(text.encode("utf-8"))
                adapter.add(text, label)
                views.append(view)
            limits = adapter.result()
            decoder = plan_decoder(plan, family, subset)
            decoded = None
            if decoder is not None:
                decoded = 0
                for view, (_, answer) in zip(views, records):
                    try:
                        decoded += key(apply_decoder(decoder, view)) == key(answer)
                    except (Rejected, KeyError, TypeError):
                        pass
            rows.append({"fields": list(subset), "bytes": nbytes, "mixed": limits["mixed"],
                         "best_correct": limits["best_correct"], "certain": limits["certain"],
                         "first_witness": limits["first_witness"], "decoder": decoder, "decoded": decoded})
    return rows


def choose(rows, records):
    passing = [r for r in rows if r["mixed"] == 0 and r["decoded"] == len(records)]
    return min(passing, key=lambda r: (r["bytes"], tuple(r["fields"])), default=None)


def greedy(records, vocabulary, depth):
    """Bounded heuristic: add the field separating the most unresolved pairs per added byte."""
    labels = [key(answer) for _, answer in records]

    def measure(subset):
        views = [key({name: fields[name] for name in subset}) for fields, _ in records]
        return _unresolved(views, labels), sum(len(v.encode("utf-8")) for v in views)

    chosen, (unresolved, nbytes) = (), measure(())
    steps = []
    while unresolved and len(chosen) < depth:
        best = None
        for name in sorted(set(vocabulary) - set(chosen)):
            after, size = measure(tuple(sorted(chosen + (name,))))
            gain = (unresolved - after) / max(size - nbytes, 1)
            if best is None or gain > best[0]:
                best = (gain, name, after, size)
        if best is None or best[0] <= 0:
            break
        chosen = tuple(sorted(chosen + (best[1],)))
        unresolved, nbytes = best[2], best[3]
        steps.append({"added": best[1], "unresolved_pairs": unresolved, "bytes": nbytes})
    return {"fields": list(chosen), "unresolved_pairs": unresolved, "bytes": nbytes, "steps": steps,
            "complete": unresolved == 0, "label": "heuristic bounded search, not claimed minimal"}


# ---------------------------------------------------------------- certificate and envelopes

def certificate(plan, selection):
    fields = selection["fields"]
    used = sorted({rule for _, rule in selection["decoder"]})
    cert = {
        "synthesis_version": SYNTHESIS_VERSION, "contract": CONTRACT, "authorization": AUTHORIZATION,
        "source_schema": list(SOURCE_SCHEMA), "fields": fields, "decoder": selection["decoder"],
        "assumptions": {rule: plan["assumptions"][rule] for rule in used if rule in plan["assumptions"]},
        "schema": {"$schema": "https://json-schema.org/draft/2020-12/schema",
                   "$id": "%s/workorders/%s" % (SYNTHESIS_VERSION, "+".join(fields)), "type": "object",
                   "additionalProperties": False, "required": fields,
                   "properties": {name: FIELD_SCHEMAS[name] for name in fields}},
        "expiry": "invalid when the contract version, authorization scope, source schema, synthesis version or any "
                  "listed assumption changes",
    }
    return cert, value_digest(cert)


def check_certificate(cert, participant):
    if (cert.get("synthesis_version") != SYNTHESIS_VERSION or cert.get("contract") != participant["query"]["contract"]
            or cert.get("authorization") != AUTHORIZATION or tuple(cert.get("source_schema", ())) != SOURCE_SCHEMA):
        raise ServerError("certificate_expired")


def envelope(arm, participant, *, principal, cert=None, truncation=2):
    meta = {"arm": arm, "authorization": AUTHORIZATION, "contract": participant["query"].get("contract"),
            "coverage": None, "snapshot": None}
    try:
        rows, snapshot, bounds = authorized_rows(participant, principal)
        if arm == "compiled":
            check_certificate(cert, participant)
        if arm == "compiled" and any(r["crew"] not in ("A", "B") for r in rows) and any(
                rule.startswith("scalar") for _, rule in cert["decoder"]):
            raise ServerError("certificate_expired")
    except ServerError as exc:
        return dict(meta, status="error", error=exc.code)
    fields = workorder_fields(rows, bounds)
    if arm == "rows":
        payload = {"rows": rows}
    elif arm == "summary":
        payload = {name: fields[name] for name in ("crews", "ids", "lead")}
    elif arm == "truncated":
        payload = {"rows": rows[:truncation], "truncated": len(rows) > truncation}
    else:
        payload = {name: fields[name] for name in cert["fields"]}
    result = dict(meta, coverage="complete", snapshot=snapshot, status="ok", payload=payload)
    if arm == "compiled":
        result["certificate"] = value_digest(cert)
    return result


def check_envelope(env, *, arm, contract, digest):
    if type(env) is not dict or set(env) - META_KEYS:
        raise Rejected("malformed")
    if env.get("arm") != arm or env.get("contract") != contract or env.get("authorization") != AUTHORIZATION:
        raise Rejected("scope")
    if env.get("status") == "error":
        if type(env.get("error")) is not str or "payload" in env:
            raise Rejected("malformed")
        return None
    if env.get("status") != "ok" or env.get("coverage") != "complete":
        raise Rejected("coverage")
    if type(env.get("snapshot")) is not str or not env["snapshot"]:
        raise Rejected("snapshot")
    if (arm == "compiled") != ("certificate" in env) or (arm == "compiled" and env["certificate"] != digest):
        raise Rejected("stale_certificate")
    return env.get("payload")


def decode(arm, env, query, *, cert=None):
    """Return the decoded answer, ABSTAIN, or raise Rejected. Error envelopes decode to error answers."""
    payload = check_envelope(env, arm=arm, contract=query["contract"], digest=value_digest(cert) if cert else None)
    if payload is None:
        return {"error": env["error"]}
    if arm == "summary":
        check_payload(payload, ("crews", "ids", "lead"))
        return {"ids": payload["ids"], "crews": payload["crews"], "lead": payload["lead"]}
    if arm == "compiled":
        check_payload(payload, cert["fields"])
        return apply_decoder(cert["decoder"], payload)
    if arm == "truncated":
        if type(payload) is not dict or set(payload) != {"rows", "truncated"} or type(payload["truncated"]) is not bool:
            raise Rejected("malformed")
        if payload["truncated"]:
            return ABSTAIN
    elif type(payload) is not dict or set(payload) != {"rows"}:
        raise Rejected("malformed")
    rows = payload["rows"]
    if type(rows) is not list or any(type(r) is not dict or tuple(sorted(r)) != SOURCE_SCHEMA for r in rows):
        raise Rejected("malformed")
    return candidates.workorders_b({"query": query, "delivery": {"mode": "rows", "revision": env["snapshot"],
                                                                 "rows": rows}})


def mcp_result(env, cap):
    text = key(env)
    if cap is not None and len(text.encode("utf-8")) > cap:
        text = key({"capped": True, "metadata": {k: v for k, v in env.items() if k != "payload"},
                    "payload_sha256": value_digest(env.get("payload"))})
    return {"content": [{"type": "text", "text": text}], "structuredContent": env}


def receive(result):
    """Transport checks without the oracle: tool errors, contradictory or altered text."""
    if type(result) is not dict:
        raise Rejected("malformed")
    if result.get("isError", False) is not False:
        raise Rejected("tool_error")
    structured, content = result.get("structuredContent"), result.get("content")
    if type(structured) is not dict or type(content) is not list or len(content) != 1 or content[0].get("type") != "text":
        raise Rejected("malformed")
    try:
        text = loads(content[0].get("text", ""))
    except EvidenceError:
        raise Rejected("text_conflict") from None
    if key(text) == key(structured):
        return structured
    if type(text) is dict and set(text) == {"capped", "metadata", "payload_sha256"} and text["capped"] is True:
        metadata = {k: v for k, v in structured.items() if k != "payload"}
        if key(text["metadata"]) == key(metadata) and text["payload_sha256"] == value_digest(structured.get("payload")):
            return structured
    raise Rejected("text_conflict")


def tool_definition(arm):
    return {"name": "workorders_%s" % arm, "description": "Synthetic work-order %s result for offline lab tests" % arm,
            "inputSchema": {"type": "object", "required": ["fixture"], "additionalProperties": False, "properties": {
                "fixture": {"type": "integer", "minimum": 0},
                "mode": {"type": "string", "enum": ["valid", "tool_error", "text_conflict"]}}},
            "outputSchema": {"type": "object", "required": ["arm", "authorization", "contract", "coverage", "snapshot",
                                                            "status"]},
            "annotations": {"readOnlyHint": True}}


class McpHandler:
    """Server side for `python3 -m benchmark.lab.mcp`. Fixtures are selected by index only."""

    def __init__(self, config):
        data = config["data"]
        self.cases, self.cert, self.cap = data["cases"], data["certificate"], data["text_cap"]
        self.principal, self.truncation = tuple(data["principal"]), data["truncation"]

    def call(self, name, arguments):
        arm = name.split("_", 1)[1]
        mode = arguments.get("mode", "valid")
        if arm not in ARMS or type(arguments.get("fixture")) is not int or mode not in (
                "valid", "tool_error", "text_conflict"):
            raise ValueError("bad call")
        env = envelope(arm, self.cases[arguments["fixture"]], principal=self.principal, cert=self.cert,
                       truncation=self.truncation)
        result = mcp_result(env, self.cap)
        if mode == "tool_error":
            result["isError"] = True
        elif mode == "text_conflict":
            result["content"][0]["text"] = key(dict(env, snapshot="conflicting-snapshot"))
        return result


# ---------------------------------------------------------------- evaluation

def _grade(got, required):
    if got == ABSTAIN:
        return "abstained"
    return "correct" if key(got) == key(required) else "incorrect"


def evaluate_local(cases, answers, cert, truncation):
    arms = {arm: Counter() for arm in ARMS}
    for case in cases:
        for arm in ARMS:
            env = envelope(arm, case.participant, principal=PRINCIPAL, cert=cert, truncation=truncation)
            cell = arms[arm]
            cell["assigned"] += 1
            cell["calls"] += 1
            if "payload" in env:
                cell["payload_bytes"] += len(key(env["payload"]).encode("utf-8"))
            try:
                cell[_grade(decode(arm, env, case.participant["query"], cert=cert), answers[case.case_id])] += 1
            except Rejected:
                cell["rejected"] += 1
    return {arm: {k: cell[k] for k in ("assigned", "calls", "correct", "incorrect", "abstained", "rejected",
                                       "payload_bytes")} for arm, cell in arms.items()}


def evaluate_route(route, config_path, cases, answers, cert, directory, repo_root, env, faults):
    command, prefix = server_command(config_path), ""
    if route == "proxy":
        command, prefix = proxy_command(command, directory, repo_root)
    session = Session(command, cwd=repo_root, env=env, stderr_path=Path(directory) / ("%s.stderr" % route))
    arms = {arm: Counter() for arm in ARMS}
    fault_rows = Counter()
    failures = []
    try:
        tools, setup = initialize(session)
        discovered = all(tools.get(prefix + d["name"], {}).get("inputSchema") == d["inputSchema"]
                         and tools[prefix + d["name"]].get("outputSchema") == d["outputSchema"]
                         for d in map(tool_definition, ARMS))
        for index, case in enumerate(cases):
            for arm in ARMS:
                reply = session.request("tools/call", {"name": prefix + "workorders_" + arm,
                                                       "arguments": {"fixture": index, "mode": "valid"}})
                cell = arms[arm]
                cell["calls"] += 1
                cell["request_bytes"] += reply.request_bytes
                cell["response_bytes"] += reply.response_bytes
                try:
                    if reply.error:
                        raise Rejected("rpc_error")
                    got = decode(arm, receive(reply.result), case.participant["query"], cert=cert)
                    verdict = _grade(got, answers[case.case_id])
                    cell[verdict] += 1
                    cell["accepted"] += verdict == "correct"
                except Rejected as exc:
                    cell["rejected"] += 1
                    failures.append([index, arm, exc.reason])
        for index in range(min(faults, len(cases))):
            for arm in ARMS:
                for mode in ("tool_error", "text_conflict"):
                    reply = session.request("tools/call", {"name": prefix + "workorders_" + arm,
                                                           "arguments": {"fixture": index, "mode": mode}})
                    fault_rows["assigned"] += 1
                    try:
                        decode(arm, receive(reply.result), cases[index].participant["query"], cert=cert)
                        fault_rows["undetected"] += 1
                    except Rejected as exc:
                        fault_rows["detected" if exc.reason == mode else "misclassified"] += 1
    finally:
        session.close()
    return {"setup": setup, "discovery_ok": discovered, "failures": failures[:20], "failure_count": len(failures),
            "faults": {k: fault_rows[k] for k in ("assigned", "detected", "misclassified", "undetected")},
            "arms": {arm: {k: cell[k] for k in ("calls", "accepted", "correct", "incorrect", "abstained", "rejected",
                                                "request_bytes", "response_bytes")} for arm, cell in arms.items()}}


def negative_claims(plan, cases, answers, cert):
    rows = {name: Counter() for name in plan["negative_claims"] + plan["valid_variants"]}
    digest = value_digest(cert)

    def outcome(name, attempt, required):
        cell = rows[name]
        cell["applied"] += 1
        try:
            got = attempt()
        except ServerError:
            got = None
            cell["rejected_by_server"] += 1
            return
        except Rejected as exc:
            cell["rejected_by_%s" % ("receiver" if exc.reason in ("tool_error", "text_conflict") else "decoder")] += 1
            return
        if type(got) is dict and "error" in got and "error" not in required:
            cell["rejected_by_server"] += 1
        elif got == ABSTAIN or key(got) != key(required):
            cell["rejected_by_grader"] += 1
        else:
            cell["accepted"] += 1

    for case in cases:
        required, query = answers[case.case_id], case.participant["query"]
        base = envelope("compiled", case.participant, principal=PRINCIPAL, cert=cert)
        if base["status"] != "ok":
            continue

        def tamper(change, arm="compiled", source=base):
            env = copy.deepcopy(source)
            change(env)
            return lambda: decode(arm, env, query, cert=cert)

        first = sorted(base["payload"])[0]
        outcome("omitted_field", tamper(lambda e: e["payload"].pop(first)), required)
        zero = [c for c, v in base["payload"].get("crews", {}).items() if v == 0]
        if zero:
            outcome("zero_group_dropped", tamper(lambda e: e["payload"]["crews"].pop(zero[0])), required)
            summary = envelope("summary", case.participant, principal=PRINCIPAL)
            outcome("zero_group_dropped", tamper(lambda e: e["payload"]["crews"].pop(zero[0]), "summary", summary),
                    required)
        renamed = copy.deepcopy(case.participant)
        for row in renamed["delivery"].get("rows", []) or [r for p in renamed["delivery"].get("pages", [])
                                                           for r in p["rows"]]:
            row["effort"] = row.pop("hours")
        outcome("renamed_column", lambda: decode("compiled", envelope("compiled", renamed, principal=PRINCIPAL,
                                                                      cert=cert), query, cert=cert), required)
        outcome("stale_certificate", tamper(lambda e: e.update(certificate="0" * 64)), required)
        outcome("unauthorized_principal", lambda: decode("compiled", envelope("compiled", case.participant,
                                                                              principal=(), cert=cert), query,
                                                         cert=cert), required)
        other = copy.deepcopy(case.participant)
        other["query"]["contract"] = "workorders-open-overlap-v0"
        outcome("out_of_scope_contract", lambda: decode("compiled", envelope("compiled", other, principal=PRINCIPAL,
                                                                             cert=cert), query, cert=cert), required)
        failed = dict(mcp_result(base, None), isError=True)
        outcome("failed_tool", lambda: decode("compiled", receive(failed), query, cert=cert), required)
        conflict = mcp_result(base, None)
        conflict["content"][0]["text"] = key(dict(base, snapshot="other"))
        outcome("contradictory_text", lambda: decode("compiled", receive(conflict), query, cert=cert), required)
        capped = mcp_result(base, 0)
        altered = loads(capped["content"][0]["text"])
        altered["metadata"]["snapshot"] = "other"
        capped_bad = {"content": [{"type": "text", "text": key(altered)}], "structuredContent": base}
        outcome("capped_text_altered_metadata", lambda: decode("compiled", receive(capped_bad), query, cert=cert),
                required)
        outcome("wrong_snapshot_type", tamper(lambda e: e.update(snapshot=7)), required)
        shuffled = {"content": [{"type": "text", "text": json.dumps(dict(reversed(list(base.items()))))}],
                    "structuredContent": base}
        outcome("shuffled_keys", lambda: decode("compiled", receive(shuffled), query, cert=cert), required)
        outcome("capped_text_valid", lambda: decode("compiled", receive(mcp_result(base, 0)), query, cert=cert),
                required)
    summary = {}
    for name, cell in rows.items():
        summary[name] = {k: cell[k] for k in ("applied", "accepted", "rejected_by_server", "rejected_by_receiver",
                                               "rejected_by_decoder", "rejected_by_grader")}
    return summary


def _records(plan, family, cases, answers, compute):
    return [(compute(c), answers[c.case_id]) for c in cases if "error" not in answers[c.case_id]]


def execute(ctx):
    plan = ctx.plan_parameters()
    stage01 = loads(ctx.upstream_file("01-oracle", "summary.json"))
    if stage01["status"] != "PASS":
        raise EvidenceError("Stage 01 must PASS before synthesis")
    oracle_plan = loads(ctx.upstream_file("01-oracle", "interface.json"))
    contracts = {f: Contract.from_plan(f, d) for f, d in oracle_plan["contracts"].items()}
    cases = list(all_cases())
    answers = {c.case_id: oracle_for(contracts[c.family]).answer(c) for c in cases}
    errors = check_rules(plan)
    role_of = {}
    for family, transformations in oracle_plan["families"].items():
        for name, cell in transformations.items():
            role_of[(family, name)] = cell["partition"]
    optimizer = [c for c in cases if c.family == "workorders" and c.transformation in plan["optimizer_inputs"]["workorders"]]
    fresh = [c for c in cases if c.family == "workorders" and c.transformation in plan["fresh_family"]["workorders"]]
    if any(role_of[(c.family, c.transformation)] == "withheld" for c in optimizer):
        errors.append("a withheld case reached the optimizer")
    if any(role_of[(c.family, c.transformation)] != "withheld" for c in fresh):
        errors.append("the fresh family is not withheld")

    house = [c for c in cases if c.family == "warehouse"]
    house_records = _records(plan, "warehouse", house, answers, lambda c: warehouse_fields(c.participant["delivery"]["rows"]))
    house_rows = screen(plan, "warehouse", house_records, plan["vocabulary"]["warehouse"], plan["field_budget"])
    house_pick = choose(house_rows, house_records)
    paper = loads(ctx.repo_root.joinpath("docs/research/kiro-evidence-lab/paper/paper.json").read_bytes())
    paper_rows = {tuple(r["fields"]): (r["bytes"], r["conflicts"]) for r in paper["warehouse"]["subset_results"]}
    paper_matched = sum(paper_rows.get(tuple(r["fields"])) == (r["bytes"], r["mixed"]) for r in house_rows)
    controls = plan["controls"]
    house_ok = (len(house_rows) == controls["warehouse_subsets"] == paper_matched
                and sum(r["mixed"] == 0 for r in house_rows) == controls["warehouse_sufficient"]
                and house_pick and house_pick["fields"] == controls["warehouse_selected"]
                and house_pick["bytes"] == controls["warehouse_minimum_bytes"]
                and house_pick["decoded"] == controls["warehouse_decoded"])
    masks = [c for c in cases if c.family == "imports"]
    import_records = _records(plan, "imports", masks, answers, lambda c: import_fields(c.participant["delivery"]["files"]))
    import_rows = screen(plan, "imports", import_records, plan["vocabulary"]["imports"], plan["field_budget"])
    by_fields = {tuple(r["fields"]): r for r in import_rows}
    import_ok = (by_fields[("direct_importers",)]["first_witness"] == controls["imports_direct_importers_witness"]
                 and by_fields[("dependents",)]["mixed"] == controls["imports_dependents_mixed"])
    if not house_ok:
        errors.append("warehouse control did not reproduce the paper")
    if not import_ok:
        errors.append("import control did not reproduce the collision and exact control")

    def wo_fields(c):
        rows, _, bounds = authorized_rows(c.participant, PRINCIPAL)
        return workorder_fields(rows, bounds)

    dev_records = _records(plan, "workorders", optimizer, answers, wo_fields)
    dev_rows = screen(plan, "workorders", dev_records, plan["vocabulary"]["workorders"], plan["field_budget"])
    pick = choose(dev_rows, dev_records) if dev_rows is not None else None
    heuristic = greedy(dev_records, plan["vocabulary"]["workorders"], plan["greedy_depth"])
    files, private_files, metrics = {}, {}, {}
    negative = {}
    local = routes = None
    if pick is None:
        status_reason = "unsupported: no candidate decoded every development state"
    else:
        status_reason = None
        cert, digest = certificate(plan, pick)
        counter = []
        for name in pick["fields"]:
            reduced = [f for f in pick["fields"] if f != name]
            row = next(r for r in dev_rows if r["fields"] == reduced)
            counter.append({"without": name, "mixed": row["mixed"], "witness": row["first_witness"],
                            "decoder": row["decoder"], "decoded": row["decoded"]})
        files["decoder.json"] = dumps({"certificate": cert, "certificate_sha256": digest})
        files["schema.json"] = dumps(cert["schema"])
        files["counterexamples.json"] = dumps(counter)
        local = {"development": evaluate_local(optimizer, answers, cert, plan["truncation_rows"]),
                 "fresh": evaluate_local(fresh, answers, cert, plan["truncation_rows"])}
        negative = negative_claims(plan, fresh, answers, cert)
        config = {"server": {"name": "lab-synthesis", "version": SYNTHESIS_VERSION}, "handler": "synthesis",
                  "tools": [tool_definition(arm) for arm in ARMS],
                  "data": {"cases": [c.participant for c in fresh], "certificate": cert, "principal": list(PRINCIPAL),
                           "text_cap": plan["text_cap_bytes"], "truncation": plan["truncation_rows"]}}
        directory = ctx.private_dir / "mcp"
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        config_path = directory / "server.json"
        config_path.write_bytes(dumps(config))
        env = ctx.clean_env()
        routes = {route: evaluate_route(route, config_path, fresh, answers, cert, directory, ctx.repo_root, env, 25)
                  for route in plan["routes"]}
        config_path.unlink()
    witnesses = {"warehouse": [{"fields": r["fields"], "witness": r["first_witness"]} for r in house_rows if r["mixed"]],
                 "imports": [{"fields": r["fields"], "witness": r["first_witness"]} for r in import_rows if r["mixed"]],
                 "workorders": [{"fields": r["fields"], "witness": r["first_witness"]} for r in (dev_rows or [])
                                if r["mixed"]][:64]}
    files["negative-witnesses.json"] = dumps(witnesses)

    sufficient = [r for r in dev_rows or [] if r["mixed"] == 0]
    metrics["controls"] = {
        "warehouse": {"subsets": len(house_rows), "paper_subsets_matched": paper_matched,
                      "sufficient": sum(r["mixed"] == 0 for r in house_rows),
                      "decodable_sufficient": sum(r["mixed"] == 0 and r["decoded"] == len(house_records)
                                                  for r in house_rows),
                      "selected": house_pick["fields"] if house_pick else [], "selected_bytes": house_pick["bytes"]
                      if house_pick else 0, "decoded": house_pick["decoded"] if house_pick else 0, "reproduced": house_ok},
        "imports": {"subsets": len(import_rows), "direct_importers_witness": by_fields[("direct_importers",)]["first_witness"],
                    "dependents_mixed": by_fields[("dependents",)]["mixed"],
                    "selected": (choose(import_rows, import_records) or {}).get("fields", []), "reproduced": import_ok},
    }
    metrics["search"] = {
        "development_assignments": len(dev_records), "subsets": len(dev_rows or []),
        "exhaustive": dev_rows is not None, "sufficient": len(sufficient),
        "sufficient_but_undecodable": sum(1 for r in sufficient if r["decoded"] != len(dev_records)),
        "selected": pick["fields"] if pick else [], "selected_bytes": pick["bytes"] if pick else 0,
        "decoder": pick["decoder"] if pick else [], "greedy": heuristic,
        "greedy_matches_exhaustive": bool(pick) and heuristic["fields"] == pick["fields"],
    }
    if pick is not None:
        metrics["certificate_sha256"] = digest
        metrics["negative_claims"] = negative
        metrics["subcohorts"] = {
            "offline": {"evidence_type": "deterministic offline", **local},
            "direct_mcp": {"evidence_type": "direct MCP", **routes["direct"]},
            "proxied_mcp": {"evidence_type": "proxied MCP", **routes["proxy"]},
        }
        fresh_arms = local["fresh"]
        lost = fresh_arms["summary"]["correct"] - fresh_arms["compiled"]["correct"]
        saved = fresh_arms["summary"]["payload_bytes"] - fresh_arms["compiled"]["payload_bytes"]
        metrics["decision"] = {"lost_correctness_vs_summary": lost, "payload_bytes_saved_vs_summary": saved,
                               "wire_bytes_saved_vs_summary": {route: r["arms"]["summary"]["response_bytes"]
                                                               - r["arms"]["compiled"]["response_bytes"]
                                                               for route, r in routes.items()}}
        invalid_accepted = sum(negative[n]["accepted"] for n in plan["negative_claims"])
        valid_lost = sum(negative[n]["applied"] - negative[n]["accepted"] for n in plan["valid_variants"])
        transport_ok = all(r["discovery_ok"] and r["failure_count"] == 0
                           and r["faults"]["detected"] == r["faults"]["assigned"] for r in routes.values())
        route_consistent = all(r["arms"][arm]["correct"] == fresh_arms[arm]["correct"]
                               for r in routes.values() for arm in ARMS)
        if invalid_accepted:
            errors.append("an invalid claim was accepted")
        if valid_lost:
            errors.append("a valid variant was rejected")
        if not transport_ok or not route_consistent:
            errors.append("transport delivery or fault detection failed")
    if errors:
        status = "FAIL"
    elif pick is None or metrics["decision"]["lost_correctness_vs_summary"] > 0 or \
            metrics["decision"]["payload_bytes_saved_vs_summary"] <= 0:
        status = "NEGATIVE"
    else:
        status = "PASS"
    metrics["errors"] = errors
    limitations = [
        "All families and tampering cases are self-authored. The fresh family was withheld from the optimizer by code only.",
        "The compiler guarantees nothing outside the enumerated development domain, the registered vocabulary and "
        "decoder rules, and the listed assumptions. A heuristic result is never claimed minimal.",
        "Payload bytes exclude envelopes, certificates, framing and text duplicates. Bytes are not tokens, latency "
        "or credits.",
        "The client cannot detect a dropped zero-total crew from ids and crews alone. Only independent grading "
        "rejects that claim.",
        "Direct and proxied routes are local stdio processes with scripted faults. They are not live Kiro sessions.",
    ]
    if status_reason:
        limitations.append(status_reason)
    if pick is not None and any(v < 0 for v in metrics["decision"]["wire_bytes_saved_vs_summary"].values()):
        limitations.append("The compiled arm used more complete wire bytes than the summary on at least one route, "
                           "because the certificate digest in the metadata outweighs the payload saving.")
    inputs = {"docs/research/kiro-evidence-lab/paper/paper.json": ctx.repo_digest(
        "docs/research/kiro-evidence-lab/paper/paper.json"),
        "run/01-oracle/interface.json": ctx.upstream["01-oracle"].record["files"]["interface.json"]}
    return Outcome(status=status, evidence_type="deterministic offline", metrics=metrics,
                   limitations=limitations, evidence_md=render(metrics, status), files=files,
                   private_files=private_files, inputs=inputs,
                   ledger=[{"family": "workorders", **r} for r in dev_rows or []] +
                          [{"family": "warehouse", **r} for r in house_rows] + [{"family": "imports", **r}
                                                                                for r in import_rows])


def render(metrics, status):
    c = metrics["controls"]
    s = metrics["search"]
    lines = ["", "## Controls", "",
             "Warehouse: %d subsets, %d matched the paper's bytes and collisions, %d sufficient, %d decodable. Selected "
             "%s at %d bytes, decoded %d/81. Imports: direct importers first witness %s, exact dependents mixed classes "
             "%d, selected %s." % (c["warehouse"]["subsets"], c["warehouse"]["paper_subsets_matched"],
                                   c["warehouse"]["sufficient"], c["warehouse"]["decodable_sufficient"],
                                   c["warehouse"]["selected"], c["warehouse"]["selected_bytes"], c["warehouse"]["decoded"],
                                   c["imports"]["direct_importers_witness"], c["imports"]["dependents_mixed"],
                                   c["imports"]["selected"]),
             "", "## Search on development states", "",
             "Exhaustive over %d subsets of the work-order vocabulary on %d development assignments. %d sufficient, %d of "
             "them not decodable by registered rules. Selected %s at %d bytes with decoder %s. Greedy heuristic chose %s "
             "(%s the exhaustive optimum)." % (s["subsets"], s["development_assignments"], s["sufficient"],
                                               s["sufficient_but_undecodable"], s["selected"], s["selected_bytes"],
                                               s["decoder"], s["greedy"]["fields"],
                                               "matches" if s["greedy_matches_exhaustive"] else "differs from")]
    if "subcohorts" in metrics:
        offline, routes = metrics["subcohorts"]["offline"], {"direct": metrics["subcohorts"]["direct_mcp"],
                                                             "proxy": metrics["subcohorts"]["proxied_mcp"]}
        lines += ["", "## Fresh family (withheld from the optimizer)", "",
                  "| Arm | Assigned | Correct | Abstained | Incorrect | Rejected | Payload bytes | Direct wire bytes | "
                  "Proxied wire bytes |", "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for arm, cell in offline["fresh"].items():
            lines.append("| %s | %d | %d | %d | %d | %d | %d | %d | %d |" % (
                arm, cell["assigned"], cell["correct"], cell["abstained"], cell["incorrect"], cell["rejected"],
                cell["payload_bytes"], routes["direct"]["arms"][arm]["response_bytes"],
                routes["proxy"]["arms"][arm]["response_bytes"]))
        d = metrics["decision"]
        lines += ["", "Lost correctness versus summary: %d. Payload bytes saved: %d. Complete wire bytes saved: %s." % (
            d["lost_correctness_vs_summary"], d["payload_bytes_saved_vs_summary"], d["wire_bytes_saved_vs_summary"])]
        for route, r in routes.items():
            lines.append("Route %s: setup %d round trips and %d notification (%d bytes sent, %d received), discovery "
                         "matched %s, faults detected %d/%d, delivery failures %d." % (
                             route, r["setup"]["round_trips"], r["setup"]["notifications"], r["setup"]["bytes_sent"],
                             r["setup"]["bytes_received"], r["discovery_ok"], r["faults"]["detected"],
                             r["faults"]["assigned"], r["failure_count"]))
        lines += ["", "## Claims", "", "| Claim | Applied | Accepted | Server | Receiver | Decoder | Grader |",
                  "|---|---:|---:|---:|---:|---:|---:|"]
        for name, cell in metrics["negative_claims"].items():
            lines.append("| %s | %d | %d | %d | %d | %d | %d |" % (
                name, cell["applied"], cell["accepted"], cell["rejected_by_server"], cell["rejected_by_receiver"],
                cell["rejected_by_decoder"], cell["rejected_by_grader"]))
    if metrics["errors"]:
        lines += ["", "## Failed checks", ""] + ["- %s" % e for e in metrics["errors"]]
    lines += ["", "Status %s. Artifacts: `decoder.json`, `schema.json`, `counterexamples.json`, "
              "`negative-witnesses.json`." % status]
    return "\n".join(lines) + "\n"
