#!/usr/bin/env python3
"""PreToolUse guard: block write or DDL SQL sent to database MCP tools.

Reads the hook event JSON on STDIN. Exit 2 blocks PreToolUse on CLI V3
and IDE. Other non-zero exits may only warn in CLI V3.
See https://kiro.dev/docs/hooks/actions/.
"""
import json
import os
import re
import sys

DB_CLIENT = re.compile(r"\b(sqlcmd|osql|bteq|tdsql|bcp|mssql-cli|usql|isql|invoke-sqlcmd)\b", re.IGNORECASE)
SQL_FILE = re.compile(r"[^\s\"'<>|;&=]+\.sql\b", re.IGNORECASE)
MAX_SCRIPT_BYTES = 1000000

BLOCKED = re.compile(
    r"\b(INSERT|UPDATE|DELETE|MERGE|DROP|ALTER|CREATE|TRUNCATE|GRANT|REVOKE|"
    r"EXEC|EXECUTE|CALL|REPLACE|RENAME|COLLECT\s+STATISTICS|BT|ET)\b",
    re.IGNORECASE,
)


def strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from strings(item)


def strip_comments_and_literals(sql):
    sql = re.sub(r"/\*.*?\*/", " ", sql, flags=re.DOTALL)
    sql = re.sub(r"--[^\n]*", " ", sql)
    return re.sub(r"'(?:[^']|'')*'", "''", sql)


def scan_shell_command(command):
    """Return a block message if a database client command would run write SQL."""
    if not DB_CLIENT.search(command):
        return None
    match = BLOCKED.search(strip_comments_and_literals(command))
    if match:
        return "command to a database client contains %r" % match.group(1).upper()
    for name in SQL_FILE.findall(command):
        path = os.path.expanduser(name)
        try:
            if os.path.getsize(path) > MAX_SCRIPT_BYTES:
                return "script %s is too large to inspect" % name
            with open(path, encoding="utf-8", errors="replace") as handle:
                text = handle.read()
        except OSError:
            return "script %s cannot be read, so it cannot be inspected" % name
        match = BLOCKED.search(strip_comments_and_literals(text))
        if match:
            return "script %s contains %r" % (name, match.group(1).upper())
    return None


def main():
    try:
        event = json.load(sys.stdin)
    except json.JSONDecodeError:
        return 0
    tool_input = event.get("tool_input", {})
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    # Bounded also exposes GitLab. A merge request title can contain SQL
    # keywords, but its tool is not a database client. Inspect describe_*
    # separately through the normal path because it can forward nested args.
    tool_name = event.get("tool_name", "")
    if tool_name.startswith(("mcp_bounded_gitlab__", "@bounded/gitlab__")):
        return 0
    if isinstance(command, str) and tool_name in {"execute_bash", "execute_pwsh", "shell"}:
        reason = scan_shell_command(command)
        if reason:
            sys.stderr.write(
                "Blocked by sql_guard: %s. SQL run from a shell is read-only here. "
                "Ask the user to run write SQL outside the agent.\n" % reason
            )
            return 2
        return 0
    for text in strings(tool_input):
        match = BLOCKED.search(strip_comments_and_literals(text))
        if match:
            sys.stderr.write(
                "Blocked by sql_guard: statement contains %r. Database MCP tools are "
                "read-only here. Ask the user to run write SQL outside the agent.\n"
                % match.group(1).upper()
            )
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
