#!/usr/bin/env python3
"""PreToolUse guard: block write or DDL SQL sent to database MCP tools.

Reads the hook event JSON on STDIN. Exit 2 with a message on STDERR blocks the
call. Verify the blocking behavior in your Kiro version before relying on it.
"""
import json
import re
import sys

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


def main():
    try:
        event = json.load(sys.stdin)
    except json.JSONDecodeError:
        return 0
    for text in strings(event.get("tool_input", {})):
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
