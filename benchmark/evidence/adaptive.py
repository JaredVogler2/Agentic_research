"""Optional size gate for the server-side membership validator."""

from .membership import Binding, Decision, Delta, check


def check_adaptive(previous: Binding, current: Binding, delta: Delta | None, contribution,
                   *, feed_images: int | None, scan_images: int | None) -> Decision:
    """Validate only when the advertised change feed is cheaper than a scan.

    Both sizes are trusted source metadata. A feed size counts each non-null
    before and after image. Never inspect row content to estimate these sizes.
    Estimates select a strategy only. They cannot certify unchanged evidence.
    All freshness and contribution restrictions of membership.check apply.
    """
    if not isinstance(previous, Binding) or not isinstance(current, Binding):
        return Decision(False, 0, "missing binding")
    if previous == current or previous.scope != current.scope:
        return check(previous, current, None, contribution)
    if any(type(n) is not int or n < 0 for n in (feed_images, scan_images)):
        return Decision(False, 0, "missing or invalid size estimate")
    if feed_images >= scan_images:
        return Decision(False, 0, "scan no larger than feed")
    return check(previous, current, delta, contribution)
