"""Candidate implementations graded by the Stage 01 oracle.

Each family has a straightforward implementation (suffix _a) whose keyword
flags produce the preregistered mutants, and a differently structured correct
implementation (suffix _b). Candidates see participant inputs only.
"""

import ast
import datetime as dt
import functools
import itertools
import time
from collections import defaultdict
from operator import itemgetter

DAY = dt.timedelta(days=1)


# ---------------------------------------------------------------- warehouse

def warehouse_a(inp, *, ready_ignored=False, zone_flipped=False, zero_zone_kept=False, numeric_id_sort=False,
                cancelling_pair=False):
    rows = inp["delivery"]["rows"]
    if len({r["id"] for r in rows}) != len(rows):
        return {"error": "duplicate_identity"}
    zones = {"east": 0, "west": 0} if zero_zone_kept else {}
    chosen = []
    for r in rows:
        if not (r["ready"] or ready_ignored):
            continue
        if cancelling_pair and r["id"] == "0":
            continue
        zone = r["zone"]
        if zone_flipped:
            zone = "west" if zone == "east" else "east"
        units = r["units"] * (2 if cancelling_pair and r["id"] == "2" else 1)
        zones[zone] = zones.get(zone, 0) + units
        chosen.append(r["id"])
    return {"ids": sorted(chosen, key=int if numeric_id_sort else str), "zones": zones}


def warehouse_b(inp):
    rows = sorted(inp["delivery"]["rows"], key=lambda r: (r["zone"], r["id"]))
    if len({r["id"] for r in rows}) != len(rows):
        return {"error": "duplicate_identity"}
    ready = [r for r in rows if r["ready"]]
    zones = {zone: sum(r["units"] for r in group) for zone, group in itertools.groupby(ready, key=itemgetter("zone"))}
    return {"ids": sorted(r["id"] for r in ready), "zones": zones}


# ---------------------------------------------------------------- imports

def imports_a(inp, *, direct_only=False, includes_target=False, reversed_edges=False, traversal_order=False):
    files, target = inp["delivery"]["files"], inp["query"]["target"]
    graph = {name[:-3]: {alias.name for node in ast.parse(code).body if isinstance(node, ast.Import)
                         for alias in node.names} for name, code in files.items()}
    adjacency = defaultdict(set)
    for module, imported in graph.items():
        for other in imported:
            if reversed_edges:
                adjacency[module].add(other)
            else:
                adjacency[other].add(module)
    order, seen, stack = [], set(), sorted(adjacency.get(target, ()))
    while stack:
        node = stack.pop()
        if node in seen:
            continue
        seen.add(node)
        order.append(node)
        if not direct_only:
            stack.extend(sorted(adjacency.get(node, ())))
    if includes_target:
        seen.add(target)
        order.append(target)
    return {"dependents": order if traversal_order else sorted(seen)}


def imports_b(inp):
    files, target = inp["delivery"]["files"], inp["query"]["target"]
    modules = sorted(name[:-3] for name in files)
    index = {m: i for i, m in enumerate(modules)}
    reach = [[False] * len(modules) for _ in modules]
    for name, code in files.items():
        for node in ast.walk(ast.parse(code)):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name in index:
                        reach[index[name[:-3]]][index[alias.name]] = True
    for k in range(len(modules)):
        for i in range(len(modules)):
            if reach[i][k]:
                for j in range(len(modules)):
                    reach[i][j] = reach[i][j] or reach[k][j]
    return {"dependents": [m for m in modules if m != target and reach[index[m]][index[target]]]}


# ---------------------------------------------------------------- work orders

def workorders_a(inp, *, status_ignored=False, exclusive_start=False, exclusive_end=False, crew_by_position=False,
                 zero_hours_dropped=False, source_order_ids=False, lead_tie_last=False, first_page_only=False,
                 mixed_revision_accepted=False, duplicate_kept=False, late_inclusion=False,
                 huge_hours_rejected=False, crash_on_empty=False, slow=False, lead_missing=False):
    query, delivery = inp["query"], inp["delivery"]
    lo, hi = dt.date.fromisoformat(query["range_start"]), dt.date.fromisoformat(query["range_end"])
    if delivery["mode"] == "pages":
        pages = delivery["pages"]
        if first_page_only:
            pages = pages[:1]
        else:
            cursors = [p["cursor"] for p in pages]
            if len(set(cursors)) != len(cursors):
                return {"error": "repeated_cursor"}
            expected = "start"
            for page in pages:
                if page["cursor"] != expected:
                    return {"error": "incomplete_coverage"}
                expected = page["next"]
            if expected is not None:
                return {"error": "incomplete_coverage"}
            if not mixed_revision_accepted and len({p["revision"] for p in pages}) != 1:
                return {"error": "mixed_revision"}
        rows = [r for page in pages for r in page["rows"]]
    else:
        rows = delivery["rows"]
    if duplicate_kept:
        rows = list({r["id"]: r for r in rows}.values())
    elif len({r["id"] for r in rows}) != len(rows):
        return {"error": "duplicate_identity"}
    parsed = []
    for position, r in enumerate(rows):
        start, end = dt.date.fromisoformat(r["start"]), dt.date.fromisoformat(r["end"])
        if end < start:
            return {"error": "invalid_interval"}
        if r["hours"] < 0 or (huge_hours_rejected and r["hours"] > 1000):
            return {"error": "negative_hours"}
        parsed.append((position, r, start, end))
    if slow and len(rows) == 3 and all(r["start"] == "2026-12-31" and r["hours"] == 3 for r in rows):
        time.sleep(5)
    selected = []
    for position, r, start, end in parsed:
        if r["status"] != "open" and not status_ignored:
            continue
        starts_ok = start < hi if exclusive_end else start <= hi
        if late_inclusion:
            starts_ok = start <= hi + DAY
        ends_ok = end > lo if exclusive_start else end >= lo
        if not (starts_ok and ends_ok) or (zero_hours_dropped and r["hours"] == 0):
            continue
        crew = ("A" if position % 2 == 0 else "B") if crew_by_position else r["crew"]
        selected.append((r["id"], crew, r["hours"]))
    if crash_on_empty and not selected:
        raise RuntimeError("empty selection")
    crews = {}
    for _, crew, hours in selected:
        crews[crew] = crews.get(crew, 0) + hours
    lead = None
    if crews:
        best = max(crews.values())
        tied = sorted(c for c, v in crews.items() if v == best)
        lead = tied[-1] if lead_tie_last else tied[0]
    ids = [i for i, _, _ in selected]
    result = {"ids": ids if source_order_ids else sorted(ids), "crews": crews, "lead": lead}
    if lead_missing:
        del result["lead"]
    return result


def workorders_b(inp):
    query, delivery = inp["query"], inp["delivery"]

    def flatten():
        if delivery["mode"] == "rows":
            return delivery["rows"], None
        chain = {}
        for page in delivery["pages"]:
            if page["cursor"] in chain:
                return None, "repeated_cursor"
            chain[page["cursor"]] = page
        rows, revisions, cursor, used = [], set(), "start", 0
        while cursor is not None:
            page = chain.get(cursor)
            if page is None or used >= len(chain):
                return None, "incomplete_coverage"
            rows.extend(page["rows"])
            revisions.add(page["revision"])
            cursor, used = page["next"], used + 1
        if used != len(chain):
            return None, "incomplete_coverage"
        return (rows, None) if len(revisions) == 1 else (None, "mixed_revision")

    rows, error = flatten()
    if error:
        return {"error": error}
    if len(rows) != len({r["id"] for r in rows}):
        return {"error": "duplicate_identity"}
    ordinal = lambda text: dt.date.fromisoformat(text).toordinal()  # noqa: E731
    lo, hi = ordinal(query["range_start"]), ordinal(query["range_end"])
    spans = [(r, ordinal(r["start"]), ordinal(r["end"])) for r in rows]
    if any(e < s for _, s, e in spans):
        return {"error": "invalid_interval"}
    if any(r["hours"] < 0 for r in rows):
        return {"error": "negative_hours"}
    chosen = sorted((r for r, s, e in spans if r["status"] == "open" and s <= hi and e >= lo),
                    key=lambda r: (r["crew"], r["id"]))
    crews = {crew: sum(r["hours"] for r in group) for crew, group in itertools.groupby(chosen, key=itemgetter("crew"))}
    lead = min(crews.items(), key=lambda item: (-item[1], item[0]))[0] if crews else None
    return {"ids": sorted(r["id"] for r in chosen), "crews": crews, "lead": lead}


# ---------------------------------------------------------------- renames

def renames_a(inp, *, alias_name_resolution=False, old_name_is_target=False, unresolved_dropped=False,
              direct_only=False, from_import_ignored=False):
    files, target = inp["delivery"]["files"], inp["query"]["target"].split(".", 1)[1]
    present = {name[4:-3] for name in files if name.startswith("pkg/") and name != "pkg/__init__.py"}
    edges, unresolved = defaultdict(set), []
    for name, code in sorted(files.items()):
        if name == "pkg/__init__.py":
            continue
        module = name[4:-3]
        for node in ast.parse(code).body:
            refs = []
            if isinstance(node, ast.Import):
                refs = [a.name.split(".", 1)[1] for a in node.names if a.name.startswith("pkg.")]
            elif isinstance(node, ast.ImportFrom) and not from_import_ignored:
                if node.module == "pkg":
                    refs = [(a.asname or a.name) if alias_name_resolution else a.name for a in node.names]
                elif node.module and node.module.startswith("pkg."):
                    refs = [node.module.split(".", 1)[1]]
            for ref in refs:
                if ref in present:
                    edges[module].add(ref)
                elif old_name_is_target:
                    edges[module].add(target)
                else:
                    unresolved.append("%s:pkg.%s" % (module, ref))
    reverse = defaultdict(set)
    for module, refs in edges.items():
        for ref in refs:
            reverse[ref].add(module)
    seen, stack = set(), list(reverse[target])
    while stack:
        node = stack.pop()
        if node not in seen:
            seen.add(node)
            if not direct_only:
                stack.extend(reverse[node])
    return {"dependents": sorted(seen), "unresolved": [] if unresolved_dropped else sorted(unresolved)}


def renames_b(inp):
    files, target = inp["delivery"]["files"], inp["query"]["target"]
    modules = {"pkg." + name[4:-3]: name for name in files
               if name.startswith("pkg/") and name.endswith(".py") and name != "pkg/__init__.py"}
    depends, unresolved = {}, set()
    for dotted, path in modules.items():
        refs = set()
        for node in ast.walk(ast.parse(files[path])):
            if isinstance(node, ast.Import):
                refs |= {a.name for a in node.names}
            elif isinstance(node, ast.ImportFrom):
                refs |= {"pkg." + a.name for a in node.names} if node.module == "pkg" else {node.module}
        for ref in refs:
            if ref in modules:
                depends.setdefault(dotted, set()).add(ref)
            else:
                unresolved.add("%s:%s" % (dotted.split(".", 1)[1], ref))
    impacted, changed = {target}, True
    while changed:
        changed = False
        for module, refs in depends.items():
            if module not in impacted and refs & impacted:
                impacted.add(module)
                changed = True
    return {"dependents": sorted(m.split(".", 1)[1] for m in impacted - {target}), "unresolved": sorted(unresolved)}


CORRECT = {
    "warehouse": {"a": warehouse_a, "b": warehouse_b},
    "imports": {"a": imports_a, "b": imports_b},
    "workorders": {"a": workorders_a, "b": workorders_b},
    "renames": {"a": renames_a, "b": renames_b},
}

_FLAGS = {
    "warehouse": (warehouse_a, {"ready_ignored": {"ready_ignored": True}, "zone_flipped": {"zone_flipped": True},
                                "zero_zone_kept": {"zero_zone_kept": True},
                                "numeric_id_sort": {"numeric_id_sort": True},
                                "cancelling_pair": {"cancelling_pair": True}}),
    "imports": (imports_a, {name: {name: True} for name in
                            ("direct_only", "includes_target", "reversed_edges", "traversal_order")}),
    "workorders": (workorders_a, {
        **{name: {name: True} for name in (
            "status_ignored", "exclusive_start", "exclusive_end", "crew_by_position", "zero_hours_dropped",
            "source_order_ids", "lead_tie_last", "first_page_only", "mixed_revision_accepted", "duplicate_kept",
            "huge_hours_rejected", "crash_on_empty", "lead_missing")},
        "cancelling_pair": {"exclusive_start": True, "late_inclusion": True}, "slow_year_end": {"slow": True}}),
    "renames": (renames_a, {name: {name: True} for name in (
        "alias_name_resolution", "old_name_is_target", "unresolved_dropped", "direct_only", "from_import_ignored")}),
}

MUTANTS = {family: {name: functools.partial(base, **flags) for name, flags in variants.items()}
           for family, (base, variants) in _FLAGS.items()}
