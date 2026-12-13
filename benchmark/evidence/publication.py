"""Deterministically publish a sanitized review snapshot from Stage 08 outputs."""

import json
from pathlib import Path

from .report import build_analysis, render_report


def compact_summary(summary):
    overall = summary.get("overall_accounting") or {}
    verification = (summary.get("behavioral_metrics") or {}).get("verification") or {}
    return {
        "schema_version": 1,
        "status": summary.get("status"),
        "mode": summary.get("mode"),
        "stages": {Path(item["path"]).parts[0]: item.get("status") for item in summary.get("prior_stage_evidence") or []}
        | {"06-controller": "PASS" if summary.get("controller_and_handoff") else "UNAVAILABLE", "07-trial": "PASS", "08-report": summary.get("status")},
        "trial": {
            "assignments": overall.get("assigned"),
            "accepted_including_timeout_passable": overall.get("accepted"),
            "complete_commitments": verification.get("complete_commitments"),
            "rejected_complete": verification.get("rejected_complete"),
            "verified_complete_commitments": verification.get("verified_commitments"),
            "independently_rejected_verified_commitments": verification.get("erroneous_verified"),
        },
        "primary_offline_comparison": summary.get("primary_comparison"),
        "accounting": {
            "kiro_credit_coverage": overall.get("metering_coverage"),
            "credits_per_accepted_assignment": overall.get("credits_per_accepted"),
            "missing_cost_sensitivity": (summary.get("missing_cost_sensitivity") or {}).get("status"),
        },
        "live": summary.get("live"),
        "artifact_digests": summary.get("artifact_digests"),
        "decision": (summary.get("decisions") or {}).get("adoption"),
        "strongest_conclusion": "Local deterministic evidence validates information-loss, verification, MCP transport and metering behavior on the pinned synthetic fixture; Kiro credit savings and production quality remain unmeasured.",
    }


def publish_validation(report_dir, out, fixtures, trial_dir, run_root):
    report_dir = Path(report_dir).resolve()
    out = Path(out).resolve()
    report_bytes = (report_dir / "report.md").read_bytes()
    summary_bytes = (report_dir / "summary.json").read_bytes()
    rebuilt = build_analysis(fixtures, trial_dir, run_root)
    if rebuilt.get("status") != "PASS" or rebuilt.get("errors"):
        raise ValueError("only a passing independently rebuilt Stage 08 bundle can be published")
    canonical_report = render_report(rebuilt)
    canonical_summary = json.dumps(rebuilt, indent=2, sort_keys=True) + "\n"
    if summary_bytes != canonical_summary.encode("utf-8") or report_bytes != canonical_report.encode("utf-8"):
        raise ValueError("Stage 08 report or summary differs from independent rebuild")
    out.mkdir(parents=True, exist_ok=True)
    report_path = out / "offline-validation-report.md"
    summary_path = out / "offline-validation-summary.json"
    report_path.write_text(canonical_report, encoding="utf-8")
    summary_path.write_text(json.dumps(compact_summary(rebuilt), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report_path, summary_path
