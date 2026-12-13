import io
import sys

import pytest

from benchmark.evidence.view_audit import audit, main


def test_off_anchor_and_duplicate_witnesses():
    a = audit(iter([(0, 0), ({"a": 1, "b": 2}, False), ({"b": 2, "a": 1}, 0),
                    ({"a": 1, "b": 2}, 2), (0, 3)]))
    assert a.witnesses == [(1, 2), (0, 4)]
    assert (a.probes, a.distinct_views) == (5, 2)
    assert not audit([([1, 2], 0), ([2, 1], 1)]).witnesses


@pytest.mark.parametrize("invalid", [[], [(0, 1)], [(1, float("nan")), (1, 1)], [({2: 1}, 1), (0, ())]])
def test_reject_invalid(invalid):
    with pytest.raises(ValueError):
        audit(invalid)


@pytest.mark.parametrize("value, code", [
    ('[{"view":0,"answer":"private"},{"view":0,"answer":2}]', 1),
    ('[{"view":1,"answer":"private"},{"view":0,"answer":2}]', 0),
    ('[{"view":0,"answer":"private","answer":1},{"view":0,"answer":2}]', 2),
])
def test_ci_exit_and_no_echo(value, code, monkeypatch, capsys):
    monkeypatch.setattr(sys, "stdin", io.StringIO(value))
    assert main() == code
    assert "private" not in str(capsys.readouterr())
