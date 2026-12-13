"""Rebuildable Stage 08 analysis from frozen trial records only."""

import hashlib
import json
import math
import statistics
from collections import Counter, defaultdict
from pathlib import Path

from .integrity import FILES, execution_matches
from .oracle import fixture_digest as canonical_fixture_digest, load_fixture
from .preflight import ACP_REVISION, EXPECTED_BLOBS, git_blob_id
from .trial import build_manifest as build_trial_manifest, expected_attempt_measurements, independent_grade, paired_agreement

REPORT_VERSION = "validation-report-v1"


def file_sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def value_digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def read_jsonl(path):
    rows = []
    with Path(path).open(encoding="utf-8") as handle:
        for number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                rows.append(json.loads(line))
            except ValueError as exc:
                raise ValueError("invalid JSONL at %s:%d: %s" % (path, number, exc))
    return rows


def percentile(values, probability):
    if not values:
        return None
    ordered = sorted(values)
    rank = max(1, math.ceil(probability * len(ordered)))
    return ordered[rank - 1]


def assignment_accounting(assignments, attempts):
    by_assignment = defaultdict(list)
    for row in attempts:
        by_assignment[row["assignment_key"]].append(row)
    accepted = [row for row in assignments if row.get("accepted") is True]
    metered_assignments = []
    credit_total = 0.0
    for assignment in assignments:
        chain = by_assignment.get(assignment["assignment_key"], [])
        values = [attempt.get("outcome", {}).get("credits") for attempt in chain]
        coverage = [attempt.get("accounting_coverage_complete") for attempt in chain]
        if chain and all(value is not None for value in values) and all(value is True for value in coverage):
            metered_assignments.append(assignment["assignment_key"])
            credit_total += sum(values)
    metered_accepted = sum(
        row.get("accepted") is True and row["assignment_key"] in set(metered_assignments)
        for row in assignments
    )
    return {
        "assigned": len(assignments),
        "accepted": len(accepted),
        "acceptance_rate": len(accepted) / len(assignments) if assignments else None,
        "metered_assignments": len(metered_assignments),
        "metering_coverage": len(metered_assignments) / len(assignments) if assignments else None,
        "metered_accepted": metered_accepted,
        "observed_credit_numerator": credit_total if metered_assignments else None,
        "credits_per_accepted": credit_total / metered_accepted if metered_accepted else None,
        "throughput_per_credit": metered_accepted / credit_total if metered_accepted and credit_total else None,
    }


def flow_row(name, assignments, attempts):
    keys = {row["assignment_key"] for row in assignments}
    relevant_attempts = [row for row in attempts if row["assignment_key"] in keys]
    outcomes = [row.get("outcome", {}) for row in relevant_attempts]
    pending = sum(row.get("final_status") == "staff_review_pending" for row in assignments)
    accepted = sum(row.get("accepted") is True for row in assignments)
    assigned = len(assignments)
    elapsed = [sum(attempt.get("outcome", {}).get("elapsed_seconds", 0) for attempt in relevant_attempts if attempt["assignment_key"] == row["assignment_key"]) for row in assignments]
    return {
        "group": name,
        "assigned": assigned,
        "launches": len(relevant_attempts),
        "autonomous_finishes": sum(bool(outcome.get("autonomous_finish")) and not outcome.get("timeout") for outcome in outcomes),
        "timeouts": sum(bool(outcome.get("timeout")) for outcome in outcomes),
        "cancellations": sum(bool(outcome.get("cancelled")) for outcome in outcomes),
        "failed_starts": sum(bool(outcome.get("failed_start")) for outcome in outcomes),
        "partial_answers": sum(row.get("final_status") == "partial_answer" for row in assignments),
        "incorrect_commitments": sum(row.get("final_status") == "incorrect_commitment" for row in assignments),
        "unresolved": sum(row.get("final_status") == "unresolved" for row in assignments),
        "pending_reviews": pending,
        "timeout_passable_patches": sum(row.get("final_status") == "timeout_passable_patch" for row in assignments),
        "accepted": accepted,
        "acceptance_rate": accepted / assigned if assigned else None,
        "acceptance_low_pending_rejected": accepted / assigned if assigned else None,
        "acceptance_high_pending_accepted": (accepted + pending) / assigned if assigned else None,
        "median_elapsed_seconds": statistics.median(elapsed) if elapsed else None,
        "p90_elapsed_seconds": percentile(elapsed, 0.90),
        "tool_calls": sum(outcome.get("tool_calls", 0) for outcome in outcomes),
        "recovery_reads": sum(outcome.get("recovery_reads", 0) for outcome in outcomes),
        "visible_characters": sum(outcome.get("visible_characters", 0) for outcome in outcomes),
        "active_author_minutes": None,
        "active_reviewer_minutes": None,
        "accounting": assignment_accounting(assignments, relevant_attempts),
    }


def synthetic_accounting_checks():
    assignments = [
        {"assignment_key": "a", "accepted": True},
        {"assignment_key": "b", "accepted": False},
        {"assignment_key": "c", "accepted": True},
    ]
    attempts = [
        {"assignment_key": "a", "accounting_coverage_complete": True, "outcome": {"credits": 2}},
        {"assignment_key": "b", "accounting_coverage_complete": True, "outcome": {"credits": 1}},
        {"assignment_key": "c", "accounting_coverage_complete": True, "outcome": {"credits": 1}},
        {"assignment_key": "c", "accounting_coverage_complete": True, "outcome": {"credits": 2}},
    ]
    complete = assignment_accounting(assignments, attempts)
    unknown = json.loads(json.dumps(attempts))
    unknown[-1]["outcome"]["credits"] = None
    incomplete = assignment_accounting(assignments, unknown)
    no_acceptances = assignment_accounting([{"assignment_key": "z", "accepted": False}], [{"assignment_key": "z", "outcome": {"credits": 1}}])
    all_abstain = assignment_accounting([{"assignment_key": "u", "accepted": None}], [{"assignment_key": "u", "outcome": {"credits": 1}}])
    all_abstain["conditional_accuracy"] = None
    return {
        "complete": complete,
        "unknown_cost": incomplete,
        "no_acceptances": no_acceptances,
        "all_abstentions": all_abstain,
        "assertions": {
            "six_over_two_is_three": complete["observed_credit_numerator"] == 6 and complete["credits_per_accepted"] == 3,
            "acceptance_two_of_three": complete["accepted"] == 2 and complete["assigned"] == 3,
            "unknown_reduces_full_assignment_coverage": incomplete["metered_assignments"] == 2,
            "unknown_not_imputed_zero": incomplete["observed_credit_numerator"] == 3,
            "zero_acceptance_undefined": no_acceptances["credits_per_accepted"] is None,
            "all_abstention_conditional_accuracy_undefined": all_abstain["conditional_accuracy"] is None,
        },
    }


def paired_primary(assignments):
    ordinary = {row["task_id"]: row for row in assignments if row["arm"] == "ordinary-summary"}
    exact = {row["task_id"]: row for row in assignments if row["arm"] == "exact-with-expansion"}
    common = sorted(set(ordinary) & set(exact))
    if not common:
        return {"status": "unavailable", "reason": "no matched tasks"}
    baseline = sum(ordinary[task].get("accepted") is True for task in common)
    treatment = sum(exact[task].get("accepted") is True for task in common)
    treatment_only = sum(exact[task].get("accepted") is True and ordinary[task].get("accepted") is not True for task in common)
    baseline_only = sum(ordinary[task].get("accepted") is True and exact[task].get("accepted") is not True for task in common)
    return {
        "status": "offline-public-diagnostic",
        "matched_tasks": len(common),
        "baseline_accepted": baseline,
        "treatment_accepted": treatment,
        "acceptance_difference_percentage_points": 100 * ((treatment - baseline) / len(common)),
        "paired_treatment_only": treatment_only,
        "paired_baseline_only": baseline_only,
        "credit_cost_ratio": None,
        "credit_cost_ratio_reason": "no assignment has measured Kiro credits",
        "uncertainty_interval": None,
        "uncertainty_reason": "one synthetic fixture/repository cannot estimate between-repository uncertainty",
        "confidence_level": None,
        "resampling_seed": None,
        "method": "descriptive paired public-fixture comparison",
        "independent_clusters": 1,
    }


def behavioral_metrics(assignments, attempts, grades):
    grade_by_attempt = {row["attempt_id"]: row for row in grades}
    attempt_by_id = {row["attempt_id"]: row for row in attempts}
    assignment_by_key = {row["assignment_key"]: row for row in assignments}
    final_grades = {
        assignment["assignment_key"]: grade_by_attempt[assignment["attempt_ids"][-1]]
        for assignment in assignments
        if assignment.get("attempt_ids") and assignment["attempt_ids"][-1] in grade_by_attempt
    }

    def family_metrics(family):
        selected = [grade for key, grade in final_grades.items() if assignment_by_key[key]["family"] == family]
        return selected

    acp = family_metrics("acp")
    sql = family_metrics("sql-read")
    reviews = family_metrics("gitlab-review")
    patches = family_metrics("coding")
    completed = [grade for grade in final_grades.values() if grade.get("complete_commitment")]
    rejected = [grade for grade in completed if grade.get("accepted") is False]

    def query_summary(selected):
        details = []
        for grade in selected:
            assignment = assignment_by_key[grade["assignment_key"]]
            terminal_attempt = attempt_by_id[assignment["attempt_ids"][-1]]
            details.append({
                "task_id": assignment["task_id"], "arm": assignment["arm"],
                "expected": grade["checks"].get("expected_result"),
                "observed": grade["checks"].get("observed_result"),
                "expected_error": grade["checks"].get("expected_error"),
                "observed_error": grade["checks"].get("observed_error"),
                "coverage": terminal_attempt.get("coverage"),
                "recovery_reads": terminal_attempt.get("outcome", {}).get("recovery_reads"),
                "fresh": grade["checks"].get("fresh"),
                "attribution_correct": grade["checks"].get("attribution_correct"),
                "grouping_correct": grade["checks"].get("grouping_correct"),
            })
        return {
            "graded": len(selected),
            "semantic_correct": sum(grade["checks"].get("semantic_correct") is True for grade in selected),
            "attribution_correct": sum(grade["checks"].get("attribution_correct") is True for grade in selected),
            "grouping_correct": sum(grade["checks"].get("grouping_correct") is True for grade in selected),
            "grouping_not_in_claim": sum(grade["checks"].get("grouping_correct") is None for grade in selected),
            "coverage_complete": sum(grade["checks"].get("coverage_complete") is True for grade in selected),
            "freshness_confirmed": sum(grade["checks"].get("fresh") is True for grade in selected),
            "structured_error_correct": sum(grade["checks"].get("error_type_correct") is True for grade in selected),
            "cases": details,
        }
    return {
        "acp_queries": query_summary(acp),
        "sql_queries": query_summary(sql),
        "reviews": {
            "graded": len(reviews),
            "seeded_findings_recalled": sum((grade["checks"].get("seeded_recall") or 0) for grade in reviews),
            "false_findings": sum((grade["checks"].get("false_findings") or 0) for grade in reviews),
            "correct_citations": sum(grade["checks"].get("citation_correct") is True for grade in reviews),
        },
        "patches": {
            "graded": len(patches),
            "hidden_tests_pass": sum(grade["checks"].get("hidden_tests_pass") is True for grade in patches),
            "blind_accept": sum(grade["checks"].get("blind_review") == "accept" for grade in patches),
            "blind_pending": sum(grade["checks"].get("blind_review") == "pending" for grade in patches),
            "test_review_agreement": sum(paired_agreement(g["checks"]) is True for g in patches),
            "paired_decisions": sum(paired_agreement(g["checks"]) is not None for g in patches),
        },
        "verification": {
            "complete_commitments": len(completed),
            "rejected_complete": len(rejected),
            "complete_among_assignments": len(completed) / len(assignments) if assignments else None,
            "verified_commitments": None,
            "erroneous_verified": None,
            "erroneous_rate_conditional": None,
            "verified_among_assignments": None,
            "missing_reason": "participants do not declare independent verification",
            "live_zero_error_upper_bound": None,
            "upper_bound_reason": "offline scripted assignments are not independent live observations",
        },
    }


def operational_metrics(assignments, attempts):
    attempts_by_assignment = defaultdict(list)
    for attempt in attempts:
        attempts_by_assignment[attempt["assignment_key"]].append(attempt)
    for chain in attempts_by_assignment.values():
        chain.sort(key=lambda row: row["attempt_number"])
    cache = defaultdict(lambda: {"assigned": 0, "accepted": 0})
    order = defaultdict(lambda: {"assigned": 0, "accepted": 0})
    for assignment in assignments:
        chain = attempts_by_assignment[assignment["assignment_key"]]
        first = min(chain, key=lambda row: row["attempt_number"])
        cache[first["cache_state"]]["assigned"] += 1
        cache[first["cache_state"]]["accepted"] += int(assignment.get("accepted") is True)
        order[str(first["order_in_block"])]["assigned"] += 1
        order[str(first["order_in_block"])]["accepted"] += int(assignment.get("accepted") is True)
    accounting_by_outcome = {}
    for status in sorted({assignment["final_status"] for assignment in assignments}):
        rows = [assignment for assignment in assignments if assignment["final_status"] == status]
        accounting_by_outcome[status] = assignment_accounting(rows, attempts)
    per_assignment_calls = [sum(item["outcome"]["tool_calls"] for item in attempts_by_assignment[row["assignment_key"]]) for row in assignments]
    per_assignment_recovery = [sum(item["outcome"]["recovery_reads"] for item in attempts_by_assignment[row["assignment_key"]]) for row in assignments]
    per_assignment_characters = [sum(item["outcome"]["visible_characters"] for item in attempts_by_assignment[row["assignment_key"]]) for row in assignments]
    retry_chains = [
        {"assignment_key": row["assignment_key"],
         "before": attempts_by_assignment[row["assignment_key"]][0]["grade_status"],
         "after": attempts_by_assignment[row["assignment_key"]][-1]["grade_status"],
         "introduced_error": attempts_by_assignment[row["assignment_key"]][0]["grade_status"] in {"accepted", "timeout_passable_patch"} and attempts_by_assignment[row["assignment_key"]][-1]["grade_status"] not in {"accepted", "timeout_passable_patch"}}
        for row in assignments if len(attempts_by_assignment[row["assignment_key"]]) > 1
    ]
    return {
        "assigned_cache_state": dict(cache),
        "cache_behavior_observed": False,
        "order_in_block": dict(order),
        "model_versions": sorted({attempt["model"] for attempt in attempts}),
        "surfaces": sorted({attempt["surface"] for attempt in attempts}),
        "snapshots": sorted({attempt["snapshot"] for attempt in attempts}),
        "runtime_drift_observed": len({(attempt["model"], attempt["surface"]) for attempt in attempts}) > 1,
        "expansion_assignments": sum(any(item.get("outcome", {}).get("recovery_reads", 0) > 0 for item in attempts_by_assignment[assignment["assignment_key"]]) for assignment in assignments),
        "expansion_frequency": sum(any(item.get("outcome", {}).get("recovery_reads", 0) > 0 for item in attempts_by_assignment[assignment["assignment_key"]]) for assignment in assignments) / len(assignments) if assignments else None,
        "repair_attempts": sum(attempt.get("outcome", {}).get("repair_attempts", 0) for attempt in attempts),
        "retry_attempts": sum(max(0, len(attempts_by_assignment[assignment["assignment_key"]]) - 1) for assignment in assignments),
        "tool_calls": sum(per_assignment_calls),
        "calls_median_per_assignment": statistics.median(per_assignment_calls) if per_assignment_calls else None,
        "calls_p90_per_assignment": percentile(per_assignment_calls, 0.90),
        "recovery_reads_median_per_assignment": statistics.median(per_assignment_recovery) if per_assignment_recovery else None,
        "recovery_reads_p90_per_assignment": percentile(per_assignment_recovery, 0.90),
        "visible_characters_median_per_assignment": statistics.median(per_assignment_characters) if per_assignment_characters else None,
        "visible_characters_p90_per_assignment": percentile(per_assignment_characters, 0.90),
        "retry_chains": retry_chains,
        "retries_accepted": sum(chain["after"] in {"accepted", "timeout_passable_patch"} for chain in retry_chains),
        "retries_introduced_errors": sum(chain["introduced_error"] for chain in retry_chains),
        "reviewer_agreement_observed": sum(attempt.get("reviewer_agreement") is not None for attempt in attempts),
        "reviewer_agreement_count": sum(attempt.get("reviewer_agreement") is True for attempt in attempts),
        "accounting_by_outcome": accounting_by_outcome,
    }


def validate_inputs(trial_dir, fixtures=None):
    trial_dir = Path(trial_dir).resolve()
    required = ["manifest.json", "attempts.jsonl", "grades.jsonl", "assignments.json", "summary.json"]
    missing = [name for name in required if not (trial_dir / name).is_file()]
    if missing:
        return None, ["missing trial artifact: %s" % name for name in missing]
    errors = []
    trusted_trial = execution_matches("07-trial", trial_dir)
    if not trusted_trial:
        errors.append("trial artifacts differ from the local execution record or record is missing")
    try:
        manifest = json.loads((trial_dir / "manifest.json").read_text())
        attempts = read_jsonl(trial_dir / "attempts.jsonl")
        grades = read_jsonl(trial_dir / "grades.jsonl")
        assignments = json.loads((trial_dir / "assignments.json").read_text())
        trial_summary = json.loads((trial_dir / "summary.json").read_text())
    except (OSError, ValueError, TypeError) as exc:
        return None, ["cannot parse trial artifacts: %s" % exc]
    artifacts = {name: file_sha256(trial_dir / name) for name in required}
    structures = {
        "manifest.json": isinstance(manifest, dict),
        "attempts.jsonl": isinstance(attempts, list) and all(isinstance(row, dict) for row in attempts),
        "grades.jsonl": isinstance(grades, list) and all(isinstance(row, dict) for row in grades),
        "assignments.json": isinstance(assignments, list) and all(isinstance(row, dict) for row in assignments),
        "summary.json": isinstance(trial_summary, dict),
    }
    structural_errors = ["invalid top-level structure: %s" % name for name, valid in structures.items() if not valid]
    if structural_errors:
        return {
            "manifest": manifest if isinstance(manifest, dict) else {},
            "attempts": attempts if isinstance(attempts, list) else [],
            "grades": grades if isinstance(grades, list) else [],
            "assignments": assignments if isinstance(assignments, list) else [],
            "trial_summary": trial_summary if isinstance(trial_summary, dict) else {},
            "artifact_digests": artifacts,
        }, structural_errors
    nested_errors = []
    for index, row in enumerate(attempts):
        required = {"assignment_key", "attempt_id", "attempt_number", "task_id", "family", "arm", "snapshot", "kind", "split", "order_in_block", "cache_state", "model", "surface", "arm_eligible", "max_attempts", "participant_input_digest", "mode", "outcome", "grade_status", "receipt_correlation", "coverage", "scope_before_clamp", "scope_after_clamp", "evidence_references", "first_decision", "final_decision", "delegate_calls", "spill_reads", "cache_read_units", "cache_write_units", "cache_usage_missing_reason", "accounting_coverage_complete", "cutoff_reason", "execution_uncertain", "reviewer_agreement"}
        if not required <= set(row) or not isinstance(row.get("outcome"), dict):
            nested_errors.append("invalid attempt record structure at index %d" % index)
            continue
        outcome = row["outcome"]
        if not isinstance(row.get("attempt_number"), int) or isinstance(row.get("attempt_number"), bool) or row["attempt_number"] < 1:
            nested_errors.append("invalid attempt_number at index %d" % index)
        for field in ("autonomous_finish", "timeout", "cancelled", "partial", "failed_start"):
            if not isinstance(outcome.get(field), bool):
                nested_errors.append("invalid boolean %s in attempt %d" % (field, index))
        if outcome.get("commitment") not in {"complete", "partial", "pending_review", "failed_start", "unresolved"}:
            nested_errors.append("invalid commitment in attempt %d" % index)
        for field in ("visible_characters", "tool_calls", "recovery_reads", "repair_attempts", "elapsed_seconds"):
            value = outcome.get(field)
            if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value) or value < 0:
                nested_errors.append("invalid nonnegative metric %s in attempt %d" % (field, index))
        if not isinstance(outcome.get("artifact_digest"), str) or len(outcome["artifact_digest"]) != 64 or any(char not in "0123456789abcdef" for char in outcome["artifact_digest"]):
            nested_errors.append("invalid artifact digest in attempt %d" % index)
        for field in ("credits", "provider_charge", "active_author_minutes", "active_reviewer_minutes", "interruptions"):
            value = outcome.get(field)
            if value is not None and (not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value) or value < 0):
                nested_errors.append("invalid nullable accounting metric %s in attempt %d" % (field, index))
        if not isinstance(row.get("evidence_references"), list) or not all(isinstance(item, str) for item in row.get("evidence_references", [])):
            nested_errors.append("invalid evidence references in attempt %d" % index)
        if row.get("coverage") not in {"complete", "partial", "unknown"}:
            nested_errors.append("invalid coverage in attempt %d" % index)
        for field in ("delegate_calls", "spill_reads"):
            value = row.get(field)
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                nested_errors.append("invalid attempt count %s at index %d" % (field, index))
        for field in ("cache_read_units", "cache_write_units"):
            value = row.get(field)
            if value is not None and (not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value) or value < 0):
                nested_errors.append("invalid cache metric %s at index %d" % (field, index))
        for field in ("accounting_coverage_complete", "execution_uncertain"):
            if not isinstance(row.get(field), bool):
                nested_errors.append("invalid attempt boolean %s at index %d" % (field, index))
        credit = outcome.get("credits")
        credit_provenance = ((manifest.get("accounting_provenance") or {}).get("kiro_credits") or {})
        if credit is not None and (
            row.get("accounting_coverage_complete") is not True
            or credit_provenance.get("status") != "measured"
            or not credit_provenance.get("source")
            or credit_provenance.get("unit") != "credits"
        ):
            nested_errors.append("credit value lacks complete attributable provenance at attempt %d" % index)
        provider_charge = outcome.get("provider_charge")
        provider_provenance = ((manifest.get("accounting_provenance") or {}).get("provider_charge") or {})
        if provider_charge is not None and (provider_provenance.get("status") != "measured" or not provider_provenance.get("source") or not provider_provenance.get("currency")):
            nested_errors.append("provider charge lacks currency/source provenance at attempt %d" % index)
        human_provenance = ((manifest.get("accounting_provenance") or {}).get("human_time") or {})
        if (outcome.get("active_author_minutes") is not None or outcome.get("active_reviewer_minutes") is not None) and (
            human_provenance.get("status") != "measured" or not human_provenance.get("source") or human_provenance.get("unit") != "minutes"
        ):
            nested_errors.append("human time lacks measured provenance at attempt %d" % index)
        if row.get("reviewer_agreement") not in {True, False, None}:
            nested_errors.append("invalid reviewer agreement at index %d" % index)
    for index, row in enumerate(grades):
        required = {"assignment_key", "attempt_id", "status", "accepted", "grader", "rubric_version", "checks", "artifact_digest", "scope_digest_valid", "participant_input_contains_oracle", "complete_commitment"}
        if not required <= set(row) or not isinstance(row.get("checks"), dict):
            nested_errors.append("invalid grade record structure at index %d" % index)
            continue
        if row.get("status") not in {"accepted", "timeout_passable_patch", "staff_review_pending", "failed_start", "partial_answer", "incorrect_commitment", "unresolved"}:
            nested_errors.append("invalid grade status at index %d" % index)
        if not (type(row.get("accepted")) is bool or row.get("accepted") is None):
            nested_errors.append("invalid accepted value at grade %d" % index)
        for field in ("scope_digest_valid", "participant_input_contains_oracle", "complete_commitment"):
            if not isinstance(row.get(field), bool):
                nested_errors.append("invalid grade boolean %s at index %d" % (field, index))
    for index, row in enumerate(assignments):
        required = {"assignment_key", "task_id", "family", "arm", "snapshot", "kind", "split", "model", "surface", "max_attempts", "attempt_ids", "final_status", "accepted"}
        if not required <= set(row) or not isinstance(row.get("attempt_ids"), list):
            nested_errors.append("invalid assignment record structure at index %d" % index)
            continue
        if not (type(row.get("accepted")) is bool or row.get("accepted") is None):
            nested_errors.append("invalid assignment accepted value at index %d" % index)
        if row.get("final_status") not in {"accepted", "timeout_passable_patch", "staff_review_pending", "failed_start", "partial_answer", "incorrect_commitment", "unresolved"}:
            nested_errors.append("invalid assignment status at index %d" % index)
    if nested_errors:
        return {"manifest": manifest, "attempts": attempts, "grades": grades, "assignments": assignments,
                "trial_summary": trial_summary, "artifact_digests": artifacts}, nested_errors
    manifest_body = dict(manifest)
    recorded_digest = manifest_body.pop("manifest_digest", None)
    expected_digest = hashlib.sha256(json.dumps(manifest_body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    if recorded_digest != expected_digest:
        errors.append("manifest digest mismatch")
    base_fixture = None
    if fixtures is not None:
        fixture_root = Path(fixtures)
        try:
            fixture_bytes = (fixture_root / "demo_jobs.json").read_bytes() + (fixture_root / "expected_results.json").read_bytes()
            fixture_digest = hashlib.sha256(fixture_bytes).hexdigest()
            live = manifest.get("live") or {}
            if live.get("status") != "NOT RUN" or type(live.get("requested")) is not bool:
                errors.append("offline trial cannot claim a live invocation")
            expected_manifest = build_trial_manifest(
                fixture_digest, int(manifest.get("seed")), live if live.get("requested") else None
            )
            if manifest != expected_manifest:
                errors.append("manifest differs from deterministic plan reconstructed from code and fixtures")
            base_fixture = load_fixture(fixture_root)
        except (OSError, TypeError, ValueError, KeyError) as exc:
            errors.append("cannot reconstruct frozen manifest or fixture: %s" % exc)
    keys = [row.get("assignment_key") for row in assignments]
    if len(keys) != len(set(keys)):
        errors.append("duplicate assignment key")
    manifest_rows = manifest.get("assignments", [])
    if not isinstance(manifest_rows, list) or not all(isinstance(row, dict) and isinstance(row.get("assignment_key"), str) for row in manifest_rows):
        errors.append("manifest assignments have invalid structure")
        manifest_rows = []
    manifest_key_list = [row["assignment_key"] for row in manifest_rows]
    if len(manifest_key_list) != len(set(manifest_key_list)):
        errors.append("duplicate assignment key in frozen manifest")
    manifest_keys = set(manifest_key_list)
    if set(keys) != manifest_keys:
        errors.append("assignment set differs from frozen manifest")
    if keys != manifest_key_list:
        errors.append("assignment ledger order differs from frozen manifest")
    attempt_ids = [row.get("attempt_id") for row in attempts]
    if len(attempt_ids) != len(set(attempt_ids)):
        errors.append("duplicate attempt ID")
    grade_attempt_ids = [row.get("attempt_id") for row in grades]
    if len(grade_attempt_ids) != len(set(grade_attempt_ids)):
        errors.append("duplicate grade attempt ID")
    if set(grade_attempt_ids) != set(attempt_ids):
        errors.append("grade ledger does not contain exactly one grade per attempt")
    if any(row.get("assignment_key") not in manifest_keys for row in attempts + grades):
        errors.append("attempt or grade references unknown assignment")
    attempts_by_assignment = defaultdict(list)
    grades_by_attempt = {row.get("attempt_id"): row for row in grades}
    manifest_by_key = {row["assignment_key"]: row for row in manifest.get("assignments", [])}
    for row in attempts:
        attempts_by_assignment[row["assignment_key"]].append(row)
        frozen = manifest_by_key.get(row["assignment_key"], {})
        for field in ("task_id", "family", "arm", "snapshot", "kind", "split", "order_in_block", "cache_state", "model", "surface", "arm_eligible", "max_attempts", "participant_input_digest"):
            if row.get(field) != frozen.get(field):
                errors.append("attempt metadata differs from manifest for %s: %s" % (row.get("attempt_id"), field))
        grade = grades_by_attempt.get(row.get("attempt_id"))
        expected_measurement = expected_attempt_measurements(frozen, row["attempt_number"], row.get("outcome", {}).get("artifact"))
        for field, expected_value in expected_measurement.items():
            if row.get("outcome", {}).get(field) != expected_value:
                errors.append("attempt measurement differs from deterministic replay for %s: %s" % (row.get("attempt_id"), field))
        stored_artifact_digest = row.get("outcome", {}).get("artifact_digest")
        computed_artifact_digest = value_digest(row.get("outcome", {}).get("artifact"))
        if stored_artifact_digest != computed_artifact_digest:
            errors.append("attempt artifact digest does not match artifact: %s" % row.get("attempt_id"))
        if grade and grade.get("assignment_key") != row.get("assignment_key"):
            errors.append("grade assignment key differs from attempt: %s" % row.get("attempt_id"))
        if grade and grade.get("status") != row.get("grade_status"):
            errors.append("attempt grade_status differs from grade ledger: %s" % row.get("attempt_id"))
        if grade and grade.get("artifact_digest") != row.get("outcome", {}).get("artifact_digest"):
            errors.append("grade artifact digest mismatch: %s" % row.get("attempt_id"))
        if grade and base_fixture is not None and trusted_trial:
            expected_grade = independent_grade(frozen, row.get("outcome"), base_fixture)
            expected_grade["attempt_id"] = row.get("attempt_id")
            if grade != expected_grade:
                errors.append("stored grade differs from independent regrade: %s" % row.get("attempt_id"))
        if grade:
            accepted = grade.get("accepted")
            status = grade.get("status")
            semantic = (grade.get("checks") or {}).get("semantic_correct")
            if accepted is True and status not in {"accepted", "timeout_passable_patch"}:
                errors.append("accepted grade has incompatible status: %s" % row.get("attempt_id"))
            if accepted is True and semantic is not True:
                errors.append("accepted grade lacks successful semantic check: %s" % row.get("attempt_id"))
            if row.get("family") == "coding" and accepted is True:
                checks = grade.get("checks") or {}
                if checks.get("hidden_tests_pass") is not True or checks.get("blind_review") != "accept":
                    errors.append("accepted patch lacks protected tests or review acceptance: %s" % row.get("attempt_id"))
    for assignment in assignments:
        frozen = manifest_by_key.get(assignment["assignment_key"], {})
        for field in ("task_id", "family", "arm", "snapshot", "kind", "split", "model", "surface", "max_attempts"):
            if assignment.get(field) != frozen.get(field):
                errors.append("assignment metadata differs from manifest for %s: %s" % (assignment["assignment_key"], field))
        chain = sorted(attempts_by_assignment.get(assignment["assignment_key"], []), key=lambda row: row.get("attempt_number", 0))
        expected_numbers = list(range(1, len(chain) + 1))
        if [row.get("attempt_number") for row in chain] != expected_numbers:
            errors.append("attempt numbers are not positive unique contiguous values: %s" % assignment["assignment_key"])
        if any(row.get("attempt_id") != "%s-a%d" % (assignment["assignment_key"], row.get("attempt_number")) for row in chain):
            errors.append("attempt ID does not encode assignment and attempt number: %s" % assignment["assignment_key"])
        if [row.get("attempt_id") for row in chain] != assignment.get("attempt_ids"):
            errors.append("assignment attempt chain mismatch: %s" % assignment["assignment_key"])
            continue
        if not chain:
            errors.append("assignment has no attempts: %s" % assignment["assignment_key"])
            continue
        for prior in chain[:-1]:
            prior_grade = grades_by_attempt.get(prior["attempt_id"])
            if prior_grade and (prior_grade.get("accepted") is True or prior_grade.get("status") == "staff_review_pending"):
                errors.append("assignment redispatched after terminal accepted or pending grade: %s" % assignment["assignment_key"])
        final_grade = grades_by_attempt.get(chain[-1]["attempt_id"])
        if final_grade and (assignment.get("final_status") != final_grade.get("status") or assignment.get("accepted") != final_grade.get("accepted")):
            errors.append("assignment final disposition differs from final independent grade: %s" % assignment["assignment_key"])
    expected_attempt_order = [attempt_id for assignment in assignments for attempt_id in assignment["attempt_ids"]]
    if attempt_ids != expected_attempt_order:
        errors.append("attempt ledger order differs from canonical assignment chains")
    expected_duplicate_successes = len([
        key for key in manifest_keys
        if sum(grade.get("assignment_key") == key and grade.get("accepted") is True for grade in grades) > 1
    ])
    if expected_duplicate_successes:
        errors.append("an assignment has more than one successful grade")
    expected_status_counts = dict(Counter(row.get("final_status") for row in assignments))
    family_counts = defaultdict(Counter)
    arm_counts = defaultdict(Counter)
    for row in assignments:
        family_counts[row["family"]][row["final_status"]] += 1
        arm_counts[row["arm"]][row["final_status"]] += 1
    expected_summary = {
        "schema_version": 1,
        "status": "PASS",
        "mode": "offline-scripted-public-validation",
        "manifest_digest": manifest.get("manifest_digest"),
        "assignment_count": len(assignments),
        "attempt_count": len(attempts),
        "unique_assignment_keys": len(set(keys)),
        "duplicate_successes": expected_duplicate_successes,
        "status_counts": expected_status_counts,
        "family_counts": {key: dict(value) for key, value in family_counts.items()},
        "arm_counts": {key: dict(value) for key, value in arm_counts.items()},
        "retry_attempts": sum(max(0, len(row.get("attempt_ids") or []) - 1) for row in assignments),
        "accounting": {
            "kiro_credits": None, "provider_charges": None, "human_minutes": None,
            "reason": "offline scripted participants and reviewer decisions", "attempted_calls_included": True,
            "provenance": manifest.get("accounting_provenance"),
        },
        "split": manifest.get("split_provenance"),
        "live": manifest.get("live"),
        "no_leakage_checks": {
            "participant_inputs_contain_oracle": False,
            "participant_inputs_contain_gold_patch": False,
            "grader_scope_digest_valid": all(grade.get("scope_digest_valid") is True for grade in grades),
        },
        "stage08_fields": {
            "manifest": "manifest.json", "attempts": "attempts.jsonl", "grades": "grades.jsonl",
            "assignments": "assignments.json", "summary": "summary.json",
        },
        "errors": [],
    }
    if trial_summary != expected_summary:
        errors.append("trial summary differs from independently reconstructed summary")
    return {
        "manifest": manifest, "attempts": attempts, "grades": grades,
        "assignments": assignments, "trial_summary": trial_summary,
        "artifact_digests": artifacts,
    }, errors


def controller_implementation_matches(document, implementation_root=None):
    root = Path(implementation_root).resolve() if implementation_root is not None else Path(__file__).resolve().parent
    recorded = (document.get("manifest") or {}).get("controller_implementation_sha256")
    return recorded == hashlib.sha256((root / "controller.py").read_bytes()).hexdigest()


def load_prior_stage_evidence(run_root, fixtures=None, repository_root=None):
    root = Path(run_root).resolve()
    fixture_root = Path(fixtures).resolve() if fixtures is not None else None
    repository_root = Path(repository_root).resolve() if repository_root is not None else Path(__file__).resolve().parents[2]
    implementation_root = Path(__file__).resolve().parent
    fixture = load_fixture(fixture_root) if fixture_root is not None else None
    expected_fixture_digest = canonical_fixture_digest(fixture) if fixture is not None else None
    expected_demo_blob = git_blob_id((fixture_root / "demo_jobs.json").read_bytes()) if fixture_root is not None else None
    expected_expected_blob = git_blob_id((fixture_root / "expected_results.json").read_bytes()) if fixture_root is not None else None
    paths = [
        root / "01-replay/replay.json", root / "02-verify/verify.json", root / "03-views/views.json",
        root / "04-metering/summary.json", root / "05-canary/case-report.json",
        root / "06-controller/summary.json",
    ]
    records, errors = [], []
    for path in paths:
        if not path.is_file():
            errors.append("missing prior-stage evidence: %s" % path.relative_to(root))
            continue
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError) as exc:
            errors.append("invalid prior-stage evidence %s: %s" % (path.relative_to(root), type(exc).__name__))
            continue
        if document.get("status") != "PASS":
            errors.append("prior stage is not PASS: %s" % path.relative_to(root))
        relative = path.relative_to(root).as_posix()
        valid_shape = True
        if relative == "01-replay/replay.json":
            fingerprints = document.get("fingerprints") or {}
            required_fingerprints = {
                "demo_jobs": EXPECTED_BLOBS["demo_jobs.json"],
                "expected_results": EXPECTED_BLOBS["expected_results.json"],
                "proxy": EXPECTED_BLOBS["proxy/kiro_mcp_proxy.py"],
                "fake_upstream": EXPECTED_BLOBS["tests/proxy/fake_upstream.py"],
            }
            valid_shape = (
                document.get("assertion_summary") == {"total": 74, "passed": 74, "failed": 0}
                and set(fingerprints) == set(required_fingerprints)
                and all(
                    fingerprints[name].get("exists") is True
                    and fingerprints[name].get("matches") is True
                    and fingerprints[name].get("expected_git_blob") == expected_blob
                    and fingerprints[name].get("actual_git_blob") == expected_blob
                    for name, expected_blob in required_fingerprints.items()
                )
                and document.get("implementation_sha256") == hashlib.sha256((implementation_root / "replay.py").read_bytes()).hexdigest()
            )
        elif relative == "02-verify/verify.json":
            counts = document.get("counts") or {}
            digests = document.get("implementation_digests") or {}
            valid_shape = (
                counts.get("public_total") == 11 and counts.get("mutants_total") == 6 and counts.get("proper_recoveries") == 1
                and document.get("source_revision") == ACP_REVISION
                and document.get("fixture_digest") == expected_fixture_digest
                and document.get("fingerprints") == {"demo_jobs": expected_demo_blob, "expected_results": expected_expected_blob}
                and digests.get("verify") == hashlib.sha256((implementation_root / "verify.py").read_bytes()).hexdigest()
                and digests.get("oracle") == hashlib.sha256((implementation_root / "oracle.py").read_bytes()).hexdigest()
            )
        elif relative == "03-views/views.json":
            wire = document.get("wire") or {}
            digests = document.get("implementation_digests") or {}
            valid_shape = (
                document.get("view_schema_version") == "1.0.0"
                and document.get("fixture_blob") == EXPECTED_BLOBS["demo_jobs.json"]
                and digests.get("views") == hashlib.sha256((implementation_root / "views.py").read_bytes()).hexdigest()
                and digests.get("view_server") == hashlib.sha256((implementation_root / "view_server.py").read_bytes()).hexdigest()
                and digests.get("working_proxy") == hashlib.sha256((repository_root / "proxy/kiro_mcp_proxy.py").read_bytes()).hexdigest()
                and (wire.get("direct") or {}).get("validation", {}).get("passed") is True
                and (wire.get("proxy") or {}).get("validation", {}).get("passed") is True
                and len(document.get("cases") or []) >= 6
            )
        elif relative == "04-metering/summary.json":
            locked = document.get("locked_regression") or {}
            revisions = document.get("fixture_revisions") or {}
            valid_shape = (
                locked.get("direct_text_characters") == 4142 and locked.get("fetched_text_characters") == 829 and locked.get("coverage") == "partial"
                and revisions.get("demo_jobs_blob") == EXPECTED_BLOBS["demo_jobs.json"]
                and revisions.get("proxy_blob_locked") == EXPECTED_BLOBS["proxy/kiro_mcp_proxy.py"]
                and revisions.get("fake_blob_locked") == EXPECTED_BLOBS["tests/proxy/fake_upstream.py"]
                and revisions.get("working_proxy_sha256") == hashlib.sha256((repository_root / "proxy/kiro_mcp_proxy.py").read_bytes()).hexdigest()
                and revisions.get("metering_implementation_sha256") == hashlib.sha256((implementation_root / "metering.py").read_bytes()).hexdigest()
                and not document.get("errors")
            )
        elif relative == "05-canary/case-report.json":
            direct = document.get("direct_control") or {}
            digests = document.get("implementation_digests") or {}
            valid_shape = (
                direct.get("evidence_state") == "verified_direct_mcp" and direct.get("server_log_matches") == 1
                and (direct.get("receipt") or {}).get("snapshotId") == expected_fixture_digest
                and document.get("prompt_count") == 11 and document.get("live", {}).get("status") == "LIVE_NOT_RUN"
                and digests.get("canary") == hashlib.sha256((implementation_root / "canary.py").read_bytes()).hexdigest()
                and digests.get("scripted_acp_agent") == hashlib.sha256((implementation_root / "scripted_acp_agent.py").read_bytes()).hexdigest()
                and digests.get("view_server") == hashlib.sha256((implementation_root / "view_server.py").read_bytes()).hexdigest()
            )
        elif relative == "06-controller/summary.json":
            valid_shape = (
                document.get("status") == "PASS"
                and controller_implementation_matches(document, implementation_root)
                and isinstance(document.get("manifest", {}).get("upstream_artifacts"), list)
                and len(document["manifest"]["upstream_artifacts"]) == 5
                and all(item.get("status") == "PASS" and isinstance(item.get("sha256"), str) and len(item["sha256"]) == 64 for item in document["manifest"]["upstream_artifacts"])
                and not document.get("errors")
            )
        if not valid_shape:
            errors.append("prior-stage evidence lacks required validated fields: %s" % relative)
        records.append({"path": path.relative_to(root).as_posix(), "status": document.get("status"),
                        "sha256": file_sha256(path), "schema_version": document.get("schema_version")})
    return records, errors


def controller_upstream_provenance_matches(prior_stage_evidence, controller_document):
    expected = [item for item in prior_stage_evidence if not item["path"].startswith("06-controller/")]
    recorded = (controller_document.get("manifest") or {}).get("upstream_artifacts")
    return recorded == expected


def build_analysis(fixtures, trial_dir, run_root):
    loaded, errors = validate_inputs(trial_dir, fixtures)
    if loaded is None:
        return {"schema_version": 1, "report_version": REPORT_VERSION, "status": "DIAGNOSTIC", "errors": errors,
                "analyses": {"assignment_flow": None, "cost": None, "decision": "NO DECISION"}}
    try:
        fixture_digest = hashlib.sha256((Path(fixtures) / "demo_jobs.json").read_bytes() + (Path(fixtures) / "expected_results.json").read_bytes()).hexdigest()
        if fixture_digest != loaded["manifest"].get("fixture_digest"):
            errors.append("fixture digest differs from trial manifest")
    except OSError as exc:
        fixture_digest = None
        errors.append("cannot read fixture inputs: %s" % exc)
    if errors:
        return {
            "schema_version": 1,
            "report_version": REPORT_VERSION,
            "status": "DIAGNOSTIC",
            "mode": loaded["trial_summary"].get("mode"),
            "artifact_digests": loaded["artifact_digests"],
            "assignment_flow": None,
            "overall_accounting": None,
            "primary_comparison": {"status": "UNAVAILABLE", "reason": "trial reconciliation failed"},
            "behavioral_metrics": None,
            "operational_metrics": None,
            "controller_and_handoff": None,
            "decisions": {"adoption": {"decision": "NO DECISION", "basis": "trial records failed reconciliation"}},
            "limitations": ["No outcome analysis was computed from inconsistent trial records."],
            "errors": errors,
        }
    assignments, attempts = loaded["assignments"], loaded["attempts"]
    flow = []
    for family in sorted({row["family"] for row in assignments}):
        rows = [row for row in assignments if row["family"] == family]
        flow.append(flow_row("family:%s" % family, rows, attempts))
    for arm in sorted({row["arm"] for row in assignments}):
        rows = [row for row in assignments if row["arm"] == arm]
        flow.append(flow_row("arm:%s" % arm, rows, attempts))

    accounting = assignment_accounting(assignments, attempts)
    primary = paired_primary(assignments)
    arithmetic = synthetic_accounting_checks()
    if not all(arithmetic["assertions"].values()):
        errors.append("synthetic accounting checks failed")

    run_root = Path(run_root).resolve()
    prior_stage_evidence, prior_stage_errors = load_prior_stage_evidence(run_root, fixtures)
    for stage in FILES:
        if stage != "07-trial" and not execution_matches(stage, run_root / stage):
            prior_stage_errors.append("%s evidence differs from local execution record or record is missing" % stage)
    errors.extend(prior_stage_errors)
    controller = None
    controller_path = run_root / "06-controller/summary.json"
    if controller_path.is_file():
        controller_doc = json.loads(controller_path.read_text())
        if not controller_upstream_provenance_matches(prior_stage_evidence, controller_doc):
            errors.append("Stage 06 upstream artifact digests differ from current Stages 01-05")
        controller = {
            "mode": controller_doc["manifest"]["mode"],
            "rescued": controller_doc["rescued_active_tasks"],
            "spoiled": controller_doc["spoiled_active_tasks"],
            "summary": controller_doc["summary"],
            "handoff": {
                "cells": controller_doc["handoff"]["cells"],
                "kiro_live": controller_doc["handoff"]["kiro_live"],
                "second_agent_live": controller_doc["handoff"]["second_agent_live"],
            },
        }
    else:
        controller = None

    live_status = loaded["trial_summary"].get("live", {"status": "NOT RUN", "reason": "missing live status"})
    decisions = {
        "evidence_preserving_view": {
            "decision": "SUPPORTED LOCALLY" if not prior_stage_errors else "UNAVAILABLE",
            "basis": "deterministic counterexamples, independent oracle, direct/proxied MCP transport and exact projection" if not prior_stage_errors else "; ".join(prior_stage_errors),
            "scope": "pinned synthetic fixture only" if not prior_stage_errors else "prior-stage evidence incomplete",
        },
        "lower_kiro_credits_per_acceptance": {
            "decision": "UNMEASURED",
            "basis": "zero assignments have attributable Kiro credit coverage",
        },
        "controller_improves_accepted_work": {
            "decision": "SCRIPTED HARNESS ONLY",
            "basis": "offline replay contains both rescues and a spoiled correct result; no randomized live cohort",
        },
        "compact_spec_transfers_better": {
            "decision": "UNMEASURED",
            "basis": "all four receiver/format cells are scripted and live receivers were unavailable",
        },
        "adoption": {
            "decision": "ANOTHER EXPERIMENT",
            "basis": "retain the simpler domain summary and exact view as trial arms; do not claim Kiro savings without confirmatory live evidence",
        },
    }
    gates = {
        "quality_margin_lower_95_above_minus_2pp": {"status": "UNAVAILABLE", "reason": "no confirmatory live independent clusters"},
        "credit_ratio_upper_95_below_0_90": {"status": "UNAVAILABLE", "reason": "Kiro credits unmeasured"},
        "human_review_margin": {"status": "UNAVAILABLE", "reason": "active human minutes unmeasured"},
        "zero_erroneous_verified_contract_holdout": {"status": "UNAVAILABLE", "reason": "no independently withheld live contract cohort"},
        "thresholds_predeclared": False,
        "threshold_note": "paper thresholds are illustrative and were not frozen as confirmatory gates in the offline manifest",
    }
    if errors:
        return {
            "schema_version": 1,
            "report_version": REPORT_VERSION,
            "status": "DIAGNOSTIC",
            "mode": loaded["trial_summary"].get("mode"),
            "artifact_digests": loaded["artifact_digests"],
            "fixture_digest": fixture_digest,
            "assignment_flow": None,
            "overall_accounting": None,
            "primary_comparison": {"status": "UNAVAILABLE", "reason": "analysis prerequisite failed"},
            "behavioral_metrics": None,
            "operational_metrics": None,
            "controller_and_handoff": None,
            "decisions": {"adoption": {"decision": "NO DECISION", "basis": "analysis prerequisite failed"}},
            "limitations": ["No outcome analysis was published because a required analysis prerequisite failed."],
            "errors": errors,
        }
    return {
        "schema_version": 1,
        "report_version": REPORT_VERSION,
        "status": "PASS",
        "mode": loaded["trial_summary"].get("mode"),
        "artifact_digests": loaded["artifact_digests"],
        "prior_stage_evidence": prior_stage_evidence,
        "prior_stage_errors": prior_stage_errors,
        "fixture_digest": fixture_digest,
        "assignment_flow": flow,
        "overall_accounting": accounting,
        "missing_cost_sensitivity": {
            "status": "INCONCLUSIVE",
            "covered_matched_assignments": 0,
            "plausible_bounds": None,
            "reason": "no attributable Kiro credits and no prespecified missing-cost bounds",
        },
        "primary_comparison": primary,
        "behavioral_metrics": behavioral_metrics(assignments, attempts, loaded["grades"]),
        "operational_metrics": operational_metrics(assignments, attempts),
        "synthetic_accounting_checks": arithmetic,
        "controller_and_handoff": controller,
        "live": live_status,
        "confirmatory_split": loaded["manifest"].get("split_provenance", {}).get("confirmatory"),
        "gates": gates,
        "decisions": decisions,
        "limitations": [
            "Elapsed seconds and call counts are placeholders. All assignment outcomes are scripted public-fixture diagnostics, not Kiro performance measurements.",
            "No Kiro credits, provider charges, cache accounting or active human minutes were observed.",
            "One synthetic fixture and repeated transformations do not estimate production risk or between-repository uncertainty.",
            "Pending staff reviews remain unknown and are shown as acceptance ranges.",
            "Live Kiro, second-agent and confirmatory held-out comparisons were not run.",
        ],
        "errors": errors,
    }


def fmt_pct(value):
    return "unavailable" if value is None else "%.1f%%" % (100 * value)


def render_report(analysis):
    if analysis.get("status") == "DIAGNOSTIC":
        lines = [
            "# Kiro evidence-preserving tools validation report",
            "",
            "## Diagnostic status",
            "",
            "Status: **DIAGNOSTIC**. Outcome, cost, comparison and adoption analyses are unavailable because trial records failed reconciliation.",
            "",
            "## Errors",
            "",
        ]
        lines.extend("- " + error for error in analysis.get("errors", []))
        lines.extend(["", "## Preserved input digests", ""])
        for name, digest_value in sorted((analysis.get("artifact_digests") or {}).items()):
            lines.append("- `%s`: `%s`" % (name, digest_value))
        lines.append("")
        return "\n".join(lines)
    adoption = (analysis.get("decisions") or {}).get("adoption", {"decision": "NO DECISION", "basis": "input diagnostics prevent analysis"})
    lines = [
        "# Kiro evidence-preserving tools validation report",
        "",
        "## Scope and verdict",
        "",
        "Status: **%s**. Mode: `%s`." % (analysis["status"], analysis.get("mode")),
        "",
        "Strongest conclusion: the local deterministic evidence establishes concrete information-loss, verification, transport and metering behavior on the pinned synthetic fixture. It does **not** establish lower Kiro credits or production coding-agent quality.",
        "",
        "Adoption decision: **%s**. %s" % (adoption["decision"], adoption["basis"]),
        "",
        "## Assignment flow",
        "",
        "| Group | Assigned | Launches | Autonomous finishes | Timeouts | Failed starts | Partial | Incorrect | Unresolved | Pending review | Timeout-passable | Accepted | Acceptance range |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in analysis.get("assignment_flow") or []:
        lines.append("| {group} | {assigned} | {launches} | {autonomous_finishes} | {timeouts} | {failed_starts} | {partial_answers} | {incorrect_commitments} | {unresolved} | {pending_reviews} | {timeout_passable_patches} | {accepted} | {low} to {high} |".format(
            low=fmt_pct(row["acceptance_low_pending_rejected"]), high=fmt_pct(row["acceptance_high_pending_accepted"]), **row
        ))
    accounting = analysis.get("overall_accounting") or {}
    lines += [
        "",
        "Retries are attempts within their original assignment. Timeout-passable patches are separate from autonomous finishes. Pending reviews remain unknown.",
        "",
        "## Cost and accounting",
        "",
        "- Assigned: %s; independently accepted: %s; acceptance: %s." % (accounting.get("assigned"), accounting.get("accepted"), fmt_pct(accounting.get("acceptance_rate"))),
        "- Completely Kiro-credit-metered assignments: %s; coverage: %s." % (accounting.get("metered_assignments"), fmt_pct(accounting.get("metering_coverage"))),
        "- Kiro credits per accepted assignment: **unavailable**. No missing cost was imputed as zero.",
        "- Provider charges, human minutes, characters and calls remain separate units.",
        "- Missing-cost sensitivity: **inconclusive**. There are no attributable Kiro credits, covered matched assignments, or prespecified plausible bounds.",
        "",
        "The arithmetic fixture passed: two accepted assignments consumed six credits across all three assignments and retries, producing 6/2 = 3 credits per acceptance and 2/3 acceptance. Making one retry cost unknown reduced full-assignment coverage and excluded that assignment rather than imputing zero.",
        "",
        "## Primary offline comparison",
        "",
    ]
    primary = analysis.get("primary_comparison") or {}
    lines += [
        "- Status: `%s`." % primary.get("status"),
        "- Matched public tasks: %s; ordinary-summary accepted: %s; exact-with-expansion accepted: %s." % (primary.get("matched_tasks"), primary.get("baseline_accepted"), primary.get("treatment_accepted")),
        "- Descriptive acceptance difference: %s percentage points." % primary.get("acceptance_difference_percentage_points"),
        "- Paired discordance: treatment-only %s, baseline-only %s." % (primary.get("paired_treatment_only"), primary.get("paired_baseline_only")),
        "- Credit cost ratio: unavailable. Uncertainty interval: unavailable because there is one synthetic repository/fixture.",
        "",
        "This public scripted diagnostic cannot support a promotion decision.",
        "",
        "## Behavioral grading",
        "",
    ]
    behavioral = analysis.get("behavioral_metrics") or {}
    acp_query = behavioral.get("acp_queries", {})
    sql_query = behavioral.get("sql_queries", {})
    review = behavioral.get("reviews", {})
    patches = behavioral.get("patches", {})
    verification = behavioral.get("verification", {})
    lines += [
        "- ACP queries: %s graded; %s semantically correct; %s with correct attribution; %s grouping checks passed (%s without a grouping check, including errors and partial answers); %s complete-coverage results; %s freshness confirmations; %s correct structured errors." % (acp_query.get("graded"), acp_query.get("semantic_correct"), acp_query.get("attribution_correct"), acp_query.get("grouping_correct"), acp_query.get("grouping_not_in_claim"), acp_query.get("coverage_complete"), acp_query.get("freshness_confirmed"), acp_query.get("structured_error_correct")),
        "- SQL queries: %s graded, %s semantically correct, %s with correct row attribution and %s matching snapshot labels. Grouping and page coverage unavailable." % (sql_query.get("graded"), sql_query.get("semantic_correct"), sql_query.get("attribution_correct"), sql_query.get("freshness_confirmed")),
        "- Reviews: %s graded; %s seeded findings recalled; %s false findings; %s correct citation outcomes." % (review.get("graded"), review.get("seeded_findings_recalled"), review.get("false_findings"), review.get("correct_citations")),
        "- Patches: %s graded; %s protected public-interface test passes; %s diff-only reviewer accepts; %s reviews pending." % (patches.get("graded"), patches.get("hidden_tests_pass"), patches.get("blind_accept"), patches.get("blind_pending")),
        "- Participants marked %s outputs complete (%s of assignments), including stopped patches. Graders rejected %s of these. Verification declarations and their error rate are unavailable." % (verification.get("complete_commitments"), fmt_pct(verification.get("complete_among_assignments")), verification.get("rejected_complete")),
        "",
        "## Operational diagnostics",
        "",
    ]
    operational = analysis.get("operational_metrics") or {}
    lines += [
        "- Assigned cache-state strata (cache behavior itself was not observed): `%s`." % json.dumps(operational.get("assigned_cache_state"), sort_keys=True),
        "- Assignment-order outcomes: `%s`." % json.dumps(operational.get("order_in_block"), sort_keys=True),
        "- Models: `%s`; surfaces: `%s`; runtime drift observed: `%s`." % (operational.get("model_versions"), operational.get("surfaces"), operational.get("runtime_drift_observed")),
        "- Expansions: %s assignments (%s); retries: %s; retry chains: %s accepted and %s introduced errors." % (operational.get("expansion_assignments"), fmt_pct(operational.get("expansion_frequency")), operational.get("retry_attempts"), operational.get("retries_accepted"), operational.get("retries_introduced_errors")),
        "- Scripted per-assignment calls median/p90: %s/%s; recovery reads: %s/%s; visible characters: %s/%s." % (operational.get("calls_median_per_assignment"), operational.get("calls_p90_per_assignment"), operational.get("recovery_reads_median_per_assignment"), operational.get("recovery_reads_p90_per_assignment"), operational.get("visible_characters_median_per_assignment"), operational.get("visible_characters_p90_per_assignment")),
        "- Test and scripted reviewer agreement: %s of %s observed decisions; accounting coverage by outcome remains in machine-readable `summary.json`." % (operational.get("reviewer_agreement_count"), operational.get("reviewer_agreement_observed")),
        "",
        "## Controller and handoff",
        "",
    ]
    controller = analysis.get("controller_and_handoff")
    if controller:
        lines.append("The scripted active controller rescued `%s` and spoiled `%s`. These are deterministic harness cases, not causal estimates." % (", ".join(controller["rescued"]), ", ".join(controller["spoiled"])))
        lines.append("")
        lines.append("All four scripted receiver/format cells delivered their packets and failed the hidden composition check. Live Kiro and second-agent receiver comparisons were not run.")
    else:
        lines.append("Controller and handoff analysis unavailable.")
    lines += [
        "",
        "## Prespecified gate status",
        "",
        "The paper's quality, credit-ratio, human-review and zero-error thresholds are illustrative. The offline trial manifest did not freeze them as confirmatory gates. Every confirmatory gate is therefore **UNAVAILABLE**, not failed or passed.",
        "",
        "## Hypothesis decisions",
        "",
    ]
    for name, decision in analysis.get("decisions", {}).items():
        lines.append("- **%s:** %s. %s" % (name.replace("_", " "), decision["decision"], decision["basis"]))
    lines += ["", "## Limitations", ""]
    for limitation in analysis.get("limitations", []):
        lines.append("- " + limitation)
    lines += ["", "## Rebuild inputs", ""]
    for name, digest_value in sorted((analysis.get("artifact_digests") or {}).items()):
        lines.append("- `%s`: `%s`" % (name, digest_value))
    if analysis.get("errors"):
        lines += ["", "## Diagnostics", ""] + ["- " + error for error in analysis["errors"]]
    lines.append("")
    return "\n".join(lines)


def run_report(fixtures, trial_dir, out, run_root):
    out = Path(out).resolve()
    trial_path = Path(trial_dir).resolve()
    if out == trial_path:
        return {
            "schema_version": 1, "report_version": REPORT_VERSION, "status": "DIAGNOSTIC",
            "artifact_digests": {}, "assignment_flow": None, "overall_accounting": None,
            "primary_comparison": {"status": "UNAVAILABLE"}, "behavioral_metrics": None, "operational_metrics": None,
            "decisions": {"adoption": {"decision": "NO DECISION", "basis": "report output collides with frozen trial evidence"}},
            "errors": ["report output directory must differ from trial directory; no files were written"],
        }
    out.mkdir(parents=True, exist_ok=True)
    try:
        analysis = build_analysis(fixtures, trial_dir, run_root)
    except Exception as exc:
        trial_root = Path(trial_dir)
        required = ["manifest.json", "attempts.jsonl", "grades.jsonl", "assignments.json", "summary.json"]
        preserved = {name: file_sha256(trial_root / name) for name in required if (trial_root / name).is_file()}
        analysis = {
            "schema_version": 1,
            "report_version": REPORT_VERSION,
            "status": "DIAGNOSTIC",
            "artifact_digests": preserved,
            "assignment_flow": None,
            "overall_accounting": None,
            "primary_comparison": {"status": "UNAVAILABLE"},
            "behavioral_metrics": None,
            "decisions": {"adoption": {"decision": "NO DECISION", "basis": "malformed nested trial evidence"}},
            "errors": ["malformed nested trial evidence: %s" % type(exc).__name__],
        }
    (out / "summary.json").write_text(json.dumps(analysis, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (out / "report.md").write_text(render_report(analysis), encoding="utf-8")
    return analysis
