"""Self-authored, exhaustive synthetic Python import workload.

A graph index is only a fixture selector. It cannot be an observation. Compare
the returned view alone, excluding request IDs, input selectors and routing.
Each valid case also has two separately scored transport negative controls.
"""

import ast
from collections import Counter, defaultdict
from itertools import combinations
import json
import os
from pathlib import Path
import sys
import tempfile

from benchmark.evidence.view_audit import audit, key
from benchmark.evidence.views import JsonRpcSession, initialize_session, mcp_result


MODULES = ("m0", "m1", "m2", "m3")
EDGES = tuple((later, earlier) for earlier, later in combinations(MODULES, 2))
MASKS = range(1 << len(EDGES))
LOSS_EXPECTED = {"direct_importers": True, "edge_count": True, "graph": False, "dependents": False}
ROUTES = ("direct", "proxy")
MODES = ("valid", "tool_error", "text_conflict")


def workload(mask):
    """Generate only literal top-level imports. No dynamic loading or execution."""
    edges = {edge for i, edge in enumerate(EDGES) if mask & (1 << i)}
    sources = {name: "".join(f"import {dst}\n" for src, dst in sorted(edges) if src == name)
               for name in MODULES}
    # Oracle: a path starting at m0 in the reverse graph has strictly
    # increasing indices. Enumerate every nonempty choice of later modules.
    reachable = set()
    for length in range(1, len(MODULES)):
        for path in combinations(MODULES[1:], length):
            if all((src, dst) in edges for src, dst in zip(path, MODULES[:1] + path)):
                reachable.add(path[-1])
    return sources, sorted(reachable)


def ast_views(sources):
    """Traverse reverse adjacency built only from Python syntax trees."""
    imports = {name: sorted(alias.name for node in ast.parse(code).body
                            if isinstance(node, ast.Import) for alias in node.names)
               for name, code in sources.items()}
    reverse = defaultdict(set)
    for name, targets in imports.items():
        for target in targets:
            reverse[target].add(name)
    pending = list(reverse["m0"])
    seen = set()
    while pending:
        node = pending.pop()
        if node not in seen:
            seen.add(node)
            pending.extend(reverse[node])
    return {"direct_importers": sorted(reverse["m0"]),
            "edge_count": sum(map(len, imports.values())),
            "graph": imports, "dependents": sorted(seen)}


def definition(name):
    kind = {"edge_count": "integer", "graph": "object"}.get(name, "array")
    return {
        "name": name,
        "description": "Synthetic static import fixture for testing " + name,
        "inputSchema": {"type": "object", "required": ["mask", "mode"], "properties": {
            "mask": {"type": "integer", "minimum": 0, "maximum": len(MASKS) - 1},
            "mode": {"type": "string", "enum": list(MODES)},
        }},
        "outputSchema": {"type": "object", "required": ["value"],
                         "properties": {"value": {"type": kind}}, "additionalProperties": False},
        "annotations": {"readOnlyHint": True},
    }


def serve():
    """Local MCP fixture. Only the deterministic view goes in a result."""
    cache = {mask: ast_views(workload(mask)[0]) for mask in MASKS}
    for line in sys.stdin:
        request = json.loads(line)
        if "id" not in request:
            continue
        reply = {"jsonrpc": "2.0", "id": request["id"]}
        method = request["method"]
        if method == "initialize":
            reply["result"] = {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}},
                               "serverInfo": {"name": "static-import-fixture", "version": "1"}}
        elif method == "tools/list":
            reply["result"] = {"tools": [definition(name) for name in LOSS_EXPECTED]}
        elif method == "tools/call":
            name = request["params"]["name"]
            args = request["params"]["arguments"]
            result = mcp_result({"value": cache[args["mask"]][name]})
            if args["mode"] == "tool_error":
                result["isError"] = True
            elif args["mode"] == "text_conflict":
                # Flipping the m1 -> m0 edge changes all four views.
                alternative = cache[args["mask"] ^ 1][name]
                result["content"][0]["text"] = key({"value": alternative})
            reply["result"] = result
        else:
            reply["error"] = {"code": -32601, "message": "Unknown method"}
        print(json.dumps(reply), flush=True)


def receive(result):
    """Check the actual MCP delivery without consulting the oracle or fault label."""
    if result.get("isError", False) is not False:
        return "tool_error", None
    obj = result["structuredContent"]
    if result["content"] != [{"type": "text", "text": key(obj)}]:
        return "text_conflict", None
    if set(obj) != {"value"}:
        raise ValueError("unrecognized projection")
    return "valid", obj["value"]


def score(records):
    """No projection can pass on a subset left after dropping failed calls."""
    result = {"assigned": len(MASKS), "observed": len(records), "complete": len(records) == len(MASKS)}
    if not result["complete"]:
        return result
    grouped = defaultdict(Counter)
    for value, answer in records:
        grouped[key(value)][key(answer)] += 1
    checked = audit(records)
    result.update(
        distinct_views=checked.distinct_views,
        ambiguous_views=len(checked.witnesses),
        first_witness=list(checked.witnesses[0]) if checked.witnesses else None,
        forced=sum(sum(counts.values()) for counts in grouped.values() if len(counts) == 1),
        optimal_correct=sum(max(counts.values()) for counts in grouped.values()),
    )
    return result


def route_scores(route, cases, directory):
    """All transport failures are retained, including exceptions in negative arms."""
    server = [sys.executable, str(Path(__file__).resolve()), "--serve"]
    command, prefix = server, ""
    root = Path(__file__).resolve().parents[2]
    session = None
    records = {name: [] for name in LOSS_EXPECTED}
    failures = []
    counts = {mode: {"assigned": len(MASKS) * len(LOSS_EXPECTED), "attempted": 0, "matched": 0}
              for mode in MODES}
    try:
        if route == "proxy":
            path = directory / "proxy.json"
            path.write_text(json.dumps({"upstreams": {
                "fixture": {"command": server[0], "args": server[1:]},
            }}), encoding="utf-8")
            command = [sys.executable, str(root / "proxy/kiro_mcp_proxy.py"), "--config", str(path)]
            prefix = "fixture__"
        session = JsonRpcSession(command, cwd=root, env={**os.environ, "PYTHONPATH": str(root)})
        initialize_session(session)
        discovered = {tool["name"]: tool for tool in session.request("tools/list")["tools"]}
        for name in LOSS_EXPECTED:
            tool = discovered[prefix + name]
            if tool["outputSchema"] != definition(name)["outputSchema"]:
                raise ValueError("unexpected discovered schema")
        for mask, (views, answer) in enumerate(cases):
            for name in LOSS_EXPECTED:
                for mode in MODES:
                    params = {"name": prefix + name, "arguments": {"mask": mask, "mode": mode}}
                    counts[mode]["attempted"] += 1
                    try:
                        response = session.request("tools/call", params)
                        observed, value = receive(response)
                        if observed != mode:
                            failures.append([mask, name, mode, observed])
                            continue
                        # Confirm scripted faults survived the route. A generic
                        # upstream error cannot count as a successful injection.
                        expected = mcp_result({"value": views[name]})
                        if mode == "tool_error":
                            expected["isError"] = True
                        if mode == "text_conflict":
                            expected["content"][0]["text"] = key({"value": cases[mask ^ 1][0][name]})
                        if key(response) != key(expected):
                            failures.append([mask, name, mode, "delivery_changed"])
                            continue
                        if mode == "valid":
                            records[name].append((value, answer))
                        counts[mode]["matched"] += 1
                    except Exception as exc:
                        failures.append([mask, name, mode, type(exc).__name__])
    except Exception as exc:
        failures.append(["setup", type(exc).__name__])
    finally:
        if session is not None:
            try:
                session.close()
            except Exception as exc:
                failures.append(["close", type(exc).__name__])
    return {"calls": counts, "failures": failures, "views": {k: score(v) for k, v in records.items()}}


def evaluate():
    cases = []
    errors = []
    for mask in MASKS:
        try:
            sources, answer = workload(mask)
            views = ast_views(sources)
            if views["dependents"] != answer:
                errors.append([mask, "oracle_disagreement"])
            cases.append((views, answer))
        except Exception as exc:
            errors.append([mask, type(exc).__name__])
            cases.append(({}, None))
    local = {name: score([(views[name], answer) for views, answer in cases if name in views])
             for name in LOSS_EXPECTED}
    with tempfile.TemporaryDirectory() as tmp:
        routes = {route: route_scores(route, cases, Path(tmp)) for route in ROUTES}
    passed = (not errors and all(bool(local[name]["ambiguous_views"]) == lossy
                                 for name, lossy in LOSS_EXPECTED.items())
              and all(not run["failures"] and run["views"] == local
                      and all(cell["matched"] == cell["assigned"] for cell in run["calls"].values())
                      for run in routes.values()))
    return {"evidence": "deterministic offline, direct MCP and proxied MCP, self-authored synthetic imports",
            "graphs": len(MASKS), "ast_agreement": len(MASKS) - len(errors), "errors": errors,
            "local": local, "routes": routes, "passed": passed}


if __name__ == "__main__":
    if sys.argv[1:] == ["--serve"]:
        serve()
    else:
        print(json.dumps(evaluate(), sort_keys=True))
