#!/usr/bin/env python3
"""Regenerate power/kiro-agentic-research/ from .kiro/ so there is one source of truth.

Usage:
  python3 installers/build_power.py           write power/kiro-agentic-research
  python3 installers/build_power.py --check   exit 1 if the checked-in power differs

Hooks and agents are NOT part of the generated power. The Agent Plugins hook
format does not use the exit-code blocking rules of native Kiro hooks, so the
guards ship through installers/install.sh and install.ps1.
"""
import argparse
import json
import os
import re
import shutil
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(REPO, ".kiro")
OUT = os.path.join(REPO, "power", "kiro-agentic-research")

STEERING = ["context-hygiene", "mcp-usage", "security", "sql-gotchas", "gitlab-gotchas"]
VERSION = "0.1.0"

PLUGIN = {
    "$schema": "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json",
    "name": "kiro-agentic-research",
    "version": VERSION,
    "description": "Bounded, read-only-first workflows for GitLab merge requests, Teradata and SQL Server through MCP, with token-cost and context hygiene rules.",
    "author": {"name": "JaredVogler2", "url": "https://github.com/JaredVogler2"},
    "keywords": [
        "gitlab", "merge request", "teradata", "sql server", "sqlserver", "mcp",
        "token cost", "context", "sql review", "query tuning",
    ],
    "homepage": "https://github.com/JaredVogler2/Agentic_research",
    "repository": "https://github.com/JaredVogler2/Agentic_research",
}

# Release tag of the proxy that receives the credentials below. Create this tag on the repository
# before publishing the power, and bump it together with proxy/pyproject.toml.
PROXY_REF = "v0.1.0"

MCP = {
    "$schema": "https://agent-plugins.org/schemas/1.0.0/mcp.schema.json",
    "mcpServers": {
        "bounded": {
            "type": "stdio",
            "command": "uvx",
            "args": [
                "--from",
                "git+https://github.com/JaredVogler2/Agentic_research@" + PROXY_REF + "#subdirectory=proxy",
                "kiro-mcp-proxy",
            ],
            "env": {
                "KIRO_MCP_PROXY_CONFIG": "${KIRO_MCP_PROXY_CONFIG}",
                "GITLAB_TOKEN": "${GITLAB_TOKEN}",
                "TERADATA_DATABASE_URI": "${TERADATA_DATABASE_URI}",
                "MSSQL_CONNECTION_STRING": "${MSSQL_CONNECTION_STRING}",
            },
            "extensions": {"dev.kiro": {"disabled": True}},
        }
    },
}

INSTRUCTIONS = """# Kiro Agentic Research

Workflows and rules for working with GitLab, Teradata and SQL Server through MCP while keeping token cost and context small.

## What it covers

- Skills: `gitlab-mr-review`, `teradata-query-optimization`, `sqlserver-query-tuning`, `mcp-server-onboarding`.
- Steering in `dev.kiro/steering/`: context hygiene, MCP usage, security, SQL gotchas, GitLab gotchas.
- An MCP server entry `bounded` (disabled) that launches `kiro-mcp-proxy`, which caps rows, `per_page` and characters of tool results.

## Setup

1. Write a proxy config as a JSON file with `upstreams` (each with `command`, `args`, `env`, and optional `allow_tools` and `deny_tools`) and a `policy` object (`max_rows`, `max_chars`, `max_per_page`, `redact_patterns`). A full sample is `proxy/proxy.example.json` at https://github.com/JaredVogler2/Agentic_research. Set `KIRO_MCP_PROXY_CONFIG` to the absolute path of your file.
2. Set the environment variables the config references and add their names to the Kiro setting `Mcp Approved Env Vars`.
3. Enable the `bounded` server only after the upstreams are configured. Sign in per account where a server needs OAuth.

## Not included

Hooks and custom agents are not part of this power. The guard hooks rely on native Kiro exit-code blocking, which Agent Plugins hook handlers do not use. Install hooks and agents with `installers/install.sh` or `installers/install.ps1` from the repository.

Steering files here carry no inclusion front matter, because the power steering format does not document inclusion modes. The agent reads the file it needs.
"""

FRONT_MATTER = re.compile(r"\A---\r?\n.*?\r?\n---\r?\n", re.S)


def build():
    """Return {relative path: bytes} for the whole power."""
    files = {}
    files["plugin.json"] = (json.dumps(PLUGIN, indent=2) + "\n").encode("utf-8")
    files["mcp.json"] = (json.dumps(MCP, indent=2) + "\n").encode("utf-8")
    files["dev.kiro/INSTRUCTIONS.md"] = INSTRUCTIONS.encode("utf-8")
    for name in STEERING:
        with open(os.path.join(SRC, "steering", name + ".md"), encoding="utf-8", newline="") as handle:
            text = handle.read()
        files["dev.kiro/steering/%s.md" % name] = FRONT_MATTER.sub("", text, count=1).lstrip("\r\n").encode("utf-8")
    skills = os.path.join(SRC, "skills")
    for dirpath, dirnames, filenames in os.walk(skills):
        dirnames[:] = sorted(d for d in dirnames if d != "__pycache__")
        for name in sorted(filenames):
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, skills).replace(os.sep, "/")
            with open(full, "rb") as handle:
                files["skills/" + rel] = handle.read()
    return files


def current():
    files = {}
    for dirpath, _dirs, filenames in os.walk(OUT):
        for name in filenames:
            full = os.path.join(dirpath, name)
            with open(full, "rb") as handle:
                files[os.path.relpath(full, OUT).replace(os.sep, "/")] = handle.read()
    return files


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    want = build()
    if args.check:
        have = current()
        drift = sorted(set(want) ^ set(have)) + sorted(k for k in want if k in have and want[k] != have[k])
        if drift:
            print("power/ is out of date, run: python3 installers/build_power.py", file=sys.stderr)
            for item in drift:
                print("  " + item, file=sys.stderr)
            return 1
        return 0
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    for rel, data in want.items():
        path = os.path.join(OUT, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as handle:
            handle.write(data)
    print("wrote %d files to %s" % (len(want), OUT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
