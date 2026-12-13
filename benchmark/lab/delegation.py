"""Stage 09: stop, expand or delegate one unresolved obligation, with a persisted decision ledger.

Scripted world and reviewer. The same verifier certifies only supported claims
and revalidates every reviewer citation. Policies never see the hidden grade.
Results establish harness sensitivity only.
"""

import random

from .canonical import EvidenceError, dumps, jsonl, sha256, value_digest
from .stage import Outcome

EXPANDABLE = {"coverage", "group", "freshness"}
FAMILIES = {
    # family: (obligation type, limits left, reviewer behavior)
    "complete_answer": (None, 2, "redundant"),
    "missing_final_page": ("coverage", 2, "fetches_page"),
    "changed_group_same_total": ("group", 2, "fixes_group"),
    "plausible_wrong_suggestion": ("group", 2, "wrong_suggestion"),
    "stale_reviewer_source": ("freshness", 2, "stale_source"),
    "missed_interaction": ("interaction", 2, "finds_interaction"),
    "redundant_review": (None, 2, "redundant"),
    "exhausted_limits": ("coverage", 0, "fetches_page"),
}
PACKET_FIELDS = ("question", "acceptance_condition", "allowed_handles", "revision", "uncertainty", "limits")
POLICY_REVISION = "delegation-policy-v1"


def tasks(plan):
    out = []
    for split, families in (("development", plan["development_families"]), ("holdout", plan["holdout_families"])):
        for family in families:
            for i in range(plan["instances_per_family"]):
                obligation, limits, reviewer = FAMILIES[family]
                out.append({"id": "%s-%02d" % (family, i), "family": family, "split": split, "obligation": obligation,
                            "limits_left": limits, "reviewer": reviewer, "revision": "rev-%d" % i,
                            "candidate_digest": sha256(("%s:%d" % (family, i)).encode())[:16]})
    return out


def eligible(task):
    actions = ["stop"]
    if task["limits_left"] > 0 and task["obligation"] in EXPANDABLE:
        actions.append("expand")
    if task["limits_left"] > 0 and task["obligation"] is not None:
        actions.append("delegate")
    return actions


def packet(task, limits):
    body = {"question": "resolve obligation %s for candidate %s" % (task["obligation"], task["candidate_digest"]),
            "acceptance_condition": "cite current authorized handles supporting the claim",
            "allowed_handles": ["source-a", "source-b"] if task["obligation"] == "interaction" else ["source-a"],
            "revision": task["revision"], "uncertainty": task["obligation"], "limits": limits,
            "denied": ["write", "nested_delegation", "out_of_scope_read"]}
    data = dumps(body)
    if len(data) > limits["handoff_bytes"]:
        raise EvidenceError("packet exceeds the reader limit")
    return body, len(data)


def review(task, body, noop=False):
    """Scripted read-only reviewer. Returned text is evidence to check, never an answer."""
    if noop:
        return {"citations": [], "claim": None, "calls": 1}
    behavior = task["reviewer"]
    current = body["revision"]
    if behavior == "stale_source":
        return {"citations": [{"handle": "source-a", "revision": "rev-old"}], "claim": "fresh", "calls": 2}
    if behavior == "wrong_suggestion":
        return {"citations": [{"handle": "source-a", "revision": current}], "claim": "regroup", "matches_source": False,
                "calls": 2}
    if behavior == "redundant":
        return {"citations": [{"handle": "source-a", "revision": current}], "claim": None, "calls": 2}
    handles = body["allowed_handles"]
    return {"citations": [{"handle": h, "revision": current} for h in handles], "claim": "resolved",
            "matches_source": True, "calls": 2}


def revalidate(task, body, result):
    """Parent check: every citation is allowed, current and matches the cited source."""
    if not result.get("claim") or result["claim"] in (None, "fresh") and task["obligation"] != "freshness":
        return False
    cited = {c["handle"] for c in result["citations"]}
    if not cited or not cited <= set(body["allowed_handles"]):
        return False
    if any(c["revision"] != task["revision"] for c in result["citations"]):
        return False
    if task["obligation"] == "interaction" and cited != {"source-a", "source-b"}:
        return False
    return result.get("matches_source", False)


def execute_action(task, action, limits, noop=False):
    """Returns (resolved, work). Expansion resolves expandable gaps. Delegation resolves only after revalidation."""
    work = {"calls": 0, "duplicate_reads": 0, "handoff_bytes": 0}
    if action == "stop":
        return False, work
    if action == "expand":
        work["calls"] = 1
        return task["obligation"] in EXPANDABLE, work
    body, size = packet(task, limits)
    work["handoff_bytes"] = size
    result = review(task, body, noop)
    work["calls"] = result["calls"]
    return revalidate(task, body, result), work


def grade(task, resolved):
    """Evaluator: accepted only when no obligation stays open. Policies never call this before acting."""
    return task["obligation"] is None or resolved


def choose(arm, task, rng):
    options = eligible(task)
    if arm in ("single_worker", "shadow"):
        return ("expand" if "expand" in options else "stop"), options, None
    if arm == "fixed_review":
        return ("delegate" if "delegate" in options else "stop"), options, None
    if arm == "evidence_conditioned":
        if task["obligation"] in EXPANDABLE and "expand" in options:
            return "expand", options, None
        if task["obligation"] == "interaction" and "delegate" in options:
            return "delegate", options, None
        return "stop", options, None
    draw = rng.randrange(len(options))
    return options[draw], options, {a: round(1 / len(options), 6) for a in options}


class Ledger:
    """Decisions persist before dispatch. A duplicate packet never dispatches twice. Resume never redraws."""

    def __init__(self):
        self.rows, self.dispatched = [], set()

    def record(self, row):
        self.rows.append(dict(row, status="assigned"))
        return len(self.rows) - 1

    def dispatch(self, index, digest):
        if digest in self.dispatched:
            raise EvidenceError("duplicate packet")
        self.dispatched.add(digest)
        self.rows[index]["status"] = "dispatched"

    def settle(self, index, status):
        self.rows[index]["status"] = status

    def resume(self):
        for row in self.rows:
            if row["status"] == "dispatched":
                row["status"] = "uncertain"
        return self.rows


def run(plan, crash_at=None):
    rng_by_arm = {arm: random.Random("%s:%s" % (plan["seed"], arm)) for arm in plan["arms"]}
    ledger = Ledger()
    results = {arm: [] for arm in plan["arms"]}
    for task in tasks(plan):
        for arm in plan["arms"]:
            action, options, probabilities = choose(arm, task, rng_by_arm[arm])
            recommendation = "delegate" if arm == "shadow" and "delegate" in options else None
            index = ledger.record({"task": task["id"], "arm": arm, "eligible": options, "assigned": action,
                                   "probabilities": probabilities, "policy": POLICY_REVISION,
                                   "recommendation": recommendation})
            digest = value_digest([task["id"], arm, action])
            ledger.dispatch(index, digest)
            if crash_at == (task["id"], arm):
                return ledger, results
            before = grade(task, False)
            try:
                resolved, work = execute_action(task, action, plan["limits"])
                status = "completed"
            except EvidenceError:
                resolved, work, status = False, {"calls": 0, "duplicate_reads": 0, "handoff_bytes": 0}, "failed"
            work["duplicate_reads"] = int(action == "expand" and task["obligation"] is None)
            ledger.settle(index, status)
            after = grade(task, resolved)
            results[arm].append({"task": task["id"], "family": task["family"], "split": task["split"],
                                 "action": action, "eligible": options, "before": before, "after": after,
                                 "certified_unsupported": int(after and task["obligation"] is not None and not resolved),
                                 "abandoned": int(task["obligation"] is not None and not resolved), **work})
    return ledger, results


def summarize(rows):
    cell = {"assigned": len(rows), "accepted": sum(r["after"] for r in rows),
            "rescue": sum(not r["before"] and r["after"] for r in rows),
            "spoil": sum(r["before"] and not r["after"] for r in rows),
            "unchanged": sum(r["before"] == r["after"] for r in rows), "missing_post_grade": 0,
            "unsupported_certifications": sum(r["certified_unsupported"] for r in rows),
            "abandoned": sum(r["abandoned"] for r in rows), "calls": sum(r["calls"] for r in rows),
            "duplicate_reads": sum(r["duplicate_reads"] for r in rows),
            "handoff_bytes": sum(r["handoff_bytes"] for r in rows)}
    cell["actions"] = {a: sum(r["action"] == a for r in rows) for a in ("stop", "expand", "delegate")}
    return cell


def strata(rows):
    """Exploration: acceptance by action within each eligible set, only where every action had positive probability."""
    out = {}
    for row in rows:
        key = "+".join(row["eligible"])
        cell = out.setdefault(key, {a: {"assigned": 0, "accepted": 0} for a in row["eligible"]})
        cell[row["action"]]["assigned"] += 1
        cell[row["action"]]["accepted"] += int(row["after"])
    return out


def execute(ctx):
    plan = ctx.plan_parameters()
    ledger, results = run(plan)
    errors = []
    holdout = {arm: summarize([r for r in rows if r["split"] == "holdout"]) for arm, rows in results.items()}
    development = {arm: summarize([r for r in rows if r["split"] == "development"]) for arm, rows in results.items()}
    for arm, cell in list(holdout.items()) + list(development.items()):
        if cell["unsupported_certifications"]:
            errors.append("unsupported certification in %s" % arm)
    _, again = run(plan)
    reproducible = again == results
    crashed, _ = run(plan, crash_at=(tasks(plan)[3]["id"], "exploration"))
    uncertain = [r for r in crashed.resume() if r["status"] == "uncertain"]
    if not reproducible or len(uncertain) != 1:
        errors.append("assignment did not reproduce or a crash was not preserved as uncertain")
    base, policy = holdout["single_worker"], holdout["evidence_conditioned"]
    advance = (policy["accepted"] > base["accepted"] and policy["unsupported_certifications"] <= base[
        "unsupported_certifications"] and policy["abandoned"] <= base["abandoned"])
    status = "FAIL" if errors else ("PASS" if advance else "NEGATIVE")
    contract = {"policy": POLICY_REVISION, "packet_fields": list(PACKET_FIELDS), "limits": plan["limits"],
                "denied": ["write", "nested_delegation", "out_of_scope_read"],
                "parent_duties": ["revalidate citations", "rerun the final verifier"]}
    metrics = {"holdout": holdout, "development": development,
               "exploration_strata": strata([r for r in results["exploration"] if r["split"] == "holdout"]),
               "shadow_recommendations": sum(1 for r in ledger.rows if r.get("recommendation")),
               "reproducible_assignment": reproducible, "uncertain_after_crash": len(uncertain),
               "policy_contract": contract, "native_subagents": "NOT RUN", "credit_benefit": None,
               "human_review_minutes": None,
               "missing_reasons": {"credit_benefit": "no metered live work", "human_review_minutes": "no human reviewer"},
               "errors": errors}
    limitations = ["The world, reviewer and families are scripted and self-authored. Rescue and spoil counts show "
                   "harness sensitivity, not reviewer quality.",
                   "Native Kiro subagent visibility, permissions and costs were not observed. Live work NOT RUN."]
    return Outcome(status=status, evidence_type="scripted", metrics=metrics, limitations=limitations,
                   evidence_md=render(holdout, development, status),
                   files={"policy-contract.json": dumps(contract),
                          "reviewer-agent.example.json": dumps(REVIEWER_EXAMPLE)},
                   private_files={"decision-ledger.jsonl": jsonl(ledger.rows)})


REVIEWER_EXAMPLE = {"name": "lab-read-only-reviewer", "description": "Inert example. Answers one named question from "
                    "allowed handles. Never writes, never delegates.", "tools": ["read"], "allowedTools": ["read"],
                    "resources": [], "includeMcpJson": False, "_note": "fixture only, not installed"}


def render(holdout, development, status):
    lines = ["", "| Split | Arm | Accepted | Rescue | Spoil | Abandoned | Unsupported | Calls | Handoff bytes | "
             "Actions |", "|---|---|---|---:|---:|---:|---:|---:|---:|---|"]
    for split, table in (("holdout", holdout), ("development", development)):
        for arm, c in table.items():
            lines.append("| %s | %s | %d/%d | %d | %d | %d | %d | %d | %d | %s |" % (
                split, arm, c["accepted"], c["assigned"], c["rescue"], c["spoil"], c["abandoned"],
                c["unsupported_certifications"], c["calls"], c["handoff_bytes"],
                ", ".join("%s %d" % i for i in c["actions"].items())))
    lines += ["", "Status %s. Scripted outcomes establish harness sensitivity only." % status]
    return "\n".join(lines) + "\n"
