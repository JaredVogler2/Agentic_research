"""Stage 14: reconcile frozen lab evidence, rebuild conclusions and render the sanitized package.

Every stage is verified at its recorded execution revision: bundle bytes against
the trusted completion record, measured files and repository inputs against Git
blobs at that revision, plans against a preregistration commit that precedes
execution, predecessor summaries against their own records and attempt history
against the journal. The pilot is rebuilt from its plan, seed, event log and
session artifacts with the blind grader, and the stored attempts, grades,
assignments and family results must match. Nothing is rerun or repaired. The
result depends only on frozen evidence and history, never on the current tree.
The trusted index is local state: it detects later edits inside the run, but it
cannot establish remote authenticity or stop a writer who can also edit it.
"""

import itertools

from . import handoff, pilot, publish, registry, specs
from .canonical import EvidenceError, dumps, loads, loads_jsonl, sha256, value_digest
from .families import warehouse_rows
from .freshness import evaluate_family, followup_workload, original_transitions
from .oracle import ViewAdapter
from .runroot import read_journal, read_record, read_regular
from .stage import Outcome, git, is_ancestor, verify_bundle
from .summary import STAGES

ANALYSED = STAGES[:14]
REVISION = "lab-14-analysis-v1"
BY_STAGE = {spec.stage: spec for spec in registry.SPECS.values()}
ACP_REFERENCE = "private/sources/ACP_test/reference"
PAPER_REVISION = "b8a67ace4a2f7945448a6043bb35df641b88977d"


# ---------------------------------------------------------------- history helpers

def _blob(repo, revision, path):
    done = git(repo, "show", "%s:%s" % (revision, path))
    return done.stdout if done.returncode == 0 else None


def _plan_commit(repo, revision, path):
    done = git(repo, "log", "-1", "--format=%H", revision, "--", path)
    commit = done.stdout.decode("ascii", "replace").strip()
    return commit if done.returncode == 0 and len(commit) == 40 else None


# ---------------------------------------------------------------- stage reconciliation

def reconcile_stage(run, stage, records):
    spec, errors = BY_STAGE[stage], []
    try:
        record = read_record(run.records, stage)
    except (OSError, EvidenceError):
        return {"stage": stage, "ok": False}, ["%s: no trusted completion record" % stage], None, None
    problems, summary = verify_bundle(run.run_root / stage, record, stage=stage, run_id=run.run_id)
    errors += ["%s: %s" % (stage, p) for p in problems]
    revision, measured = record.get("revision"), record.get("measured") or {}
    if not is_ancestor(run.repo_root, revision):
        errors.append("%s: recorded revision is not in this history" % stage)
        revision = None
    if revision:
        if not measured or not all(path in measured for path in registry.SHARED):
            errors.append("%s: measured inventory lacks the shared evidence code" % stage)
        for path, digest in sorted(measured.items()):
            data = _blob(run.repo_root, revision, path)
            if data is None or sha256(data) != digest:
                errors.append("%s: measured file %s differs from the recorded revision" % (stage, path))
    plan_commit = None
    if summary is not None and revision:
        for key, digest in sorted(summary["inputs"].items()):
            if key.startswith("run/"):
                parts = key.split("/")
                if key == "run/%s/summary.json" % parts[1] and parts[1] in records:
                    if records[parts[1]].get("files", {}).get("summary.json") != digest:
                        errors.append("%s: predecessor %s summary digest differs from its record" % (stage, parts[1]))
                try:
                    if sha256(read_regular(run.run_root / key[4:])) != digest:
                        errors.append("%s: run input %s changed" % (stage, key))
                except (OSError, EvidenceError):
                    errors.append("%s: run input %s unreadable" % (stage, key))
            else:
                data = _blob(run.repo_root, revision, key)
                if data is None or sha256(data) != digest:
                    errors.append("%s: input %s differs from the recorded revision" % (stage, key))
        if spec.plan:
            plan_commit = _plan_commit(run.repo_root, revision, spec.plan)
            data = _blob(run.repo_root, plan_commit, spec.plan) if plan_commit else None
            if data is None or sha256(data) != summary["inputs"].get(spec.plan):
                errors.append("%s: plan bytes differ from the preregistration commit" % stage)
    rows = read_journal(run.records, stage)
    starts = [r["attempt"] for r in rows if r["event"] == "start"]
    finished = {r["attempt"]: r.get("status") for r in rows if r["event"] == "finish"}
    failed = [a for a in starts if a != record.get("attempt") and finished.get(a) in ("FAIL", None)]
    if starts != list(range(1, len(starts) + 1)) or record.get("attempt") != len(starts):
        errors.append("%s: journal attempts do not match the completion record" % stage)
    for attempt in failed:
        label = "fail" if finished.get(attempt) == "FAIL" else "uncertain"
        if not (run.run_root / ("%s.attempt-%03d-%s" % (stage, attempt, label))).is_dir():
            errors.append("%s: failed attempt %d is not preserved" % (stage, attempt))
    if summary is not None and summary["failures"] != len(failed):
        errors.append("%s: summary failures differ from the journal" % stage)
    row = {"stage": stage, "status": summary["status"] if summary else None,
           "evidence_type": summary["evidence_type"] if summary else None, "revision": record.get("revision"),
           "attempts": record.get("attempt"), "failures": len(failed), "plan_commit": plan_commit,
           "measured_files": len(measured), "python": record.get("python"), "ok": not errors}
    return row, errors, summary, record


def recheck_deterministic(summaries):
    """Recompute cheap deterministic upstream values and compare them with the frozen summaries."""
    out, errors = {}, []
    adapter, states = ViewAdapter(), list(itertools.product(range(3), repeat=4))
    for state in states:
        truth = pilot.truth_for(warehouse_rows(state))
        adapter.add([truth["ids"], truth["total"]], {"ids": truth["ids"], "zones": truth["zones"]})
    witness = adapter.result()["first_witness"]
    out["01_ids_total_witness"] = witness == summaries["01-oracle"]["metrics"]["adapter"]["warehouse.ids_total"][
        "first_witness"]
    fresh = summaries["04-freshness"]["metrics"]
    for name, source in (("original", original_transitions), ("followup", followup_workload)):
        out["04_%s" % name] = value_digest(evaluate_family(list(source()), fresh["parameters"])) == value_digest(
            fresh[name])
    graph, handles = specs.compile_specs(), [{"id": "h-summary", "revision": "rev-1", "owner": "operator"}]
    formats = {"full_bundle": handoff.bundle(), "packet": handoff.packet(graph, handles)}
    cells = summaries["12-handoff"]["metrics"]["cells"]
    same = True
    for key, cell in cells.items():
        receiver, fmt = key.split("/")
        rows = [handoff.run_case(receiver, fmt, f, formats[fmt]) for f in ("endpoint_attribution", "impacted_modules")]
        same = same and (sum(r["accepted"] for r in rows), sum(r["bytes"] for r in rows)) == (cell["accepted"],
                                                                                                cell["bytes"])
    out["12_cells"] = same
    stratum = summaries["13-pilot"]["metrics"]["handoff_stratum"]["cells"]
    out["13_stratum_matches_12"] = all(stratum[k]["accepted"] == cells[k]["accepted"] and stratum[k]["bytes"] ==
                                       cells[k]["bytes"] for k in cells)
    errors += ["deterministic recheck %s failed" % k for k, v in out.items() if v is not True]
    return out, errors


# ---------------------------------------------------------------- pilot reconciliation

def _demo(run, record00):
    data = {}
    for name in ("demo_jobs.json", "expected_results.json"):
        relative = "%s/%s" % (ACP_REFERENCE, name)
        raw = read_regular(run.run_root / "00-bootstrap" / relative)
        if record00["files"].get(relative) != sha256(raw):
            raise EvidenceError("Stage 00 fixture copy changed")
        data[name] = raw
    fixture = loads(data["demo_jobs.json"])
    return {"fixture": fixture, "expectations": loads(data["expected_results.json"]),
            "fixture_path": run.run_root / "00-bootstrap" / ACP_REFERENCE / "demo_jobs.json",
            "snapshot": value_digest(fixture), "fixture_sha256": sha256(data["demo_jobs.json"]),
            "expectations_sha256": sha256(data["expected_results.json"])}


def reconcile_pilot(run, summary, record, record00):
    errors = []
    metrics = summary["metrics"]
    state = run.run_root / "13-pilot" / "private" / "pilot"
    commit, plan_sha = metrics["plan"]["commit"], metrics["plan"]["sha256"]
    raw = _blob(run.repo_root, commit, pilot.PLAN_JSON)
    if raw is None or sha256(raw) != plan_sha or not is_ancestor(run.repo_root, commit):
        raise EvidenceError("pilot plan bytes differ from the preregistration commit")
    plan = loads(raw)
    for name in ["manifest.json", "events.jsonl"] + ["seeds/%s.json" % b for b, s in plan["blocks"].items()
                                                     if s["family"] == "membership"]:
        if not (state / name).is_file():
            raise EvidenceError("pilot evidence %s is missing" % name)
    manifest = loads(read_regular(state / "manifest.json"))
    expected = pilot.build_assignments(plan)
    keys = ("assignment", "order", "kind", "control", "block", "family", "arm", "policy", "blinded_id")
    if [{k: a[k] for k in keys} for a in manifest["assignments"]] != [{k: a[k] for k in keys} for a in expected]:
        raise EvidenceError("frozen assignment order does not match the plan and seed")
    if manifest["plan_sha256"] != plan_sha or manifest["plan_commit"] != commit or manifest["mode"] != "rehearsal":
        raise EvidenceError("pilot manifest does not bind the plan or mode")
    p = pilot.Pilot(state, run.records, "13-pilot.attempt-%03d.events-index.json" % record["attempt"], plan, plan_sha,
                    commit, run.run_id, _demo(run, record00))
    p.prepare()
    by, terminals, halted = p._state()
    rows = p.log.rows
    meters = {r["attempt"]: r for r in rows if r["kind"] == "meter"}
    intents = {r["attempt"]: r for r in rows if r["kind"] == "intent"}
    stored = {name: loads_jsonl(read_regular(state / name)) for name in ("attempts.jsonl", "grades.jsonl",
                                                                         "assignments.jsonl")}
    previous_post = None
    for attempt in [r["attempt"] for r in rows if r["kind"] == "intent"]:
        m = meters.get(attempt)
        if m is None or m["delta"] != m["post"] - m["pre"] or m["delta"] > intents[attempt]["reserve"] or m["delta"] < 0:
            errors.append("meter window for %s is missing or inconsistent" % attempt)
        elif previous_post is not None and m["pre"] != previous_post:
            errors.append("meter windows overlap or leave a gap before %s" % attempt)
        previous_post = m["post"] if m else previous_post
        if intents[attempt]["parent"] is not None and terminals[intents[attempt]["parent"]]["outcome"] != \
                "transport_failure":
            errors.append("unauthorised child attempt %s" % attempt)
    if sum(1 for r in intents.values() if r["parent"]) > plan["repairs"]["operator_recovery_turns"]:
        errors.append("more recovery turns than the plan allows")
    grades, attempts, finals = [], [], []
    for a in p.assignments:
        for attempt in by[a["assignment"]]:
            cost = {"calls": 0, "full_reads": 0, "bounded_reads": 0, "images": 0, "scan_rows": 0, "characters": 0}
            if terminals[attempt]["outcome"] == "completed":
                grades.append(p.grade(a, attempt))
                _, turn, trace, runs = p.session_data(attempt)
                for r in trace:
                    if r.get("event") == "call":
                        cost["calls"] += 1
                        for k in ("full_reads", "bounded_reads", "images", "scan_rows"):
                            cost[k] += r.get(k, 0)
                cost["characters"] = sum(v["characters"] for v in pilot.correlate(turn, trace, runs)[0].values())
            attempts.append({"attempt": attempt, "assignment": a["assignment"], "parent": intents[attempt]["parent"],
                             "outcome": terminals[attempt]["outcome"], **cost,
                             "simulated_delta": meters[attempt]["delta"] if attempt in meters else None})
        ids = by[a["assignment"]]
        grade = next((g for g in grades if ids and g["attempt"] == ids[-1]), None)
        finals.append({"assignment": a["assignment"], "order": a["order"], "kind": a["kind"], "block": a["block"],
                       "family": a["family"], "arm": a["arm"], "attempts": ids,
                       "first_disposition": terminals[ids[0]]["outcome"] if ids else "unstarted",
                       "terminal_disposition": terminals[ids[-1]]["outcome"] if ids else "unstarted",
                       "assignment_control": a["control"],
                       "accepted": None if grade is None else grade["decision"] == "accept",
                       "reason": grade["reason"] if grade else (terminals[ids[-1]]["outcome"] if ids else "unstarted")})
    if [dict(g) for g in grades] != stored["grades.jsonl"]:
        errors.append("recomputed grades differ from grades.jsonl")
    if len({g["attempt"] for g in stored["grades.jsonl"]}) != len(stored["grades.jsonl"]):
        errors.append("duplicate grade for an attempt")
    keys = ("attempt", "assignment", "parent", "outcome", "calls", "full_reads", "bounded_reads", "images", "scan_rows",
            "characters")
    if [{k: r[k] for k in keys} for r in attempts] != [{k: r[k] for k in keys} for r in stored["attempts.jsonl"]]:
        errors.append("recomputed attempts differ from attempts.jsonl")
    keys = ("assignment", "order", "kind", "block", "family", "arm", "attempts", "first_disposition",
            "terminal_disposition", "accepted")
    if [{k: r[k] for k in keys} for r in finals] != [{k: r[k] for k in keys} for r in stored["assignments.jsonl"]]:
        errors.append("recomputed assignment dispositions differ from assignments.jsonl")
    result = pilot.analyse(plan, p.assignments, attempts, finals, grades, halted)
    if value_digest(result["families"]) != value_digest(metrics["families"]) or result["gates"] != metrics["gates"]:
        errors.append("recomputed pilot families or gates differ from the Stage 13 summary")
    if result["status"] != summary["status"]:
        errors.append("recomputed pilot status differs from the Stage 13 summary")
    return {"plan": plan, "manifest": manifest, "attempts": attempts, "grades": grades, "finals": finals,
            "result": result, "halt": halted["reason"] if halted else None}, errors


# ---------------------------------------------------------------- accounting

def accounting(rows):
    """Aggregate by assignment before any ratio. rows: {cohort, accepted, credits: [per attempt amount or None]}."""
    out = {}
    for row in rows:
        cell = out.setdefault(row["cohort"], {"assignments": 0, "accepted": 0, "known_credits": 0.0,
                                              "metered_assignments": 0, "covered_accepted": 0, "covered_credits": 0.0,
                                              "partial_assignments": 0, "unmetered_assignments": 0})
        cell["assignments"] += 1
        cell["accepted"] += row["accepted"] is True
        known = [c for c in row["credits"] if c is not None]
        cell["known_credits"] += sum(known)
        if row["credits"] and len(known) == len(row["credits"]):
            cell["metered_assignments"] += 1
            cell["covered_credits"] += sum(known)
            cell["covered_accepted"] += row["accepted"] is True
        elif known:
            cell["partial_assignments"] += 1
        else:
            cell["unmetered_assignments"] += 1
    for cell in out.values():
        cell["credits_per_acceptance"] = (round(cell["covered_credits"] / cell["covered_accepted"], 6)
                                          if cell["covered_accepted"] else None)
        cell["acceptance"] = {"numerator": cell["accepted"], "denominator": cell["assignments"]}
        cell["missing_reasons"] = {} if cell["credits_per_acceptance"] is not None else {
            "credits_per_acceptance": "undefined: no fully metered accepted assignment"}
    return out


def pending_bounds(finals):
    graded = [f for f in finals if f["kind"] == "assigned"]
    accepted = sum(f["accepted"] is True for f in graded)
    pending = sum(f["terminal_disposition"] in ("unstarted", "uncertain", "transport_failure") or f["accepted"] is None
                  for f in graded)
    return {"lower": accepted, "upper": accepted + pending, "pending": pending, "denominator": len(graded)}


# ---------------------------------------------------------------- techniques

def _n(m, *path):
    for key in path:
        m = m[key]
    return m


TECHNIQUES = [
    # (id, stage, label, metric, numerator, denominator, comparison, gate)
    ("evidence_integrity", "00-bootstrap", "Strict evidence reader and bundle verification",
     "summary mutations refused", lambda m: _n(m, "controls", "summary", "treatment_refused"),
     lambda m: _n(m, "controls", "summary", "mutations"),
     lambda m: "baseline refused %d" % _n(m, "controls", "summary", "baseline_refused"),
     "paper replay identical and every mutation refused"),
    ("field_grader", "01-oracle", "Typed oracles and field-level grader", "designated mutants detected",
     lambda m: _n(m, "gate", "designated_detected"), lambda m: _n(m, "gate", "designated_mutants"),
     lambda m: "aggregate baseline false passes %d" % _n(m, "gate", "baseline_false_passes"),
     "all designated mutants detected with zero grader false passes"),
    ("sufficient_view", "02-synthesis", "Exhaustive sufficient-field response synthesis",
     "withheld answers correct (compiled view)",
     lambda m: _n(m, "subcohorts", "direct_mcp", "arms", "compiled", "correct"),
     lambda m: _n(m, "subcohorts", "direct_mcp", "arms", "compiled", "calls"),
     lambda m: "payload bytes saved %d, wire bytes saved %d" % (_n(m, "decision", "payload_bytes_saved_vs_summary"),
                                                                _n(m, "decision", "wire_bytes_saved_vs_summary", "direct")),
     "no lost correctness and fewer payload bytes than the summary"),
    ("conditional_expansion", "03-expansion", "Premise-checked conditional expansion with handles",
     "premise-checked bytes against plain summary bytes",
     lambda m: _n(m, "break_even", "direct", "premise_checked_bytes"),
     lambda m: _n(m, "break_even", "direct", "plain_bytes"),
     lambda m: "break-even %d bytes per expansion, measured %d" % (
         _n(m, "break_even", "direct", "break_even_bytes_per_expansion"),
         _n(m, "break_even", "direct", "measured_bytes_per_expansion")),
     "safe and cheaper than the plain summary"),
    ("membership_reuse", "04-freshness", "Membership check for cached-answer reuse",
     "logical reads, membership against revision refresh", lambda m: _n(m, "new", "arms", "membership", "reads"),
     lambda m: _n(m, "new", "arms", "revision", "reads"),
     lambda m: "membership materialized %d feed rows" % _n(m, "new", "arms", "membership", "materialized"),
     "zero stale reuse and fewer reads than every safe baseline including materialization"),
    ("acp_receipts", "05-acp", "Instrumented ACP client with receipt verification", "scenario dispositions reached",
     lambda m: sum(1 for s in m["scenarios"].values() if s["ok"]), lambda m: len(m["scenarios"]),
     lambda m: "earlier canary rule wrongly accepted %d" % len(m["baseline_wrongly_accepts"]),
     "every scripted scenario reaches its required disposition"),
    ("claim_gate", "06-claims", "Claim gate bound to fresh complete receipts", "false exports among invalid submissions",
     lambda m: _n(m, "arms", "full_gate", "counts", "false_exports"), lambda m: _n(m, "arms", "full_gate", "counts", "invalid"),
     lambda m: "checklist false exports %d of %d" % (_n(m, "arms", "checklist", "counts", "false_exports"),
                                                    _n(m, "arms", "checklist", "counts", "invalid")),
     "zero false exports and zero false holds"),
    ("obligation_ledger", "07-compaction", "Obligation ledger across compaction", "forced traces fully recovered",
     lambda m: _n(m, "arms", "ledger", "totals", "recovered"), lambda m: _n(m, "arms", "ledger", "totals", "assignments"),
     lambda m: "checklist recovered %d" % _n(m, "arms", "checklist", "totals", "recovered"),
     "no silent closure, leak or stale use"),
    ("tool_descriptions", "08-routing", "Revised tool descriptions for routing", "first correct dispatch, held-out callable",
     lambda m: _n(m, "arms", "revised", "first_correct"), lambda m: _n(m, "arms", "revised", "callable"),
     lambda m: "original catalog %d of %d" % (_n(m, "arms", "original", "first_correct"),
                                             _n(m, "arms", "original", "callable")),
     "more first correct dispatches than the original catalog with no forbidden dispatch"),
    ("evidence_delegation", "09-delegation", "Evidence-conditioned stop, expand or delegate", "held-out accepted",
     lambda m: _n(m, "holdout", "evidence_conditioned", "accepted"), lambda m: _n(m, "holdout", "evidence_conditioned", "assigned"),
     lambda m: "single worker %d of %d" % (_n(m, "holdout", "single_worker", "accepted"),
                                          _n(m, "holdout", "single_worker", "assigned")),
     "more accepted work than the single worker with zero unsupported certifications"),
    ("ears_interactions", "10-specs", "EARS interaction tests", "interaction mutants detected",
     lambda m: _n(m, "detected", "interaction"), lambda m: m["interaction_mutants"],
     lambda m: "single-rule suite %d" % _n(m, "detected", "single_rule"),
     "detect interaction mutants missed by single-rule tests with zero false rejections"),
    ("context_omission", "11-context", "Resource omission tests for session context",
     "held-out tasks lost against the unchanged configuration", lambda m: len(m["new_holdout_failures_vs_unchanged"]),
     lambda m: 6, lambda m: "proposed set equals the hand-scoped role",
     "a smaller set than the hand-scoped role with no new held-out failure"),
    ("handoff_packet", "12-handoff", "Portable obligation packet", "packet bytes against full bundle bytes",
     lambda m: _n(m, "cells", "structured/packet", "bytes"), lambda m: _n(m, "cells", "structured/full_bundle", "bytes"),
     lambda m: "packet-only loss %s" % ("yes" if m["packet_only_loss"] else "no"),
     "no packet-only loss and fewer bytes than the bundle"),
    ("pilot_protocol", "13-pilot", "Paired pilot protocol rehearsal", "protocol gates passed",
     lambda m: sum(v == "pass" for v in m["gates"].values()), lambda m: len(m["gates"]),
     lambda m: "families recommended %d of %d" % (sum(f["recommended"] == "yes" for f in m["families"].values()),
                                                 len(m["families"])),
     "all protocol gates pass and each family advances only when strictly cheaper with no discordance"),
]
DECISIONS = {"PASS": "passed the local floor; eligible for a next independent experiment",
             "NEGATIVE": "observed failure of the preregistered advance rule; keep the simple default",
             "INCONCLUSIVE": "insufficient evidence", "NOT RUN": "insufficient evidence", "FAIL": "protocol failure"}


def techniques(summaries):
    rows = []
    for ident, stage, label, metric, num, den, comparison, gate in TECHNIQUES:
        s = summaries[stage]
        rows.append({"technique": ident, "stage": stage, "label": label, "decision": s["status"],
                     "reading": DECISIONS[s["status"]], "evidence_type": s["evidence_type"], "metric": metric,
                     "numerator": num(s["metrics"]), "denominator": den(s["metrics"]),
                     "comparison": comparison(s["metrics"]), "gate": gate, "live": "NOT RUN"})
    return rows


def cohorts(summaries):
    out = {}
    for stage, s in summaries.items():
        sub = s["metrics"].get("subcohorts") or {}
        out[stage] = {"evidence_type": s["evidence_type"], "live_status": s["live_status"],
                      "subcohorts": {k: v["evidence_type"] for k, v in sorted(sub.items())}}
    return out


# ---------------------------------------------------------------- build

def build(run):
    """Return the complete analysis for a run, or raise EvidenceError with every reconciliation failure."""
    rows, errors, summaries, records = [], [], {}, {}
    for stage in ANALYSED:
        row, problems, summary, record = reconcile_stage(run, stage, records)
        rows.append(row)
        errors += problems
        if summary is not None:
            summaries[stage], records[stage] = summary, record
    if len({r.get("python") for r in rows}) != 1:
        errors.append("interpreter pins differ across stages")
    if errors or len(summaries) != len(ANALYSED):
        raise EvidenceError("; ".join(errors[:12]) or "missing stages")
    rechecks, problems = recheck_deterministic(summaries)
    errors += problems
    rebuilt, problems = reconcile_pilot(run, summaries["13-pilot"], records["13-pilot"], records["00-bootstrap"])
    errors += problems
    if errors:
        raise EvidenceError("; ".join(errors[:12]))
    table = techniques(summaries)
    finals, attempts = rebuilt["finals"], rebuilt["attempts"]
    credit_rows = [{"cohort": "control" if f["kind"] == "control" else "%s/%s" % (f["family"], f["arm"]),
                    "accepted": f["accepted"], "credits": [None for _ in f["attempts"]]} for f in finals]
    simulated = {"units": "simulated-credits", "total": sum(a["simulated_delta"] or 0 for a in attempts),
                 "controls": sum(a["simulated_delta"] or 0 for a in attempts if a["assignment"].startswith("C")),
                 "tasks": sum(a["simulated_delta"] or 0 for a in attempts if not a["assignment"].startswith("C"))}
    pilot_view = {"families": rebuilt["result"]["families"], "gates": rebuilt["result"]["gates"],
                  "controls": rebuilt["result"]["controls"], "status": summaries["13-pilot"]["status"],
                  "pending_bounds": pending_bounds(finals), "accounting": accounting(credit_rows),
                  "simulated_meter": simulated, "halt": rebuilt["halt"],
                  "first_vs_terminal": {"first_attempt_accepted": sum(1 for f in finals if f["kind"] == "assigned" and
                                                                      f["accepted"] is True and len(f["attempts"]) == 1),
                                        "terminal_accepted": sum(f["accepted"] is True for f in finals
                                                                 if f["kind"] == "assigned")},
                  "plan_commit": summaries["13-pilot"]["metrics"]["plan"]["commit"],
                  "plan_sha256": summaries["13-pilot"]["metrics"]["plan"]["sha256"]}
    reconciliation = {"analysis": REVISION, "run_id": run.run_id, "stages": rows, "deterministic_rechecks": rechecks,
                      "pilot": {"assignments": len(finals), "attempts": len(attempts), "grades": len(rebuilt["grades"]),
                                "recomputed_grades_match": True, "halt": rebuilt["halt"]},
                      "failed_gates": [{"stage": "13-pilot", "gate": k} for k, v in pilot_view["gates"].items()
                                       if v != "pass"] + [{"stage": t["stage"], "gate": t["gate"]} for t in table
                                                          if t["decision"] in ("NEGATIVE", "FAIL", "INCONCLUSIVE")],
                      "trust": "local trusted index; detects later edits, not remote authenticity or a writer with "
                               "access to the index"}
    data = {"reconciliation": reconciliation, "cohorts": cohorts(summaries), "techniques": table, "pilot": pilot_view,
            "finals": finals, "attempts": attempts, "grades": rebuilt["grades"], "summaries": summaries,
            "records": records, "pilot_plan_order": rebuilt["plan"]["block_order"], "paper_revision": PAPER_REVISION}
    data["private_report"] = render_private(data)
    return data


def render_private(data):
    rec = data["reconciliation"]
    lines = ["# Stage 14 reconciliation (private)", "", "Analysis `%s` for run `%s`. Each stage was verified at its "
             "recorded revision. Evidence links are relative to the run root." % (rec["analysis"], rec["run_id"]), "",
             "| Stage | Status | Evidence | Revision | Attempts | Failures | Plan commit | Measured files | Bundle |",
             "|---|---|---|---|---:|---:|---|---:|---|"]
    for r in rec["stages"]:
        lines.append("| %s | %s | %s | `%s` | %d | %d | `%s` | %d | [EVIDENCE](../%s/EVIDENCE.md) |" % (
            r["stage"], r["status"], r["evidence_type"], r["revision"][:12], r["attempts"], r["failures"],
            (r["plan_commit"] or "none")[:12], r["measured_files"], r["stage"]))
    lines += ["", "## Failed gates", "", "| Stage | Gate |", "|---|---|"]
    lines += ["| %s | %s |" % (g["stage"], g["gate"]) for g in rec["failed_gates"]] or ["| none | none |"]
    lines += ["", "Deterministic rechecks: %s." % ", ".join("%s %s" % (k, "ok" if v else "FAILED")
                                                         for k, v in sorted(rec["deterministic_rechecks"].items())),
              "", "Pilot: %d assignments, %d attempts, %d grades recomputed and matched." % (
                  rec["pilot"]["assignments"], rec["pilot"]["attempts"], rec["pilot"]["grades"]), "",
              "Trust boundary: %s." % rec["trust"], ""]
    return "\n".join(lines)


# ---------------------------------------------------------------- stage entry point

def execute(ctx):
    data = build(ctx.run)
    rows = read_journal(ctx.run.records, "14-analysis")
    finished = {r["attempt"]: r.get("status") for r in rows if r["event"] == "finish"}
    failures = sum(1 for r in rows if r["event"] == "start" and r["attempt"] != ctx.attempt
                   and finished.get(r["attempt"]) in ("FAIL", None))
    package = publish.render_package(data, run_id=ctx.run_id, revision=ctx.revision, attempts=ctx.attempt,
                                     failures=failures)
    metrics = loads(package["summary.json"])["metrics"]
    files = {"public/%s" % name: body for name, body in package.items()}
    private = {"reconciliation.json": dumps(data["reconciliation"]), "cohorts.json": dumps(data["cohorts"]),
               "report.md": data["private_report"].encode("utf-8")}
    limitations = list(publish.LIMITATIONS)
    inputs = {"run/%s/summary.json" % s: data["records"][s]["files"]["summary.json"] for s in ANALYSED}
    return Outcome(status="PASS", evidence_type="deterministic offline", metrics=metrics, limitations=limitations,
                   evidence_md=package["report.md"].decode("utf-8").split("\n", 2)[2], inputs=inputs, files=files,
                   private_files=private)
