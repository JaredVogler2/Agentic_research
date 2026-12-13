import pytest
from benchmark.evidence.synthesis import Limits, limits, screen, choose


def test_certainty_and_optimum_differ_with_uneven_multiplicity():
    pairs = [(False, 1), (False, 1), (False, 2), (0, 2)]
    assert limits(pairs) == Limits(4, 2, 1, 3, 1)
    assert limits(reversed(pairs)) == limits(pairs)


def test_no_solution_constant_target_and_utf8_ties():
    assert choose(screen([({}, 1), ({}, 2)])) is None
    assert choose(screen([({"a": 1}, 2), ({"a": 2}, 2)]))[1] == ()
    rows = [({"é": 1, "b": 1, "a": 1}, 1), ({"é": 2, "b": 2, "a": 2}, 2)]
    assert choose(screen(rows))[:2] == (14, ("a",))
    with pytest.raises(ValueError):
        screen(rows, max_fields=2)


@pytest.mark.parametrize("bad", [[], [({}, 1)], [({"a": 2}, 3), ({}, 2)]])
def test_bad_records(bad):
    with pytest.raises(ValueError):
        screen(bad)
