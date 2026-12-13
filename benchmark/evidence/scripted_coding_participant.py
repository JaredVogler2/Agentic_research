"""Offline coding participant subprocess that emits a concrete file replacement patch."""

import difflib
import json
import sys

BASE = '''def public_summary(records):
    values = [row["value"] for row in records]
    return {"total": sum(values), "count": len(values)}
'''

CORRECT = '''def public_summary(records):
    values = [row["value"] for row in records]
    return {
        "total": sum(values),
        "count": len(values),
        "source_ids": sorted(row["id"] for row in records),
    }
'''

INCOMPATIBLE = '''def collect_source_ids(records):
    return sorted(row["id"] for row in records)


def public_summary(records):
    values = [row["value"] for row in records]
    return {"total": sum(values), "count": len(values)}
'''


def main():
    request = json.loads(sys.stdin.readline())
    if request.get("action") == "no-answer":
        print(json.dumps({"status": "unresolved", "patch": None}))
        return
    target = INCOMPATIBLE if request.get("arm") == "shadow-controller" else CORRECT
    diff = "".join(difflib.unified_diff(BASE.splitlines(True), target.splitlines(True), fromfile="calculator.py", tofile="calculator.py"))
    print(json.dumps({
        "status": "patch",
        "patch": {"path": "calculator.py", "old_sha256": __import__("hashlib").sha256(BASE.encode()).hexdigest(),
                  "new_content": target, "unified_diff": diff},
        "conversation_phases": ["question", "edit", "review"],
    }, sort_keys=True))


if __name__ == "__main__":
    main()
