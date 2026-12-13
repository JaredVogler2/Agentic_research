"""Frozen self-authored synthetic families for the lab oracle (plan 01).

A Case separates the participant input (query and delivery only) from
evaluator-only generator facts. Participants never receive case IDs, family
names, partitions, structures or answers. Partition membership is decided by
whole transformation family in the plan, not here.
"""

import datetime as dt
import itertools
from dataclasses import dataclass

DAY = dt.timedelta(days=1)


@dataclass(frozen=True)
class Case:
    family: str
    transformation: str
    index: int
    participant: dict
    structure: dict | None = None

    @property
    def case_id(self):
        return "%s.%s.%04d" % (self.family, self.transformation, self.index)


# ---------------------------------------------------------------- warehouse (public control)

def warehouse_rows(values):
    return [{"id": str(i), "zone": "west" if i % 2 else "east", "units": units, "ready": units > 0}
            for i, units in enumerate(values)]


def warehouse_cases():
    for index, values in enumerate(itertools.product(range(3), repeat=4)):
        yield Case("warehouse", "exhaustive", index, {
            "query": {"contract": "warehouse-ready-v1"},
            "delivery": {"mode": "rows", "revision": "w1", "rows": warehouse_rows(values)}})


# ---------------------------------------------------------------- imports (public control)

MODULES = ("m0", "m1", "m2", "m3")
EDGES = tuple((later, earlier) for earlier, later in itertools.combinations(MODULES, 2))


def import_cases():
    for mask in range(1 << len(EDGES)):
        edges = sorted(edge for i, edge in enumerate(EDGES) if mask & (1 << i))
        files = {"%s.py" % name: "".join("import %s\n" % dst for src, dst in edges if src == name)
                 for name in MODULES}
        yield Case("imports", "masks", mask, {
            "query": {"contract": "imports-dependents-v1", "target": "m0"},
            "delivery": {"mode": "files", "revision": "i1", "files": files}},
            {"edges": [list(edge) for edge in edges]})


# ---------------------------------------------------------------- work orders

POSITIONS = ("before", "start_touch", "inside", "end_touch", "after")


def interval(position, start, end):
    start, end = dt.date.fromisoformat(start), dt.date.fromisoformat(end)
    first, last = {
        "before": (start - 4 * DAY, start - DAY), "start_touch": (start - 3 * DAY, start),
        "inside": (start + DAY, end - DAY), "end_touch": (end, end + 2 * DAY), "after": (end + DAY, end + 4 * DAY),
    }[position]
    return first.isoformat(), last.isoformat()


def order(identifier, crew, position, hours, rng, status="open"):
    first, last = interval(position, *rng)
    return {"id": identifier, "crew": crew, "start": first, "end": last, "hours": hours, "status": status}


def _choices(hours):
    return [(position, h) for position in POSITIONS for h in hours]


def _query(rng):
    return {"contract": "workorders-open-overlap-v1", "range_start": rng[0], "range_end": rng[1]}


def _rows_case(transformation, index, rng, rows, revision="r1"):
    return Case("workorders", transformation, index, {
        "query": _query(rng), "delivery": {"mode": "rows", "revision": revision, "rows": rows}})


CALENDAR = ("2026-12-01", "2026-12-07")
YEAR_END = ("2026-12-30", "2027-01-02")


def workorder_cases():
    index = 0
    for a, b, c in itertools.product(_choices((0, 2)), repeat=3):
        rows = [order("W1", "A", *a, CALENDAR), order("W2", "B", *b, CALENDAR), order("W3", "A", *c, CALENDAR)]
        yield _rows_case("calendar", index, CALENDAR, rows)
        index += 1
    for index, (a, c) in enumerate(itertools.product(_choices((0, 2)), repeat=2)):
        rows = [order("C1", "A", *a, CALENDAR), order("C2", "B", "inside", 2, CALENDAR, status="closed"),
                order("C3", "A", *c, CALENDAR)]
        yield _rows_case("closed_mix", index, CALENDAR, rows)
    index = 0
    for choice in _choices((0, 2)):
        rows = [order("V1", "A", *choice, CALENDAR), order("V2", "B", "inside", 2, CALENDAR),
                order("V1", "A", "inside", 2, CALENDAR)]
        yield _rows_case("invalid", index, CALENDAR, rows)
        index += 1
    for choice in _choices((0, 2)):
        broken = order("X1", "A", "inside", 2, CALENDAR)
        broken["start"], broken["end"] = "2026-12-04", "2026-12-02"
        yield _rows_case("invalid", index, CALENDAR, [broken, order("X2", "B", *choice, CALENDAR)])
        index += 1
    for choice in _choices((0, 2)):
        yield _rows_case("invalid", index, CALENDAR,
                         [order("Z1", "A", "inside", -2, CALENDAR), order("Z2", "B", *choice, CALENDAR)])
        index += 1
    for index, (a, b, c) in enumerate(itertools.product(_choices((0, 3)), repeat=3)):
        rows = [order("Y3", "A", *c, YEAR_END), order("Y2", "B", *b, YEAR_END), order("Y1", "A", *a, YEAR_END)]
        yield _rows_case("year_end", index, YEAR_END, rows)
    for index, (a, b) in enumerate(itertools.product(_choices((0, 2)), repeat=2)):
        rows = [order("N0", "B", "inside", 3, CALENDAR), order("N1", "A", *a, CALENDAR),
                order("N2", "B", *b, CALENDAR), order("N3", "A", "inside", 0, CALENDAR)]
        yield _rows_case("inserted", index, CALENDAR, rows)
    index = 0
    for a, b in itertools.product(_choices((0, 2)), repeat=2):
        rows = [order("P1", "A", *a, CALENDAR), order("P2", "B", *b, CALENDAR),
                order("P3", "A", "inside", 2, CALENDAR), order("P4", "B", "end_touch", 0, CALENDAR)]
        for mode in ("complete", "missing_last", "mixed_revision", "repeated_cursor"):
            first = {"revision": "r7", "cursor": "start", "next": "c1", "rows": rows[:2]}
            second = {"revision": "r8" if mode == "mixed_revision" else "r7",
                      "cursor": "start" if mode == "repeated_cursor" else "c1", "next": None, "rows": rows[2:]}
            pages = [first] if mode == "missing_last" else [first, second]
            yield Case("workorders", "paging", index, {
                "query": _query(CALENDAR), "delivery": {"mode": "pages", "pages": pages}}, {"mode": mode})
            index += 1


# ---------------------------------------------------------------- renames

RENAME_FAMILIES = {
    # transformation: (importers, current target, old target, allowed forms)
    "literal": (("a", "b", "c"), "core", None, ("none", "import_target", "import_earlier")),
    "aliases": (("d", "e", "f"), "base", None,
                ("none", "from_target_alias", "from_target_member", "alias_trap", "import_earlier")),
    "renamed": (("g", "h", "i"), "engine", "legacy",
                ("none", "import_target", "stale", "from_target_alias", "import_earlier")),
    "alias_rename": (("p", "q", "r"), "new", "old", ("none", "from_target_member", "stale_from", "alias_trap")),
}


def _forms(module, earlier, target, old, allowed):
    """Yield (form, source line, edge target or None, unresolved entry or None)."""
    for form in allowed:
        if form == "none":
            yield form, "", None, None
        elif form == "import_target":
            yield form, "import pkg.%s\n" % target, target, None
        elif form == "from_target_alias":
            yield form, "from pkg import %s as helper\n" % target, target, None
        elif form == "from_target_member":
            yield form, "from pkg.%s import run\n" % target, target, None
        elif form == "stale":
            yield form, "import pkg.%s\n" % old, None, "%s:pkg.%s" % (module, old)
        elif form == "stale_from":
            yield form, "from pkg.%s import run\n" % old, None, "%s:pkg.%s" % (module, old)
        elif form in ("import_earlier", "alias_trap"):
            for prior in earlier:
                line = ("import pkg.%s\n" % prior if form == "import_earlier"
                        else "from pkg import %s as %s\n" % (prior, old or target))
                yield "%s:%s" % (form, prior), line, prior, None
        else:
            raise ValueError(form)


def rename_cases():
    for transformation, (importers, target, old, allowed) in RENAME_FAMILIES.items():
        per_module = [list(_forms(m, importers[:i], target, old, allowed)) for i, m in enumerate(importers)]
        for index, picks in enumerate(itertools.product(*per_module)):
            files = {"pkg/__init__.py": "", "pkg/%s.py" % target: "def run():\n    return 1\n"}
            edges, unresolved = [], []
            for module, (_, line, edge, missing) in zip(importers, picks):
                files["pkg/%s.py" % module] = line
                if edge:
                    edges.append([module, edge])
                if missing:
                    unresolved.append(missing)
            yield Case("renames", transformation, index, {
                "query": {"contract": "renames-dependents-v1", "target": "pkg.%s" % target},
                "delivery": {"mode": "files", "revision": "n1", "files": files}},
                {"edges": edges, "unresolved": sorted(unresolved), "importers": list(importers), "target": target})


GENERATORS = {"warehouse": warehouse_cases, "imports": import_cases, "workorders": workorder_cases,
              "renames": rename_cases}


def all_cases():
    for family in ("warehouse", "imports", "workorders", "renames"):
        yield from GENERATORS[family]()
