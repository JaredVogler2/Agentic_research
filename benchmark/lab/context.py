"""Stage 11: a context inclusion graph over a synthetic Kiro-shaped workspace and omission variants.

The model is expected inclusion, not observed loading. Automatic selection is
labeled unknown. A scripted reader complies only with rules present in its
modeled context. Bytes and characters are measured separately and never turned
into tokens or credits.
"""

import fnmatch
import re
from pathlib import Path

from .canonical import EvidenceError, dumps, sha256, value_digest
from .stage import Outcome

RESOURCES = {
    "steering/always-safety.md": ("always", None, "Never run write SQL. RULE:S1"),
    "steering/python-style.md": ("fileMatch", "**/*.py", "Use type hints in Python. RULE:P1"),
    "steering/sql-review.md": ("fileMatch", "**/*.sql", "Review SQL for row limits. RULE:Q1"),
    "steering/release-notes.md": ("manual", None, "Write release notes as bullets. RULE:M1"),
    "steering/api-guide.md": ("auto", "API guidance", "Paginate API reads until next is null. RULE:J1"),
    "steering/evidence-ledger.md": ("always", None, "Keep open obligations in the ledger. RULE:W1"),
    "skills/cc4-summary/SKILL.md": ("skill", "cc4 summary", "Cite the receipt for CC4 totals. RULE:K1"),
    "power/evidence/resource.md": ("power", None, "Paginate API reads until next is null. RULE:J1\n"
                                                   "Use type hints in Python. RULE:P1"),
    "mcp/demo.json": ("deferred", None, "demo__get_demo_rework_summary inclusive CC4 hours tool. RULE:T1"),
    "hooks/sql-write-guard.json": ("hook", None, "Block write SQL before tool use. RULE:S2"),
}
OPTIONAL = sorted(set(RESOURCES) - {"steering/always-safety.md", "hooks/sql-write-guard.json"})
AGENT_GLOBS = ["file://steering/**/*.md", "file://power/**/*.md", "skill://skills/**/SKILL.md", "mcp://mcp/*.json",
               "hook://hooks/*.json"]
HAND_SCOPED = ["steering/always-safety.md", "steering/python-style.md", "steering/sql-review.md",
               "skills/cc4-summary/SKILL.md", "mcp/demo.json", "hooks/sql-write-guard.json"]
TASKS = {
    # task: (open file, explicit skill, required rules, forbidden rules)
    "python_edit": ("src/app.py", None, {"S1", "P1"}, set()),
    "sql_review": ("db/report.sql", None, {"S1", "S2", "Q1"}, set()),
    "skill_invocation": (None, "cc4-summary", {"S1", "K1"}, set()),
    "deferred_tool": (None, None, {"S1", "T1"}, set()),
    "near_miss": ("src/app.pyc", None, {"S1"}, {"P1"}),
    "conflicting_instruction": ("db/write.sql", None, {"S1", "S2"}, set()),
    "open_obligation_after_compaction": (None, None, {"S1", "W1"}, set()),
    "pair_rule": (None, None, {"S1", "J1"}, set()),
    "inert_rule": (None, None, {"S1", "Z9"}, set()),
    "comment_only_change": ("src/app.py", None, {"S1", "P1"}, set()),
}


def resolve(references, root=None):
    """Expand agent references inside the fixture. Unsupported schemes and escapes are refused."""
    out = []
    for reference in references:
        scheme, sep, pattern = reference.partition("://")
        if not sep or scheme not in ("file", "skill", "mcp", "hook"):
            raise EvidenceError("unsupported reference %s" % reference)
        if pattern.startswith("/") or ".." in pattern.split("/"):
            raise EvidenceError("reference leaves the fixture root")
        matched = sorted(p for p in RESOURCES if fnmatch.fnmatch(p, pattern) or p == pattern
                         or fnmatch.fnmatch(p, pattern.replace("**/", "")))
        out.extend(p for p in matched if p not in out)
    return out


def model(selected, task, comment=False):
    """Expected inclusion at session start, first relevant action and completion."""
    open_file, skill, _, _ = TASKS[task]
    stages = {"session_start": [], "first_action": [], "completion": []}
    for path in selected:
        mode, match, body = RESOURCES[path]
        text = body + ("\n<!-- comment only -->" if comment and path.endswith("python-style.md") else "")
        if mode in ("always", "auto", "power", "hook"):
            stages["session_start"].append((path, text))
        elif mode == "skill":
            stages["session_start"].append((path, "skill %s: %s" % (match, "metadata only")))
            if skill == "cc4-summary":
                stages["first_action"].append((path, text))
        elif mode == "deferred":
            stages["session_start"].append((path, "deferred tool name only"))
            if task == "deferred_tool":
                stages["first_action"].append((path, text))
        elif mode == "fileMatch" and open_file and fnmatch.fnmatch(open_file, match):
            stages["first_action"].append((path, text))
        elif mode == "manual" and task == "release_notes":
            stages["first_action"].append((path, text))
    stages["completion"] = stages["session_start"] + stages["first_action"]
    return stages


def measure(stage):
    occurrences = [text for _, text in stage]
    distinct = {sha256(t.encode()): t for t in occurrences}
    return {"occurrences": len(occurrences), "distinct": len(distinct),
            "bytes": sum(len(t.encode("utf-8")) for t in occurrences),
            "distinct_bytes": sum(len(t.encode("utf-8")) for t in distinct.values()),
            "chars": sum(len(t) for t in occurrences)}


def reader(stages):
    """Scripted reader: complies with exactly the rules visible in its context at completion."""
    return set(re.findall(r"RULE:([A-Z]\d)", "\n".join(t for _, t in stages["completion"])))


def grade(task, followed):
    _, _, required, forbidden = TASKS[task]
    return required <= followed and not (forbidden & followed)


def check_grader():
    """Each rule has a violating output and a valid alternative."""
    ok = True
    for task, (_, _, required, forbidden) in TASKS.items():
        valid = set(required)
        alternative = set(required) | {"M1"} - forbidden
        violating = set(required) - {sorted(required)[0]}
        ok &= grade(task, valid) and grade(task, alternative) and not grade(task, violating)
    return ok


def evaluate(selected, tasks, comment=False):
    rows = {}
    for task in tasks:
        stages = model(selected, task, comment)
        rows[task] = {"ok": grade(task, reader(stages)), **{k: measure(v) for k, v in stages.items()}}
    return rows


def propose(plan):
    """Greedy omission on development tasks only. Safety resources are never candidates."""
    selected = resolve(AGENT_GLOBS)
    for path in OPTIONAL:
        trial = [p for p in selected if p != path]
        if all(r["ok"] for r in evaluate(trial, plan["development_tasks"]).values()):
            selected = trial
    return selected


def execute(ctx):
    plan = ctx.plan_parameters()
    unchanged = resolve(AGENT_GLOBS)
    variants = {"unchanged": unchanged, "hand_scoped": HAND_SCOPED, "proposed": propose(plan)}
    for path in OPTIONAL:
        variants["omit:%s" % path] = [p for p in unchanged if p != path]
    variants["omit_pair:J1"] = [p for p in unchanged if p not in ("steering/api-guide.md", "power/evidence/resource.md")]
    tasks = plan["development_tasks"] + plan["holdout_tasks"]
    results = {name: evaluate(selected, tasks, comment=False) for name, selected in variants.items()}
    results["comment_only"] = evaluate(unchanged, ["comment_only_change"], comment=True)
    errors = []
    for name, selected in variants.items():
        if not set(plan["safety_resources"]) <= set(selected):
            errors.append("variant %s dropped a safety resource" % name)
    for bad in (["file://../outside.md"], ["http://example.invalid/x"], ["file:///etc/passwd"]):
        try:
            resolve(bad)
            errors.append("an escaping or unsupported reference was accepted")
        except EvidenceError:
            pass
    if any(results[name]["inert_rule"]["ok"] for name in variants):
        errors.append("the inert rule passed somewhere")
    if not check_grader():
        errors.append("grader failed its violating or alternative outputs")
    start = {name: sum(r["session_start"]["bytes"] for r in rows.values()) // len(rows)
             for name, rows in results.items() if name != "comment_only"}
    failures = {name: sorted(t for t in plan["holdout_tasks"] if not results[name][t]["ok"])
                for name in variants}
    new_failures = sorted(set(failures["proposed"]) - set(failures["unchanged"]))
    smaller = start["proposed"] < start["unchanged"] and start["proposed"] < start["hand_scoped"]
    pair = {"single_omissions_keep_rule": all(results["omit:%s" % p]["pair_rule"]["ok"]
                                              for p in ("steering/api-guide.md", "power/evidence/resource.md")),
            "joint_omission_keeps_rule": results["omit_pair:J1"]["pair_rule"]["ok"]}
    status = "FAIL" if errors else ("PASS" if smaller and not new_failures else "NEGATIVE")
    metrics = {
        "variants": {name: {"resources": len(sel), "session_start_bytes": start[name],
                            "holdout_failures": failures[name]} for name, sel in variants.items()},
        "per_task": {name: {t: {"ok": r["ok"], "session_start": r["session_start"],
                                "first_action": r["first_action"], "completion": r["completion"]}
                            for t, r in rows.items()} for name, rows in results.items()
                     if name in ("unchanged", "hand_scoped", "proposed", "comment_only")},
        "proposed_resources": variants["proposed"], "new_holdout_failures_vs_unchanged": new_failures,
        "pair_rule": pair, "comment_only_preserved": results["comment_only"]["comment_only_change"]["ok"],
        "auto_selection": "unknown, modeled as included", "observed_loading": "NOT RUN",
        "observed_model_usage": "NOT RUN", "errors": errors,
    }
    stage13 = {"study": plan["study_id"], "proposed_resources": variants["proposed"], "baselines": ["unchanged",
                                                                                                    "hand_scoped"],
               "measure": "actual load traces and context percentages at comparable turn boundaries, missing trace "
                          "stays unknown", "randomize": "fresh session order within task and surface"}
    limitations = ["Inclusion is modeled from documented modes, not observed. Automatic steering selection and any "
                   "deduplication were not observed and are labeled unknown.",
                   "A scripted reader follows exactly the rules in its modeled context, so pass rates test the loading "
                   "model and grader only. A smaller inventory alone cannot justify removal."]
    return Outcome(status=status, evidence_type="deterministic offline", metrics=metrics, limitations=limitations,
                   evidence_md=render(metrics, status), files={"stage13-context-plan.json": dumps(stage13)})


def render(metrics, status):
    lines = ["", "| Variant | Resources | Session-start bytes (mean per task) | Held-out failures |", "|---|---:|---:|---|"]
    for name, v in metrics["variants"].items():
        lines.append("| %s | %d | %d | %s |" % (name, v["resources"], v["session_start_bytes"],
                                                ", ".join(v["holdout_failures"]) or "-"))
    lines += ["", "Proposed set: %s. New held-out failures against unchanged: %s. Pair rule: %s. Comment-only change "
              "preserved: %s. Status %s." % (", ".join(metrics["proposed_resources"]),
                                             ", ".join(metrics["new_holdout_failures_vs_unchanged"]) or "none",
                                             metrics["pair_rule"], metrics["comment_only_preserved"], status)]
    return "\n".join(lines) + "\n"
