"""Opt-in standalone Stop hook example for the claim gate. Not part of any active configuration.

`python3 -m benchmark.lab.claim_hook --state DIR [--mode audit|block-once]` reads one JSON event on stdin.
Audit mode always exits 0 without a decision, so it never starts another turn. Block-once mode emits one
documented block decision per session when the consuming application reports withheld claims, then stays
silent. Without gate data the hook is inconclusive.
"""

import argparse
import json
import os
import sys
from pathlib import Path


def decide(payload, state_dir, mode="audit", ceiling=1):
    state = Path(state_dir)
    state.mkdir(mode=0o700, parents=True, exist_ok=True)
    gate = payload.get("lab_claim_gate") if isinstance(payload, dict) else None
    session = str(payload.get("session_id", "unknown")) if isinstance(payload, dict) else "unknown"
    audit = {"session": session, "mode": mode}
    if not isinstance(gate, dict) or "exported" not in gate:
        audit["result"] = "inconclusive"
        stdout = ""
    elif gate["exported"] or mode == "audit":
        audit["result"] = "exported" if gate["exported"] else "withheld, audit only"
        stdout = ""
    else:
        counter = state / ("retries-%s" % "".join(c for c in session if c.isalnum())[:64])
        retries = int(counter.read_text()) if counter.exists() else 0
        if retries < ceiling:
            counter.write_text(str(retries + 1))
            audit["result"] = "block requested"
            stdout = json.dumps({"decision": "block", "reason": "claims withheld: %s" % ", ".join(gate.get("held", []))})
        else:
            audit["result"] = "retry ceiling reached"
            stdout = ""
    with open(state / "audit.jsonl", "a", encoding="utf-8") as handle:
        handle.write(json.dumps(audit, sort_keys=True) + "\n")
    return 0, stdout, audit["result"]


def simulate(state_dir, ceiling):
    """Exercise the example without starting any turn."""
    held = {"session_id": "s1", "lab_claim_gate": {"exported": False, "held": ["total_hours"]}}
    checks = {
        "missing_answer": decide({"session_id": "s0"}, state_dir, "block-once", ceiling),
        "audit_withheld": decide(held, state_dir, "audit", ceiling),
        "block_first": decide(held, state_dir, "block-once", ceiling),
        "block_second": decide(held, state_dir, "block-once", ceiling),
        "exported": decide(dict(held, lab_claim_gate={"exported": True}), state_dir, "block-once", ceiling),
    }
    ok = (checks["missing_answer"][2] == "inconclusive" and checks["missing_answer"][1] == ""
          and checks["audit_withheld"][1] == "" and checks["block_first"][1].startswith('{"decision": "block"')
          and checks["block_second"][2] == "retry ceiling reached" and checks["exported"][1] == ""
          and all(code == 0 for code, _, _ in checks.values()))
    return {"ok": ok, "results": {k: v[2] for k, v in checks.items()},
            "blocks_issued": sum(1 for v in checks.values() if v[1]), "turns_started": 0}


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--state", required=True)
    parser.add_argument("--mode", choices=("audit", "block-once"), default="audit")
    args = parser.parse_args(argv)
    try:
        payload = json.loads(sys.stdin.read() or "{}")
    except ValueError:
        payload = {}
    code, stdout, _ = decide(payload, args.state, args.mode)
    if stdout:
        print(stdout)
    return code


if __name__ == "__main__":
    sys.exit(main())
