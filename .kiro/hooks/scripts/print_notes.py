#!/usr/bin/env python3
"""Print docs/notes/current-state.md (relative to the working directory) if it exists.

Replaces `cat ... || true` so the hook also works on Windows. Exit 0 always;
stdout from SessionStart and PostCompact command hooks is added to context.
"""
import os
import sys

PATH = os.path.join("docs", "notes", "current-state.md")

if os.path.isfile(PATH):
    with open(PATH, encoding="utf-8", errors="replace") as handle:
        sys.stdout.write(handle.read())
sys.exit(0)
