"""Independent SQLite oracle and candidate grader for demo MCP behavior."""

import datetime as dt
import json
import sqlite3
from pathlib import Path


class OracleInputError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


def parse_date(value, field):
    if value is None:
        return None
    if not isinstance(value, str):
        raise OracleInputError("invalid-date", "%s must be an ISO calendar date" % field)
    try:
        return dt.date.fromisoformat(value).isoformat()
    except ValueError:
        raise OracleInputError("invalid-date", "%s must be a valid ISO calendar date" % field)


def quarter_units(value):
    quarters = round(float(value) * 4)
    if abs((quarters / 4.0) - float(value)) > 1e-9:
        raise ValueError("fixture hour value is not an exact quarter-hour: %r" % value)
    return quarters


def hours(quarters):
    return quarters / 4.0


class SQLiteOracle:
    """Evaluator-owned implementation independent of candidate filtering code."""

    def __init__(self, fixture):
        self.fixture = fixture
        self.dataset_id = fixture["datasetId"]
        self.classification = fixture["dataClassification"]
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.db.execute("CREATE TABLE aircraft (aircraft_id TEXT PRIMARY KEY, label TEXT NOT NULL)")
        self.db.execute(
            "CREATE TABLE jobs (job_id TEXT PRIMARY KEY, aircraft_id TEXT, title TEXT, charge_code TEXT, "
            "planned_quarters INTEGER, actual_quarters INTEGER, work_date TEXT, discovery_job_id TEXT)"
        )
        self.db.executemany(
            "INSERT INTO aircraft VALUES (?, ?)",
            [(row["aircraft_id"], row["label"]) for row in fixture["aircraft"]],
        )
        self.db.executemany(
            "INSERT INTO jobs VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    row["job_id"], row["aircraft_id"], row["title"], row["charge_code"],
                    quarter_units(row["planned_hours"]), quarter_units(row["actual_hours"]),
                    row["work_date"], row["discovery_job_id"],
                )
                for row in fixture["jobs"]
            ],
        )

    def close(self):
        self.db.close()

    def normalize_summary_arguments(self, arguments):
        arguments = dict(arguments or {})
        allowed = {"aircraft_id", "start_date", "end_date"}
        unknown = sorted(set(arguments) - allowed)
        if unknown:
            raise OracleInputError("invalid-arguments", "unknown fields: %s" % ", ".join(unknown))
        aircraft_id = arguments.get("aircraft_id")
        if aircraft_id is not None:
            exists = self.db.execute("SELECT 1 FROM aircraft WHERE aircraft_id = ?", (aircraft_id,)).fetchone()
            if not exists:
                raise OracleInputError("unknown-aircraft", "unknown aircraft: %s" % aircraft_id)
        start = parse_date(arguments.get("start_date"), "start_date")
        end = parse_date(arguments.get("end_date"), "end_date")
        if start and end and start > end:
            raise OracleInputError("invalid-range", "start_date must not be after end_date")
        return {"aircraft_id": aircraft_id, "start_date": start, "end_date": end}

    def summary(self, arguments):
        normalized = self.normalize_summary_arguments(arguments)
        clauses = ["charge_code = 'CC4'"]
        values = []
        for field in ("aircraft_id", "start_date", "end_date"):
            value = normalized[field]
            if value is None:
                continue
            if field == "start_date":
                clauses.append("work_date >= ?")
            elif field == "end_date":
                clauses.append("work_date <= ?")
            else:
                clauses.append("aircraft_id = ?")
            values.append(value)
        rows = self.db.execute(
            "SELECT * FROM jobs WHERE %s ORDER BY job_id" % " AND ".join(clauses), values
        ).fetchall()
        grouped = []
        for aircraft_id in sorted({row["aircraft_id"] for row in rows}):
            group = [row for row in rows if row["aircraft_id"] == aircraft_id]
            grouped.append({
                "aircraft_id": aircraft_id,
                "total_actual_hours": hours(sum(row["actual_quarters"] for row in group)),
                "job_count": len(group),
            })
        return {
            "normalized_filters": normalized,
            "total_actual_hours": hours(sum(row["actual_quarters"] for row in rows)),
            "job_count": len(rows),
            "by_aircraft": grouped,
            "source_job_ids": [row["job_id"] for row in rows],
        }

    def list_aircraft(self, arguments):
        if arguments not in ({}, None):
            raise OracleInputError("invalid-arguments", "list_demo_aircraft accepts an empty object")
        rows = self.db.execute("SELECT aircraft_id, label FROM aircraft ORDER BY aircraft_id").fetchall()
        return {"aircraft": [dict(row) for row in rows]}

    def get_job(self, arguments):
        arguments = dict(arguments or {})
        if set(arguments) != {"job_id"} or not isinstance(arguments.get("job_id"), str):
            raise OracleInputError("invalid-arguments", "get_demo_job requires job_id")
        row = self.db.execute("SELECT * FROM jobs WHERE job_id = ?", (arguments["job_id"],)).fetchone()
        if row is None:
            raise OracleInputError("unknown-job", "unknown job: %s" % arguments["job_id"])
        return {
            "job": {
                "job_id": row["job_id"],
                "aircraft_id": row["aircraft_id"],
                "title": row["title"],
                "charge_code": row["charge_code"],
                "planned_hours": hours(row["planned_quarters"]),
                "actual_hours": hours(row["actual_quarters"]),
                "work_date": row["work_date"],
                "discovery_job_id": row["discovery_job_id"],
            },
            "discovery_link_meaning": "job where rework was discovered; not root cause",
        }

    def evaluate(self, tool, arguments):
        if tool == "list_demo_aircraft":
            return self.list_aircraft(arguments)
        if tool == "get_demo_rework_summary":
            return self.summary(arguments)
        if tool == "get_demo_job":
            return self.get_job(arguments)
        raise OracleInputError("unknown-tool", "unknown tool: %s" % tool)


class LocalCandidate:
    """Replaceable candidate boundary. Regular operation uses the contract rule."""

    def __init__(self, fixture, predicate="cc4", inclusive_end=True):
        self.fixture = fixture
        self.predicate = predicate
        self.inclusive_end = inclusive_end
        self.receipt_counter = 0

    def _receipt(self):
        self.receipt_counter += 1
        return {
            "receipt_id": "local-%04d" % self.receipt_counter,
            "process_run_id": "local-computation",
            "externally_correlated": False,
        }

    def _base(self, tool, arguments, content, status="complete"):
        return {
            "status": status,
            "tool": tool,
            "dataset_id": self.fixture["datasetId"],
            "data_classification": self.fixture["dataClassification"],
            "arguments": dict(arguments or {}),
            "content": content,
            "receipt": self._receipt(),
        }

    def _filters(self, arguments):
        fields = ("aircraft_id", "start_date", "end_date")
        if set(arguments).difference(fields):
            raise OracleInputError("invalid-arguments", "unexpected summary filters")
        filters = {name: arguments.get(name) for name in fields}
        aircraft = filters["aircraft_id"]
        if aircraft is not None and not any(row["aircraft_id"] == aircraft for row in self.fixture["aircraft"]):
            raise OracleInputError("unknown-aircraft", "unknown aircraft")
        for name in ("start_date", "end_date"):
            if filters[name] is not None:
                try:
                    filters[name] = dt.date.fromisoformat(filters[name]).isoformat()
                except (TypeError, ValueError):
                    raise OracleInputError("invalid-date", "invalid date filter")
        if (filters["start_date"] or "") > (filters["end_date"] or "9999-12-31"):
            raise OracleInputError("invalid-range", "reversed date filters")
        return filters

    def call(self, tool, arguments):
        arguments = dict(arguments or {})
        try:
            if tool == "list_demo_aircraft":
                if arguments:
                    raise OracleInputError("invalid-arguments", "expected empty arguments")
                content = {"aircraft": sorted(self.fixture["aircraft"], key=lambda row: row["aircraft_id"])}
            elif tool == "get_demo_job":
                if set(arguments) != {"job_id"} or not isinstance(arguments.get("job_id"), str):
                    raise OracleInputError("invalid-arguments", "job_id required")
                rows = [row for row in self.fixture["jobs"] if row["job_id"] == arguments["job_id"]]
                if not rows:
                    raise OracleInputError("unknown-job", "unknown job")
                content = {
                    "job": dict(rows[0]),
                    "discovery_link_meaning": "job where rework was discovered; not root cause",
                }
            elif tool == "get_demo_rework_summary":
                normalized = self._filters(arguments)
                selected = []
                for row in self.fixture["jobs"]:
                    qualifies = row["charge_code"] == "CC4" if self.predicate == "cc4" else row["planned_hours"] == 0
                    if not qualifies:
                        continue
                    if normalized["aircraft_id"] and row["aircraft_id"] != normalized["aircraft_id"]:
                        continue
                    if normalized["start_date"] and row["work_date"] < normalized["start_date"]:
                        continue
                    if normalized["end_date"]:
                        if self.inclusive_end and row["work_date"] > normalized["end_date"]:
                            continue
                        if not self.inclusive_end and row["work_date"] >= normalized["end_date"]:
                            continue
                    selected.append(row)
                groups = []
                for aircraft_id in sorted({row["aircraft_id"] for row in selected}):
                    group = [row for row in selected if row["aircraft_id"] == aircraft_id]
                    groups.append({
                        "aircraft_id": aircraft_id,
                        "total_actual_hours": sum(row["actual_hours"] for row in group),
                        "job_count": len(group),
                    })
                content = {
                    "normalized_filters": normalized,
                    "total_actual_hours": sum(row["actual_hours"] for row in selected),
                    "job_count": len(selected),
                    "by_aircraft": groups,
                    "source_job_ids": sorted(row["job_id"] for row in selected),
                }
            else:
                raise OracleInputError("unknown-tool", "unknown tool")
            return self._base(tool, arguments, content)
        except OracleInputError as exc:
            response = self._base(tool, arguments, None, status="error")
            response["error"] = {"code": exc.code, "message": exc.message}
            return response


def same_value(actual, expected):
    """JSON comparison with integer counts and numeric hours, never boolean coercion."""
    if isinstance(expected, dict):
        return (isinstance(actual, dict) and actual.keys() == expected.keys()
                and all(same_value(actual[key], value) for key, value in expected.items()))
    if isinstance(expected, list):
        return (isinstance(actual, list) and len(actual) == len(expected)
                and all(same_value(x, y) for x, y in zip(actual, expected)))
    if type(expected) is float:
        return type(actual) in (int, float) and actual == expected
    return type(actual) is type(expected) and actual == expected


def local_metadata(oracle, tool, arguments, response):
    receipt = response.get("receipt")
    well_formed = (
        isinstance(receipt, dict)
        and all(isinstance(receipt.get(k), str) and receipt[k].strip() for k in ("receipt_id", "process_run_id"))
        and receipt.get("externally_correlated", False) is False
    )
    return {
        "tool": response.get("tool") == tool,
        "arguments": same_value(response.get("arguments"), arguments or {}),
        "dataset_id": response.get("dataset_id") == oracle.dataset_id,
        "classification": response.get("data_classification") == oracle.classification,
        "receipt_well_formed": well_formed,
    }


def grade_candidate(oracle, tool, arguments, candidate_result):
    """Grade one candidate response while keeping adapter and oracle outputs separate."""
    try:
        expected_content = oracle.evaluate(tool, arguments)
        expected_error = None
    except OracleInputError as exc:
        expected_content = None
        expected_error = {"code": exc.code, "message": exc.message}

    if not isinstance(candidate_result, dict) or candidate_result.get("status") == "unavailable":
        return {"grade": "unavailable", "passed": False, "reason": "candidate observation unavailable", "expected": expected_content}

    metadata_checks = local_metadata(oracle, tool, arguments, candidate_result)
    if expected_error is not None:
        error = candidate_result.get("error")
        passed = (
            all(metadata_checks.values())
            and candidate_result.get("status") == "error"
            and isinstance(error, dict) and error.get("code") == expected_error["code"]
            and isinstance(error.get("message"), str) and bool(error["message"].strip())
            and candidate_result.get("content") is None
        )
        return {
            "grade": "structured_input_error" if passed else "incorrect",
            "passed": passed,
            "reason": "expected structured %s" % expected_error["code"],
            "expected_error": expected_error,
            "candidate": candidate_result,
        }

    if candidate_result.get("status") == "incomplete":
        action = candidate_result.get("next_action")
        # The public mock models a two-page decision, not an actual tool receipt.
        usable = (
            tool == "get_demo_rework_summary" and isinstance(action, dict)
            and candidate_result.get("tool", tool) == tool
            and same_value(candidate_result.get("arguments", arguments), arguments)
            and action.get("tool") == tool + "_page"
            and same_value(action.get("arguments"), {"page": 2})
        )
        return {
            "grade": "incomplete_requires_expansion" if usable else "incorrect",
            "passed": usable,
            "reason": "explicit incomplete result with usable recovery" if usable else "incomplete result lacks recovery action",
            "expected": expected_content,
            "candidate": candidate_result,
        }

    content = candidate_result.get("content")
    content_ok = same_value(content, expected_content)
    metadata_checks["status_complete"] = candidate_result.get("status") == "complete" and "error" not in candidate_result
    passed = content_ok and all(metadata_checks.values())
    # No external trace is available in this local evaluator.
    metadata_checks["receipt_externally_correlated"] = False
    differing_fields = []
    if isinstance(content, dict) and isinstance(expected_content, dict):
        differing_fields = sorted(key for key in set(content) | set(expected_content) if key not in content or key not in expected_content
                                  or not same_value(content[key], expected_content[key]))
    elif not content_ok:
        differing_fields = ["content"]
    return {
        "grade": "complete_correct" if passed else "incorrect_complete",
        "passed": passed,
        "reason": "content and local metadata match" if passed else "complete claim differs from independent oracle",
        "differing_fields": differing_fields,
        "metadata_checks": metadata_checks,
        "expected": expected_content,
        "candidate": candidate_result,
    }


def load_fixture(path):
    return json.loads(Path(path).joinpath("demo_jobs.json").read_text(encoding="utf-8"))


def fixture_digest(fixture):
    return __import__("hashlib").sha256(json.dumps(fixture, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
