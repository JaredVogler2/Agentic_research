"""The gate must skip work without ever certifying freshness by size alone."""

import pytest

from benchmark.evidence.adaptive import check_adaptive
from benchmark.evidence.membership import Binding, Delta


OLD = Binding("a", "r0")
NEW = Binding("a", "r1")
NOTE = ({"x": 1}, {"x": 1, "note": "updated"})
FEED = Delta(OLD, NEW, (NOTE,), True)


def refuse_read(row):
    pytest.fail("unexpected row inspection")


@pytest.mark.parametrize("feed, scan", [(2, 2), (2, 1), (None, 9), (1, None), (-1, 2),
                                         (True, 8), (0, False), (2.0, 3), (2, "3")])
def test_skip_unprofitable_or_unpriced_feed(feed, scan):
    decision = check_adaptive(OLD, NEW, FEED, refuse_read, feed_images=feed, scan_images=scan)
    assert not decision.reuse and decision.images == 0


def test_authorized_revision_can_be_reused_without_sizes():
    assert check_adaptive(OLD, OLD, None, refuse_read, feed_images=None, scan_images=None).reuse
    other = Binding("b", "r0")
    assert not check_adaptive(OLD, other, None, refuse_read, feed_images=0, scan_images=1).reuse


@pytest.mark.parametrize("feed", [None, Delta(OLD, NEW, (NOTE,), False),
                                  Delta(NEW, NEW, (NOTE,), True)])
def test_small_or_empty_advertisement_cannot_certify_a_broken_feed(feed):
    decision = check_adaptive(OLD, NEW, feed, refuse_read, feed_images=0, scan_images=3)
    assert not decision.reuse and decision.images == 0


def test_cheap_feed_still_requires_projection_validation():
    decision = check_adaptive(OLD, NEW, FEED, lambda r: r["x"], feed_images=2, scan_images=3)
    assert decision.reuse and decision.images == 2
    changed = Delta(OLD, NEW, ((None, {"x": 1}), NOTE), True)
    decision = check_adaptive(OLD, NEW, changed, lambda r: r["x"], feed_images=3, scan_images=4)
    assert not decision.reuse and decision.images == 1
