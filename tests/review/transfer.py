"""Follow-up distribution shift, no change to original decoder or scoring."""

from limits import features, unpack
from warehouse import answer, states


def evaluate(selected_fields):
    arms = {name: dict(assigned=0, correct=0, calls=0, failures=0, early=0, early_errors=0)
            for name in ("plain", "compiled", "selective")}
    for case in states():
        for index, shelf in enumerate(case):
            if not shelf["ready"]:
                continue
            rows = case.copy()
            rows[index] = dict(shelf, zone="west" if shelf["zone"] == "east" else "east")
            target = answer(rows)
            for name, keys in (("plain", ("ids", "zones")), ("compiled", selected_fields),
                               ("selective", ("ids", "total"))):
                arm = arms[name]
                arm["assigned"] += 1
                arm["calls"] += 1
                try:
                    projection = features(rows)
                    msg = {k: projection[k] for k in keys}
                    result = unpack(msg)
                    if name == "selective" and result is None:
                        arm["calls"] += 1
                        result = unpack({**msg, "east": projection["east"]})
                    else:
                        arm["early"] += 1
                        arm["early_errors"] += int(result != target)
                    arm["correct"] += int(result == target)
                except (KeyError, TypeError, ValueError):
                    arm["failures"] += 1
    return arms
