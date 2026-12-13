"""Warehouse experiment. No label or gold answer is sent to either decoder."""

from dataclasses import asdict
from benchmark.evidence.synthesis import limits, screen, choose
from benchmark.evidence.view_audit import key
from warehouse import answer, projections, states
from evaluate import summary


def features(rows):
    plain = summary(rows)
    zones = plain["zones"]
    return dict(plain, count=len(plain["ids"]), total=sum(zones.values()),
                east=zones.get("east", 0), west=zones.get("west", 0))


def unpack(fields):
    ids = fields["ids"]
    if "zones" in fields:
        return {"ids": ids, "zones": fields["zones"]}
    east_ids = sum(int(i) % 2 == 0 for i in ids)
    west_ids = len(ids) - east_ids
    # Fixed location and positive quantities. Each ready item contributes 1 or 2.
    if "east" in fields:
        east = fields["east"]
    elif "west" in fields:
        east = fields["total"] - fields["west"]
    else:
        lo = max(east_ids, fields["total"] - 2 * west_ids)
        hi = min(2 * east_ids, fields["total"] - west_ids)
        if lo != hi:
            return None
        east = lo
    west = fields["west"] if "west" in fields else fields["total"] - east
    return {"ids": ids, "zones": {z: v for z, v in (("east", east), ("west", west)) if v}}


def independent(pairs):
    # Direct pair comparisons with native equality on these integer-only records.
    seen = []
    optimum = certain = 0
    for view, _ in pairs:
        if view not in seen:
            seen.append(view)
            labels = [a for v, a in pairs if v == view]
            optimum += max(labels.count(a) for a in labels)
            if all(x == labels[0] for x in labels):
                certain += len(labels)
    return optimum, certain


def evaluate():
    cases = states()
    targets = [answer(x) for x in cases]
    views = {}
    for name, _, project in projections():
        pairs = [(project(rows, summary(rows)), target) for rows, target in zip(cases, targets)]
        scores = limits(pairs)
        if independent(pairs) != (scores.best_correct, scores.certain):
            raise ValueError("reader bound disagreement")
        views[name] = asdict(scores)
    records = [(features(x), a) for x, a in zip(cases, targets)]
    results = screen(records)
    size, fields, _ = choose(results)
    arms = {name: dict(correct=0, bytes=0, calls=0, failures=0)
            for name in ("plain", "compiled", "selective")}
    for row, target in records:
        for name, keys in (("plain", ("ids", "zones")), ("compiled", fields),
                           ("selective", ("ids", "total"))):
            arm = arms[name]
            try:
                msg = {k: row[k] for k in keys}
                arm["calls"] += 1
                arm["bytes"] += len(key(msg).encode())
                result = unpack(msg)
                if name == "selective" and result is None:
                    extra = {"east": row["east"]}
                    arm["calls"] += 1
                    arm["bytes"] += len(key(extra).encode())
                    result = unpack({**msg, **extra})
                arm["correct"] += int(result == target)
            except (TypeError, KeyError, ValueError):
                arm["failures"] += 1

    def semantic(rows):
        return {k: v for k, v in features(rows).items() if k in fields}

    shifted = []
    for rows in cases:
        for i, r in enumerate(rows):
            if r["ready"]:
                changed = list(rows)
                changed[i] = dict(r, zone="east" if r["zone"] == "west" else "west")
                shifted.append((semantic(changed), answer(changed)))
    all_pairs = [(semantic(x), y) for x, y in zip(cases, targets)] + shifted
    return {"states": len(cases), "views": views, "subsets": len(results),
            "sufficient": sum(s.conflicts == 0 for _, _, s in results),
            "selected": list(fields), "minimum_bytes": size, "arms": arms,
            "shifted_states": len(shifted), "combined_limits": asdict(limits(all_pairs)),
            "subset_results": [{"fields": list(f), "bytes": b, "conflicts": s.conflicts}
                               for b, f, s in results]}
