"""Stage 03: premise-checked selective expansion with server-owned expiring handles.

The warehouse server owns locations, declared unit constraints, data revisions
and handles. The premise-checked reader uses the historical parity interval
only after verifying the grouping revision and units constraint it learned on
development states, and only for a server version whose grouping revision was
observed to change when a shelf moved. Every other case requests a fresh full
summary or abstains. The historical selective reader is kept as a negative
control and never deployed.
"""

import copy
import itertools
import re
from collections import Counter, defaultdict
from pathlib import Path

from benchmark.evidence.view_audit import key

from .canonical import EvidenceError, dumps, loads, value_digest
from .families import Case, warehouse_rows
from .mcp import Session, initialize, proxy_command, server_command
from .oracle import WarehouseOracle
from .stage import Outcome
from .synthesis import Rejected, receive

QUERY = {"contract": "warehouse-ready-v1"}
PRINCIPAL = ("stock.read",)
TOOLS = ("summary", "compiled", "start", "page", "expand")
START_ARMS = ("fixed_expansion", "selective_original", "premise_checked")
CERTIFICATE = {"synthesis_version": "lab-synthesis-v1", "contract": "warehouse-ready-v1", "fields": ["east", "ids", "west"],
               "decoder": [["ids", "ids"], ["zones", "east_west_positive"]],
               "assumptions": {"east_west_positive": "every ready quantity is positive and only east and west exist"}}
HANDLE = re.compile(r"[0-9a-f]{64}")


# ---------------------------------------------------------------- tasks

def _task(rows, units=(1, 2), **extra):
    return {"rows": rows, "revision": "d-" + value_digest(rows)[:16], "units": list(units), **extra}


def original_states():
    return [list(values) for values in itertools.product(range(3), repeat=4)]


def moved_rows(values, index):
    rows = warehouse_rows(values)
    rows[index]["zone"] = "west" if rows[index]["zone"] == "east" else "east"
    return rows


def parity_interval(ids, total):
    east = sum(int(i) % 2 == 0 for i in ids)
    west = len(ids) - east
    return max(east, total - 2 * west), min(2 * east, total - west)


def task_sets():
    base = original_states()
    moves = [moved_rows(v, i) for v in base for i in range(4) if v[i] > 0]
    sets = {"original": [_task(warehouse_rows(v)) for v in base], "moves": [_task(r) for r in moves],
            "invisible_moves": [_task(r) for r in moves], "unavailable_fallback": [_task(r) for r in moves]}
    zero = []
    for values in base:
        for i in range(4):
            if values[i] == 0:
                rows = warehouse_rows(values)
                rows[i]["ready"] = True
                zero.append(_task(rows, (0, 2)))
    sets["zero_units"] = zero
    north = []
    for values in base:
        if values[3] > 0:
            rows = warehouse_rows(values)
            rows[3]["zone"] = "north"
            north.append(_task(rows))
    sets["new_zones"] = north
    sets["out_of_range"] = [_task(warehouse_rows([3] + v[1:]), (1, 3)) for v in base if v[0] == 0]
    sets["repeated_cursors"] = [_task(warehouse_rows(v), repeat_cursor=True) for v in base
                                if sum(x > 0 for x in v) >= 3]
    ambiguous = []
    for values in base:
        ids = [str(i) for i in range(4) if values[i] > 0]
        lo, hi = parity_interval(ids, sum(values))
        if lo != hi:
            after = [((values[0] % 2) + 1) if values[0] else 1] + values[1:]
            ambiguous.append(_task(warehouse_rows(values), after=_task(warehouse_rows(after))))
    sets["mixed_snapshots"] = ambiguous
    sets["contradictory"] = [_task(warehouse_rows(v), contradictory=True) for v in base]
    return sets


SERVERS = {
    "honest": {"version_grouping": True, "enforce_stale": True, "page_size": 4, "summary": True},
    "invisible": {"version_grouping": False, "enforce_stale": True, "page_size": 4, "summary": True},
    "paged": {"version_grouping": True, "enforce_stale": True, "page_size": 2, "summary": True},
    "unenforced": {"version_grouping": True, "enforce_stale": False, "page_size": 4, "summary": True},
    "no_summary": {"version_grouping": True, "enforce_stale": True, "page_size": 4, "summary": False},
    "contradictory": {"version_grouping": True, "enforce_stale": True, "page_size": 4, "summary": True},
}


def probe_tasks():
    ones = [1, 1, 1, 1]
    return [_task(warehouse_rows(ones))] + [_task(moved_rows(ones, i)) for i in range(4)]


# ---------------------------------------------------------------- server

class McpHandler:
    """Server side for `python3 -m benchmark.lab.mcp` with handler `expansion`."""

    def __init__(self, config):
        data = config["data"]
        self.tasks = copy.deepcopy(data["tasks"])
        self.variant = data["variant"]
        self.principal = set(data["principal"])
        self.revoked = set(data.get("revoke_after_start", []))
        self.expiry = data["handle_expiry_calls"]
        self.current = {i: t for i, t in enumerate(self.tasks)}
        self.handles, self.clock, self.first = {}, 0, set()

    def _grouping(self, task):
        if not self.variant["version_grouping"]:
            return "locations-static"
        return value_digest(sorted([r["id"], r["zone"]] for r in task["rows"]))

    def _meta(self, tool, task, status="ok", **extra):
        return {"tool": tool, "contract": QUERY["contract"], "data_revision": task["revision"],
                "grouping_revision": self._grouping(task), "units_constraint": task["units"], "status": status,
                **extra}

    def _result(self, env, fixture):
        result = {"content": [{"type": "text", "text": key(env)}], "structuredContent": env}
        if self.tasks[fixture].get("contradictory") and fixture not in self.first:
            result["content"][0]["text"] = key(dict(env, data_revision="conflicting"))
        self.first.add(fixture)
        return result

    def _handle(self, arguments, fixture, task):
        token = arguments.get("handle")
        if type(token) is not str or not HANDLE.fullmatch(token):
            return None, "malformed_receipt"
        binding = self.handles.get(token)
        if binding is None:
            return None, "unknown_handle"
        if binding["session"] != arguments.get("session"):
            return None, "other_session"
        if binding["fixture"] != fixture or binding["query"] != arguments.get("query", binding["query"]):
            return None, "scope_change"
        if self.clock - binding["issued"] > self.expiry:
            return None, "expired"
        if fixture in self.revoked:
            return None, "permission_revoked"
        if self.variant["enforce_stale"] and binding["data_revision"] != task["revision"]:
            return None, "stale_snapshot"
        return binding, None

    def call(self, name, arguments):
        self.clock += 1
        tool = name.split("_", 1)[1]
        fixture = arguments["fixture"]
        if type(fixture) is not int or tool not in TOOLS or type(arguments.get("session")) is not str:
            raise ValueError("bad call")
        task = self.current[fixture]
        rows = task["rows"]
        ready = [r for r in rows if r["ready"]]
        ids = sorted(r["id"] for r in ready)
        zones = {}
        for r in ready:
            zones[r["zone"]] = zones.get(r["zone"], 0) + r["units"]
        if not self.principal & set(PRINCIPAL):
            return self._result(self._meta(tool, task, "error", error="unauthorized"), fixture)
        if tool == "summary":
            if not self.variant["summary"]:
                return {"content": [{"type": "text", "text": "summary unavailable"}], "isError": True}
            return self._result(self._meta(tool, task, coverage="complete", payload={"ids": ids, "zones": zones}),
                                fixture)
        if tool == "compiled":
            if any(r["units"] < 1 for r in ready) or set(zones) - {"east", "west"}:
                return self._result(self._meta(tool, task, "error", error="certificate_expired"), fixture)
            return self._result(self._meta(tool, task, coverage="complete", certificate=value_digest(CERTIFICATE),
                                           payload={"east": zones.get("east", 0), "ids": ids,
                                                    "west": zones.get("west", 0)}), fixture)
        if tool == "start":
            if arguments.get("query") != QUERY:
                return self._result(self._meta(tool, task, "error", error="out_of_scope"), fixture)
            size = self.variant["page_size"]
            token = value_digest([arguments["session"], fixture, task["revision"], self.clock])
            self.handles[token] = {"session": arguments["session"], "fixture": fixture, "query": QUERY,
                                   "data_revision": task["revision"], "grouping_revision": self._grouping(task),
                                   "claims": ["east"], "schema": "warehouse-start-v1", "rule": "parity-interval-v1",
                                   "issued": self.clock, "pages": {"c1": ids[size:]} if len(ids) > size else {}}
            env = self._meta(tool, task, coverage="partial" if len(ids) > size else "complete",
                             next="c1" if len(ids) > size else None, handle=token, claims=["east"],
                             expires_after_calls=self.expiry,
                             payload={"ids": ids[:size], "total": sum(zones.values())})
            if self.tasks[fixture].get("after"):
                self.current[fixture] = self.tasks[fixture]["after"]
            return self._result(env, fixture)
        binding, error = self._handle(arguments, fixture, task)
        if error:
            return self._result(self._meta(tool, task, "error", error=error), fixture)
        if tool == "page":
            cursor = arguments.get("cursor")
            if cursor not in binding["pages"]:
                return self._result(self._meta(tool, task, "error", error="unknown_cursor"), fixture)
            repeat = self.tasks[fixture].get("repeat_cursor")
            return self._result(self._meta(tool, task, next=cursor if repeat else None,
                                           payload={"ids": binding["pages"][cursor]}), fixture)
        if arguments.get("claim") not in binding["claims"]:
            return self._result(self._meta(tool, task, "error", error="unbound_claim"), fixture)
        return self._result(self._meta(tool, task, payload={"east": zones.get("east", 0)}), fixture)


# ---------------------------------------------------------------- client and policies

class Client:
    def __init__(self, session, prefix):
        self.session, self.prefix = session, prefix
        self.calls = self.request_bytes = self.response_bytes = 0
        self.by_tool = Counter()

    def call(self, tool, arguments):
        reply = self.session.request("tools/call", {"name": self.prefix + "warehouse_" + tool, "arguments": arguments})
        self.calls += 1
        self.request_bytes += reply.request_bytes
        self.response_bytes += reply.response_bytes
        self.by_tool["bytes_%s" % tool] += reply.request_bytes + reply.response_bytes
        self.by_tool["calls_%s" % tool] += 1
        if reply.error:
            raise Rejected("rpc_error")
        env = receive(reply.result)
        if (type(env.get("data_revision")) is not str or env.get("status") not in ("ok", "error")
                or env.get("contract") != QUERY["contract"]):
            raise Rejected("malformed")
        return env


def _zones(east, total):
    return {zone: value for zone, value in (("east", east), ("west", total - east)) if value}


def _claim(decision, ids, zones, revision, reason):
    return {"decision": decision, "claim": {"ids": ids, "zones": zones}, "revision": revision, "reason": reason}


def _abstain(reason):
    return {"decision": "abstain", "claim": None, "revision": None, "reason": reason}


def _collect(client, base, env, ceiling, careful):
    ids, cursor, seen = list(env["payload"]["ids"]), env.get("next"), set()
    while cursor is not None:
        if client.calls >= ceiling or (careful and cursor in seen):
            return None, "cursor did not progress before the call ceiling"
        seen.add(cursor)
        page = client.call("page", dict(base, handle=env["handle"], cursor=cursor))
        if page["status"] != "ok" or (careful and page["data_revision"] != env["data_revision"]):
            return None, "page refused or from another revision"
        ids += page["payload"]["ids"]
        cursor = page.get("next")
    if careful and ids != sorted(set(ids)):
        return None, "pages repeated or reordered identities"
    return ids, None


def plain(client, base, premise, ceiling):
    try:
        env = client.call("summary", base)
    except Rejected as exc:
        return _abstain("summary rejected: %s" % exc.reason)
    if env["status"] != "ok" or env.get("coverage") != "complete":
        return _abstain("summary refused")
    return _claim("summary", env["payload"]["ids"], env["payload"]["zones"], env["data_revision"], "one exact call")


def compiled(client, base, premise, ceiling):
    try:
        env = client.call("compiled", base)
    except Rejected as exc:
        return _abstain("compiled rejected: %s" % exc.reason)
    if env["status"] != "ok" or env.get("certificate") != value_digest(CERTIFICATE):
        return _abstain("compiled refused: %s" % env.get("error", "certificate"))
    p = env["payload"]
    return _claim("compiled", p["ids"], {z: v for z, v in (("east", p["east"]), ("west", p["west"])) if v},
                  env["data_revision"], "one compiled call")


def _start(client, base, ceiling, careful):
    env = client.call("start", dict(base, query=QUERY))
    if env["status"] != "ok":
        return env, None, "start refused: %s" % env.get("error")
    ids, problem = _collect(client, base, env, ceiling, careful)
    return env, ids, problem


def fixed_expansion(client, base, premise, ceiling):
    try:
        env, ids, problem = _start(client, base, ceiling, careful=False)
        if problem:
            return _abstain(problem)
        exp = client.call("expand", dict(base, handle=env["handle"], claim="east", query=QUERY))
    except Rejected as exc:
        return _abstain("rejected: %s" % exc.reason)
    if exp["status"] != "ok":
        return _abstain("expansion refused: %s" % exp.get("error"))
    return _claim("expand", ids, _zones(exp["payload"]["east"], env["payload"]["total"]), env["data_revision"],
                  "fixed expansion")


def selective_original(client, base, premise, ceiling):
    try:
        env, ids, problem = _start(client, base, ceiling, careful=False)
        if problem:
            return _abstain(problem)
        total = env["payload"]["total"]
        lo, hi = parity_interval(ids, total)
        if lo == hi:
            return _claim("stop", ids, _zones(lo, total), env["data_revision"], "historical interval determined")
        exp = client.call("expand", dict(base, handle=env["handle"], claim="east", query=QUERY))
    except Rejected as exc:
        return _abstain("rejected: %s" % exc.reason)
    if exp["status"] != "ok":
        return _abstain("expansion refused: %s" % exp.get("error"))
    return _claim("expand", ids, _zones(exp["payload"]["east"], total), env["data_revision"], "historical expansion")


def _fallback(client, base, reason):
    result = plain(client, base, None, None)
    if result["decision"] == "abstain":
        return _abstain("%s; fallback unavailable" % reason)
    return dict(result, decision="fallback", reason=reason)


def premise_checked(client, base, premise, ceiling):
    try:
        env, ids, problem = _start(client, base, ceiling - 1, careful=True)
    except Rejected as exc:
        return _fallback(client, base, "start rejected: %s" % exc.reason)
    if problem:
        return _fallback(client, base, problem)
    if not (premise["probe_safe"] and env["grouping_revision"] == premise["grouping_revision"]
            and env["units_constraint"] == premise["units_constraint"]):
        return _fallback(client, base, "premise changed or unverifiable")
    total = env["payload"]["total"]
    lo, hi = parity_interval(ids, total)
    if lo == hi:
        return _claim("stop", ids, _zones(lo, total), env["data_revision"], "interval determined under verified premise")
    try:
        exp = client.call("expand", dict(base, handle=env["handle"], claim=premise["expand_claim"], query=QUERY))
    except Rejected as exc:
        return _fallback(client, base, "expansion rejected: %s" % exc.reason)
    if exp["status"] != "ok":
        return _fallback(client, base, "expansion refused: %s" % exp.get("error"))
    if exp["data_revision"] != env["data_revision"] or exp["grouping_revision"] != env["grouping_revision"]:
        return _fallback(client, base, "expansion from another revision, never merged")
    east = exp["payload"]["east"]
    if type(east) is not int or not lo <= east <= hi:
        return _fallback(client, base, "expansion outside the feasible interval")
    return _claim("expand", ids, _zones(east, total), env["data_revision"], "one unresolved claim expanded")


POLICIES = {"plain": plain, "compiled": compiled, "fixed_expansion": fixed_expansion,
            "selective_original": selective_original, "premise_checked": premise_checked}


def compile_rules(states):
    """On development states, check that the east sum separates every pair of answers sharing a first view."""
    classes = defaultdict(dict)
    for values in states:
        rows = warehouse_rows(values)
        ids = tuple(sorted(r["id"] for r in rows if r["ready"]))
        answer = WarehouseOracle().answer(Case("warehouse", "lab", 0, {"delivery": {"rows": rows}}))
        east = sum(r["units"] for r in rows if r["ready"] and r["zone"] == "east")
        classes[(ids, sum(values))].setdefault(key(answer), set()).add(east)
    ambiguous = {k: v for k, v in classes.items() if len(v) > 1}
    separated = 0
    for answers in ambiguous.values():
        values = [east for easts in answers.values() for east in easts]
        separated += len(values) == len(set(values)) and all(len(e) == 1 for e in answers.values())
    return {"ambiguous_classes": len(ambiguous), "separated_by_east": separated,
            "expand_claim": "east" if separated == len(ambiguous) else "summary",
            "tie_rule": "lowest measured response size, then name", "depth": 1}


def probe(client, start_fixture, rules):
    """Premise probe: every single-shelf move must change the advertised grouping revision."""
    revisions = []
    for offset in range(5):
        env = client.call("start", {"fixture": start_fixture + offset, "session": "probe-%d" % offset, "query": QUERY})
        revisions.append((env["grouping_revision"], env["units_constraint"]))
    safe = all(revisions[0][0] != r[0] for r in revisions[1:])
    return {"probe_safe": safe, "grouping_revision": revisions[0][0], "units_constraint": revisions[0][1],
            "expand_claim": rules["expand_claim"]}


# ---------------------------------------------------------------- evaluation

def grade(task, claim, revision):
    states = {task["revision"]: task["rows"]}
    if task.get("after"):
        states[task["after"]["revision"]] = task["after"]["rows"]
    if revision not in states:
        return False
    required = WarehouseOracle().answer(Case("warehouse", "lab", 0, {"delivery": {"rows": states[revision]}}))
    return key(claim) == key(required)


def run_set(name, tasks, server, route, directory, repo_root, env, plan, rules):
    config = {"server": {"name": "lab-expansion-%s" % server, "version": "lab-expansion-v1-%s" % server},
              "handler": "expansion", "tools": [tool_definition(t) for t in TOOLS],
              "data": {"tasks": tasks + probe_tasks(), "variant": SERVERS[server], "principal": list(PRINCIPAL),
                       "handle_expiry_calls": plan["handle_expiry_calls"]}}
    path = Path(directory) / ("%s-%s.json" % (name, route))
    path.write_bytes(dumps(config))
    command, prefix = server_command(path), ""
    if route == "proxy":
        command, prefix = proxy_command(command, directory, repo_root)
    session = Session(command, cwd=repo_root, env=env, stderr_path=Path(directory) / ("%s-%s.stderr" % (name, route)))
    results, ledger = {}, []
    try:
        _, setup = initialize(session)
        prober = Client(session, prefix)
        premise = probe(prober, len(tasks), rules)
        setup = dict(setup, probe_calls=prober.calls, probe_bytes=prober.request_bytes + prober.response_bytes)
        for arm in plan["arms"]:
            cell = Counter()
            for index, task in enumerate(tasks):
                client = Client(session, prefix)
                base = {"fixture": index, "session": "%s-%s-%d" % (arm, name, index)}
                outcome = POLICIES[arm](client, base, premise, plan["call_ceiling"])
                cell["assigned"] += 1
                cell["calls"] += client.calls
                cell["request_bytes"] += client.request_bytes
                cell["response_bytes"] += client.response_bytes
                cell["decision_%s" % outcome["decision"]] += 1
                cell["over_ceiling"] += client.calls > plan["call_ceiling"]
                cell.update(client.by_tool)
                if outcome["claim"] is None:
                    cell["abstained"] += 1
                    verdict = "abstained"
                else:
                    cell["verified"] += 1
                    ok = grade(task, outcome["claim"], outcome["revision"])
                    cell["accepted" if ok else "erroneous"] += 1
                    if outcome["decision"] == "stop":
                        cell["early_stops"] += 1
                        cell["early_errors"] += not ok
                    verdict = "correct" if ok else "incorrect"
                ledger.append({"set": name, "route": route, "arm": arm, "task": index, "decision": outcome["decision"],
                               "reason": outcome["reason"], "verdict": verdict, "calls": client.calls})
            # A fresh server per arm would hide cross-arm state. Restart for the next arm instead.
            results[arm] = dict(cell)
            session.close()
            session = Session(command, cwd=repo_root, env=env,
                              stderr_path=Path(directory) / ("%s-%s.stderr" % (name, route)))
            initialize(session)
    finally:
        session.close()
        path.unlink()
    return {"setup": setup, "premise": premise, "arms": results}, ledger


def handle_controls(directory, repo_root, env, plan):
    ones = original_states()[40]
    moving = _task(warehouse_rows(ones), after=_task(moved_rows(ones, 0)))
    tasks = [_task(warehouse_rows(ones)), moving, _task(warehouse_rows(ones))]
    config = {"server": {"name": "lab-expansion-controls", "version": "lab-expansion-v1-controls"},
              "handler": "expansion", "tools": [tool_definition(t) for t in TOOLS],
              "data": {"tasks": tasks, "variant": SERVERS["honest"], "principal": list(PRINCIPAL),
                       "handle_expiry_calls": plan["handle_expiry_calls"], "revoke_after_start": [2]}}
    path = Path(directory) / "controls.json"
    path.write_bytes(dumps(config))
    session = Session(server_command(path), cwd=repo_root, env=env, stderr_path=Path(directory) / "controls.stderr")
    out = {}
    try:
        initialize(session)
        client = Client(session, "")

        def started(fixture, session_id="s"):
            return client.call("start", {"fixture": fixture, "session": session_id, "query": QUERY})["handle"]

        def expand(fixture, handle, session_id="s", claim="east", query=QUERY):
            return client.call("expand", {"fixture": fixture, "session": session_id, "handle": handle, "claim": claim,
                                          "query": query}).get("error")

        out["scope_change"] = expand(0, started(0), query={"contract": "warehouse-ready-v2"})
        out["other_session"] = expand(0, started(0), session_id="t")
        out["stale_snapshot"] = expand(1, started(1))
        out["malformed_receipt"] = expand(0, "not-a-handle")
        token = started(0)
        for _ in range(plan["handle_expiry_calls"] + 1):
            client.call("summary", {"fixture": 0, "session": "s"})
        out["expired"] = expand(0, token)
        out["permission_revoked"] = expand(2, started(2))
        out["unbound_claim"] = expand(0, started(0), claim="west")
        out["valid_control"] = expand(0, started(0)) or "accepted"
    finally:
        session.close()
        path.unlink()
    return out


def tool_definition(tool):
    return {"name": "warehouse_%s" % tool, "description": "Synthetic warehouse %s tool for offline lab tests" % tool,
            "inputSchema": {"type": "object", "required": ["fixture", "session"], "properties": {
                "fixture": {"type": "integer", "minimum": 0}, "session": {"type": "string"},
                "query": {"type": "object"}, "handle": {"type": "string"}, "cursor": {"type": "string"},
                "claim": {"type": "string"}}},
            "annotations": {"readOnlyHint": True}}


def historical(states):
    """The unchanged historical reader on the paper's 81 states and 216 moves (payload-level replay)."""
    stops = expansions = 0
    for values in states:
        ids = [str(i) for i in range(4) if values[i] > 0]
        lo, hi = parity_interval(ids, sum(values))
        stops += lo == hi
        expansions += lo != hi
    errors = 0
    for values in states:
        for index in range(4):
            if values[index] > 0:
                rows = moved_rows(values, index)
                ids = sorted(r["id"] for r in rows if r["ready"])
                total = sum(r["units"] for r in rows if r["ready"])
                lo, hi = parity_interval(ids, total)
                if lo == hi:
                    required = WarehouseOracle().answer(Case("warehouse", "lab", 0, {"delivery": {"rows": rows}}))
                    errors += key({"ids": ids, "zones": _zones(lo, total)}) != key(required)
    return {"early_stops": stops, "expansions": expansions, "moves_early_errors": errors}


def execute(ctx):
    plan = ctx.plan_parameters()
    if loads_status(ctx, "02-synthesis") != "PASS":
        raise EvidenceError("Stage 02 must PASS before expansion")
    sets = task_sets()
    errors = []
    for name, spec in plan["task_sets"].items():
        if len(sets[name]) != spec["tasks"]:
            errors.append("task set %s has %d tasks, plan froze %d" % (name, len(sets[name]), spec["tasks"]))
    rules = compile_rules(original_states())
    history = historical(original_states())
    expected = plan["historical_expectations"]
    if (history["early_stops"], history["expansions"], history["moves_early_errors"]) != (
            expected["original_early_stops"], expected["original_expansions"], expected["moves_early_errors"]):
        errors.append("historical control did not reproduce")
    directory = ctx.private_dir / "mcp"
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    env = ctx.clean_env()
    results, ledger = {}, []
    for route in plan["routes"]:
        for name, spec in plan["task_sets"].items():
            outcome, rows = run_set(name, sets[name], spec["server"], route, directory, ctx.repo_root, env, plan, rules)
            results.setdefault(route, {})[name] = outcome
            ledger.extend(rows)
    controls = handle_controls(directory, ctx.repo_root, env, plan)
    refused = {name: controls[name] for name in plan["handle_controls"]}
    if not all(refused.values()) or controls["valid_control"] != "accepted":
        errors.append("a handle control was not refused or the valid control failed")

    def arm(route, name, which):
        return results[route][name]["arms"][which]

    safety = all(arm(r, n, "premise_checked").get("erroneous", 0) == 0
                 and arm(r, n, "premise_checked").get("accepted", 0) >= arm(r, n, "plain").get("accepted", 0)
                 for r in plan["routes"] for n in plan["task_sets"])
    protocol_history = all(arm(r, "original", "selective_original").get("early_stops", 0) == 35
                           and arm(r, "original", "selective_original").get("decision_expand", 0) == 46
                           and arm(r, "moves", "selective_original").get("early_errors", 0) == 72
                           for r in plan["routes"])
    if not protocol_history:
        errors.append("historical arm did not reproduce over the protocol")
    bytes_of = lambda r, n, a: arm(r, n, a).get("request_bytes", 0) + arm(r, n, a).get("response_bytes", 0)  # noqa: E731
    cheaper = all(bytes_of(r, n, "premise_checked") < bytes_of(r, n, "plain") for r in plan["routes"]
                  for n in ("original", "moves"))
    ceiling = all(arm(r, n, "premise_checked").get("over_ceiling", 0) == 0 for r in plan["routes"]
                  for n in plan["task_sets"])
    break_even = {}
    for route in plan["routes"]:
        cell = arm(route, "original", "premise_checked")
        expansions = cell.get("calls_expand", 0)
        without = bytes_of(route, "original", "premise_checked") - cell.get("bytes_expand", 0)
        plain_bytes = bytes_of(route, "original", "plain")
        break_even[route] = {
            "plain_bytes": plain_bytes, "premise_checked_bytes": bytes_of(route, "original", "premise_checked"),
            "start_bytes_without_expansions": without, "expansions": expansions,
            "measured_bytes_per_expansion": cell.get("bytes_expand", 0) // expansions if expansions else 0,
            "break_even_bytes_per_expansion": (plain_bytes - without) // expansions if expansions else 0,
        }
    if errors or not safety:
        status = "FAIL"
        if not safety:
            errors.append("premise-checked safety gate failed")
    elif cheaper and ceiling:
        status = "PASS"
    else:
        status = "NEGATIVE"
    confusion = {route: {name: {a: {k: v for k, v in results[route][name]["arms"][a].items()
                                    if k.startswith("decision_") or k in ("accepted", "erroneous", "abstained")}
                                for a in plan["arms"]} for name in plan["task_sets"]} for route in plan["routes"]}
    metrics = {
        "historical_payload_replay": history, "compiled_rules": rules, "handle_controls": controls,
        "gates": {"safety_ok": safety, "historical_protocol_ok": protocol_history, "cheaper_than_plain": cheaper,
                  "within_ceiling": ceiling},
        "subcohorts": {route: {"evidence_type": "direct MCP" if route == "direct" else "proxied MCP",
                               "sets": results[route]} for route in plan["routes"]},
        "confusion": confusion, "break_even": break_even, "errors": errors,
        "latency": None, "missing_reasons": {"latency": "local stdio timing is unrepresentative and was not measured"},
    }
    limitations = [
        "All task sets, server variants and faults are self-authored and scripted. They test mechanics, not a model.",
        "The premise probe can only detect grouping changes it exercises. A server that versions nothing it probes "
        "would pass unnoticed.",
        "Correctness is graded against the snapshot each claim names. A claim about an older snapshot is only "
        "correct for that snapshot.",
        "Bytes count complete JSON-RPC lines for task calls. Setup and probe calls are reported separately. Bytes are "
        "not tokens, latency or credits.",
    ]
    if status == "NEGATIVE":
        limitations.append("The premise-checked reader was safe but did not use fewer bytes than the plain summary.")
    return Outcome(status=status, evidence_type="direct MCP", metrics=metrics, limitations=limitations,
                   evidence_md=render(metrics, plan, status), ledger=ledger,
                   files={"break-even.json": dumps(break_even)})


def loads_status(ctx, stage):
    return loads(ctx.upstream_file(stage, "summary.json"))["status"]


def render(metrics, plan, status):
    h = metrics["historical_payload_replay"]
    lines = ["", "## Historical control", "",
             "Payload replay: %d early stops and %d expansions on the 81 original states, %d erroneous early stops on "
             "the 216 moves." % (h["early_stops"], h["expansions"], h["moves_early_errors"]),
             "Compiled ambiguity rule: %(ambiguous_classes)d ambiguous classes, %(separated_by_east)d separated by the "
             "east sum, expansion claim `%(expand_claim)s`, depth %(depth)d." % metrics["compiled_rules"],
             "", "## Outcomes by task set (direct route)", "",
             "| Set | Arm | Assigned | Accepted | Erroneous | Abstained | Stops | Expands | Fallbacks | Calls | Bytes |",
             "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    sets = metrics["subcohorts"]["direct"]["sets"]
    for name in plan["task_sets"]:
        for arm in plan["arms"]:
            c = sets[name]["arms"][arm]
            lines.append("| %s | %s | %d | %d | %d | %d | %d | %d | %d | %d | %d |" % (
                name, arm, c.get("assigned", 0), c.get("accepted", 0), c.get("erroneous", 0), c.get("abstained", 0),
                c.get("decision_stop", 0), c.get("decision_expand", 0), c.get("decision_fallback", 0),
                c.get("calls", 0), c.get("request_bytes", 0) + c.get("response_bytes", 0)))
    proxy = metrics["subcohorts"]["proxy"]["sets"]
    lines += ["", "Proxied route totals (bytes) for original and moves: " + ", ".join(
        "%s %s %d" % (n, a, proxy[n]["arms"][a].get("request_bytes", 0) + proxy[n]["arms"][a].get("response_bytes", 0))
        for n in ("original", "moves") for a in plan["arms"]) + "."]
    premises = {n: s["premise"]["probe_safe"] for n, s in sets.items()}
    lines += ["", "## Premise probe and handles", "",
              "Probe marked the shortcut safe per server: %s." % ", ".join("%s %s" % i for i in sorted(premises.items())),
              "Handle controls (server refusal codes): %s." % ", ".join(
                  "%s %s" % i for i in sorted(metrics["handle_controls"].items())),
              "", "## Gates", "", "Status %s. %s." % (status, ", ".join("%s %s" % i for i in metrics["gates"].items())),
              "Break-even inputs on the original set (direct): %s." % metrics["break_even"]]
    if metrics["errors"]:
        lines += ["", "## Failed checks", ""] + ["- %s" % e for e in metrics["errors"]]
    return "\n".join(lines) + "\n"
