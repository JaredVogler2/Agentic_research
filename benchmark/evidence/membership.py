"""Server-side cache validation for deterministic row-local JSON contributions.

Call only with trusted revisions and a complete atomic change feed from the
authorized source. Missing evidence means refresh under current permissions.
"""

from dataclasses import dataclass

from .view_audit import key


@dataclass(frozen=True)
class Binding:
    scope: str  # binds principal, permissions, dataset, query and contract version
    revision: str

    def __post_init__(self):
        if not all(type(x) is str and x.strip() for x in (self.scope, self.revision)):
            raise ValueError("scope and immutable revision required")


@dataclass(frozen=True)
class Delta:
    start: Binding
    end: Binding
    changes: tuple[tuple[dict | None, dict | None], ...]
    complete: bool


@dataclass(frozen=True)
class Decision:
    reuse: bool
    images: int
    reason: str


def check(previous: Binding, current: Binding, delta: Delta | None, contribution) -> Decision:
    """None means excluded. Include stable identity in each attributed contribution.

    Valid only for order-independent answers derived from the multiset of
    contributions. Never use for joins, time-dependent predicates or top-k pages
    unless all dependencies are covered by scope and the delta contract.
    """
    if not isinstance(previous, Binding) or not isinstance(current, Binding):
        return Decision(False, 0, "missing binding")
    if previous.scope != current.scope:
        return Decision(False, 0, "scope changed")
    if previous == current:
        return Decision(True, 0, "same snapshot")
    if (not isinstance(delta, Delta) or delta.complete is not True
            or delta.start != previous or delta.end != current
            or type(delta.changes) is not tuple):
        return Decision(False, 0, "unproven transition")

    inspected = 0
    for change in delta.changes:
        if type(change) is not tuple or len(change) != 2 or change == (None, None):
            return Decision(False, inspected, "invalid change")
        values = []
        for image in change:
            if image is None:
                values.append(None)
                continue
            inspected += 1
            if type(image) is not dict:
                return Decision(False, inspected, "invalid row")
            try:
                value = contribution(image)
                values.append(None if value is None else key(value))
            except (KeyError, ValueError, TypeError, ArithmeticError, RecursionError):
                return Decision(False, inspected, "invalid contribution")
        if values[0] != values[1]:
            return Decision(False, inspected, "membership or evidence changed")
    return Decision(True, inspected, "unchanged contributions")
