"""Stage 10: a small EARS subset compiled to an obligation graph with rule-scoped and interaction tests.

The compiler reads requirements.md, design.md and tasks.md only. Mutant labels,
hidden expectations and the oracle stay outside its input. Generated tests
assert only the fields their rules govern, so an interaction test is the only
way to check two rules together. Embedded code is never evaluated.
"""

import random
import re
from pathlib import Path

from .canonical import EvidenceError, dumps, sha256, value_digest
from .stage import Outcome

FIXTURE = Path(__file__).resolve().parent / "spec_fixture"
RULE = re.compile(r"^(R\d+)\. (WHEN|IF) (.+?) THE SYSTEM SHALL (.+)\.$")
TERMS = {
    "a CC4 job has a work_date within the inclusive range": "in_range",
    "a CC4 job is counted": "counted",
    "results arrive in pages": "paged",
    "a job ID appears more than once across pages": "duplicated",
}
OUTCOMES = {
    "count the job and add its actual_hours in hours to the total": ("total_count", ("total", "count")),
    "attribute the job ID, its count and its actual_hours in hours to its aircraft group": ("groups", ("groups",)),
    "read every page until next is null": ("pagination", ("count", "total")),
    "count it once using the last occurrence": ("dedup_last", ("count", "total")),
}
START, END = "2026-12-01", "2026-12-07"


# ---------------------------------------------------------------- compiler

def compile_specs(directory=FIXTURE):
    files = {name: (Path(directory) / name).read_text(encoding="utf-8") for name in
             ("requirements.md", "design.md", "tasks.md")}
    digests = {name: sha256(text.encode()) for name, text in files.items()}
    rules, diagnostics, examples, edges = {}, [], [], []
    for number, line in enumerate(files["requirements.md"].splitlines(), 1):
        if line.startswith("R") and line[1:2].isdigit():
            match = RULE.match(line)
            if not match:
                diagnostics.append({"line": number, "rule": None, "code": "unsupported_prose"})
                continue
            ident, _, condition, outcome = match.groups()
            if ident in rules:
                diagnostics.append({"line": number, "rule": ident, "code": "duplicate_id"})
                continue
            predicate, assertion = TERMS.get(condition), OUTCOMES.get(outcome)
            if predicate is None or assertion is None:
                diagnostics.append({"line": number, "rule": ident, "code": "requires_clarification",
                                    "detail": "unknown term in condition or outcome"})
                rules[ident] = {"id": ident, "line": number, "status": "unresolved"}
                continue
            if "hours" in outcome and "in hours" not in outcome:
                diagnostics.append({"line": number, "rule": ident, "code": "missing_unit"})
            rules[ident] = {"id": ident, "line": number, "status": "compiled", "predicate": predicate,
                            "assertion": assertion[0], "fields": list(assertion[1]), "file": "requirements.md"}
        elif line.startswith("E") and line[1:2].isdigit():
            examples.append({"id": line.split(".", 1)[0], "line": number})
        elif line.startswith("Relations:"):
            for pair in line.split(":", 1)[1].strip().rstrip(".").split(","):
                left, _, right = pair.strip().partition(" with ")
                edges.append([left.strip(), right.strip()])
    for left, right in edges:
        for ident in (left, right):
            if ident not in rules:
                diagnostics.append({"line": None, "rule": ident, "code": "unresolved_reference"})
    referenced = set(re.findall(r"R\d+", files["design.md"])) & set(re.findall(r"R\d+", files["tasks.md"]))
    for ident in rules:
        if ident not in referenced:
            diagnostics.append({"line": rules[ident]["line"], "rule": ident, "code": "unresolved_reference"})
    if not rules:
        diagnostics.append({"line": None, "rule": None, "code": "malformed_spec"})
    return {"version": "lab-specs-v1", "digests": digests, "rules": rules, "edges": edges, "examples": examples,
            "diagnostics": diagnostics}


def check_fresh(graph, directory=FIXTURE):
    for name, digest in graph["digests"].items():
        if sha256((Path(directory) / name).read_bytes()) != digest:
            raise EvidenceError("stale source digest for %s" % name)


# ---------------------------------------------------------------- cases

def job(ident, aircraft, date, hours, charge="CC4"):
    return {"job_id": ident, "aircraft_id": aircraft, "work_date": date, "actual_hours": hours, "charge_code": charge}


def single_rule_cases(rule):
    if rule["predicate"] == "in_range":
        return [("%s-%s" % (rule["id"], label), [[job("J1", "A", date, 1.5), job("J0", "A", "2026-12-04", 1.0)]])
                for label, date in (("before", "2026-11-30"), ("start", START), ("end", END), ("after", "2026-12-08"))]
    if rule["predicate"] == "counted":
        return [("%s-groups" % rule["id"], [[job("J1", "A", "2026-12-02", 2.0), job("J2", "B", "2026-12-03", 1.0)]]),
                ("%s-shuffled" % rule["id"], [[job("J2", "B", "2026-12-03", 1.0), job("J1", "A", "2026-12-02", 2.0)]])]
    if rule["predicate"] == "paged":
        return [("%s-two-pages" % rule["id"], [[job("J1", "A", "2026-12-02", 2.0)], [job("J2", "B", "2026-12-03", 1.0)]])]
    return [("%s-within-page" % rule["id"], [[job("J1", "A", "2026-12-02", 2.0), job("J1", "A", "2026-12-02", 3.0)]])]


def interaction_cases(left, right):
    pair = {left["predicate"], right["predicate"]}
    if pair == {"in_range", "counted"}:
        return [("I-%s-%s-endpoints" % (left["id"], right["id"]),
                 [[job("J1", "B", START, 1.25), job("J2", "A", END, 2.0), job("J3", "A", "2026-12-04", 0.5)]]),
                ("I-%s-%s-transfer" % (left["id"], right["id"]),
                 [[job("J1", "B", END, 1.0), job("J2", "A", "2026-12-03", 1.0)]])]
    if pair == {"paged", "duplicated"}:
        return [("I-%s-%s-seam" % (left["id"], right["id"]),
                 [[job("J0", "A", "2026-12-02", 1.0), job("J1", "A", "2026-12-03", 2.0)],
                  [job("J1", "A", "2026-12-03", 2.5), job("J2", "B", "2026-12-05", 1.0)]]),
                ("I-%s-%s-seam-same" % (left["id"], right["id"]),
                 [[job("J1", "B", "2026-12-03", 2.0)], [job("J1", "B", "2026-12-03", 2.0)]])]
    if "in_range" in pair:
        return [("X-%s-%s" % (left["id"], right["id"]), [[job("J1", "A", "2026-12-03", 1.0), job("J1", "A", "2026-12-03",
                                                                                                   1.0)]])]
    return [("X-%s-%s" % (left["id"], right["id"]), [[job("J1", "A", "2026-12-02", 1.0)],
                                                      [job("J2", "B", "2026-12-04", 1.0)]])]


def public_cases(graph):
    cases = {"E1": ([[job("J1", "A", "2026-12-02", 2.0), job("J2", "B", "2026-12-03", 1.0)]], ("total",)),
             "E2": ([[job("J1", "A", "2026-12-02", 2.0)], [job("J2", "B", "2026-12-03", 1.0)]], ("count",))}
    return [(e["id"], cases[e["id"]][0], cases[e["id"]][1]) for e in graph["examples"] if e["id"] in cases]


def build_suites(graph, budget, seed):
    compiled = {k: r for k, r in graph["rules"].items() if r["status"] == "compiled"}
    singles = [(cid, pages, tuple(r["fields"]), r["id"]) for r in compiled.values()
               for cid, pages in single_rule_cases(r)]
    edges = [e for e in graph["edges"] if e[0] in compiled and e[1] in compiled]
    interactions = []
    for left, right in edges:
        fields = tuple(sorted(set(compiled[left]["fields"]) | set(compiled[right]["fields"])))
        interactions += [(cid, pages, fields, "%s+%s" % (left, right))
                         for cid, pages in interaction_cases(compiled[left], compiled[right])]
    rng = random.Random(seed)
    ids = sorted(compiled)
    shuffled_pairs = []
    while len(shuffled_pairs) < len(edges):
        pair = sorted(rng.sample(ids, 2))
        if pair not in edges and pair not in shuffled_pairs:
            shuffled_pairs.append(pair)
    shuffled = []
    for left, right in shuffled_pairs:
        fields = tuple(sorted(set(compiled[left]["fields"]) | set(compiled[right]["fields"])))
        shuffled += [(cid, pages, fields, "%s+%s" % (left, right))
                     for cid, pages in interaction_cases(compiled[left], compiled[right])]
    public = [(cid, pages, fields, "example") for cid, pages, fields in public_cases(graph)]

    def fill(head, pool):
        out = list(head)[:budget]
        index = 0
        while len(out) < budget and pool:
            out.append(pool[index % len(pool)])
            index += 1
        return out

    suites = {"public_examples": fill([], public), "single_rule": fill([], singles),
              "interaction": fill(interactions, singles), "shuffled_edges": fill(shuffled, singles)}
    covered = {name: sorted({c[3] for c in cases if "+" in c[3] and c[3] in {"%s+%s" % tuple(e) for e in edges}})
               for name, cases in suites.items()}
    return suites, covered, edges


def check_unique_ids(cases):
    unique = {}
    for cid, pages, fields, origin in cases:
        if cid in unique and unique[cid] != value_digest(pages):
            raise EvidenceError("duplicate test ID with different inputs: %s" % cid)
        unique[cid] = value_digest(pages)
    return len(unique)


# ---------------------------------------------------------------- programs

def oracle(pages, start=START, end=END):
    """Independent evaluator implementation. Never placed under test."""
    latest = {}
    for page in pages:
        for row in page:
            latest[row["job_id"]] = row
    chosen = [r for r in latest.values() if r["charge_code"] == "CC4" and start <= r["work_date"] <= end]
    groups = {}
    for r in sorted(chosen, key=lambda r: r["job_id"]):
        cell = groups.setdefault(r["aircraft_id"], {"hours": 0.0, "count": 0, "ids": []})
        cell["hours"] += r["actual_hours"]
        cell["count"] += 1
        cell["ids"].append(r["job_id"])
    return {"total": sum(r["actual_hours"] for r in chosen), "count": len(chosen), "groups": groups}


def straightforward(pages, start=START, end=END, mutant=None):
    rows = {}
    for index, page in enumerate(pages):
        if mutant == "drop_last_page" and index == len(pages) - 1 and len(pages) > 1:
            break
        seen_here = {}
        for row in page:
            if mutant == "seam_duplicate":
                seen_here[row["job_id"]] = row
            elif mutant == "seam_first_hours" and row["job_id"] in rows and row["job_id"] not in seen_here:
                continue
            else:
                rows[row["job_id"]] = row
                seen_here[row["job_id"]] = row
        if mutant == "seam_duplicate":
            for ident, row in seen_here.items():
                rows["%s#%d" % (ident, index)] = row
    total, count, groups = 0.0, 0, {}
    for row in rows.values():
        date = row["work_date"]
        inside = start <= date < end if mutant == "exclusive_end" else start <= date <= end
        if row["charge_code"] != "CC4" or not inside:
            continue
        hours = round(row["actual_hours"] * 4) / 4 if mutant == "quarter_rounding" else row["actual_hours"]
        total += hours
        count += 1
        if mutant == "endpoint_group_loss" and date == end:
            continue
        aircraft = "A" if mutant == "start_group_misattribution" and date == start else row["aircraft_id"]
        cell = groups.setdefault(aircraft, {"hours": 0.0, "count": 0, "ids": []})
        cell["hours"] += hours
        cell["count"] += 1
        cell["ids"].append(row["job_id"])
    for cell in groups.values():
        cell["ids"].sort()
    if mutant == "zero_total":
        return {"total": 0.0, "count": 0, "groups": {}}
    return {"total": total, "count": count, "groups": groups}


def equivalent(pages, start=START, end=END):
    flat = {r["job_id"]: r for page in pages for r in page}
    keep = sorted((r for r in flat.values() if r["charge_code"] == "CC4" and not (r["work_date"] < start)
                   and not (r["work_date"] > end)), key=lambda r: (r["aircraft_id"], r["job_id"]))
    groups = {}
    for r in keep:
        groups.setdefault(r["aircraft_id"], []).append(r)
    return {"total": sum(r["actual_hours"] for r in keep), "count": len(keep),
            "groups": {a: {"hours": sum(r["actual_hours"] for r in rs), "count": len(rs),
                           "ids": [r["job_id"] for r in rs]} for a, rs in groups.items()}}


def refactor(pages, start=START, end=END):
    def merged():
        latest = {}
        for page in pages:
            latest.update({row["job_id"]: row for row in page})
        return latest.values()

    def qualifies(row):
        return row["charge_code"] == "CC4" and start <= row["work_date"] <= end
    return straightforward([[r for r in merged() if qualifies(r)]], start, end)


def programs(plan):
    out = {"straightforward": straightforward, "equivalent": equivalent, "refactor": refactor}
    for family, mutants in plan["mutants"].items():
        for name in mutants:
            out[name] = (lambda m: (lambda pages: straightforward(pages, mutant=m)))(name)
    return out


def run_suite(cases, program):
    executions, failures, crashes, witness = 0, 0, 0, None
    for cid, pages, fields, origin in cases:
        executions += 1
        expected = oracle(pages)
        try:
            got = program(pages)
        except Exception:  # noqa: BLE001 - a crash is reported apart from a behavioral disagreement
            crashes += 1
            continue
        if any(value_digest(got.get(f)) != value_digest(expected.get(f)) for f in fields):
            failures += 1
            witness = witness or {"case": cid, "input_sha256": value_digest(pages), "fields": list(fields)}
    return {"executions": executions, "failures": failures, "crashes": crashes, "detected": failures > 0,
            "witness": witness}


def execute(ctx):
    plan = ctx.plan_parameters()
    graph = compile_specs()
    check_fresh(graph)
    suites, covered, edges = build_suites(graph, plan["budget"], plan["seed"])
    progs = programs(plan)
    results = {suite: {name: run_suite(cases, program) for name, program in progs.items()}
               for suite, cases in suites.items()}
    interaction_mutants = [(f, m) for f, ms in plan["mutants"].items() for m, kind in ms.items() if kind == "interaction"]
    detected = {suite: sum(results[suite][m]["detected"] for _, m in interaction_mutants) for suite in suites}
    false_rejections = {suite: sum(results[suite][p]["detected"] for p in plan["correct_programs"]) for suite in suites}
    unresolved = [d for d in graph["diagnostics"] if d["code"] == "requires_clarification"]
    silent = [r for r, rule in graph["rules"].items() if rule["status"] != "compiled"
              and not any(d["rule"] == r for d in graph["diagnostics"])]
    composed_passing_single = [m for _, m in interaction_mutants if not results["single_rule"][m]["detected"]]
    witnesses_ok = all(results["interaction"][m]["witness"] for _, m in interaction_mutants
                       if results["interaction"][m]["detected"])
    errors = []
    if any(false_rejections.values()):
        errors.append("a correct program was rejected")
    if silent:
        errors.append("a required rule was silently omitted")
    if not results["public_examples"]["zero_total"]["detected"] or any(
            results[s]["quarter_rounding"]["detected"] for s in suites):
        errors.append("positive control or expected survivor misbehaved")
    advance = (detected["interaction"] > detected["public_examples"] and detected["interaction"] > detected["single_rule"]
               and composed_passing_single and witnesses_ok)
    status = "FAIL" if errors else ("PASS" if advance else "NEGATIVE")
    by_family = {family: {suite: sum(results[suite][m]["detected"] for m, kind in plan["mutants"][family].items()
                                     if kind == "interaction") for suite in suites}
                 for family in ("dates_groups", "pages_dedup")}
    public_graph = {"version": graph["version"], "digests": graph["digests"], "edges": graph["edges"],
                    "rules": {k: {kk: vv for kk, vv in r.items() if kk != "status"} for k, r in graph["rules"].items()},
                    "tests": {suite: [c[0] for c in cases] for suite, cases in suites.items()}}
    metrics = {
        "interaction_mutants": len(interaction_mutants), "detected": detected,
        "paired_difference": {"vs_public_examples": detected["interaction"] - detected["public_examples"],
                              "vs_single_rule": detected["interaction"] - detected["single_rule"],
                              "vs_shuffled_edges": detected["interaction"] - detected["shuffled_edges"]},
        "false_rejections": false_rejections, "unresolved_rules": len(unresolved),
        "edge_coverage": {s: {"covered": len(c), "edges": len(edges)} for s, c in covered.items()},
        "executions": {s: plan["budget"] for s in suites},
        "unique_cases": {s: check_unique_ids(c) for s, c in suites.items()},
        "by_family": by_family, "splits": plan["splits"],
        "composed_defects_passing_single_rule": composed_passing_single,
        "witnesses": {m: results["interaction"][m]["witness"] for _, m in interaction_mutants
                      if results["interaction"][m]["witness"]},
        "survivors": sorted(m for m in progs if m not in plan["correct_programs"] and not any(
            results[s][m]["detected"] for s in suites)),
        "crashes": sum(r["crashes"] for s in results.values() for r in s.values()),
        "graph_sha256_for_stage12": value_digest(public_graph), "native_analysis": "NOT RUN", "errors": errors,
    }
    limitations = ["The EARS subset, specs, programs and mutants are self-authored. Detection counts measure this "
                   "harness on two families, not a general testing method.",
                   "Native Kiro requirement analysis and property generation were not run."]
    return Outcome(status=status, evidence_type="deterministic offline", metrics=metrics, limitations=limitations,
                   evidence_md=render(metrics, status), files={"graph.json": dumps(public_graph)},
                   private_files={"evaluator-ledger.json": dumps(results)},
                   inputs={"benchmark/lab/spec_fixture/%s" % n: d for n, d in graph["digests"].items()})


def render(metrics, status):
    lines = ["", "| Suite | Interaction mutants detected | Correct-program rejections | Edges covered | Executions |",
             "|---|---|---:|---|---:|"]
    for suite, value in metrics["detected"].items():
        cover = metrics["edge_coverage"][suite]
        lines.append("| %s | %d/%d | %d | %d/%d | %d |" % (suite, value, metrics["interaction_mutants"],
                                                         metrics["false_rejections"][suite], cover["covered"],
                                                         cover["edges"], metrics["executions"][suite]))
    lines += ["", "By family: %s." % metrics["by_family"], "Unresolved rules requiring clarification: %d. Survivors: "
              "%s. Graph digest for Stage 12: `%s`. Status %s." % (metrics["unresolved_rules"],
                                                                   ", ".join(metrics["survivors"]),
                                                                   metrics["graph_sha256_for_stage12"], status)]
    return "\n".join(lines) + "\n"
