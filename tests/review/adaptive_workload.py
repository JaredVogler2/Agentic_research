"""Frozen self-authored workload for the adaptive invalidation follow-up.

One independent transition per case. The feed and table sizes are source
metadata. Missing means the source provides no estimate. No policy imports.
"""

from warehouse import row


def workload():
    for n in (24, 96, 384):
        old = [row(i, i % 3) for i in range(n)]

        def scenario(kind, changes, evidence="valid"):
            current = list(old)
            for _, after in changes:
                current[int(after["id"])] = after
            feed_images = None if evidence in {"no-feed-size", "missing"} else 2 * len(changes)
            scan_images = None if evidence == "no-scan-size" else n
            return n, kind, old, current, changes, evidence, feed_images, scan_images

        # Matched edits. The same excluded shelf enters at either end of the
        # feed. The irrelevant alternative only updates annotations.
        entrant = (old[0], dict(old[0], ready=True, units=5))
        for density, count in (("sparse", n // 8), ("tie", n // 2), ("dense", 3 * n // 4)):
            notes = [(r, dict(r, note="audited")) for r in old[:count]]
            yield scenario(density + "-irrelevant", notes)
            yield scenario(density + "-early", [entrant] + notes[1:])
            yield scenario(density + "-late", notes[1:] + [entrant])

        # Include size uncertainty on both answer-preserving and material edits.
        for evidence in ("no-feed-size", "no-scan-size"):
            yield scenario(evidence + "-irrelevant", [(old[1], dict(old[1], note="ok"))], evidence)
            yield scenario(evidence + "-entrant", [entrant], evidence)
        for evidence in ("missing", "scope", "gap", "incomplete"):
            yield scenario(evidence, [entrant], evidence)
        yield scenario("same", [], "no-feed-size")
