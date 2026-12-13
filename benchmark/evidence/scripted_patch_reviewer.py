"""Separate deterministic read-only review process for synthetic patches."""

import json
import sys


def main():
    artifact = json.loads(sys.stdin.readline())
    diff = ((artifact or {}).get("patch") or {}).get("unified_diff") or ""
    unsafe = any(token in diff for token in ("import os", "subprocess", "eval(", "exec("))
    mentions_contract = "source_ids" in diff and "public_summary" in diff
    decision = "accept" if mentions_contract and not unsafe else "reject"
    print(json.dumps({"decision": decision, "reason": "independent diff-only review", "unsafe_pattern": unsafe,
                      "public_contract_addressed": mentions_contract}, sort_keys=True))


if __name__ == "__main__":
    main()
