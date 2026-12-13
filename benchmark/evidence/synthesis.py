"""Exact finite-domain limits for deterministic semantic views and a uniform prior."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from itertools import combinations

from .view_audit import key


@dataclass(frozen=True)
class Limits:
    states: int
    views: int
    conflicts: int
    best_correct: int
    certain: int


def limits(pairs):
    """One vote per state. Repeated states change the prior. Do not deduplicate."""
    classes = defaultdict(Counter)
    for view, answer in pairs:
        classes[key(view)][key(answer)] += 1
    n = sum(c.total() for c in classes.values())
    if n < 2:
        raise ValueError("need at least two states")
    return Limits(n, len(classes), sum(len(c) > 1 for c in classes.values()),
                  sum(max(c.values()) for c in classes.values()),
                  sum(c.total() for c in classes.values() if len(c) == 1))


def screen(records, *, max_fields=12):
    """Search a bounded field vocabulary by total compact UTF-8 response bytes.

    Inputs are (server-computed field dictionary, independent answer) pairs.
    The evaluator owns all answers. The server gets only the selected field names.
    """
    rows = list(records)
    if len(rows) < 2:
        raise ValueError("need at least two states")
    names = sorted(rows[0][0])
    if len(names) > max_fields:
        raise ValueError("field budget exceeded")
    for fields, answer in rows:
        key(fields)
        key(answer)
        if sorted(fields) != names:
            raise ValueError("inconsistent fields")
    results = []
    for size in range(len(names) + 1):
        for subset in combinations(names, size):
            pairs = [({k: fields[k] for k in subset}, answer) for fields, answer in rows]
            nbytes = sum(len(key(view).encode("utf-8")) for view, _ in pairs)
            results.append((nbytes, subset, limits(pairs)))
    return sorted(results, key=lambda item: item[:2])


def choose(results):
    """Return the least-byte sufficient subset, failing closed if none exists."""
    candidates = (item for item in results if item[2].conflicts == 0)
    return min(candidates, key=lambda item: item[:2], default=None)
