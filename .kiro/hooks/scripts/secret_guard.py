#!/usr/bin/env python3
"""PreToolUse guard: block file writes that contain likely secrets.

Reads the hook event JSON on STDIN. Exit 2 with a message on STDERR blocks the
call. Verify the blocking behavior in your Kiro version before relying on it.
"""
import json
import re
import sys

PATTERNS = {
    "GitLab token": r"glpat-[A-Za-z0-9_\-]{20,}",
    "AWS access key": r"AKIA[0-9A-Z]{16}",
    "private key": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    "connection string password": r"(?i)(password|pwd)\s*=\s*[^;\s${][^;\s]{3,}",
    "URI with password": r"(?i)\b(teradata|mssql|sqlserver|postgres(?:ql)?|mysql)://[^/\s:@]+:(?!\$\{)[^@\s]+@",
    "bearer token": r"(?i)bearer\s+[A-Za-z0-9_\-\.]{30,}",
}


def strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from strings(item)


def main():
    try:
        event = json.load(sys.stdin)
    except json.JSONDecodeError:
        return 0
    for text in strings(event.get("tool_input", {})):
        for label, pattern in PATTERNS.items():
            if re.search(pattern, text):
                sys.stderr.write(
                    "Blocked by secret_guard: content looks like a %s. Use an "
                    "${ENV_VAR} reference instead.\n" % label
                )
                return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
