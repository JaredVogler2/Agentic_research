"""Self-authored public holdout. No imports from the implementations."""

import itertools
import sqlite3


def row(i, state):
    return {"id": str(i), "zone": "west" if i % 2 else "east",
            "units": state, "ready": state > 0, "note": ""}


def answer(rows):
    """Dispatch ready inventory, grouped and attributed."""
    with sqlite3.connect(":memory:") as db:
        db.execute("CREATE TABLE stock (id TEXT PRIMARY KEY, zone TEXT, units INT, ready INT)")
        db.executemany("INSERT INTO stock VALUES (:id,:zone,:units,:ready)", rows)
        groups = db.execute("SELECT zone, SUM(units) FROM stock WHERE ready GROUP BY zone").fetchall()
        ids = db.execute("SELECT id FROM stock WHERE ready ORDER BY id").fetchall()
    db.close()
    return {"zones": dict(groups), "ids": [i for i, in ids]}


def states():
    # Empty qualifying set at the anchor. All individual shelves have three states.
    return [[row(i, state) for i, state in enumerate(values)]
            for values in itertools.product(range(3), repeat=4)]


def projections():
    # name, loss expected, deterministic semantic tool output
    return [
        ("raw", False, lambda rows, a: rows),
        ("domain-summary", False, lambda rows, a: a),
        ("with-count", False, lambda rows, a: dict(a, count=len(a["ids"]))),
        ("first-two", True, lambda rows, a: rows[:2]),
        ("availability", True, lambda rows, a: bool(a["ids"])),
        ("contributors", True, lambda rows, a: a["ids"]),
        ("total", True, lambda rows, a: sum(a["zones"].values())),
        ("per-zone", True, lambda rows, a: a["zones"]),
        ("count-total", True, lambda rows, a: [len(a["ids"]), sum(a["zones"].values())]),
        ("ids-total", True, lambda rows, a: [a["ids"], sum(a["zones"].values())]),
        ("over-cap", True, lambda rows, a: a if len(a["ids"]) < 3 else {"overflow": True}),
    ]


def transitions():
    # Each transition starts from its own cached snapshot.
    for n in (8, 32, 128):
        old = [row(i, 1 if i < n // 2 else 0) for i in range(n)]
        def change(i, **fields):
            return (old[i], dict(old[i], **fields))

        for kind, edits in [
            ("same", []),
            ("entrant", [change(n-1, ready=True, units=7)]),
            ("insert", [(None, row(n, 1))]),
            ("exit", [change(0, ready=False)]),
            ("delete", [(old[1], None)]),
            ("nonmember", [change(n-1, units=9)]),
            ("comment", [change(0, note="ok")]),
            ("quantity", [change(0, units=3)]),
            ("group", [change(0, zone="west")]),
            ("same-total", [change(0, units=2), change(1, units=0)]),
            ("swap-id", [(old[0], None), (None, row(n, 1))]),
            ("gap", [change(n-1, ready=True, units=5)]),
            ("missing", [change(1, units=8)]),
            ("scope", [change(0, note="new role")]),
            ("bulk", [change(i, note="ok") for i in range(n)]),
            ("bulk-last", [change(i, note="ok") for i in range(n-1)] +
                          [change(n-1, ready=True, units=3)]),
        ]:
            current = {r["id"]: r for r in old}
            for before, after in edits:
                if before:
                    del current[before["id"]]
                if after:
                    current[after["id"]] = after
            yield n, kind, old, list(current.values()), edits
