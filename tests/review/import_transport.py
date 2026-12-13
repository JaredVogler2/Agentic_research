"""Self-authored, exhaustive synthetic Python import workload.

A graph index is only a fixture selector. It cannot be an observation. Compare
the returned view alone, excluding request IDs, input selectors and routing.
Each valid case also has two separately scored transport negative controls.
"""

from itertools import combinations


MODULES = ("m0", "m1", "m2", "m3")
EDGES = tuple((later, earlier) for earlier, later in combinations(MODULES, 2))
MASKS = range(1 << len(EDGES))
LOSS_EXPECTED = {"direct_importers": True, "edge_count": True, "graph": False, "dependents": False}
ROUTES = ("direct", "proxy")
MODES = ("valid", "tool_error", "text_conflict")


def workload(mask):
    """Generate only literal top-level imports. No dynamic loading or execution."""
    edges = {edge for i, edge in enumerate(EDGES) if mask & (1 << i)}
    sources = {name: "".join(f"import {dst}\n" for src, dst in sorted(edges) if src == name)
               for name in MODULES}
    # Oracle: a path starting at m0 in the reverse graph has strictly
    # increasing indices. Enumerate every nonempty choice of later modules.
    reachable = set()
    for length in range(1, len(MODULES)):
        for path in combinations(MODULES[1:], length):
            if all((src, dst) in edges for src, dst in zip(path, MODULES[:1] + path)):
                reachable.add(path[-1])
    return sources, sorted(reachable)
