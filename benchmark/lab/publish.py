"""Sanitized public package for one lab run.

Only allowlisted aggregates, controlled reason codes and template text leave
the private run. Rows use the exact public schema below, validated on export
and on readback. Publication rebuilds the whole analysis from original inputs,
compares canonical bytes with Stage 14, renders into a private staging
directory, validates the staged copy with the public reader and renames it
atomically into a new destination (see release.py). A checksum detects drift.
It does not certify provenance.
"""

import math
import os
import re
from pathlib import Path

from . import summary as summary_mod
from .canonical import EvidenceError, absolute_paths, dumps, loads, loads_jsonl, sha256
from .summary import RUN_ID, EVIDENCE_TYPES

SCHEMA_VERSION = 1
PUBLIC_FILES = ("summary.json", "assignments.jsonl", "report.md")
ALL_FILES = PUBLIC_FILES + ("checksums.json",)
ROW_KEYS = ("accepted", "arm", "assignment_id", "attempts", "calls", "complete", "credit_reason", "credits",
            "evidence_type", "family", "images", "order", "outcome", "pair_id", "role", "schema_version", "verified")
OUTCOMES = ("accepted", "rejected", "abstained", "pending", "timeout", "cancelled", "failed", "uncertain", "unstarted")
CREDIT_REASONS = ("offline", "unstarted", "missing_meter", "ambiguous", "partial", "suppressed")
FAMILY = {"bounded_collision": "projection", "membership": "freshness"}
ROLE = {"positive_canary": "positive_control", "invalid_range": "invalid_control"}
FORBIDDEN = [re.compile(p) for p in (
    r"\.kiro-validation", r"private/", r"file://", r"\.\./", r"AKIA[0-9A-Z]{16}", r"gh[pousr]_[A-Za-z0-9]{20,}",
    r"-----BEGIN", r"\bsk-[A-Za-z0-9]{16,}", r"xox[abprs]-", r"lab-demo-secret", r"\bsess-\d", r"\$LAB_RUN/\d",
    r"(?i)\b(?:api[_-]?key|password|passwd|bearer|credential)\b\s*[:=]", r"(?<![0-9a-f])[0-9a-f]{32}(?![0-9a-f])",
    r"!\[", r"\]\(")]
LIMITATIONS = (
    "Every result comes from self-authored synthetic fixtures run offline. No Kiro session, model or provider ran.",
    "Pilot sessions used one deterministic scripted reader, so both arms of a pair received identical reasoning.",
    "Receipt correlation in scripted sessions is a simulation of verification, so verified is null in every row.",
    "Usage in the pilot came from a simulated meter. It is reported separately and never as credits.",
    "Counts are exact for finite synthetic domains. Variants of one fixture are dependent. No interval is claimed.",
    "The trusted index is local state. It detects later edits but cannot prove remote authenticity.",
    "No result here establishes adoption, a production error bound or a causal cost reduction.",
)


# ---------------------------------------------------------------- rows

def public_rows(data):
    plan = data["pilot_plan_order"]
    attempts = {}
    for a in data["attempts"]:
        attempts.setdefault(a["assignment"], []).append(a)
    grades = {g["attempt"]: g for g in data["grades"]}
    rows = []
    for f in sorted(data["finals"], key=lambda f: f["order"]):
        mine = attempts.get(f["assignment"], [])
        last = grades.get(f["attempts"][-1]) if f["attempts"] else None
        terminal = f["terminal_disposition"]
        if terminal == "unstarted":
            outcome = "unstarted"
        elif terminal == "uncertain":
            outcome = "uncertain"
        elif terminal == "transport_failure" or last is None:
            outcome = "failed"
        elif f["accepted"]:
            outcome = "accepted"
        else:
            outcome = "abstained" if last["abstention"] else "rejected"
        task = f["kind"] == "assigned"
        control = None if task else f["assignment_control"]
        rows.append({
            "schema_version": SCHEMA_VERSION, "assignment_id": "A%03d" % f["order"],
            "role": "task" if task else ROLE[control],
            "pair_id": "P%02d" % (plan.index(f["block"]) + 1) if task else None,
            "order": int(f["assignment"].rsplit(".", 1)[1]) if task else None,
            "family": FAMILY[f["family"]] if task else "control", "arm": f["arm"] if task else "control",
            "evidence_type": "scripted", "attempts": len(f["attempts"]),
            "calls": sum(a["calls"] for a in mine) if mine else None,
            "images": sum(a["images"] for a in mine) if mine else None,
            "accepted": f["accepted"], "complete": None if last is None else last["completeness_claim"],
            "verified": None, "outcome": outcome, "credits": None,
            "credit_reason": "unstarted" if terminal == "unstarted" else "offline"})
    return rows


def validate_row(row):
    errors = []
    if type(row) is not dict or tuple(sorted(row)) != ROW_KEYS:
        return ["row keys differ from the public schema"]

    def count(v, nullable):
        return (v is None and nullable) or (type(v) is int and v >= 0)

    def flag(v):
        return v is None or type(v) is bool
    if row["schema_version"] != 1 or type(row["schema_version"]) is not int:
        errors.append("schema_version")
    if type(row["assignment_id"]) is not str or not re.fullmatch(r"A\d{3,}", row["assignment_id"]):
        errors.append("assignment_id")
    if row["role"] == "task":
        if type(row["pair_id"]) is not str or not re.fullmatch(r"P\d{2,}", row["pair_id"]) or row["order"] not in (1, 2) \
                or type(row["order"]) is not int or row["family"] not in ("projection", "freshness") \
                or row["arm"] not in ("baseline", "candidate"):
            errors.append("task fields")
    elif row["role"] in ("positive_control", "invalid_control"):
        if row["pair_id"] is not None or row["order"] is not None or row["family"] != "control" or row["arm"] != "control":
            errors.append("control fields")
    else:
        errors.append("role")
    if row["evidence_type"] not in EVIDENCE_TYPES:
        errors.append("evidence_type")
    if not count(row["attempts"], False) or not count(row["calls"], True) or not count(row["images"], True):
        errors.append("counts")
    if not all(flag(row[k]) for k in ("accepted", "complete", "verified")):
        errors.append("flags")
    if row["outcome"] not in OUTCOMES:
        errors.append("outcome")
    credits = row["credits"]
    if credits is None:
        if row["credit_reason"] not in CREDIT_REASONS:
            errors.append("credit_reason")
    elif type(credits) not in (int, float) or type(credits) is bool or not math.isfinite(credits) or credits < 0 \
            or row["credit_reason"] is not None:
        errors.append("credits")
    return errors


def jsonl_rows(rows):
    for row in rows:
        problems = validate_row(row)
        if problems:
            raise EvidenceError("public row %s invalid: %s" % (row.get("assignment_id"), ", ".join(problems)))
    return b"".join(dumps(row, pretty=False) + b"\n" for row in rows)


# ---------------------------------------------------------------- summary and report

def _family_view(families):
    out = {}
    for name, f in families.items():
        out[FAMILY[name]] = {
            "cost_measure": f["cost_measure"], "baseline_cost": f["baseline_cost"], "candidate_cost": f["candidate_cost"],
            "paired_difference_pp": f["paired_difference_pp"], "discordant_baseline_only": f["discordant_baseline_only"],
            "discordant_candidate_only": f["discordant_candidate_only"], "graded_pairs": f["graded_pairs"],
            "recommended": f["recommended"],
            "arms": {arm: {k: c[k] for k in ("assigned", "accepted", "unstarted", "calls", "full_reads", "bounded_reads",
                                             "images", "scan_rows")} for arm, c in f["arms"].items()}}
    return out


def public_metrics(data):
    p = data["pilot"]
    accounting = {}
    for cohort, cell in sorted(p["accounting"].items()):
        name = cohort if cohort == "control" else "%s/%s" % (FAMILY[cohort.split("/")[0]], cohort.split("/")[1])
        accounting[name] = {k: cell[k] for k in ("assignments", "accepted", "metered_assignments", "covered_accepted",
                                                 "partial_assignments", "unmetered_assignments", "acceptance")}
        accounting[name].update(known_credits=None, covered_credits=None, credits_per_acceptance=None,
                                missing_reasons={"known_credits": "offline: no live meter", "covered_credits":
                                                 "offline: no live meter", "credits_per_acceptance":
                                                 "undefined: no fully metered accepted assignment"})
    return {
        "analysis": data["reconciliation"]["analysis"],
        "techniques": [{k: t[k] for k in ("technique", "stage", "decision", "evidence_type", "numerator",
                                          "denominator")} for t in data["techniques"]],
        "pilot": {"status": p["status"], "gates": p["gates"], "families": _family_view(p["families"]),
                  "controls": {r["role"]: r["outcome"] for r in public_rows(data) if r["role"] != "task"},
                  "pending_bounds": p["pending_bounds"], "first_attempt_accepted": p["first_vs_terminal"][
                      "first_attempt_accepted"], "terminal_accepted": p["first_vs_terminal"]["terminal_accepted"],
                  "simulated_meter": p["simulated_meter"], "accounting": accounting,
                  "assignments": len(data["finals"]), "tasks": sum(f["kind"] == "assigned" for f in data["finals"])},
        "verification": {"verified_rows": 0, "reason": "scripted receipt correlation is a simulation"},
        "live": {"status": "NOT RUN", "dispatched_sessions": 0, "granular_rows_suppressed": 0},
        "suppression": {"live_rows": "none exist", "simulated_credits": "withheld from the credits field",
                        "prompts_traces_payloads": "never published"},
        "uncertainty": "exact finite counts and descriptive paired tables; no intervals",
        "denominators": {"task_acceptance": "accepted tasks over assigned tasks per family and arm; controls excluded",
                         "controls": "two controls reported outside task denominators",
                         "paired_difference_pp": "candidate minus baseline accepted, over pairs, in percentage points"},
        "sources": {"plan_commit": p["plan_commit"], "plan_sha256": p["plan_sha256"],
                    "paper_revision": data["paper_revision"],
                    "stage_revisions": {r["stage"]: r["revision"] for r in data["reconciliation"]["stages"]}},
    }


def render_summary(data, *, run_id, revision, attempts, failures):
    document = {"schema_version": 1, "stage": "14-analysis", "run_id": run_id, "revision": revision,
                "evidence_type": "deterministic offline", "status": "PASS",
                "inputs": {"docs/research/kiro-evidence-lab/plans/13-pilot-v2.json": data["pilot"]["plan_sha256"]},
                "metrics": public_metrics(data), "attempts": attempts, "failures": failures, "live_status": "NOT RUN",
                "limitations": list(LIMITATIONS), "next_command": None}
    return summary_mod.encode(document)


def render_report(data, *, run_id, revision):
    p, m = data["pilot"], public_metrics(data)
    lines = ["# Kiro evidence lab results, run `%s`" % run_id, "",
             "Offline synthetic study rebuilt by analysis `%s` at revision `%s`. Live Kiro sessions, providers, second "
             "agents and human review were NOT RUN. Nothing here justifies rollout." % (m["analysis"], revision), "",
             "## Decisions by technique", "",
             "| Stage | Technique | Decision | Evidence | Metric | Value | Comparison | Gate |",
             "|---|---|---|---|---|---:|---|---|"]
    for t in data["techniques"]:
        lines.append("| %s | %s | %s (%s) | %s | %s | %s / %s | %s | %s |" % (
            t["stage"], t["label"], t["decision"], t["reading"], t["evidence_type"], t["metric"], t["numerator"],
            t["denominator"], t["comparison"], t["gate"]))
    lines += ["", "## Stage 13 paired rehearsal", "",
              "Status %s. Controls: positive control %s, invalid control %s, outside task denominators. Accepted at the "
              "first attempt %d, at the terminal attempt %d. Pending bounds %d to %d of %d tasks." % (
                  p["status"], m["pilot"]["controls"]["positive_control"], m["pilot"]["controls"]["invalid_control"],
                  m["pilot"]["first_attempt_accepted"], m["pilot"]["terminal_accepted"], p["pending_bounds"]["lower"],
                  p["pending_bounds"]["upper"], p["pending_bounds"]["denominator"]), "",
              "| Family | Arm | Accepted / assigned | Calls | Full reads | Bounded reads | Images | Scan rows |",
              "|---|---|---:|---:|---:|---:|---:|---:|"]
    for family, f in m["pilot"]["families"].items():
        for arm, c in f["arms"].items():
            lines.append("| %s | %s | %d / %d | %d | %d | %d | %d | %d |" % (
                family, arm, c["accepted"], c["assigned"], c["calls"], c["full_reads"], c["bounded_reads"], c["images"],
                c["scan_rows"]))
    lines += ["", "| Family | Cost measure | Baseline | Candidate | Paired difference (pp) | Baseline only | "
              "Candidate only | Graded pairs | Recommended |", "|---|---|---:|---:|---:|---:|---:|---:|---|"]
    for family, f in m["pilot"]["families"].items():
        lines.append("| %s | %s | %d | %d | %+.1f | %d | %d | %d | %s |" % (
            family, f["cost_measure"], f["baseline_cost"], f["candidate_cost"], f["paired_difference_pp"],
            f["discordant_baseline_only"], f["discordant_candidate_only"], f["graded_pairs"], f["recommended"]))
    lines += ["", "Protocol gates: %s." % ", ".join("%s %s" % (k, v) for k, v in sorted(p["gates"].items())), "",
              "## Accounting", "",
              "| Cohort | Assignments | Accepted | Fully metered | Covered acceptances | Credits per acceptance |",
              "|---|---:|---:|---:|---:|---|"]
    for cohort, cell in sorted(m["pilot"]["accounting"].items()):
        lines.append("| %s | %d | %d | %d | %d | undefined |" % (cohort, cell["assignments"], cell["accepted"],
                                                                 cell["metered_assignments"], cell["covered_accepted"]))
    sim = p["simulated_meter"]
    lines += ["", "No attributable credits exist, so every credit field is null with reason `offline` and savings are "
              "inconclusive. A simulated meter, kept separate, recorded %s %s (%s for controls, %s for tasks)." % (
                  sim["total"], sim["units"], sim["controls"], sim["tasks"]), "",
              "## Withheld data", "",
              "Prompts, traces, MCP payloads, receipts, workspace names and usage identifiers are never published. No "
              "live rows exist to suppress. Simulated usage never appears in the credits field. Rows carry `verified` "
              "null because scripted correlation is a simulation. Full reads, bounded reads, scan rows and the "
              "technique table cannot be reconstructed from the released rows. Paired accepted counts, calls and "
              "images can.", "",
              "## Uncertainty", "",
              "Exact finite counts for exhaustive synthetic domains. The four pilot pairs are reported as descriptive "
              "paired tables. Variants of one fixture are dependent. No interval or between-repository claim is made.", "",
              "## Reproduce", "",
              "```sh", "python3 -m pytest -q -rs tests/test_lab_pilot.py tests/test_lab_analysis.py",
              "python3 -m benchmark.lab verify --run-root \"$LAB_RUN\"",
              "python3 -m benchmark.lab analysis --run-root \"$LAB_RUN\"",
              "python3 -m benchmark.evidence publish --lab-run-root \"$LAB_RUN\" --out docs/research/kiro-evidence-lab/results",
              "```", "", "## Study revisions", "",
              "Pilot plan commit `%s`, SHA-256 `%s`. Historical paper revision `%s`." % (
                  p["plan_commit"], p["plan_sha256"], data["paper_revision"]), "",
              "| Stage | Recorded revision |", "|---|---|"]
    lines += ["| %s | `%s` |" % (stage, rev) for stage, rev in m["sources"]["stage_revisions"].items()]
    lines += ["", "## Next experiment", "",
              "Run the same frozen eight-session design with a real signed-in Kiro participant only after an operator "
              "supplies a positive budget, an approved executable, a model pin, an isolated attributable usage source, "
              "an enforceable per-turn credit bound and operating-system isolation of the participant. Use an "
              "evaluator-controlled split with no repository or transformation-family overlap.", "",
              "## Limitations", ""] + ["- %s" % item for item in LIMITATIONS] + [""]
    return "\n".join(lines)


def render_package(data, *, run_id, revision, attempts, failures):
    if not RUN_ID.fullmatch(run_id or ""):
        raise EvidenceError("unsafe public run ID")
    package = {"summary.json": render_summary(data, run_id=run_id, revision=revision, attempts=attempts,
                                              failures=failures),
               "assignments.jsonl": jsonl_rows(public_rows(data)),
               "report.md": render_report(data, run_id=run_id, revision=revision).encode("utf-8")}
    package["checksums.json"] = dumps({name: sha256(package[name]) for name in PUBLIC_FILES})
    problems = validate_package(package, run_id)
    if problems:
        raise EvidenceError("public package refused: %s" % "; ".join(problems[:5]))
    return package


# ---------------------------------------------------------------- validation and the public reader

def scan(name, data):
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return ["%s is not UTF-8" % name]
    problems = ["%s contains a forbidden pattern" % name for pattern in FORBIDDEN if pattern.search(text)]
    if absolute_paths(text):
        problems.append("%s contains a local absolute path" % name)
    if "\r" in text or not text.endswith("\n"):
        problems.append("%s must use LF and end with a newline" % name)
    return problems


def validate_package(package, run_id):
    problems = []
    if sorted(package) != sorted(ALL_FILES):
        return ["unexpected public file set"]
    for name in ALL_FILES:
        problems += scan(name, package[name])
    checksums = loads(package["checksums.json"])
    if sorted(checksums) != sorted(PUBLIC_FILES) or any(sha256(package[n]) != checksums[n] for n in PUBLIC_FILES):
        problems.append("checksums do not describe the published bytes")
    try:
        summary = summary_mod.parse(package["summary.json"], stage="14-analysis", run_id=run_id)
        rows = loads_jsonl(package["assignments.jsonl"])
    except EvidenceError as exc:
        return problems + ["unreadable summary or rows: %s" % exc]
    for row in rows:
        problems += ["row %s: %s" % (row.get("assignment_id") if type(row) is dict else "?", p) for p in validate_row(row)]
    if len({r["assignment_id"] for r in rows if type(r) is dict}) != len(rows):
        problems.append("duplicate public assignment IDs")
    if not problems:
        problems += reconstruct(summary, rows)[1]
    return problems


def reconstruct(summary, rows):
    """Rebuild paired counts from released rows and compare them with the published aggregates."""
    families = summary["metrics"]["pilot"]["families"]
    rebuilt, problems = {}, []
    for family in families:
        tasks = [r for r in rows if r["family"] == family]
        cell = rebuilt.setdefault(family, {})
        for arm in ("baseline", "candidate"):
            mine = [r for r in tasks if r["arm"] == arm]
            cell[arm] = {"assigned": len(mine), "accepted": sum(r["accepted"] is True for r in mine),
                         "calls": sum(r["calls"] or 0 for r in mine), "images": sum(r["images"] or 0 for r in mine)}
        pairs = {}
        for r in tasks:
            pairs.setdefault(r["pair_id"], {})[r["arm"]] = r["accepted"]
        graded = [v for v in pairs.values() if len(v) == 2 and None not in v.values()]
        cell["discordant_baseline_only"] = sum(v["baseline"] and not v["candidate"] for v in graded)
        cell["discordant_candidate_only"] = sum(v["candidate"] and not v["baseline"] for v in graded)
        published = families[family]
        for arm in ("baseline", "candidate"):
            for key in ("assigned", "accepted", "calls", "images"):
                if published["arms"][arm][key] != cell[arm][key]:
                    problems.append("published %s %s %s cannot be reconstructed from rows" % (family, arm, key))
        for key in ("discordant_baseline_only", "discordant_candidate_only"):
            if published[key] != cell[key]:
                problems.append("published %s %s cannot be reconstructed from rows" % (family, key))
    controls = {r["role"]: r["outcome"] for r in rows if r["role"] != "task"}
    if {k: v for k, v in summary["metrics"]["pilot"]["controls"].items()} != controls:
        problems.append("published control outcomes cannot be reconstructed from rows")
    return rebuilt, problems


def read_public(directory, run_id=None):
    """Public reader: exact file set, no links, checksums, schema and reconstructable paired counts."""
    directory = Path(directory)
    names = sorted(os.listdir(directory))
    if names != sorted(ALL_FILES):
        raise EvidenceError("unexpected files in the public directory")
    package = {}
    for name in names:
        path = directory / name
        if path.is_symlink() or not path.is_file():
            raise EvidenceError("public file %s is a link or not a regular file" % name)
        package[name] = path.read_bytes()
    summary = loads(package["summary.json"])
    problems = validate_package(package, run_id or summary.get("run_id"))
    if problems:
        raise EvidenceError("; ".join(problems[:5]))
    return reconstruct(summary, loads_jsonl(package["assignments.jsonl"]))[0]
