import pytest

from benchmark.evidence.membership import Binding, Delta, check

OLD = Binding("s", "a")
NEW = Binding("s", "b")
ROW = {"id": "1", "score": 0}


def project(row):
    return row if row["score"] > 0 else None


def test_scope_and_chain():
    with pytest.raises(ValueError):
        Binding("", "a")
    assert check(OLD, OLD, None, project).reuse
    assert not check(OLD, Binding("other", "a"), None, project).reuse
    for delta in (None, Delta(NEW, OLD, (), True), Delta(OLD, NEW, (), 1),
                  Delta(OLD, NEW, (), False), Delta(NEW, NEW, (), True)):
        assert not check(OLD, NEW, delta, project).reuse
    assert check(OLD, NEW, Delta(OLD, NEW, (), True), project).reuse


@pytest.mark.parametrize("change", [(None, None), ({}, None), (ROW,), (ROW, dict(ROW, score=1)),
                                     (dict(ROW, score=1), None), (None, dict(ROW, score=1))])
def test_refresh_on_invalid_or_material_change(change):
    assert not check(OLD, NEW, Delta(OLD, NEW, (change,), True), project).reuse


def test_ignore_nonmembers_and_stop_at_first_change():
    delta = Delta(OLD, NEW, ((None, ROW), (ROW, None)), True)
    result = check(OLD, NEW, delta, project)
    assert result.reuse and result.images == 2
    delta = Delta(OLD, NEW, ((None, dict(ROW, score=1)), (ROW, None)), True)
    assert check(OLD, NEW, delta, project).images == 1
