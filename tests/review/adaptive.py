"""Deterministic follow-up. Run with PYTHONPATH=. python3 tests/review/adaptive.py."""

from collections import Counter
import json

from adaptive_workload import workload
from evaluate import contribution, run_arm, summary
from warehouse import answer, transitions

from benchmark.evidence.adaptive import check_adaptive
from benchmark.evidence.membership import Binding, Delta


BASELINES = ("revision", "membership", "summary")


def original():
    for n, kind, old, current, changes in transitions():
        images = sum(image is not None for pair in changes for image in pair)
        yield n, kind, old, current, changes, kind, images if kind != "missing" else None, len(current)


def score(arm, old, rows, changes, evidence, feed_images, scan_images):
    previous = Binding("inventory-v1", "r0")
    current = Binding("other" if evidence == "scope" else previous.scope, "r1" if changes else "r0")
    start = Binding(previous.scope, "rx") if evidence == "gap" else previous
    delta = None if evidence == "missing" else Delta(start, current, tuple(changes), evidence != "incomplete")
    cached = summary(old)
    if cached != answer(old):
        raise ValueError("invalid initial cache")
    expected = answer(rows)
    if arm == "adaptive":
        decision = check_adaptive(previous, current, delta, contribution,
                                  feed_images=feed_images, scan_images=scan_images)
        reuse = decision.reuse
        images = decision.images + (0 if reuse else len(rows))
        observed = cached if reuse else summary(rows)
    else:
        observed, images, reuse = run_arm(arm, cached, previous, current, delta, rows)
    return dict(assigned=1, correct=int(observed == expected), failures=0,
                changed=int(cached != expected), reuse=int(reuse), stale=int(reuse and cached != expected),
                images=images, above_scan=int(images > len(rows)))


def compare(cases):
    totals = {arm: Counter() for arm in BASELINES + ("adaptive",)}
    strata = {}
    failures = []
    for n, kind, old, rows, changes, evidence, feed_images, scan_images in cases:
        for arm, total in totals.items():
            try:
                observation = score(arm, old, rows, changes, evidence, feed_images, scan_images)
            except Exception as exc:
                failures.append([n, kind, arm, type(exc).__name__])
                penalty = len(rows) + sum(x is not None for pair in changes for x in pair)
                observation = dict(assigned=1, correct=0, failures=1, images=penalty)
            total.update(observation)
            strata.setdefault(kind, {}).setdefault(arm, Counter()).update(observation)
    return {"arms": totals, "by_kind": strata, "failures": failures}


def evaluate():
    exploratory = compare(original())
    frozen = compare(workload())
    quality = all(
        counts["assigned"] == counts["correct"] == expected and not counts["stale"] and not counts["failures"]
        for result, expected in ((exploratory, 48), (frozen, 54)) for counts in result["arms"].values()
    )
    totals = frozen["arms"]
    efficiency = all(totals["adaptive"]["images"] < totals[arm]["images"] for arm in BASELINES)
    return {"evidence": "deterministic offline, self-authored", "original": exploratory, "new": frozen,
            "quality": quality, "efficiency": efficiency, "advance": quality and efficiency}


if __name__ == "__main__":
    print(json.dumps(evaluate(), sort_keys=True))
