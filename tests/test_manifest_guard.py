import json

import pytest

from benchmark.evidence_budget import build_manifest


def scan(tmp_path, **changes):
    guard = ".kiro/hooks/scripts/sql_guard.py"
    hook = {"trigger": "PreToolUse", "matcher": "@bounded",
            "action": {"type": "command", "command": "python3 " + guard}, **changes}
    for name, doc in [
        (".kiro/settings/mcp.proxy.example.json", {"mcpServers": {"bounded": {"disabled": True}}}),
        ("proxy/proxy.example.json", {"upstreams": {"sqlserver": {}}}),
        (".kiro/hooks/sql-write-guard.json", {"version": "v1", "hooks": [hook]}),
        (guard, "stub"),
    ]:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(doc))
    return {f["code"]: f["level"] for f in build_manifest(tmp_path)["findings"]}


def test_example_only_guard_and_unknown_server(tmp_path):
    assert scan(tmp_path) == {"example-only-guard": "warning"}
    assert scan(tmp_path, matcher="@absent")["unknown-hook-server"] == "error"


@pytest.mark.parametrize("change", [{"enabled": False}, {"matcher": "@bounded/other"},
                                     {"action": {"type": "command", "command": "true"}},
                                     {"trigger": "PostToolUse"}])
def test_unrelated_hooks_cannot_clear_warning(tmp_path, change):
    findings = scan(tmp_path, **change)
    assert findings["proxied-sql-hook-gap"] == "warning"
    assert findings["unknown-hook-server"] == "error"
