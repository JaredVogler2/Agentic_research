"""Stage 01: typed, versioned oracles, a field-level grader, mutants and a streaming view adapter.

Oracles are independent of the candidates. SQLite answers the warehouse and
work-order families. Path enumeration over evaluator-only generator edges
answers both import families, so no oracle parses the Python sources a
candidate parses. A crash, timeout, invalid value or missing field is a
failure verdict and never a detected mutant.
"""

import ast
import copy
import itertools
import signal
import sqlite3
from collections import Counter, defaultdict
from dataclasses import dataclass

from benchmark.evidence.view_audit import key

from .canonical import EvidenceError, dumps, sha256, value_digest
from .families import MODULES, all_cases
from .stage import Outcome

ORACLE_VERSION = "lab-oracle-v1"
CONTRACT_KEYS = ("version", "scope", "required_fields", "grouping", "identity", "serialization", "units",
                 "invalid_inputs", "freshness", "coverage")
PARTICIPANT_FORBIDDEN = {"case_id", "family", "transformation", "partition", "answer", "structure", "expected",
                         "required"}
EVALUATOR_LABELS = ("missing_last", "mixed_revision", "repeated_cursor")
_MISSING = "\u0000missing"


@dataclass(frozen=True)
class Contract:
    family: str
    version: str
    scope: str
    required_fields: tuple
    grouping: str
    identity: str
    serialization: str
    units: str
    invalid_inputs: tuple
    freshness: str
    coverage: str

    @classmethod
    def from_plan(cls, family, data):
        if type(data) is not dict or sorted(data) != sorted(CONTRACT_KEYS):
            raise EvidenceError("contract %s must define exactly %s" % (family, ", ".join(CONTRACT_KEYS)))
        if any(type(data[k]) is not str or not data[k] for k in CONTRACT_KEYS if k not in
               ("required_fields", "invalid_inputs")):
            raise EvidenceError("contract %s has an empty text field" % family)
        if type(data["required_fields"]) is not list or not data["required_fields"]:
            raise EvidenceError("contract %s needs required fields" % family)
        return cls(family=family, **{k: tuple(v) if type(v) is list else v for k, v in data.items()})


# ---------------------------------------------------------------- oracles

class WarehouseOracle:
    version = "warehouse-sqlite-v1"

    def answer(self, case):
        rows = case.participant["delivery"]["rows"]
        db = sqlite3.connect(":memory:")
        try:
            db.execute("CREATE TABLE stock (id TEXT PRIMARY KEY, zone TEXT, units INT, ready INT)")
            try:
                db.executemany("INSERT INTO stock VALUES (:id, :zone, :units, :ready)", rows)
            except sqlite3.IntegrityError:
                return {"error": "duplicate_identity"}
            groups = db.execute("SELECT zone, SUM(units) FROM stock WHERE ready GROUP BY zone").fetchall()
            ids = db.execute("SELECT id FROM stock WHERE ready ORDER BY id").fetchall()
        finally:
            db.close()
        return {"ids": [i for i, in ids], "zones": dict(groups)}


class ImportOracle:
    version = "imports-paths-v1"

    def answer(self, case):
        edges = {tuple(edge) for edge in case.structure["edges"]}
        reachable = set()
        for length in range(1, len(MODULES)):
            for path in itertools.combinations(MODULES[1:], length):
                if all((src, dst) in edges for src, dst in zip(path, MODULES[:1] + path)):
                    reachable.add(path[-1])
        return {"dependents": sorted(reachable)}


class WorkorderOracle:
    version = "workorders-sqlite-v1"

    @staticmethod
    def _pages(pages):
        seen, expected, revisions, rows = set(), "start", set(), []
        for page in pages:
            if page["cursor"] in seen:
                return None, "repeated_cursor"
            seen.add(page["cursor"])
            if page["cursor"] != expected:
                return None, "incomplete_coverage"
            revisions.add(page["revision"])
            rows.extend(page["rows"])
            expected = page["next"]
        if expected is not None:
            return None, "incomplete_coverage"
        if len(revisions) != 1:
            return None, "mixed_revision"
        return rows, None

    def answer(self, case):
        query, delivery = case.participant["query"], case.participant["delivery"]
        if delivery["mode"] == "pages":
            rows, error = self._pages(delivery["pages"])
            if error:
                return {"error": error}
        else:
            rows = delivery["rows"]
        db = sqlite3.connect(":memory:")
        try:
            db.execute("CREATE TABLE orders (id TEXT, crew TEXT, start TEXT, finish TEXT, hours INT, status TEXT)")
            db.executemany("INSERT INTO orders VALUES (:id, :crew, :start, :end, :hours, :status)", rows)
            if db.execute("SELECT 1 FROM orders GROUP BY id HAVING COUNT(*) > 1").fetchone():
                return {"error": "duplicate_identity"}
            if db.execute("SELECT 1 FROM orders WHERE julianday(finish) < julianday(start)").fetchone():
                return {"error": "invalid_interval"}
            if db.execute("SELECT 1 FROM orders WHERE hours < 0").fetchone():
                return {"error": "negative_hours"}
            where = ("status = 'open' AND julianday(start) <= julianday(:hi) "
                     "AND julianday(finish) >= julianday(:lo)")
            bounds = {"lo": query["range_start"], "hi": query["range_end"]}
            ids = [i for i, in db.execute("SELECT id FROM orders WHERE %s ORDER BY id" % where, bounds)]
            crews = dict(db.execute("SELECT crew, SUM(hours) FROM orders WHERE %s GROUP BY crew" % where, bounds))
            lead = db.execute("SELECT crew FROM orders WHERE %s GROUP BY crew ORDER BY SUM(hours) DESC, crew ASC "
                              "LIMIT 1" % where, bounds).fetchone()
        finally:
            db.close()
        return {"ids": ids, "crews": crews, "lead": lead[0] if lead else None}


class RenameOracle:
    version = "renames-paths-v1"

    def answer(self, case):
        importers, target = case.structure["importers"], case.structure["target"]
        edges = {tuple(edge) for edge in case.structure["edges"]}
        dependents = []
        for i, module in enumerate(importers):
            earlier = importers[:i][::-1]
            if any(all(step in edges for step in zip((module,) + chain, chain + (target,)))
                   for length in range(len(earlier) + 1) for chain in itertools.combinations(earlier, length)):
                dependents.append(module)
        return {"dependents": sorted(dependents), "unresolved": list(case.structure["unresolved"])}


REGISTRY = {
    ("warehouse", "warehouse-ready-v1"): WarehouseOracle(),
    ("imports", "imports-dependents-v1"): ImportOracle(),
    ("workorders", "workorders-open-overlap-v1"): WorkorderOracle(),
    ("renames", "renames-dependents-v1"): RenameOracle(),
}


def oracle_for(contract):
    try:
        return REGISTRY[(contract.family, contract.version)]
    except KeyError:
        raise EvidenceError("no registered oracle for %s %s" % (contract.family, contract.version)) from None


# ---------------------------------------------------------------- grading

@dataclass(frozen=True)
class Verdict:
    status: str  # pass, fail, crash, timeout, missing or invalid
    fields: tuple = ()


class _Timeout(BaseException):
    """BaseException so a candidate's broad except clause cannot swallow it."""


def run_candidate(function, participant, timeout):
    """Run in-process on a deep copy. This is not host isolation."""
    data = copy.deepcopy(participant)

    def alarm(signum, frame):
        raise _Timeout()

    previous = signal.signal(signal.SIGALRM, alarm)
    signal.setitimer(signal.ITIMER_REAL, timeout)
    try:
        return "ok", function(data)
    except _Timeout:
        return "timeout", None
    except Exception:  # noqa: BLE001 - any candidate exception is a crash verdict
        return "crash", None
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)


def _canonical(value):
    return _MISSING if value is _MISSING else key(value)


def safe_key(value):
    try:
        return key(value)
    except (TypeError, ValueError, RecursionError):
        return None


def grade(contract, required, run_status, output):
    if run_status != "ok":
        return Verdict(run_status)
    if type(output) is not dict:
        return Verdict("invalid")
    try:
        key(output)
    except (TypeError, ValueError):
        return Verdict("invalid")
    if "error" not in output and any(field not in output for field in contract.required_fields):
        return Verdict("missing")
    fields = tuple(sorted(name for name in set(required) | set(output)
                          if _canonical(required.get(name, _MISSING)) != _canonical(output.get(name, _MISSING))))
    return Verdict("fail" if fields else "pass", fields)


def aggregate(answer):
    """Strong simple baseline: counts and numeric totals only."""
    if type(answer) is not dict:
        return None
    if "error" in answer:
        return ("error",)
    groups = answer.get("zones", answer.get("crews"))
    total = sum(groups.values()) if type(groups) is dict else None
    listed = answer.get("ids", answer.get("dependents"))
    return (len(listed) if type(listed) is list else None, total, len(answer.get("unresolved", [])))


# ---------------------------------------------------------------- view adapter

class ViewAdapter:
    """Streaming equal-view classes over (observation, required answer) pairs."""

    def __init__(self):
        self._classes = {}
        self.states = 0

    def add(self, observation, answer):
        view, label = key(observation), key(answer)
        cell = self._classes.get(view)
        if cell is None:
            cell = self._classes[view] = {"first": self.states, "label": label, "counts": Counter(), "witness": None}
        elif cell["witness"] is None and label != cell["label"]:
            cell["witness"] = [cell["first"], self.states]
        cell["counts"][label] += 1
        self.states += 1

    def result(self):
        cells = list(self._classes.values())
        witnesses = sorted(c["witness"] for c in cells if c["witness"])
        return {"states": self.states, "views": len(cells), "mixed": sum(len(c["counts"]) > 1 for c in cells),
                "best_correct": sum(max(c["counts"].values()) for c in cells),
                "certain": sum(c["counts"].total() for c in cells if len(c["counts"]) == 1),
                "first_witness": witnesses[0] if witnesses else []}


def enumerate_pairs(pairs):
    """Independent check by direct pairwise native equality. Quadratic by design."""
    assigned, result = [False] * len(pairs), {"states": len(pairs), "views": 0, "mixed": 0, "best_correct": 0,
                                               "certain": 0}
    for i, (view, _) in enumerate(pairs):
        if assigned[i]:
            continue
        members = [j for j in range(i, len(pairs)) if not assigned[j] and pairs[j][0] == view]
        labels = [pairs[j][1] for j in members]
        for j in members:
            assigned[j] = True
        distinct = []
        for label in labels:
            if label not in distinct:
                distinct.append(label)
        result["views"] += 1
        result["best_correct"] += max(labels.count(label) for label in distinct)
        if len(distinct) == 1:
            result["certain"] += len(labels)
        else:
            result["mixed"] += 1
    return result


def _names_view(case):
    """Local names bound by each import, as a name-based tool would list them."""
    names = []
    for path, code in sorted(case.participant["delivery"]["files"].items()):
        for node in ast.parse(code).body:
            for alias in getattr(node, "names", []):
                names.append("%s:%s" % (path, alias.asname or alias.name))
    return sorted(names)


def adapter_views(cases, answers):
    """(view name, list of (observation, answer)) for the Stage 01 analyses."""
    by = defaultdict(list)
    for case in cases:
        by[(case.family, case.transformation)].append(case)
    out = {}

    def pairs(group, view):
        return [(view(c, answers[c.case_id]), answers[c.case_id]) for c in group]

    house = by[("warehouse", "exhaustive")]
    total = lambda a: sum(a["zones"].values())  # noqa: E731
    out["warehouse.contributors"] = pairs(house, lambda c, a: a["ids"])
    out["warehouse.per_zone"] = pairs(house, lambda c, a: a["zones"])
    out["warehouse.ids_total"] = pairs(house, lambda c, a: [a["ids"], total(a)])
    out["warehouse.summary"] = pairs(house, lambda c, a: a)
    masks = by[("imports", "masks")]
    out["imports.direct_importers"] = pairs(masks, lambda c, a: sorted(s for s, d in c.structure["edges"] if d == "m0"))
    out["imports.dependents"] = pairs(masks, lambda c, a: a)
    calendar = by[("workorders", "calendar")]
    out["workorders.ids"] = pairs(calendar, lambda c, a: a["ids"])
    out["workorders.crews"] = pairs(calendar, lambda c, a: a["crews"])
    out["workorders.ids_crews"] = pairs(calendar, lambda c, a: {"ids": a["ids"], "crews": a["crews"]})
    out["workorders.summary"] = pairs(calendar, lambda c, a: a)
    paging = by[("workorders", "paging")]
    out["workorders.paging_semantic"] = pairs(
        paging, lambda c, a: [r for p in c.participant["delivery"]["pages"] for r in p["rows"]])
    out["workorders.paging_wire"] = pairs(paging, lambda c, a: c.participant["delivery"])
    renames = [c for c in cases if c.family == "renames"]
    out["renames.names"] = pairs(renames, lambda c, a: _names_view(c))
    out["renames.summary"] = pairs(renames, lambda c, a: a)
    return out


# ---------------------------------------------------------------- partitions and interface

def _forbidden(value):
    found = []
    if isinstance(value, dict):
        for name, item in value.items():
            if name in PARTICIPANT_FORBIDDEN:
                found.append(name)
            found.extend(_forbidden(item))
    elif isinstance(value, list):
        for item in value:
            found.extend(_forbidden(item))
    elif isinstance(value, str) and value in EVALUATOR_LABELS:
        found.append(value)
    return found


def record_set(case):
    delivery = case.participant["delivery"]
    if delivery["mode"] == "files":
        records = sorted(delivery["files"].items())
    elif delivery["mode"] == "pages":
        records = sorted(key(r) for p in delivery["pages"] for r in p["rows"])
    else:
        records = sorted(key(r) for r in delivery["rows"])
    return value_digest(records)


def roles(plan):
    return {(family, transformation): role for family, partition in plan["partitions"].items()
            for role, transformations in partition.items() for transformation in transformations}


def check_partitions(cases, plan):
    errors, role_of = [], roles(plan)
    counts = Counter("%s.%s" % (c.family, c.transformation) for c in cases)
    if dict(counts) != plan["expected_cases"]:
        errors.append("case counts differ from the frozen plan")
    if any(n == 0 for n in plan["expected_cases"].values()):
        errors.append("a frozen family is empty")
    if any((c.family, c.transformation) not in role_of for c in cases):
        errors.append("a transformation has no partition")
    digests = Counter(value_digest(c.participant) for c in cases)
    duplicates = sum(n - 1 for n in digests.values() if n > 1)
    owners = defaultdict(set)
    for c in cases:
        owners[record_set(c)].add(role_of.get((c.family, c.transformation)))
    record_overlap = sum(1 for roles_ in owners.values() if len(roles_) > 1)
    forbidden = sum(len(_forbidden(c.participant)) for c in cases)
    if duplicates:
        errors.append("duplicate participant inputs: %d" % duplicates)
    if record_overlap:
        errors.append("record sets shared across partitions: %d" % record_overlap)
    if forbidden:
        errors.append("evaluator-only keys or labels in participant inputs: %d" % forbidden)
    return errors, {"duplicates": duplicates, "cross_partition_record_overlap": record_overlap,
                    "participant_forbidden_values": forbidden, "families": len(plan["expected_cases"])}


def select_evaluation(plan, names):
    """Reject empty, duplicated or overlapping evaluation requests."""
    known = {"%s.%s" % pair for pair in roles(plan)}
    if not names:
        raise EvidenceError("empty evaluation")
    if len(set(names)) != len(names):
        raise EvidenceError("duplicated evaluation entry")
    for name in names:
        if name not in known and name not in plan["partitions"]:
            raise EvidenceError("unknown evaluation entry %s" % name)
    families = [n for n in names if "." not in n]
    if any(n.split(".", 1)[0] in families for n in names if "." in n):
        raise EvidenceError("overlapping evaluation entries")
    return sorted(names)


def development_inputs(plan, family, transformation):
    """Public development interface: participant inputs for non-withheld transformations only."""
    if roles(plan).get((family, transformation)) not in ("development", "public_control"):
        raise PermissionError("withheld or unknown transformation")
    for case in all_cases():
        if (case.family, case.transformation) == (family, transformation):
            yield copy.deepcopy(case.participant)


# ---------------------------------------------------------------- stage execution

def evaluate(plan, cases=None):
    from .candidates import CORRECT, MUTANTS
    cases = list(all_cases() if cases is None else cases)
    contracts = {family: Contract.from_plan(family, data) for family, data in plan["contracts"].items()}
    timeout = float(plan["timeout_seconds"])
    role_of = roles(plan)
    answers = {c.case_id: oracle_for(contracts[c.family]).answer(c) for c in cases}
    errors, ledger = [], []
    if {f: sorted(m) for f, m in plan["mutants"].items()} != {f: sorted(m) for f, m in MUTANTS.items()}:
        errors.append("registered mutants differ from the frozen plan")
    families = {}
    for family in contracts:
        group = [c for c in cases if c.family == family]
        cell = {"cases": len(group), "by_partition": dict(Counter(role_of[(family, c.transformation)] for c in group)),
                "valid": {}, "oracle_agreement": 0}
        outputs = {}
        for label, function in CORRECT[family].items():
            passed = 0
            for c in group:
                status, output = run_candidate(function, c.participant, timeout)
                verdict = grade(contracts[family], answers[c.case_id], status, output)
                passed += verdict.status == "pass"
                outputs.setdefault(c.case_id, []).append(safe_key(output) if status == "ok" else status)
                if verdict.status != "pass":
                    ledger.append({"family": family, "candidate": label, "case": c.case_id, "verdict": verdict.status,
                                   "fields": list(verdict.fields)})
            cell["valid"][label] = {"passed": passed, "assigned": len(group)}
            if passed != len(group):
                errors.append("correct alternative %s failed %d %s cases" % (label, len(group) - passed, family))
        cell["oracle_agreement"] = sum(1 for c in group if outputs[c.case_id] == [key(answers[c.case_id])] * 2)
        families[family] = cell

    mutants, missed = {}, []
    for family, registry in plan["mutants"].items():
        contract = contracts[family]
        group = [c for c in cases if c.family == family]
        for name, spec in registry.items():
            function = MUTANTS[family].get(name)
            if function is None:
                continue
            counts = Counter()
            observed, by_partition = set(), defaultdict(bool)
            detected = False
            for c in group:
                required = answers[c.case_id]
                status, output = run_candidate(function, c.participant, timeout)
                verdict = grade(contract, required, status, output)
                counts[verdict.status] += 1
                differs = status == "ok" and safe_key(output) != key(required)
                if differs:
                    counts["discriminating"] += 1
                    if verdict.status == "pass":
                        counts["false_passes"] += 1
                    if aggregate(output) == aggregate(required):
                        counts["baseline_false_passes"] += 1
                    groups = "zones" if family == "warehouse" else "crews"
                    if (spec["kind"] == "composed" and type(output) is dict and groups in required
                            and output.get(groups) == required.get(groups)):
                        counts["cancelled_numeric"] += 1
                if verdict.status == "fail":
                    observed.update(verdict.fields)
                    if spec["fields"] and set(spec["fields"]) <= set(verdict.fields):
                        detected = True
                        by_partition[role_of[(family, c.transformation)]] = True
                if verdict.status != "pass" or differs:
                    ledger.append({"family": family, "mutant": name, "case": c.case_id, "verdict": verdict.status,
                                   "fields": list(verdict.fields), "differs": differs})
            row = {"kind": spec["kind"], "expect": spec["expect"], "preregistered_fields": spec["fields"],
                   "assigned": len(group), "discriminating": counts["discriminating"], "detected": detected,
                   "fields_observed": sorted(observed), "false_passes": counts["false_passes"],
                   "baseline_false_passes": counts["baseline_false_passes"],
                   "cancelled_numeric": counts["cancelled_numeric"], "crash": counts["crash"],
                   "timeout": counts["timeout"], "missing": counts["missing"], "invalid": counts["invalid"],
                   "detected_by_partition": dict(sorted(by_partition.items()))}
            expect = spec["expect"]
            if counts["false_passes"]:
                errors.append("grader false pass for %s.%s" % (family, name))
            if expect == "detected":
                row["prediction_held"] = detected
                if not detected:
                    missed.append("%s.%s" % (family, name))
            elif expect == "unobservable":
                row["prediction_held"] = counts["discriminating"] == 0
            else:
                row["prediction_held"] = counts[expect] > 0 and not detected and counts["fail"] == 0
                if not row["prediction_held"]:
                    errors.append("failure control %s.%s did not behave as a failure" % (family, name))
            mutants.setdefault(family, {})[name] = row

    views = adapter_views(cases, answers)
    adapter = {}
    for name, pairs in views.items():
        streaming = ViewAdapter()
        for observation, answer in pairs:
            streaming.add(observation, answer)
        result = streaming.result()
        check = enumerate_pairs(pairs)
        agree = all(result[k] == check[k] for k in check)
        adapter[name] = dict(result, cross_check=agree)
        if not agree:
            errors.append("adapter disagrees with pair enumeration on %s" % name)
    for name, value in plan["paper_adapter_values"].items():
        if adapter[name]["best_correct"] != value:
            errors.append("adapter value for %s differs from the paper" % name)
    partition_errors, partition_metrics = check_partitions(cases, plan)
    errors.extend(partition_errors)
    return {"families": families, "mutants": mutants, "adapter": adapter, "partitions": partition_metrics,
            "errors": errors, "missed": missed, "ledger": ledger, "answers": answers, "cases": cases}


def interface(plan, cases):
    role_of = roles(plan)
    families = {}
    for case in cases:
        role = role_of[(case.family, case.transformation)]
        cell = families.setdefault(case.family, {}).setdefault(case.transformation, {"partition": role, "cases": 0})
        cell["cases"] += 1
    for family, transformations in families.items():
        for transformation, cell in transformations.items():
            if cell["partition"] != "withheld":
                cell["participant_digest"] = value_digest([c.participant for c in cases if
                                                           (c.family, c.transformation) == (family, transformation)])
    return {"schema_version": 1, "oracle_version": ORACLE_VERSION, "contracts": plan["contracts"],
            "families": families, "authorship": "self-authored by the implementing session, no second maintainer",
            "grader": {"interface": "benchmark.lab.oracle.grade with answers computed by the registered oracle",
                       "answer_keys_published": False,
                       "oracles": {"%s:%s" % k: v.version for k, v in REGISTRY.items()}},
            "development_interface": "benchmark.lab.oracle.development_inputs(plan, family, transformation)"}


def execute(ctx):
    plan = ctx.plan_parameters()
    result = evaluate(plan)
    cases, answers = result["cases"], result["answers"]
    manifest = {"schema_version": 1, "oracle_version": ORACLE_VERSION, "cases": [
        {"case": c.case_id, "partition": roles(plan)[(c.family, c.transformation)],
         "participant_sha256": value_digest(c.participant), "answer_sha256": value_digest(answers[c.case_id])}
        for c in cases]}
    if result["errors"]:
        status = "FAIL"
    elif result["missed"]:
        status = "NEGATIVE"
    else:
        status = "PASS"
    mutant_rows = [row for family in result["mutants"].values() for row in family.values()]
    designated = [r for r in mutant_rows if r["expect"] == "detected"]
    metrics = {
        "families": result["families"], "mutants": result["mutants"], "adapter": result["adapter"],
        "partitions": result["partitions"],
        "gate": {"valid_alternatives_ok": all(v["passed"] == v["assigned"] for f in result["families"].values()
                                                  for v in f["valid"].values()),
                 "designated_mutants": len(designated),
                 "designated_detected": sum(r["detected"] for r in designated),
                 "false_passes": sum(r["false_passes"] for r in mutant_rows),
                 "baseline_false_passes": sum(r["baseline_false_passes"] for r in mutant_rows),
                 "missing_observations": sum(r["missing"] for r in mutant_rows),
                 "failure_verdicts": {k: sum(r[k] for r in mutant_rows) for k in ("crash", "timeout", "invalid")},
                 "missed": result["missed"]},
        "finite_domain": {"states": len(cases), "sampling": "none, every case in each frozen family is evaluated"},
    }
    limitations = [
        "All families, partitions and mutants are self-authored by the implementing session. No task is independent.",
        "Withheld partitions are withheld from participant inputs by code, not from the author, who read them.",
        "Results are exact inside each finite synthetic domain and support no inference to other domains.",
        "Candidates run in-process on deep copies with a timer. Python flags or a private directory are not host "
        "isolation.",
        "The aggregate baseline is a strong simple grader comparing counts and totals only. It does not affect the "
        "decision.",
    ]
    failed_predictions = ["%s.%s" % (f, n) for f, rows in result["mutants"].items() for n, r in rows.items()
                          if not r["prediction_held"]]
    if failed_predictions:
        limitations.append("Failed preregistered predictions: %s." % ", ".join(failed_predictions))
    return Outcome(status=status, evidence_type="deterministic offline", metrics=metrics, limitations=limitations,
                   evidence_md=render(result, metrics, status, failed_predictions),
                   files={"interface.json": dumps(interface(plan, cases))},
                   private_files={"suite-manifest.json": dumps(manifest)}, ledger=result["ledger"])


def render(result, metrics, status, failed_predictions):
    lines = ["", "## Families", "", "| Family | Cases | Partitions | Valid A | Valid B | Oracle agreement |",
             "|---|---:|---|---:|---:|---:|"]
    for family, cell in result["families"].items():
        parts = ", ".join("%s %d" % item for item in sorted(cell["by_partition"].items()))
        lines.append("| %s | %d | %s | %d/%d | %d/%d | %d/%d |" % (
            family, cell["cases"], parts, cell["valid"]["a"]["passed"], cell["valid"]["a"]["assigned"],
            cell["valid"]["b"]["passed"], cell["valid"]["b"]["assigned"], cell["oracle_agreement"], cell["cases"]))
    lines += ["", "## Mutants", "", "| Family | Mutant | Expect | Discriminating | Detected | Fields seen | "
              "False passes | Baseline false passes | Crash/timeout/missing | Detected in |",
              "|---|---|---|---:|---|---|---:|---:|---|---|"]
    for family, rows in result["mutants"].items():
        for name, r in rows.items():
            lines.append("| %s | %s | %s | %d | %s | %s | %d | %d | %d/%d/%d | %s |" % (
                family, name, r["expect"], r["discriminating"], r["detected"], ", ".join(r["fields_observed"]) or "-",
                r["false_passes"], r["baseline_false_passes"], r["crash"], r["timeout"], r["missing"],
                ", ".join(k for k, v in r["detected_by_partition"].items() if v) or "-"))
    lines += ["", "## View adapter", "", "| View | States | Views | Mixed | Best correct | Certain | Pair check |",
              "|---|---:|---:|---:|---:|---:|---|"]
    for name, r in result["adapter"].items():
        lines.append("| %s | %d | %d | %d | %d | %d | %s |" % (name, r["states"], r["views"], r["mixed"],
                                                               r["best_correct"], r["certain"], r["cross_check"]))
    gate = metrics["gate"]
    lines += ["", "## Gate", "",
              "Status %s. Valid alternatives passed: %s. Designated mutants detected %d/%d. False passes %d. "
              "Aggregate-baseline false passes %d. Missing observations %d. Partition checks: %s." % (
                  status, gate["valid_alternatives_ok"], gate["designated_detected"], gate["designated_mutants"],
                  gate["false_passes"], gate["baseline_false_passes"], gate["missing_observations"],
                  ", ".join("%s %s" % item for item in sorted(metrics["partitions"].items())))]
    if failed_predictions:
        lines.append("Failed predictions: %s." % ", ".join(failed_predictions))
    if result["errors"]:
        lines += ["", "## Failed checks", ""] + ["- %s" % e for e in result["errors"]]
    lines += ["", "Answers are computed by the registered oracle at grading time. `interface.json` publishes "
              "contracts, counts and development digests only. The private suite manifest holds per-case digests."]
    return "\n".join(lines) + "\n"
