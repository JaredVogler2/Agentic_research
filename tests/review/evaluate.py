"""Frozen public comparison driver. Emits only aggregate results and case labels."""

from collections import Counter
from itertools import combinations
import json

from warehouse import answer, projections, states, transitions
from benchmark.evidence.membership import Binding, Delta, check
from benchmark.evidence.view_audit import audit


def summary(rows):
    zones = Counter()
    ids = []
    for row in rows:
        if row["ready"]:
            zones[row["zone"]] += row["units"]
            ids.append(row["id"])
    return {"zones": dict(zones), "ids": sorted(ids)}


def views():
    cases = states()
    records = []
    for name, lossy, render in projections():
        result = {"projection": name, "lossy": lossy}
        records.append(result)
        try:
            # Materialize exactly once. All arms receive identical observations.
            observations = [(render(rows, summary(rows)), answer(rows)) for rows in cases]
            reference = []
            anchor = False
            pairs = 0
            for i, j in combinations(range(len(cases)), 2):
                pairs += 1
                a, b = observations[i], observations[j]
                if a[0] == b[0] and a[1] != b[1]:
                    if i == 0:
                        anchor = True
                    if a[0] not in reference:
                        reference.append(a[0])
            result.update(anchor=anchor, exhaustive=len(reference), pairs=pairs)
            grouped = audit(observations)
            observed = []
            for i, j in grouped.witnesses:
                a, b = observations[i], observations[j]
                if a[0] != b[0] or a[1] == b[1] or a[0] in observed:
                    raise ValueError("invalid witness")
                observed.append(a[0])
            result.update(grouped=len(observed), probes=grouped.probes,
                          matches=len(observed) == len(reference) and all(v in reference for v in observed))
        except Exception as exc:
            result["failed"] = type(exc).__name__
    return {"states": len(cases), "results": records}


def contribution(row):
    return [row["id"], row["zone"], row["units"]] if row["ready"] else None


def run_arm(arm, cached, previous, current, delta, rows):
    images = 0
    reuse = False
    if arm == "membership":
        decision = check(previous, current, delta, contribution)
        images, reuse = decision.images, decision.reuse
    elif arm == "revision":
        reuse = previous == current
    elif arm == "old-ids":
        reuse = previous == current
        if delta and previous.scope == current.scope and delta.start == previous and delta.end == current:
            reuse = True
            known = set(cached["ids"])
            for change in delta.changes:
                images += sum(image is not None for image in change)
                if any(image is not None and image["id"] in known for image in change):
                    reuse = False
                    break
    elif arm != "summary":
        raise ValueError("unknown arm")
    if reuse:
        return cached, images, True
    return summary(rows), images + len(rows), False


def inventory():
    arms = ("summary", "revision", "old-ids", "membership")
    totals = {arm: Counter() for arm in arms}
    by_kind = {}
    failures = []
    for n, kind, old, rows, edits in transitions():
        previous = Binding("inventory-v1", "r0")
        current = Binding("other" if kind == "scope" else previous.scope, "r1" if edits else "r0")
        start = Binding(previous.scope, "rx") if kind == "gap" else previous
        delta = None if kind == "missing" else Delta(start, current, tuple(edits), True)
        for arm in arms:
            try:
                cached = summary(old)
                expected = answer(rows)
                if cached != answer(old):
                    raise ValueError("invalid initial cache")
                value, images, reuse = run_arm(arm, cached, previous, current, delta, rows)
                counts = dict(assigned=1, correct=int(value == expected), images=images, reuse=int(reuse),
                              stale=int(reuse and cached != expected), failures=0,
                              refresh_same=int(not reuse and cached == expected),
                              above_scan=int(images > len(rows)), changed=int(cached != expected))
            except Exception as exc:
                failures.append([n, kind, arm, type(exc).__name__])
                counts = dict(assigned=1, correct=0, failures=1,
                              images=len(rows) + sum(x is not None for pair in edits for x in pair))
            totals[arm].update(counts)
            by_kind.setdefault(kind, {}).setdefault(arm, Counter()).update(counts)
    return {"arms": totals, "by_kind": by_kind, "failures": failures}


if __name__ == "__main__":
    print(json.dumps({"evidence": "deterministic offline, self-authored", "views": views(),
                      "inventory": inventory()}, sort_keys=True))
