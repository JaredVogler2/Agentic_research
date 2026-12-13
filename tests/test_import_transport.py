"""Regression checks for the public, synthetic MCP transfer experiment."""

import importlib.util
from pathlib import Path

from benchmark.evidence.views import JsonRpcSession


def load_lab():
    path = Path(__file__).parent / "review/import_transport.py"
    spec = importlib.util.spec_from_file_location("import_transport", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_static_import_tasks():
    lab = load_lab()
    graphs = [lab.workload(mask)[0] for mask in lab.MASKS]
    assert len(set(map(lab.key, graphs))) == 64
    chain = {"m0": "", "m1": "import m0\n", "m2": "import m1\n", "m3": "import m2\n"}
    views = lab.ast_views(chain)
    assert views["direct_importers"] == ["m1"]
    assert views["dependents"] == ["m1", "m2", "m3"]
    assert lab.workload(graphs.index(chain))[1] == views["dependents"]


def test_import_transfer():
    result = load_lab().evaluate()
    assert result["passed"]
    assert result["ast_agreement"] == result["graphs"] == 64
    for run in result["routes"].values():
        assert run["views"] == result["local"]
        for cell in run["calls"].values():
            assert cell["assigned"] == cell["attempted"] == cell["matched"] == 256
        for name, view in run["views"].items():
            assert bool(view["ambiguous_views"]) == (name in ("direct_importers", "edge_count"))


def test_failed_call_retained(monkeypatch):
    real = JsonRpcSession.request
    missed = []

    def interrupted(session, method, params=None):
        if method == "tools/call" and not missed:
            missed.append(True)
            raise RuntimeError("synthetic exception with private details")
        return real(session, method, params)

    monkeypatch.setattr(JsonRpcSession, "request", interrupted)
    result = load_lab().evaluate()
    assert not result["passed"]
    direct = result["routes"]["direct"]
    assert direct["failures"] == [[0, "direct_importers", "valid", "RuntimeError"]]
    assert direct["calls"]["valid"] == {"assigned": 256, "attempted": 256, "matched": 255}
    assert direct["views"]["direct_importers"] == {"assigned": 64, "observed": 63, "complete": False}
    assert not result["routes"]["proxy"]["failures"]
