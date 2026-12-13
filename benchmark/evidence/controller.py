"""Deterministic stop, expand, review and spec-handoff controller replay."""

import hashlib
import json
import math
import random
from pathlib import Path

POLICY_VERSION = "controller-v2"
SEED = 20261212


def state_digest(observation):
    # Observation objects contain pre-action evidence only; hidden outcomes live in a separate case field.
    return hashlib.sha256(json.dumps(observation, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def review_net(rescue_probability, spoil_probability=0.10, avoided_loss=10.0, added_loss=5.0, marginal_cost=2.0):
    return rescue_probability * avoided_loss - spoil_probability * added_loss - marginal_cost


def valid_amount(value):
    return type(value) in (int, float) and 0 <= value < math.inf


def authorized_expansion(state):
    return (state.get("handle") == "valid" and bool(state.get("scope"))
            and state.get("handle_scope") == state["scope"])


def decide(observation, seen_digests=None):
    """Use pre-action evidence only. Hidden outcomes are not accepted here."""
    seen_digests = seen_digests or set()
    digest = state_digest(observation)
    if digest in seen_digests:
        return {"action": "stop_unresolved", "reason": "duplicate_state", "state_digest": digest}
    if observation.get("interpretations") and len(observation["interpretations"]) > 1:
        return {"action": "request_clarification", "reason": "behaviorally_distinct_interpretations", "state_digest": digest}
    if not valid_amount(observation.get("budget_remaining")) or any(
        not valid_amount(value) for key, value in observation.items() if key.endswith("_cost")
    ):
        return {"action": "stop_unresolved", "reason": "required_budget_unknown", "state_digest": digest}
    if observation.get("timeout"):
        return {"action": "abstain", "reason": "timeout", "state_digest": digest}
    if observation.get("receipt_required") and not observation.get("receipt"):
        cost = observation.get("reconcile_cost", 1)
        if cost <= observation["budget_remaining"]:
            return {"action": "reconcile_receipt", "reason": "required_receipt_missing", "state_digest": digest}
        return {"action": "abstain", "reason": "receipt_check_exceeds_budget", "state_digest": digest}
    if observation.get("coverage") != "complete":
        if authorized_expansion(observation):
            cost = observation.get("expansion_cost", 1)
            if cost <= observation["budget_remaining"]:
                return {"action": "expand", "reason": "authorized_handle_can_close_gap", "state_digest": digest}
        if observation.get("handle") == "stale":
            if observation.get("requery_cost", 1) > observation["budget_remaining"]:
                return {"action": "abstain", "reason": "requery_exceeds_budget", "state_digest": digest}
            return {"action": "requery", "reason": "source_snapshot_changed", "state_digest": digest}
        if observation.get("handle") == "cross_scope":
            return {"action": "abstain", "reason": "handle_scope_mismatch", "state_digest": digest}
        return {"action": "stop_unresolved", "reason": "incomplete_without_authorized_recovery", "state_digest": digest}
    if not observation.get("verified"):
        cost = observation.get("verifier_cost", 1)
        if cost <= observation["budget_remaining"]:
            return {"action": "verify", "reason": "mandatory_independent_check", "state_digest": digest}
        return {"action": "abstain", "reason": "verifier_exceeds_budget", "state_digest": digest}
    if observation.get("optional_review"):
        review_cost = observation.get("review_cost", 2)
        rescue = observation.get("estimated_rescue_probability", 0)
        spoil = observation.get("estimated_spoil_probability", 0.10)
        if not all(valid_amount(p) and p <= 1 for p in (rescue, spoil)):
            return {"action": "stop_verified", "reason": "unknown_benefit", "state_digest": digest}
        net = review_net(rescue, spoil, marginal_cost=review_cost)
        expansion_net = observation.get("expansion_net")
        if (authorized_expansion(observation) and valid_amount(expansion_net) and expansion_net > 0
                and (expansion_net > net or review_cost > observation["budget_remaining"])
                and observation.get("expansion_cost", 1) <= observation["budget_remaining"]):
            return {"action": "expand", "reason": "cheaper_higher_value_alternative", "estimated_net": expansion_net, "state_digest": digest}
        if net > 0 and review_cost <= observation["budget_remaining"]:
            return {"action": "review", "reason": "positive_expected_net", "estimated_net": net, "state_digest": digest}
        return {"action": "stop_verified", "reason": "optional_review_not_positive_value", "estimated_net": net, "state_digest": digest}
    return {"action": "stop_verified", "reason": "claims_current_complete_and_verified", "state_digest": digest}


def development_cases():
    base = {
        "goal": "weekly CC4 answer", "snapshot": "snapshot-a", "scope": "weekly-summary",
        "required_claims": ["hours", "source_ids"], "coverage": "complete", "verified": True,
        "receipt": "receipt-a", "receipt_required": True, "budget_remaining": 5,
    }
    return [
        {"task_id": "immediate-stop", "observation": dict(base), "pre_grade": "correct", "outcomes": {}},
        {"task_id": "missing-page-rescue", "observation": dict(base, coverage="partial", handle="valid", handle_scope="weekly-summary", expansion_cost=1),
         "pre_grade": "incorrect", "outcomes": {"expand": "correct", "review": "incorrect"}},
        {"task_id": "beneficial-review", "observation": dict(base, optional_review=True, estimated_rescue_probability=0.30, review_cost=2),
         "pre_grade": "incorrect", "outcomes": {"review": "correct"}},
        {"task_id": "harmful-review", "observation": dict(base, optional_review=True, estimated_rescue_probability=0.30, review_cost=2),
         "pre_grade": "correct", "outcomes": {"review": "incorrect"}},
        {"task_id": "cost-only-review", "observation": dict(base, optional_review=True, estimated_rescue_probability=0.25, review_cost=2),
         "pre_grade": "correct", "outcomes": {"review": "correct"}},
        {"task_id": "cheaper-expansion", "observation": dict(base, optional_review=True, estimated_rescue_probability=0.30, review_cost=2,
                                                                handle="valid", handle_scope="weekly-summary", expansion_net=9.0, expansion_cost=1),
         "pre_grade": "incorrect", "outcomes": {"expand": "correct", "review": "correct"}},
        {"task_id": "stale-handle-new-row", "observation": dict(base, coverage="partial", handle="stale"),
         "pre_grade": "incorrect", "outcomes": {"requery": "correct"}},
        {"task_id": "cross-scope-handle", "observation": dict(base, coverage="partial", handle="cross_scope"),
         "pre_grade": "unresolved", "outcomes": {}},
        {"task_id": "missing-receipt", "observation": dict(base, receipt=None, reconcile_cost=1),
         "pre_grade": "unresolved", "outcomes": {"reconcile_receipt": "correct"}},
        {"task_id": "interpretation-conflict", "observation": dict(base, interpretations=["inclusive", "exclusive"]),
         "pre_grade": "unresolved", "outcomes": {}},
        {"task_id": "budget-exhausted", "observation": dict(base, verified=False, budget_remaining=0, verifier_cost=1),
         "pre_grade": "unresolved", "outcomes": {}},
        {"task_id": "timeout", "observation": dict(base, timeout=True), "pre_grade": "unresolved", "outcomes": {}},
        {"task_id": "inconclusive-metering", "observation": dict(base, budget_remaining=None), "pre_grade": "correct", "outcomes": {}},
        {"task_id": "unchanged-total-wrong-ids", "observation": dict(base, verified=False, verifier_cost=1),
         "pre_grade": "incorrect", "outcomes": {"verify": "incorrect"}},
    ]


def action_cost(action, state):
    field = {"expand": "expansion", "verify": "verifier", "reconcile_receipt": "reconcile"}.get(action, action)
    if action in {"expand", "verify", "reconcile_receipt", "requery", "review"} and field + "_cost" in state:
        return state[field + "_cost"]
    return {"stop_verified": 0, "stop_unresolved": 0, "abstain": 0, "request_clarification": 0,
            "expand": 1, "verify": 1, "reconcile_receipt": 1, "requery": 1, "review": 2}.get(action, 0)


def apply_action(case, action):
    post = case["outcomes"].get(action, case["pre_grade"])
    unresolved = post == "unresolved" or action in {"abstain", "stop_unresolved", "request_clarification"}
    accepted = post == "correct" and not unresolved
    false_verified = action == "stop_verified" and post != "correct"
    return post, accepted, unresolved, false_verified


def run_controller_arms(cases):
    ledger = []
    seen = set()
    rng = random.Random(SEED)
    for block, case in enumerate(cases, 1):
        observed = dict(case["observation"], task_instance=case["task_id"])
        recommendation = decide(observed, seen)
        seen.add(recommendation["state_digest"])
        # Mandatory failures and checks cannot enter the elective lottery.
        mandatory = (not observed.get("verified") or observed.get("coverage") != "complete"
                     or recommendation["action"] not in {"review", "expand", "stop_verified"})
        if mandatory:
            eligible = [recommendation["action"]]
        else:
            eligible = ["stop_verified"]
            for action, possible in (("review", observed.get("optional_review")),
                                     ("expand", authorized_expansion(observed))):
                cost = action_cost(action, observed)
                if possible and valid_amount(cost) and cost <= observed["budget_remaining"]:
                    eligible.append(action)
        assignments = {
            "fixed-verifier": eligible[0],
            "fixed-optional": eligible[-1],
            "shadow": eligible[0],
            "active": recommendation["action"],
            "development-draw": rng.choice(eligible),
        }
        for arm, actual in assignments.items():
            cost = action_cost(actual, observed)
            if (not valid_amount(cost) or (cost > 0 and not valid_amount(observed.get("budget_remaining")))
                    or (cost > 0 and cost > observed["budget_remaining"]) or (actual == "expand" and not authorized_expansion(observed))):
                actual, cost = "abstain", 0
            post, accepted, unresolved, false_verified = apply_action(case, actual)
            ledger.append({
                "task_id": case["task_id"], "block": block, "arm": arm,
                "assignment_probability": 1 / len(eligible) if arm == "development-draw" else 1.0,
                "eligible_actions": eligible,
                "pre_action": observed,
                "proposed_action": recommendation,
                "actual_action": actual,
                "pre_grade": case["pre_grade"], "post_grade": post,
                "accepted": accepted, "unresolved_or_abstained": unresolved, "false_verified": false_verified,
                "hypothetical_credits": cost,
                "provider_credits": None,
                "provider_credit_missing_reason": "offline scripted replay",
                "latency_ms": cost * 100,
                "active_reviewer_minutes": 1 if actual == "review" else 0,
                "action_id": hashlib.sha256((case["task_id"] + arm + actual).encode()).hexdigest()[:16],
            })
    # Explicit duplicate retry after the original state has been seen.
    duplicate_case = cases[0]
    duplicate_observation = dict(duplicate_case["observation"], task_instance=duplicate_case["task_id"])
    duplicate = decide(duplicate_observation, {state_digest(duplicate_observation)})
    ledger.append({
        "task_id": "duplicate-retry", "block": len(cases) + 1, "arm": "active", "assignment_probability": 1.0,
        "eligible_actions": [duplicate["action"]], "retry_of": duplicate_case["task_id"], "pre_action": duplicate_observation, "proposed_action": duplicate,
        "actual_action": duplicate["action"], "pre_grade": "correct", "post_grade": "correct", "accepted": False,
        "unresolved_or_abstained": True, "false_verified": False, "hypothetical_credits": 0,
        "provider_credits": None, "provider_credit_missing_reason": "offline scripted replay", "latency_ms": 0,
        "active_reviewer_minutes": 0, "action_id": "duplicate-blocked",
    })
    return ledger


def summarize_ledger(ledger):
    summary = {}
    for arm in sorted({row["arm"] for row in ledger}):
        rows = [row for row in ledger if row["arm"] == arm and "retry_of" not in row]
        accepted = sum(row["accepted"] for row in rows)
        hypothetical = sum(row["hypothetical_credits"] for row in rows)
        measured_credits = [row["provider_credits"] for row in rows]
        complete_metering = all(value is not None for value in measured_credits)
        latencies = sorted(row["latency_ms"] for row in rows)
        tail = latencies[max(0, math.ceil(0.95 * len(latencies)) - 1)] if latencies else None
        summary[arm] = {
            "assigned": len(rows), "accepted": accepted,
            "false_verification": sum(row["false_verified"] for row in rows),
            "abstentions_or_unresolved": sum(row["unresolved_or_abstained"] for row in rows),
            "hypothetical_credits": hypothetical,
            "hypothetical_credits_per_accepted": hypothetical / accepted if accepted else None,
            "provider_credits_per_accepted": sum(measured_credits) / accepted if complete_metering and accepted else None,
            "provider_credit_coverage_complete": complete_metering,
            "tail_latency_ms_p95_nearest_rank": tail,
            "active_reviewer_minutes": sum(row["active_reviewer_minutes"] for row in rows),
        }
    return summary


def handoff_experiment():
    requirements = [
        {"id": "R1", "input": "job records", "relation": "charge_code is CC4 and use actual_hours", "acceptance": "correct total", "source": "fixture"},
        {"id": "R2", "input": "date bounds", "relation": "inclusive UTC calendar dates", "acceptance": "both endpoints included", "source": "tool contract"},
        {"id": "R3", "input": "selected rows", "relation": "group hours and preserve source IDs", "acceptance": "groups and IDs exact", "source": "fixture"},
        {"id": "R4", "input": "invalid request", "relation": "structured error", "acceptance": "no fabricated result", "source": "tool contract"},
        {"id": "I1", "input": "R2 plus R3", "relation": "inclusive membership drives groups and IDs", "acceptance": "endpoint row appears in group and attribution", "source": "interaction test"},
    ]
    native = {
        "requirements": requirements,
        "design": "Filter the complete authorized snapshot, group selected rows, preserve attribution and reject invalid inputs.",
        "tasks": ["implement components", "compose through public summary interface", "run interaction tests"],
    }
    compact = {"obligations": requirements}
    public_facts_equal = native["requirements"] == compact["obligations"]
    cells = []
    for receiver in ("kiro", "second-agent"):
        for representation in ("native", "compact"):
            cells.append({
                "receiver": receiver, "representation": representation,
                "mode": "scripted_receiver_trace",
                "delivery_complete": True,
                "capability_restricted": True,
                "component_tests_pass": True,
                "composed_behavior_pass": False,
                "hidden_grade": "interaction_failure",
                "omitted_requirements": [],
                "repair_attempts": 0,
                "clarification_case": "requested_clarification",
                "provider_cost": None,
                "provider_cost_missing_reason": "receiver replay is scripted",
            })
    return {
        "suite_version": "spec-handoff-v1",
        "native": native,
        "compact": compact,
        "native_bytes": len(json.dumps(native, sort_keys=True).encode("utf-8")),
        "compact_bytes": len(json.dumps(compact, sort_keys=True).encode("utf-8")),
        "compact_preparation_hypothetical_credits": 1,
        "reuse_count": 1,
        "public_facts_equal": public_facts_equal,
        "cells": cells,
        "second_agent_live": {"status": "NOT RUN", "reason": "no approved second-agent executable/surface or positive finite budget supplied"},
        "kiro_live": {"status": "NOT RUN", "reason": "offline controller path selected; approved kiro-cli unavailable and positive finite budget/mode not supplied"},
    }


def run_controller(fixtures, out, run_root):
    out = Path(out).resolve()
    run_root = Path(run_root).resolve()
    out.mkdir(parents=True, exist_ok=True)
    required = [
        run_root / "01-replay/replay.json", run_root / "02-verify/verify.json", run_root / "03-views/views.json",
        run_root / "04-metering/summary.json", run_root / "05-canary/case-report.json",
    ]
    missing = [path.name for path in required if not path.is_file()]
    if missing:
        return {"schema_version": 1, "status": "FAIL", "errors": ["missing upstream artifact: %s" % name for name in missing]}
    upstream_evidence = []
    upstream_errors = []
    for path in required:
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError) as exc:
            upstream_errors.append("invalid upstream artifact %s: %s" % (path.relative_to(run_root), type(exc).__name__))
            continue
        if document.get("status") != "PASS":
            upstream_errors.append("upstream stage did not pass: %s" % path.relative_to(run_root))
        upstream_evidence.append({
            "path": path.relative_to(run_root).as_posix(),
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "status": document.get("status"),
            "schema_version": document.get("schema_version"),
        })
    if upstream_errors:
        return {"schema_version": 1, "status": "FAIL", "errors": upstream_errors}
    cases = development_cases()
    ledger = run_controller_arms(cases)
    summary = summarize_ledger(ledger)
    handoff = handoff_experiment()
    active_rows = [row for row in ledger if row["arm"] == "active"]
    rescued = [row for row in active_rows if row["pre_grade"] != "correct" and row["post_grade"] == "correct"]
    spoiled = [row for row in active_rows if row["pre_grade"] == "correct" and row["post_grade"] == "incorrect"]
    threshold = {
        "formula": "P(rescue)*10 - P(spoil)*5 - 2",
        "spoil_probability": 0.10,
        "below": {"rescue_probability": 0.20, "net": review_net(0.20), "spend": review_net(0.20) > 0},
        "tie": {"rescue_probability": 0.25, "net": review_net(0.25), "spend": review_net(0.25) > 0},
        "above": {"rescue_probability": 0.30, "net": review_net(0.30), "spend": review_net(0.30) > 0},
    }
    errors = []
    if not rescued:
        errors.append("active controller produced no rescued result")
    if not spoiled:
        errors.append("active controller did not demonstrate intervention harm")
    if threshold["tie"]["spend"]:
        errors.append("tie incorrectly authorized review")
    if any(cell["composed_behavior_pass"] for cell in handoff["cells"]):
        errors.append("scripted composition defect escaped hidden grading")
    manifest = {
        "schema_version": 1, "policy_version": POLICY_VERSION, "seed": SEED,
        "controller_implementation_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "mode": "deterministic-synthetic-replay", "time_and_prices": "scripted placeholders", "upstream_artifacts": upstream_evidence,
        "primary_baseline": "fixed-verifier", "quality_margin": "no increase in false verification",
        "promotion_criterion": "positive accepted-task benefit with complete provider accounting and no quality-margin violation",
        "provider_accounting": "unavailable",
    }
    result = {
        "schema_version": 1, "status": "PASS" if not errors else "FAIL", "manifest": manifest,
        "threshold_illustration": threshold, "summary": summary, "handoff": handoff,
        "rescued_active_tasks": [row["task_id"] for row in rescued],
        "spoiled_active_tasks": [row["task_id"] for row in spoiled],
        "errors": errors,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    with (out / "ledger.jsonl").open("w", encoding="utf-8") as handle:
        for row in ledger:
            handle.write(json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n")
    (out / "summary.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (out / "native-spec.json").write_text(json.dumps(handoff["native"], indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (out / "compact-spec.json").write_text(json.dumps(handoff["compact"], indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return result
