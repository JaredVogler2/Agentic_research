"""Run the hook scripts as Kiro does: event JSON on stdin, exit code and stderr out."""
import json
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / ".kiro" / "hooks" / "scripts"


def run(script, tool_name, tool_input, tmp_path):
    event = {
        "hook_event_name": "PreToolUse",
        "tool_name": tool_name,
        "tool_input": tool_input,
        "cwd": str(tmp_path),
    }
    return subprocess.run(
        [sys.executable, str(SCRIPTS / script)],
        input=json.dumps(event),
        capture_output=True,
        text=True,
        timeout=20,
    )


def test_secret_guard_blocks_gitlab_token(tmp_path):
    token = "glpat-" + "a" * 24
    r = run("secret_guard.py", "fs_write", {"path": "a.txt", "content": token}, tmp_path)
    assert r.returncode == 2
    assert "secret_guard" in r.stderr


def test_secret_guard_blocks_env_file_read(tmp_path):
    r = run("secret_guard.py", "fs_read", {"path": ".env"}, tmp_path)
    assert r.returncode == 2
    assert ".env" in r.stderr


def test_secret_guard_blocks_ssh_in_shell(tmp_path):
    r = run("secret_guard.py", "execute_bash", {"command": "cat ~/.ssh/id_rsa"}, tmp_path)
    assert r.returncode == 2


def test_secret_guard_allows_env_example_and_env_reference(tmp_path):
    r = run("secret_guard.py", "fs_read", {"path": ".env.example"}, tmp_path)
    assert r.returncode == 0 and r.stderr == ""
    r = run("secret_guard.py", "fs_write", {"path": "a.json", "content": "password=${DB_PASSWORD}"}, tmp_path)
    assert r.returncode == 0


def test_secret_guard_ignores_bad_stdin(tmp_path):
    r = subprocess.run([sys.executable, str(SCRIPTS / "secret_guard.py")], input="not json", capture_output=True, text=True)
    assert r.returncode == 0


def test_sql_guard_blocks_write_sql_to_mcp(tmp_path):
    r = run("sql_guard.py", "mcp_teradata_query", {"sql": "DROP TABLE x"}, tmp_path)
    assert r.returncode == 2
    assert "sql_guard" in r.stderr and "DROP" in r.stderr


def test_sql_guard_allows_select(tmp_path):
    r = run("sql_guard.py", "mcp_sqlserver_query", {"sql": "SELECT TOP 10 a FROM t -- DELETE note"}, tmp_path)
    assert r.returncode == 0 and r.stderr == ""


def test_sql_guard_blocks_shell_client_with_write(tmp_path):
    r = run("sql_guard.py", "execute_bash", {"command": "sqlcmd -Q \"UPDATE t SET a=1\""}, tmp_path)
    assert r.returncode == 2


def test_sql_guard_scans_sql_script_from_shell(tmp_path):
    script = tmp_path / "w.sql"
    script.write_text("INSERT INTO t VALUES (1);")
    r = run("sql_guard.py", "execute_bash", {"command": "sqlcmd -i %s" % script}, tmp_path)
    assert r.returncode == 2
    script.write_text("SELECT 1;")
    r = run("sql_guard.py", "execute_bash", {"command": "sqlcmd -i %s" % script}, tmp_path)
    assert r.returncode == 0


def test_sql_guard_ignores_non_db_shell(tmp_path):
    r = run("sql_guard.py", "execute_bash", {"command": "ls -la"}, tmp_path)
    assert r.returncode == 0


def test_sql_guard_proxy_selector_and_nested_call(tmp_path):
    config = json.loads((SCRIPTS.parent / "sql-write-guard.json").read_text())
    guards = {item["matcher"]: item["action"]["command"] for item in config["hooks"]
              if item["trigger"] == "PreToolUse"}
    assert guards["@bounded"] == guards["@teradata"] == guards["@sqlserver"]
    assert guards["@bounded"].endswith("sql_guard.py")
    for name in ("mcp_bounded_teradata__base_readquery", "mcp_bounded_sqlserver__read"):
        assert run("sql_guard.py", name, {"sql": "DROP TABLE x"}, tmp_path).returncode == 2
        assert run("sql_guard.py", name, {"sql": "SELECT 1"}, tmp_path).returncode == 0
    request = {"tool": "sqlserver__read", "arguments": {"sql": "DELETE FROM x"}}
    assert run("sql_guard.py", "mcp_bounded_describe_sqlserver", request, tmp_path).returncode == 2
    assert run("sql_guard.py", "mcp_bounded_gitlab__get_issue",
               {"title": "merge update"}, tmp_path).returncode == 0


def test_sql_guard_mcp_command_is_not_shell(tmp_path):
    for name in ("mcp_sqlserver_read", "mcp_bounded_sqlserver__read"):
        assert run("sql_guard.py", name, {"command": "DROP TABLE x"}, tmp_path).returncode == 2
