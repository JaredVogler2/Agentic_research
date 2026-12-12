#!/usr/bin/env python3
"""PostFileSave check: parse JSON files and YAML front matter of Markdown files.

Usage: validate_config.py [path ...]. With no paths, reads the hook event JSON
on STDIN and uses its file path. Prints a problem report and exits 1 on error.
"""
import json
import re
import sys

try:
    import yaml
except ImportError:
    yaml = None


def check(path):
    try:
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
    except OSError as exc:
        return "%s: cannot read (%s)" % (path, exc)
    if "\u2014" in text:
        return "%s: contains an em dash" % path
    if path.endswith(".json"):
        try:
            json.loads(text)
        except json.JSONDecodeError as exc:
            return "%s: invalid JSON (%s)" % (path, exc)
    elif path.endswith(".md") and yaml is not None:
        match = re.match(r"---\n(.*?)\n---\n", text, re.DOTALL)
        if match:
            try:
                yaml.safe_load(match.group(1))
            except yaml.YAMLError as exc:
                return "%s: invalid front matter (%s)" % (path, exc)
    return None


def find_paths():
    if len(sys.argv) > 1:
        return sys.argv[1:]
    try:
        event = json.load(sys.stdin)
    except json.JSONDecodeError:
        return []
    for key in ("file_path", "path", "filePath"):
        if isinstance(event.get(key), str):
            return [event[key]]
        tool_input = event.get("tool_input")
        if isinstance(tool_input, dict) and isinstance(tool_input.get(key), str):
            return [tool_input[key]]
    return []


def main():
    problems = [p for p in (check(path) for path in find_paths()) if p]
    for problem in problems:
        sys.stderr.write(problem + "\n")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
