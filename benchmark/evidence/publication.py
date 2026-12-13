"""Deterministically publish a sanitized review snapshot from Stage 08 outputs."""

import json
from pathlib import Path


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


def publish_validation(report_dir, out):
    report_dir = Path(report_dir).resolve()
    out = Path(out).resolve()
    report_text = (report_dir / "report.md").read_text(encoding="utf-8")
    summary = json.loads((report_dir / "summary.json").read_text(encoding="utf-8"))
    if summary.get("status") != "PASS":
        raise ValueError("only a passing Stage 08 report can be published")
    out.mkdir(parents=True, exist_ok=True)
    report_path = out / "offline-validation-report.md"
    summary_path = out / "offline-validation-summary.json"
    report_path.write_text(report_text, encoding="utf-8")
    summary_path.write_text(json.dumps(compact_summary(summary), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report_path, summary_path
