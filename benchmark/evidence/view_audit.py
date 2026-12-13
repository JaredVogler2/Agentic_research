"""Finite observation audit. Feed JSON records on stdin for an offline CI check."""

from dataclasses import asdict, dataclass
import json
import sys


def key(value):
    """Only accept JSON trees. Avoid silent tuple, key and non-finite conversions."""
    def validate(node):
        if type(node) is dict:
            for name, child in node.items():
                if type(name) is not str:
                    raise ValueError("expected string field names")
                validate(child)
        elif type(node) is list:
            for child in node:
                validate(child)
        elif node is not None and type(node) not in (int, float, bool, str):
            raise ValueError("expected JSON values")
    validate(value)
    return json.dumps(value, allow_nan=False, separators=(",", ":"), sort_keys=True)


@dataclass(frozen=True)
class Audit:
    observations: int
    distinct_views: int
    probes: int
    witnesses: list[tuple[int, int]]


def audit(observations):
    """Consume (semantic view, required answer) pairs from independent adapters.

    Emit the first discriminating pair per view. Never echo source records.
    """
    first = {}
    witnesses = []
    count = 0
    for i, (view, answer) in enumerate(observations):
        answer_key = key(answer)
        bucket = first.setdefault(key(view), [i, answer_key, False])
        count += 1
        if not bucket[2] and bucket[0] != i and bucket[1] != answer_key:
            witnesses.append((bucket[0], i))
            bucket[2] = True
    if count < 2:
        raise ValueError("at least two observations required")
    return Audit(count, len(first), count, witnesses)


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate JSON field")
    return result


def main():
    try:
        records = json.load(sys.stdin, object_pairs_hook=_unique)
        if not isinstance(records, list):
            raise ValueError("expected list")
        result = audit((row["view"], row["answer"]) for row in records)
    except (KeyError, ValueError, TypeError, RecursionError):
        print("Invalid observation set", file=sys.stderr)
        return 2
    print(json.dumps(asdict(result), sort_keys=True))
    return int(bool(result.witnesses))


if __name__ == "__main__":
    raise SystemExit(main())
