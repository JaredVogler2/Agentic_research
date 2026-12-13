"""Check per-call telemetry against contradictory synthetic pages."""

import json

import pytest

from proxy.kiro_mcp_proxy import DEFAULT_POLICY, Proxy


def observe(tmp_path, page, *, args=None, error=False, structured=False, policy=None):
    payload = {"content": [{"type": "text", "text": json.dumps(page)}], "isError": error}
    if structured:
        payload = {"content": [], "structuredContent": page, "isError": error}

    class Fake:
        def request(self, method, params):
            return payload

    path = tmp_path / "events.jsonl"
    config = {"upstreams": {}, "policy": dict(DEFAULT_POLICY, **(policy or {}))}
    proxy = Proxy(config, events_file=path)
    proxy.upstreams["test"] = Fake()
    proxy.tools = {"test__page": ("test", {"name": "page"})}
    proxy.call_tool("test__page", args or {})
    return json.loads(path.read_text().splitlines()[-1])


@pytest.mark.parametrize("page,kwargs", [
    ({"rows": [], "next_cursor": None, "total": 0}, {"error": True}),
    ({"next_cursor": None}, {}),
    ({"rows": [1], "next_cursor": None, "has_more": True, "total": 1}, {}),
    ({"rows": [1], "next_cursor": None, "total": 0}, {}),
    ({"rows": [1], "next_cursor": None, "total": True}, {}),
    ({"rows": [1], "next_cursor": None}, {"args": {"cursor": "later"}}),
    ({"rows": [1], "next_cursor": None, "total": 1}, {"policy": {"max_rows": 0}}),
])
def test_reject_false_complete(tmp_path, page, kwargs):
    assert observe(tmp_path, page, **kwargs)["coverage"] != "complete"


@pytest.mark.parametrize("structured", [False, True])
def test_terminal_zero(tmp_path, structured):
    event = observe(tmp_path, {"rows": [], "total": 0, "has_more": False}, structured=structured)
    assert event["coverage"] == "complete"
    assert event["fetched_rows"] == 0


def test_invalid_page_size_never_becomes_telemetry_payload(tmp_path):
    observe(tmp_path, {"rows": []}, args={"per_page": {"opaque": "example-value"}})
    assert "example-value" not in (tmp_path / "events.jsonl").read_text()
