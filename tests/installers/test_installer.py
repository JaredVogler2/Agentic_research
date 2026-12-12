"""Tests for installers/install.sh and installers/build_power.py.

Each test runs the real installer with HOME set to a temp directory. PowerShell
tests run only when pwsh is on PATH; the PowerShell launcher is otherwise untested.
"""
import json
import os
import shutil
import subprocess
import sys

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SH = os.path.join(REPO, "installers", "install.sh")
PS1 = os.path.join(REPO, "installers", "install.ps1")

pytestmark = pytest.mark.skipif(shutil.which("bash") is None, reason="bash not available")


def run(home, *args, script=SH):
    env = dict(os.environ, HOME=str(home), USERPROFILE=str(home))
    return subprocess.run(["bash", script, *args], env=env, cwd=REPO,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)


def snapshot(root):
    out = {}
    for dirpath, _d, files in os.walk(root):
        for name in files:
            path = os.path.join(dirpath, name)
            with open(path, "rb") as handle:
                out[os.path.relpath(path, root)] = handle.read()
    return out


def baks(root):
    return [f for _d, _s, fs in os.walk(root) for f in fs if ".bak-" in f]


def test_dry_run_writes_nothing(tmp_path):
    res = run(tmp_path, "--dry-run", "--scope", "user")
    assert res.returncode == 0, res.stderr
    assert "create" in res.stdout and "DRY RUN" in res.stdout
    assert list(tmp_path.iterdir()) == []


def test_fresh_install_creates_expected_files(tmp_path):
    res = run(tmp_path, "--yes")
    assert res.returncode == 0, res.stderr
    kiro = tmp_path / ".kiro"
    for rel in ["steering/security.md", "hooks/secret-guard.json", "hooks/scripts/secret_guard.py",
                "agents/reviewer.json", "skills/gitlab-mr-review/SKILL.md",
                "tools/kiro-mcp-proxy/kiro_mcp_proxy.py", ".agentic-research-manifest.json"]:
        assert (kiro / rel).is_file(), rel
    assert not (kiro / "settings" / "mcp.json").exists()  # mcp not in default components
    assert not (kiro / "steering" / "product.md").exists()  # repo-specific
    hook = json.loads((kiro / "hooks" / "secret-guard.json").read_text())
    cmd = hook["hooks"][0]["action"]["command"]
    assert str(kiro / "hooks" / "scripts" / "secret_guard.py") in cmd
    assert cmd.split()[0] in ("python3", "python", "py")


def test_second_run_is_identical_and_makes_no_backups(tmp_path):
    assert run(tmp_path, "--yes", "--components", "steering,hooks,agents,skills,mcp,proxy").returncode == 0
    first = snapshot(tmp_path)
    res = run(tmp_path, "--yes", "--components", "steering,hooks,agents,skills,mcp,proxy")
    assert res.returncode == 0, res.stderr
    assert snapshot(tmp_path) == first
    assert baks(tmp_path) == []


def test_edited_file_gets_backup(tmp_path):
    run(tmp_path, "--yes")
    target = tmp_path / ".kiro" / "steering" / "security.md"
    original = target.read_text()
    target.write_text(original + "\nmy local rule\n")
    res = run(tmp_path, "--yes")
    assert res.returncode == 0, res.stderr
    found = [f for f in os.listdir(target.parent) if f.startswith("security.md.bak-")]
    assert len(found) == 1
    assert "my local rule" in (target.parent / found[0]).read_text()
    assert target.read_text() == original
    # A third run is stable again.
    before = snapshot(tmp_path)
    run(tmp_path, "--yes")
    assert snapshot(tmp_path) == before


def test_uninstall_removes_only_unmodified(tmp_path):
    run(tmp_path, "--yes")
    kiro = tmp_path / ".kiro"
    edited = kiro / "steering" / "security.md"
    edited.write_text("mine\n")
    other = kiro / "steering" / "my-own.md"
    other.write_text("keep me\n")
    res = run(tmp_path, "--yes", "--uninstall")
    assert res.returncode == 0, res.stderr
    assert edited.read_text() == "mine\n"
    assert other.read_text() == "keep me\n"
    assert not (kiro / "agents").exists()
    assert not (kiro / "hooks").exists()
    assert not (kiro / "steering" / "context-hygiene.md").exists()
    assert "keep" in res.stdout


def test_mcp_merge_keeps_existing_servers(tmp_path):
    settings = tmp_path / ".kiro" / "settings"
    settings.mkdir(parents=True)
    mine = {"mcpServers": {"gitlab": {"url": "https://git.mine.example/mcp", "disabled": False},
                           "extra": {"command": "x"}}, "other": 1}
    (settings / "mcp.json").write_text(json.dumps(mine))
    res = run(tmp_path, "--yes", "--components", "mcp")
    assert res.returncode == 0, res.stderr
    merged = json.loads((settings / "mcp.json").read_text())
    assert merged["mcpServers"]["gitlab"] == mine["mcpServers"]["gitlab"]
    assert merged["mcpServers"]["extra"] == {"command": "x"}
    assert merged["other"] == 1
    for name in ("gitlab-write", "teradata", "sqlserver"):
        assert merged["mcpServers"][name]["disabled"] is True
    assert [f for f in os.listdir(settings) if f.startswith("mcp.json.bak-")]
    # Uninstall removes only the added servers.
    run(tmp_path, "--yes", "--uninstall", "--components", "mcp")
    after = json.loads((settings / "mcp.json").read_text())
    assert set(after["mcpServers"]) == {"gitlab", "extra"}


def test_mcp_invalid_json_fails_without_changes(tmp_path):
    settings = tmp_path / ".kiro" / "settings"
    settings.mkdir(parents=True)
    (settings / "mcp.json").write_text("{not json")
    res = run(tmp_path, "--yes", "--components", "mcp")
    assert res.returncode != 0
    assert (settings / "mcp.json").read_text() == "{not json"


def test_workspace_scope_uses_relative_hook_paths_and_never_copies_env(tmp_path):
    home = tmp_path / "home"
    work = tmp_path / "work"
    home.mkdir()
    work.mkdir()
    (work / ".env").write_text("SECRET=1\n")
    res = run(home, "--yes", "--scope", "workspace", "--target", str(work))
    assert res.returncode == 0, res.stderr
    assert list(home.iterdir()) == []
    hook = json.loads((work / ".kiro" / "hooks" / "sql-write-guard.json").read_text())
    assert ".kiro/hooks/scripts/sql_guard.py" in hook["hooks"][0]["action"]["command"]
    assert not any(n.startswith(".env") for _d, _s, fs in os.walk(work / ".kiro") for n in fs)
    assert (work / ".env").read_text() == "SECRET=1\n"


def test_bad_flags_exit_nonzero(tmp_path):
    assert run(tmp_path, "--components", "bogus", "--yes").returncode == 2
    assert run(tmp_path, "--target", str(tmp_path), "--yes").returncode == 2
    assert run(tmp_path).returncode == 2  # non-interactive without --yes


@pytest.mark.skipif(shutil.which("pwsh") is None,
                    reason="pwsh not installed: install.ps1 is untested on this machine")
def test_powershell_launcher_dry_run(tmp_path):
    env = dict(os.environ, HOME=str(tmp_path), USERPROFILE=str(tmp_path))
    res = subprocess.run(["pwsh", "-NoProfile", "-File", PS1, "--dry-run"], env=env,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
    assert res.returncode == 0, res.stderr
    assert list(tmp_path.iterdir()) == []


def test_power_is_in_sync_and_valid():
    res = subprocess.run([sys.executable, os.path.join(REPO, "installers", "build_power.py"), "--check"],
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
    assert res.returncode == 0, res.stderr
    root = os.path.join(REPO, "power", "kiro-agentic-research")
    plugin = json.load(open(os.path.join(root, "plugin.json"), encoding="utf-8"))
    assert plugin["name"] == "kiro-agentic-research"
    assert plugin["version"] and plugin["description"] and plugin["author"]["name"]
    assert "gitlab" in plugin["keywords"] and "teradata" in plugin["keywords"]
    mcp = json.load(open(os.path.join(root, "mcp.json"), encoding="utf-8"))
    text = json.dumps(mcp)
    assert "glpat" not in text
    for server in mcp["mcpServers"].values():
        assert server["extensions"]["dev.kiro"]["disabled"] is True
        for value in server["env"].values():
            assert value.startswith("${") and value.endswith("}")
    assert not os.path.exists(os.path.join(root, "hooks.json"))
    assert not os.path.exists(os.path.join(root, "hooks"))


def test_print_notes_hook_script(tmp_path):
    script = os.path.join(REPO, ".kiro", "hooks", "scripts", "print_notes.py")
    res = subprocess.run([sys.executable, script], cwd=tmp_path, stdout=subprocess.PIPE, universal_newlines=True)
    assert res.returncode == 0 and res.stdout == ""
    (tmp_path / "docs" / "notes").mkdir(parents=True)
    (tmp_path / "docs" / "notes" / "current-state.md").write_text("state\n")
    res = subprocess.run([sys.executable, script], cwd=tmp_path, stdout=subprocess.PIPE, universal_newlines=True)
    assert res.stdout == "state\n"


def test_uninstall_with_invalid_mcp_json_is_clean_error(tmp_path):
    assert run(tmp_path, "--yes", "--components", "mcp").returncode == 0
    path = tmp_path / ".kiro" / "settings" / "mcp.json"
    path.write_text("{broken")
    res = run(tmp_path, "--yes", "--uninstall", "--components", "mcp")
    assert res.returncode != 0
    assert "not valid JSON" in res.stderr
    assert "Traceback" not in res.stderr
    assert path.read_text() == "{broken"


def test_force_uninstall_removes_edited_files_after_backup(tmp_path):
    run(tmp_path, "--yes")
    edited = tmp_path / ".kiro" / "steering" / "security.md"
    edited.write_text("mine\n")
    res = run(tmp_path, "--yes", "--uninstall", "--force")
    assert res.returncode == 0, res.stderr
    assert not edited.exists()
    assert baks(tmp_path / ".kiro")
