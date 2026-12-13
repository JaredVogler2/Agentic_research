"""Challenge Stage 04's synthetic cursor adapter and source binding."""

import pytest

from benchmark.evidence import metering


@pytest.mark.parametrize("overrides,total", [
    ({"rows": [{"id": 1}, {"id": 1}]}, 2),
    ({"snapshot": None}, 1),
    ({"has_more": True}, 1),
    ({"rows": [{"id": 1}, {"id": 2}]}, 1),
    ({}, True),
])
def test_require_consistent_terminal_page(overrides, total):
    page = dict({"rows": [{"id": 1}], "snapshot": "s", "next_cursor": None}, **overrides)
    result = metering.consume_pager(metering.ScenarioPager({"start": page}, source_total=total))
    assert result["complete"] is False


def test_missing_terminal_field():
    result = metering.consume_pager(metering.ScenarioPager(
        {"start": {"rows": [{"id": 1}], "snapshot": "s"}}, source_total=1))
    assert not result["complete"]


def test_cross_page_duplicate():
    result = metering.consume_pager(metering.ScenarioPager({
        "start": {"rows": [{"id": 1}], "snapshot": "s", "next_cursor": "next"},
        "next": {"rows": [{"id": 1}], "snapshot": "s", "next_cursor": None},
    }, source_total=2))
    assert not result["complete"]


def test_empty_page_complete():
    result = metering.consume_pager(metering.ScenarioPager({
        "start": {"rows": [], "snapshot": "s", "next_cursor": None}
    }, source_total=0))
    assert result["complete"]
