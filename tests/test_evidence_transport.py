"""Adversarial examples for the versioned synthetic evidence protocol."""

import copy
import json
import sys
from pathlib import Path

import pytest

from benchmark.evidence.views import (
    OUTPUT_SCHEMA, TOOL_NAME, JsonRpcSession, ViewService, initialize_session,
    mcp_result, tool_definitions, validate_transport,
)

ROOT = Path(__file__).resolve().parents[1]


def exact():
    fixture = {"jobs": [{"charge_code": "CC4", "actual_hours": 1, "job_id": "J1"}]}
    return ViewService(fixture).invoke({})


@pytest.mark.parametrize("field,bad", [
    ("query", None), ("snapshot_id", []), ("receipt", {}),
    ("answer", {"actual_hours": True, "contributor_count": 1, "source_job_ids": ["J1"]}),
    ("answer", {"actual_hours": 1, "contributor_count": 2, "source_job_ids": ["J1"]}),
])
def test_invalid_envelope(field, bad):
    envelope = exact()
    envelope[field] = bad
    assert not validate_transport(mcp_result(envelope))["passed"]


def test_discovered_schema_drift():
    schema = copy.deepcopy(OUTPUT_SCHEMA)
    schema["properties"]["snapshot_id"] = {"type": "integer"}
    assert not validate_transport(mcp_result(exact()), schema)["passed"]


def test_ambiguous_text_and_json_boolean():
    result = mcp_result(exact())
    ambiguous = copy.deepcopy(result)
    ambiguous["content"].insert(0, {"type": "text", "text": "a different answer"})
    assert not validate_transport(ambiguous)["passed"]
    result["structuredContent"]["answer"]["actual_hours"] = True
    assert not validate_transport(result)["passed"]


@pytest.mark.parametrize("via_proxy", [False, True])
def test_wire_modes(tmp_path, via_proxy):
    # A scripted stdio server sends each shape over both discovery and call paths.
    server = tmp_path / "server.py"
    server.write_text("""
import json
import sys

tools, responses = json.load(open(sys.argv[1]))
ready = False
for line in sys.stdin:
    message = json.loads(line)
    if 'id' not in message:
        ready = message['method'] == 'notifications/initialized'
        continue
    if message['method'] == 'initialize':
        result = {'protocolVersion': '2025-06-18', 'capabilities': {'tools': {}}}
    elif message['method'] == 'tools/list':
        assert ready
        result = {'tools': tools}
    else:
        result = responses.pop(0)
    print(json.dumps({'jsonrpc': '2.0', 'id': message['id'], 'result': result}), flush=True)
""")
    combined = mcp_result(exact())
    mismatch = copy.deepcopy(combined)
    mismatch["structuredContent"]["answer"]["actual_hours"] = 99
    cases = [
        ({"content": combined["content"]}, True),
        ({"structuredContent": combined["structuredContent"], "content": []}, True),
        (combined, True),
        (mismatch, False),
        (dict(combined, isError=True), False),
    ]
    cases_path = tmp_path / "cases.json"
    cases_path.write_text(json.dumps([tool_definitions(), [result for result, _ in cases]]))
    command, name = [sys.executable, str(server), str(cases_path)], TOOL_NAME
    if via_proxy:
        path = tmp_path / "proxy.json"
        path.write_text(json.dumps({"upstreams": {"test": {"command": command[0], "args": command[1:]}}}))
        command = [sys.executable, str(ROOT / "proxy/kiro_mcp_proxy.py"), "--config", str(path)]
        name = "test__" + name
    session = JsonRpcSession(command)
    try:
        initialize_session(session)
        tools = session.request("tools/list")["tools"]
        schema = next(tool["outputSchema"] for tool in tools if tool["name"] == name)
        for _, expected in cases:
            result = session.request("tools/call", {"name": name, "arguments": {}})
            assert validate_transport(result, schema)["passed"] is expected
    finally:
        session.close()


@pytest.mark.parametrize("policy", [{"max_chars": 20}, {"redact_patterns": ["J1"]}])
def test_schema_bound_projection_damage_is_explicit(tmp_path, policy):
    from proxy.kiro_mcp_proxy import DEFAULT_POLICY, Proxy

    class Fake:
        def request(self, method, params):
            return mcp_result(exact())

    config = {"upstreams": {}, "policy": dict(DEFAULT_POLICY, spill_dir=str(tmp_path), **policy)}
    proxy = Proxy(config)
    proxy.upstreams["fixture"] = Fake()
    proxy.tools = {"fixture__view": ("fixture", tool_definitions()[0])}
    result = proxy.call_tool("fixture__view", {})
    assert result["isError"] is True
    assert "structuredContent" not in result
    assert not validate_transport(result)["passed"]
