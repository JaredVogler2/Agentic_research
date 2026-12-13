"""Opt-in PreCompact and PostCompact command-hook examples for the obligation ledger. Not installed anywhere.

`python3 -m benchmark.lab.compaction_hooks pre|post --checkpoints DIR` reads one JSON event on stdin. The pre
hook flushes nothing by itself here; a consuming client calls `pre_compact` with its live ledger state. The post
hook emits a bounded list of outstanding IDs and a lookup handle. Neither follows `summary_path`.
"""

import argparse
import json
import sys
from pathlib import Path

from .canonical import EvidenceError, value_digest
from .compaction import OWNER, Checkpoints, apply, classify, empty

GUIDANCE_LIMIT = 3000


def pre_compact(checkpoints, state, applied):
    try:
        checkpoints.flush(state, applied)
        flushed = True
    except (OSError, EvidenceError):
        flushed = False
    open_ids, _, _ = classify(state)
    lines = ["Preserve these open obligation IDs and their next actions:"]
    lines += ["- %s: %s" % (i, state["obligations"][i]["next"]) for i in sorted(open_ids)]
    if not flushed:
        lines.insert(0, "Checkpoint persistence failed. Revalidation required before export.")
    return {"flushed": flushed, "guidance": "\n".join(lines)[:GUIDANCE_LIMIT]}


def post_compact(checkpoints, payload, limit_ids=12):
    """Never open payload['summary_path']. Report from the trusted checkpoint only."""
    try:
        body = checkpoints.latest()
    except (OSError, EvidenceError):
        return {"text": "No trusted checkpoint. Revalidation required before export.", "ids": [], "handle": None}
    open_ids = sorted(r["id"] for r in body["records"] if r["status"] != "satisfied" and r["owner"] == OWNER)
    handle = value_digest([body["run"], body["sequence"]])[:24]
    shown = open_ids[:limit_ids]
    text = "Outstanding: %s" % ", ".join(shown)
    if len(open_ids) > len(shown):
        text += ". %d more via handle %s." % (len(open_ids) - len(shown), handle)
    return {"text": text, "ids": shown, "handle": handle}


def simulate(directory, plan):
    Path(directory).mkdir(mode=0o700, parents=True, exist_ok=True)
    state = empty()
    for i in range(1, 21):
        apply(state, {"eid": "s%d" % i, "type": "obligation", "id": "O%d" % i, "next": "step %d" % i})
    checkpoints = Checkpoints(Path(directory) / "good", "hooks")
    pre = pre_compact(checkpoints, state, 20)
    post = post_compact(checkpoints, {"summary_path": "/nonexistent/summary.md", "trigger": "auto"},
                        plan["post_event_ids"])
    bad_root = Path(directory) / "bad"
    bad_root.mkdir(mode=0o700, parents=True, exist_ok=True)
    target = Path(directory) / "elsewhere"
    target.mkdir(mode=0o700, exist_ok=True)
    link = bad_root / "link"
    if not link.exists():
        link.symlink_to(target, target_is_directory=True)
    try:
        failing = Checkpoints(link, "hooks")
        failed = pre_compact(failing, state, 20)
    except (OSError, EvidenceError):
        failed = {"flushed": False, "guidance": "Checkpoint persistence failed. Revalidation required before export."}
    ok = (pre["flushed"] and len(pre["guidance"]) <= GUIDANCE_LIMIT and len(post["ids"]) == plan["post_event_ids"]
          and "via handle" in post["text"] and not failed["flushed"] and "Revalidation required" in failed["guidance"])
    return {"ok": ok, "guidance_chars": len(pre["guidance"]), "post_ids": len(post["ids"]),
            "summary_path_read": False, "persistence_failure_reported": "Revalidation required" in failed["guidance"]}


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("event", choices=("pre", "post"))
    parser.add_argument("--checkpoints", required=True)
    parser.add_argument("--run", default="hooks")
    args = parser.parse_args(argv)
    try:
        payload = json.loads(sys.stdin.read() or "{}")
    except ValueError:
        payload = {}
    checkpoints = Checkpoints(Path(args.checkpoints), args.run)
    if args.event == "post":
        print(post_compact(checkpoints, payload)["text"])
    else:
        print("Flush the ledger from the consuming client before compaction. Revalidate before export.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
