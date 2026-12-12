#!/usr/bin/env python3
"""PreToolUse guard: block likely secrets in writes and access to sensitive paths.

Also blocks read, write and shell calls that name .env files (except
.env.example) or ~/.ssh. Path keys and the shell command are checked, not file
content, so documentation that mentions ".env" is still allowed.

Reads the hook event JSON on STDIN. Any non-zero exit blocks a PreToolUse
call and STDERR is sent to the agent (confirmed in
https://kiro.dev/docs/hooks/actions/); this script uses exit 2.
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


PATH_KEYS = ("path", "file_path", "filePath", "file", "paths", "files", "target")
ENV_FILE = re.compile(
    r"(?:^|[\s/\\\"'=<>:])\.env(?!\.example\b)(?:\.[A-Za-z0-9_-]+)?(?=$|[\s/\\\"';|&)<>])"
)
SSH_DIR = re.compile(r"(?:^|[\s/\\\"'=~:])\.ssh(?=$|[\s/\\\"';|&)])")


def sensitive_path(text):
    if ENV_FILE.search(text):
        return ".env file"
    if SSH_DIR.search(text):
        return "~/.ssh"
    return None


def path_values(tool_input):
    if not isinstance(tool_input, dict):
        return
    for key in PATH_KEYS:
        value = tool_input.get(key)
        if isinstance(value, str):
            yield value
        elif isinstance(value, list):
            for item in value:
                if isinstance(item, str):
                    yield item
    command = tool_input.get("command")
    if isinstance(command, str):
        yield command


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
    tool_input = event.get("tool_input", {})
    for text in path_values(tool_input):
        label = sensitive_path(text)
        if label:
            sys.stderr.write(
                "Blocked by secret_guard: access to %s is not allowed for the "
                "agent. Ask the user for the value outside the agent.\n" % label
            )
            return 2
    for text in strings(tool_input):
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
