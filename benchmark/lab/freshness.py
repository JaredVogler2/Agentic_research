"""Stage 04: validate remembered results against current query membership.

The frozen helpers benchmark.evidence.membership.check and
benchmark.evidence.adaptive.check_adaptive are called unchanged. This module
adds the revision service, bindings, feed integrity, the cost-aware gate and
evaluator-controlled grading. Logical reads count inspected images and every
fallback row. Feed materialization and metadata requests are kept separate.
"""

import ast
import datetime as dt
import re
from collections import Counter
from pathlib import Path

from benchmark.evidence.adaptive import check_adaptive
from benchmark.evidence.membership import Binding, Delta, check
from benchmark.evidence.view_audit import key

from .canonical import EvidenceError, dumps, loads, value_digest
from .families import Case
from .oracle import WarehouseOracle
from .stage import Outcome

ARMS = ("refresh", "revision", "old_ids", "membership", "size_gate", "cost_aware")
ADDENDUM = "docs/research/kiro-evidence-lab/plans/04-freshness-addendum.md"


# ---------------------------------------------------------------- visible controls (ported verbatim in behavior)

def wh_row(i, state):
    return {"id": str(i), "zone": "west" if i % 2 else "east", "units": state, "ready": state > 0, "note": ""}


def wh_summary(rows):
    zones, ids = Counter(), []
    for row in rows:
        if row["ready"]:
            zones[row["zone"]] += row["units"]
            ids.append(row["id"])
    return {"zones": dict(zones), "ids": sorted(ids)}


def wh_contribution(row):
    return [row["id"], row["zone"], row["units"]] if row["ready"] else None


def _apply(old, edits, key_name="id"):
    current = {r[key_name]: r for r in old}
    for before, after in edits:
        if before:
            del current[before[key_name]]
        if after:
            current[after[key_name]] = after
    return list(current.values())


def original_transitions():
    for n in (8, 32, 128):
        old = [wh_row(i, 1 if i < n // 2 else 0) for i in range(n)]

        def change(i, **fields):
            return (old[i], dict(old[i], **fields))

        for kind, edits in [
            ("same", []), ("entrant", [change(n - 1, ready=True, units=7)]), ("insert", [(None, wh_row(n, 1))]),
            ("exit", [change(0, ready=False)]), ("delete", [(old[1], None)]), ("nonmember", [change(n - 1, units=9)]),
            ("comment", [change(0, note="ok")]), ("quantity", [change(0, units=3)]),
            ("group", [change(0, zone="west")]), ("same-total", [change(0, units=2), change(1, units=0)]),
            ("swap-id", [(old[0], None), (None, wh_row(n, 1))]), ("gap", [change(n - 1, ready=True, units=5)]),
            ("missing", [change(1, units=8)]), ("scope", [change(0, note="new role")]),
            ("bulk", [change(i, note="ok") for i in range(n)]),
            ("bulk-last", [change(i, note="ok") for i in range(n - 1)] + [change(n - 1, ready=True, units=3)]),
        ]:
            images = sum(x is not None for pair in edits for x in pair)
            current = _apply(old, edits)
            yield _warehouse_case("original", kind, n, old, current, edits, kind,
                                  images if kind != "missing" else None, len(current))


def followup_workload():
    for n in (24, 96, 384):
        old = [wh_row(i, i % 3) for i in range(n)]

        def scenario(kind, changes, evidence="valid"):
            current = list(old)
            for _, after in changes:
                current[int(after["id"])] = after
            feed = None if evidence in {"no-feed-size", "missing"} else 2 * len(changes)
            scan = None if evidence == "no-scan-size" else n
            return _warehouse_case("followup", kind, n, old, current, changes, evidence, feed, scan)

        entrant = (old[0], dict(old[0], ready=True, units=5))
        for density, count in (("sparse", n // 8), ("tie", n // 2), ("dense", 3 * n // 4)):
            notes = [(r, dict(r, note="audited")) for r in old[:count]]
            yield scenario(density + "-irrelevant", notes)
            yield scenario(density + "-early", [entrant] + notes[1:])
            yield scenario(density + "-late", notes[1:] + [entrant])
        for evidence in ("no-feed-size", "no-scan-size"):
            yield scenario(evidence + "-irrelevant", [(old[1], dict(old[1], note="ok"))], evidence)
            yield scenario(evidence + "-entrant", [entrant], evidence)
        for evidence in ("missing", "scope", "gap", "incomplete"):
            yield scenario(evidence, [entrant], evidence)
        yield scenario("same", [], "no-feed-size")


def _warehouse_case(family, kind, n, old, new, edits, evidence, feed, scan):
    previous = Binding("inventory-v1", "r0")
    current = Binding("other" if evidence == "scope" else previous.scope, "r1" if edits else "r0")
    return {"family": family, "kind": kind, "size": n, "query": "warehouse", "row_local": True, "old": old,
            "new": new, "changes": tuple(edits), "evidence": evidence, "feed_estimate": feed, "scan_estimate": scan,
            "previous": previous, "current": current}


# ---------------------------------------------------------------- new family: callers

def caller_source(i, calls, note=""):
    head = '"""module %d %s"""\n' % (i, note)
    if calls == "direct":
        return head + "from pkg.core import run\n\n\ndef main():\n    return run()\n"
    if calls == "helper":
        return head + "from pkg import helper\n\n\ndef main():\n    return helper.go()\n"
    return head + "import os\n\n\ndef main():\n    return os.sep\n"


def file_row(i, calls, note="", acl="team-a"):
    return {"id": "pkg/m%03d.py" % i, "text": caller_source(i, calls, note), "acl": acl, "calls": calls}


def caller_contribution(row):
    """Row-local: a file contributes its path when it imports pkg.core.run and calls run()."""
    tree = ast.parse(row["text"])
    imported = any(isinstance(node, ast.ImportFrom) and node.module == "pkg.core"
                   and any(a.name == "run" and a.asname is None for a in node.names) for node in tree.body)
    called = any(isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "run"
                 for node in ast.walk(tree))
    return row["id"] if imported and called else None


def _scope(**binding):
    return value_digest(binding)


def _binding(groups=("team-a", "team-b"), query="callers", as_of=None, revision="r0"):
    return Binding(_scope(principal="analyst", tenant="t1", data_scope="pkg", projection="paths", predicate=query,
                          interpreter="python-ast-v1", groups=list(groups), as_of=as_of), revision)


def _callers_case(family, kind, n, old, new, edits, evidence="valid", feed=None, scan=None, query="callers",
                  previous=None, current=None, row_local=True, step=None):
    images = sum(x is not None for pair in edits for x in pair)
    previous = previous or _binding(query=query)
    if current is None:
        current = _binding(query=query, revision="r1" if edits else "r0")
    return {"family": family, "kind": kind, "size": n, "query": query, "row_local": row_local, "old": old,
            "new": new, "changes": tuple(edits), "evidence": evidence,
            "feed_estimate": images if feed is None else feed, "scan_estimate": n if scan is None else scan,
            "previous": previous, "current": current, "step": step}


def _notes(old, count, note="audited"):
    return [(r, dict(r, text=caller_source(int(r["id"][5:8]), r["calls"], note))) for r in old[:count]]


def _become(row, calls):
    return (row, dict(row, calls=calls, text=caller_source(int(row["id"][5:8]), calls)))


NEW_STRATA = ("irrelevant_sparse", "irrelevant_dense", "entrant_early", "entrant_late", "caller_removed",
              "same_count_swapped", "boundary_equal", "missing_estimates", "false_hint", "authorization", "gap",
              "duplicate", "incomplete", "non_row_local", "time_dependent")


def callers_family(sizes=(24, 96, 384), strata=None, family="callers"):
    out = []
    for n in sizes:
        old = [file_row(i, "direct" if i % 5 == 0 else "none", acl="team-b" if i % 10 == 5 else "team-a")
               for i in range(n)]
        sparse = _notes(old, n // 8)
        entrant = _become(old[1], "direct")
        removed = _become(old[0], "none")
        cases = {
            "irrelevant_sparse": lambda: _callers_case(family, "irrelevant_sparse", n, old, _apply(old, sparse), sparse),
            "irrelevant_tie": lambda: (lambda e: _callers_case(family, "irrelevant_tie", n, old, _apply(old, e), e))(
                _notes(old, n // 2)),
            "irrelevant_dense": lambda: (lambda e: _callers_case(family, "irrelevant_dense", n, old, _apply(old, e),
                                                                 e))(_notes(old, 3 * n // 4)),
            "entrant_early": lambda: (lambda e: _callers_case(family, "entrant_early", n, old, _apply(old, e), e))(
                [entrant] + [c for c in sparse if c[0]["id"] != entrant[0]["id"]]),
            "entrant_late": lambda: (lambda e: _callers_case(family, "entrant_late", n, old, _apply(old, e), e))(
                [c for c in sparse if c[0]["id"] != entrant[0]["id"]] + [entrant]),
            "caller_removed": lambda: (lambda e: _callers_case(family, "caller_removed", n, old, _apply(old, e), e))(
                (lambda s: s[:len(s) // 2] + [removed] + s[len(s) // 2:])(
                    [c for c in sparse if c[0]["id"] != removed[0]["id"]])),
            "same_count_swapped": lambda: (lambda e: _callers_case(family, "same_count_swapped", n, old,
                                                                   _apply(old, e), e))([removed, entrant]),
            "boundary_equal": lambda: (lambda e: _callers_case(family, "boundary_equal", n, old, _apply(old, e), e))(
                _notes(old, n // 2)),
            "missing_estimates": lambda: (lambda e: _callers_case(family, "missing_estimates", n, old, _apply(old, e),
                                                                  e, "no-sizes"))(_notes(old, 1)),
            "false_hint": lambda: (lambda e: _callers_case(family, "false_hint", n, old, _apply(old, e), e, feed=2))(
                [c for c in _notes(old, n // 2) if c[0]["id"] != entrant[0]["id"]] + [entrant]),
            "authorization": lambda: _callers_case(family, "authorization", n, old, old, (), "scope",
                                                   current=_binding(groups=("team-a",))),
            "gap": lambda: _callers_case(family, "gap", n, old, _apply(old, [entrant]), [entrant], "gap"),
            "duplicate": lambda: _callers_case(family, "duplicate", n, old, _apply(old, sparse[:1]),
                                               sparse[:1] + sparse[:1]),
            "incomplete": lambda: _callers_case(family, "incomplete", n, old, _apply(old, [entrant]), [entrant],
                                                "incomplete"),
            "non_row_local": lambda: (lambda e: _callers_case(family, "non_row_local", n, old, _apply(old, e), e,
                                                              query="dependents", row_local=False))(
                [_become(old[2], "helper")]),
            "time_dependent": lambda: _time_case(family, n),
        }
        for name in strata or NEW_STRATA:
            out.append(cases[name]())
        if strata is None:
            out.extend(_history(family, n, old, entrant, sparse))
    return out


def _history(family, n, old, entrant, sparse):
    step1 = [entrant]
    mid = _apply(old, step1)
    notes = [(r, dict(r, text=caller_source(int(r["id"][5:8]), r["calls"], "later"))) for r in mid[2:2 + n // 8]]
    after2 = _apply(mid, notes)
    late = _become(next(r for r in after2 if r["id"] == "pkg/m003.py"), "direct")
    step3 = [(r, dict(r, text=caller_source(int(r["id"][5:8]), r["calls"], "final")))
             for r in after2[10:10 + n // 8]] + [late]
    after3 = _apply(after2, step3)
    b0, b1, b2, b3 = (_binding(revision=r) for r in ("r0", "r1", "r2", "r3"))
    return [_callers_case(family, "history", n, old, mid, step1, previous=b0, current=b1, step=1),
            _callers_case(family, "history", n, mid, after2, notes, previous=b1, current=b2, step=2),
            _callers_case(family, "history", n, after2, after3, step3, previous=b2, current=b3, step=3)]


def _time_case(family, n):
    base = dt.date(2026, 12, 1)
    rows = [{"id": "o%03d" % i, "due": (base + dt.timedelta(days=i % 20)).isoformat()} for i in range(n)]
    case = _callers_case(family, "time_dependent", n, rows, rows, (), query="due",
                         previous=_binding(query="due", as_of="2026-12-01"),
                         current=_binding(query="due", as_of="2026-12-04"))
    return dict(case, as_of=("2026-12-01", "2026-12-04"))


# ---------------------------------------------------------------- answers

def _authorized(case, which):
    rows = case[which]
    if case["query"] in ("callers", "dependents") and case["kind"] == "authorization" and which == "new":
        return [r for r in rows if r["acl"] == "team-a"]
    return rows


def refresh_answer(case, which="new"):
    """The arms' own full query on the authorized snapshot."""
    rows = _authorized(case, which)
    if case["query"] == "warehouse":
        return wh_summary(rows)
    if case["query"] == "callers":
        return sorted(r["id"] for r in rows if caller_contribution(r))
    if case["query"] == "dependents":
        return sorted(r["id"] for r in rows if caller_contribution(r) or "from pkg import helper" in r["text"])
    as_of = dt.date.fromisoformat(case["as_of"][0 if which == "old" else 1])
    return sorted(r["id"] for r in rows if dt.date.fromisoformat(r["due"]) <= as_of + dt.timedelta(days=7))


def expected_answer(case, which="new"):
    """Evaluator-controlled answer from generator facts, independent of the arms' parser."""
    rows = _authorized(case, which)
    if case["query"] == "warehouse":
        return WarehouseOracle().answer(Case("warehouse", "lab", 0, {"delivery": {"rows": rows}}))
    if case["query"] == "callers":
        return sorted(r["id"] for r in rows if r["calls"] == "direct")
    if case["query"] == "dependents":
        return sorted(r["id"] for r in rows if r["calls"] in ("direct", "helper"))
    limit = dt.date.fromisoformat(case["as_of"][0 if which == "old" else 1]).toordinal() + 7
    return sorted(r["id"] for r in rows if dt.date.fromisoformat(r["due"]).toordinal() <= limit)


def contribution_for(case):
    return wh_contribution if case["query"] == "warehouse" else caller_contribution


# ---------------------------------------------------------------- arms

def _delta(case):
    previous, current, evidence = case["previous"], case["current"], case["evidence"]
    if evidence == "missing":
        return None
    start = Binding(previous.scope, "rx") if evidence == "gap" else previous
    return Delta(start, current, tuple(case["changes"]), evidence != "incomplete")


def _estimates(case):
    feed, scan = case["feed_estimate"], case["scan_estimate"]
    if case["evidence"] in ("no-feed-size", "no-sizes"):
        feed = None
    if case["evidence"] in ("no-scan-size", "no-sizes"):
        scan = None
    return feed, scan


def _duplicates(changes):
    ids = [(after or before)["id"] for before, after in changes]
    return len(ids) != len(set(ids))


def run_arm(arm, case, cache, params):
    previous, current, delta = cache["binding"], case["current"], _delta(case)
    feed_size = sum(x is not None for pair in case["changes"] for x in pair)
    scan_rows = len(_authorized(case, "new"))
    reads = materialized = metadata = 0
    reuse = False
    contribution = contribution_for(case)
    if arm != "refresh":
        metadata += 1
    if arm == "revision":
        reuse = previous == current
    elif arm == "old_ids":
        reuse = previous == current
        if (not reuse and delta and previous.scope == current.scope and delta.start == previous
                and delta.end == current):
            materialized += feed_size
            reuse = True
            known = set(cache["answer"]["ids"] if type(cache["answer"]) is dict else cache["answer"])
            for change in delta.changes:
                reads += sum(image is not None for image in change)
                if any(image is not None and image["id"] in known for image in change):
                    reuse = False
                    break
    elif arm in ("membership", "size_gate", "cost_aware"):
        if previous == current:
            reuse = True
        elif not case["row_local"] or _duplicates(case["changes"]):
            reuse = False
        elif arm == "membership":
            if delta is not None and previous.scope == current.scope:
                materialized += feed_size
            decision = check(previous, current, delta, contribution)
            reads, reuse = reads + decision.images, decision.reuse
        else:
            metadata += 2
            feed, scan = _estimates(case)
            if arm == "size_gate":
                validates = (type(feed) is int and type(scan) is int and feed < scan and previous.scope == current.scope
                             and delta is not None)
                decision = check_adaptive(previous, current, delta, contribution, feed_images=feed, scan_images=scan)
            else:
                p, m, c = params["p"], params["m"], params["c"]
                validates = (type(feed) is int and type(scan) is int and previous.scope == current.scope
                             and delta is not None and feed * (c + (1 - p) + p * m) < (1 - p) * scan)
                decision = check(previous, current, delta, contribution) if validates else None
            if validates:
                materialized += feed_size
            if decision is not None:
                reads, reuse = reads + decision.images, decision.reuse
    if not reuse:
        reads += scan_rows
    observed = cache["answer"] if reuse else refresh_answer(case)
    return observed, reuse, {"reads": reads, "materialized": materialized, "metadata": metadata,
                             "scan_rows": scan_rows}


def evaluate_family(cases, params):
    totals = {arm: Counter() for arm in ARMS}
    strata = {}
    failures = []
    caches = {arm: {} for arm in ARMS}
    for case in cases:
        expected = expected_answer(case)
        for arm in ARMS:
            history = (case["family"], case["kind"], case["size"]) if case.get("step") else None
            cache = caches[arm].get(history) if history and case["step"] > 1 else None
            if cache is None:
                cached = refresh_answer(case, "old")
                if key(cached) != key(expected_answer(case, "old")):
                    raise EvidenceError("invalid initial cache for %s" % case["kind"])
                cache = {"binding": case["previous"], "answer": cached}
            try:
                observed, reuse, cost = run_arm(arm, case, cache, params)
                ok = key(observed) == key(expected)
                row = {"assigned": 1, "correct": int(ok), "failures": 0, "reuse": int(reuse),
                       "stale": int(reuse and key(cache["answer"]) != key(expected)),
                       "changed": int(key(cache["answer"]) != key(expected)),
                       "unnecessary_invalidation": int(not reuse and key(cache["answer"]) == key(expected)),
                       "reads": cost["reads"], "materialized": cost["materialized"], "metadata": cost["metadata"],
                       "above_scan": int(cost["reads"] > cost["scan_rows"])}
                if history:
                    caches[arm][history] = {"binding": case["current"], "answer": observed}
            except Exception as exc:  # noqa: BLE001 - an unknown result keeps its assignment as a failure
                failures.append([case["family"], case["kind"], case["size"], arm, exc.__class__.__name__])
                row = {"assigned": 1, "correct": 0, "failures": 1, "reads": len(case["new"]) + len(case["changes"]) * 2}
            totals[arm].update(row)
            strata.setdefault(case["kind"], {}).setdefault(arm, Counter()).update(row)
    return {"arms": {a: dict(c) for a, c in totals.items()},
            "by_kind": {k: {a: dict(c) for a, c in v.items()} for k, v in strata.items()}, "failures": failures}


def estimate_parameters(cases, materialization):
    """p and m from the development split only."""
    material, positions = 0, []
    for case in cases:
        contribution = contribution_for(case)
        flags = [contribution(b) != contribution(a) if b and a else True for b, a in case["changes"]]
        if any(flags):
            material += 1
            positions.append(flags.index(True) / len(flags))
    p = material / len(cases)
    m = sum(positions) / len(positions) if positions else 0.0
    return {"p": round(p, 6), "m": round(m, 6), "c": materialization}


def development_split():
    return callers_family(sizes=(48, 192), strata=("irrelevant_sparse", "irrelevant_tie", "entrant_early",
                                                   "entrant_late", "caller_removed"), family="development")


def _plan_block(text):
    match = re.search(r"^```json\n(.*?)^```", text, re.M | re.S)
    if not match:
        raise EvidenceError("addendum has no JSON block")
    return loads(match.group(1))


def execute(ctx):
    plan = ctx.plan_parameters()
    addendum = _plan_block((ctx.repo_root / ADDENDUM).read_text(encoding="utf-8"))
    errors = []
    dev = development_split()
    params = estimate_parameters(dev, plan["materialization_reads_per_image"])
    if params != addendum["parameters"]:
        errors.append("recomputed development parameters differ from the frozen addendum")
    params = addendum["parameters"]
    original = evaluate_family(list(original_transitions()), params)
    followup = evaluate_family(list(followup_workload()), params)
    fresh = callers_family()
    if len(fresh) != plan["new_family_assignments"] or len(dev) != plan["development_assignments"]:
        errors.append("workload sizes differ from the plan")
    new = evaluate_family(fresh, params)
    paper = plan["paper_controls"]
    names = {"summary": "refresh", "revision": "revision", "membership": "membership", "adaptive": "size_gate"}
    for family, result in (("original", original), ("followup", followup)):
        for paper_name, arm in names.items():
            if result["arms"][arm]["reads"] != paper[family][paper_name]:
                errors.append("visible control %s %s did not reproduce" % (family, arm))
    if original["arms"]["old_ids"].get("stale", 0) != paper["old_ids_original_stale"]:
        errors.append("old-ID control did not reproduce its stale count")
    checked = plan["candidates"] + plan["safe_baselines"]
    for family, result in (("original", original), ("followup", followup), ("new", new)):
        for arm in checked:
            cell = result["arms"][arm]
            if cell.get("stale", 0) or cell.get("correct", 0) != cell["assigned"] or cell.get("failures", 0):
                errors.append("%s arm %s was stale, incorrect or failed" % (family, arm))
    advancing = [c for c in plan["candidates"]
                 if all(new["arms"][c]["reads"] < new["arms"][b]["reads"] for b in plan["safe_baselines"])]
    status = "FAIL" if errors else ("PASS" if advancing else "NEGATIVE")
    best_safe = min(plan["safe_baselines"], key=lambda arm: (new["arms"][arm]["reads"], arm))
    regressions = {kind: {arm: cells[arm]["reads"] - cells["revision"]["reads"] for arm in ARMS}
                   for kind, cells in new["by_kind"].items()}
    metrics = {
        "parameters": params, "development_parameters": estimate_parameters(dev, plan["materialization_reads_per_image"]),
        "original": original, "followup": followup, "new": new, "advancing": advancing,
        "best_safe_baseline_on_new": best_safe, "regressions_vs_revision_by_stratum": regressions,
        "revision_refresh_preferable": not advancing and best_safe == "revision",
        "elapsed": None, "serialization_bytes": None,
        "missing_reasons": {"elapsed": "not measured; logical work only",
                            "serialization_bytes": "no transport in this stage; feeds are in-process objects"},
        "errors": errors,
    }
    limitations = [
        "All workloads are self-authored. The new family emphasizes boundary and failure strata on purpose, so its "
        "totals reflect that mix, not a realistic edit distribution. Per-stratum results allow reweighting.",
        "Logical reads count images and rows. They exclude feed materialization, metadata, storage and SQL grading, "
        "which are reported separately and never mixed with row counts.",
        "The contribution check is admissible only for row-local contracts. Transitive and time-dependent queries "
        "refresh. A dependency model for them was not built.",
        "Size estimates are trusted metadata. A false hint can make a validating policy read more than a scan.",
    ]
    return Outcome(status=status, evidence_type="deterministic offline", metrics=metrics, limitations=limitations,
                   evidence_md=render(metrics, plan, status),
                   inputs={ADDENDUM: ctx.repo_digest(ADDENDUM)},
                   files={"workload.json": dumps({"new": [{"kind": c["kind"], "size": c["size"], "step": c.get("step"),
                                                          "evidence": c["evidence"], "query": c["query"]}
                                                         for c in fresh]})})


def render(metrics, plan, status):
    lines = ["", "Parameters frozen from the development split: %s." % metrics["parameters"], "",
             "| Workload | Arm | Assigned | Correct | Stale | Reuse | Changed | Unnecessary refresh | Logical reads | "
             "Materialized | Metadata | Above scan |", "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for family in ("original", "followup", "new"):
        for arm in ARMS:
            c = metrics[family]["arms"][arm]
            lines.append("| %s | %s | %d | %d | %d | %d | %d | %d | %d | %d | %d | %d |" % (
                family, arm, c.get("assigned", 0), c.get("correct", 0), c.get("stale", 0), c.get("reuse", 0),
                c.get("changed", 0), c.get("unnecessary_invalidation", 0), c.get("reads", 0),
                c.get("materialized", 0), c.get("metadata", 0), c.get("above_scan", 0)))
    lines += ["", "## Logical reads relative to revision refresh on the new family, by stratum", "",
              "| Stratum | " + " | ".join(ARMS) + " |", "|---|" + "---:|" * len(ARMS)]
    for kind, row in metrics["regressions_vs_revision_by_stratum"].items():
        lines.append("| %s | %s |" % (kind, " | ".join("%+d" % row[a] for a in ARMS)))
    lines += ["", "Advancing candidates: %s. Best safe baseline on the new family: %s. Revision refresh remains "
              "preferable: %s. Status %s." % (", ".join(metrics["advancing"]) or "none",
                                              metrics["best_safe_baseline_on_new"],
                                              metrics["revision_refresh_preferable"], status)]
    if metrics["errors"]:
        lines += ["", "## Failed checks", ""] + ["- %s" % e for e in metrics["errors"]]
    lines += ["", "## Development record", "", "- A focused test written before the recorded run found that the "
              "new-family generator emitted 57 assignments because it included the development-only `irrelevant_tie` "
              "stratum. The generator was restricted to the 15 frozen strata. No expectation, threshold or parameter "
              "changed."]
    return "\n".join(lines) + "\n"
