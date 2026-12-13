"""Deterministic replay of the paper's four offline findings."""

import copy
import itertools
import json
import platform
import runpy
import tempfile
from pathlib import Path

from .preflight import EXPECTED_BLOBS, RESEARCH_REVISION, ACP_REVISION, git_blob_id, sha256

EXPERIMENT_VERSION = "1.0.0"
CAP_EXPECTATIONS = {
    1: (614, 18),
    2: (817, 15),
    3: (1020, 12),
    4: (1221, 8),
    6: (1635, 6),
    8: (2040, 2),
    10: (2456, 1),
    12: (2461, 0),
}
CASE_EXPECTATIONS = {
    "all-cc4": (17.75, 9, 1),
    "inclusive-week": (12.25, 6, 3),
    "one-aircraft-week": (4.75, 2, 2),
    "endpoints-included": (2.25, 1, 1),
    "empty-valid-window": (0, 0, 1),
}


def select(rows, arguments, predicate):
    return [
        row for row in rows
        if predicate(row)
        and arguments.get("aircraft_id", row["aircraft_id"]) == row["aircraft_id"]
        and arguments.get("start_date", "") <= row["work_date"] <= arguments.get("end_date", "9999")
    ]


def project(rows):
    return {
        "actual_hours": sum(row["actual_hours"] for row in rows),
        "source_job_ids": sorted(row["job_id"] for row in rows),
    }


def complete(rows):
    rows = list(rows)
    result = project(rows)
    result["job_count"] = len(rows)
    result["by_aircraft"] = []
    for aircraft in sorted({row["aircraft_id"] for row in rows}):
        group = [row for row in rows if row["aircraft_id"] == aircraft]
        result["by_aircraft"].append({
            "aircraft_id": aircraft,
            "total_actual_hours": sum(row["actual_hours"] for row in group),
            "job_count": len(group),
        })
    return result


def cc4(row):
    return row["charge_code"] == "CC4"


def mutant_predicate(row):
    return row["planned_hours"] == 0


def add_assertion(assertions, name, observed, expected):
    passed = observed == expected
    assertions.append({"name": name, "passed": passed, "observed": observed, "expected": expected})
    return passed


def load_pinned_sources(fixtures, research_sources):
    fixtures = Path(fixtures).resolve()
    research_sources = Path(research_sources).resolve()
    paths = {
        "demo_jobs": fixtures / "demo_jobs.json",
        "expected_results": fixtures / "expected_results.json",
        "proxy": research_sources / "proxy/kiro_mcp_proxy.py",
        "fake_upstream": research_sources / "tests/proxy/fake_upstream.py",
    }
    expected = {
        "demo_jobs": EXPECTED_BLOBS["demo_jobs.json"],
        "expected_results": EXPECTED_BLOBS["expected_results.json"],
        "proxy": EXPECTED_BLOBS["proxy/kiro_mcp_proxy.py"],
        "fake_upstream": EXPECTED_BLOBS["tests/proxy/fake_upstream.py"],
    }
    fingerprints = {}
    errors = []
    for name, path in paths.items():
        if not path.is_file():
            fingerprints[name] = {"path": str(path), "exists": False, "expected_git_blob": expected[name]}
            errors.append("missing input: %s" % path)
            continue
        data = path.read_bytes()
        actual = git_blob_id(data)
        fingerprints[name] = {
            "path": str(path),
            "exists": True,
            "expected_git_blob": expected[name],
            "actual_git_blob": actual,
            "sha256": sha256(data),
            "matches": actual == expected[name],
        }
        if actual != expected[name]:
            errors.append("source fingerprint mismatch: %s" % path)
    if errors:
        return None, fingerprints, errors
    try:
        demo = json.loads(paths["demo_jobs"].read_text(encoding="utf-8"))
        expected_doc = json.loads(paths["expected_results"].read_text(encoding="utf-8"))
        proxy = runpy.run_path(str(paths["proxy"]))
        fake = runpy.run_path(str(paths["fake_upstream"]))
    except (OSError, ValueError, TypeError) as exc:
        return None, fingerprints, ["cannot load pinned source: %s" % exc]
    return (demo, expected_doc, proxy, fake), fingerprints, []


def reachable_row_sets(jobs):
    dates = sorted({row["work_date"] for row in jobs})
    aircraft = sorted({row["aircraft_id"] for row in jobs})
    sets = set()
    for aircraft_id in [None] + aircraft:
        for start in [None] + dates:
            for end in [None] + dates:
                if start is not None and end is not None and start > end:
                    continue
                arguments = {}
                if aircraft_id is not None:
                    arguments["aircraft_id"] = aircraft_id
                if start is not None:
                    arguments["start_date"] = start
                if end is not None:
                    arguments["end_date"] = end
                ids = tuple(sorted(row["job_id"] for row in select(jobs, arguments, cc4)))
                sets.add(ids)
    return sets


def compare_freshness(original_jobs, changed_jobs, arguments):
    before = select(original_jobs, arguments, cc4)
    after = select(changed_jobs, arguments, cc4)
    old, new = complete(before), complete(after)
    old_ids = set(old["source_job_ids"])
    old_rows_now = [row for row in changed_jobs if row["job_id"] in old_ids]
    return {
        "same_total": old["actual_hours"] == new["actual_hours"],
        "same_ids": old["source_job_ids"] == new["source_job_ids"],
        "same_full_summary": old == new,
        "old_rows_unchanged": before == old_rows_now,
    }


def run_replay(fixtures, research_sources, wrong_expectation=False):
    loaded, fingerprints, load_errors = load_pinned_sources(fixtures, research_sources)
    result = {
        "schema_version": 1,
        "experiment_version": EXPERIMENT_VERSION,
        "run_mode": "offline-local-python-replay",
        "source_revisions": {"agentic_research": RESEARCH_REVISION, "acp_test": ACP_REVISION},
        "python_version": platform.python_version(),
        "implementation_sha256": __import__("hashlib").sha256(Path(__file__).read_bytes()).hexdigest(),
        "fingerprints": fingerprints,
        "measured_units": ["characters", "rows", "subsets", "edits"],
        "unmeasured_units": ["tokens", "dollars", "Kiro credits", "live agent quality"],
        "assertions": [],
        "experiments": {},
        "errors": list(load_errors),
    }
    if loaded is None:
        result["status"] = "FAIL"
        return result

    demo, expected_doc, proxy, fake = loaded
    jobs = demo["jobs"]
    cases = expected_doc["summaryCases"]
    assertions = result["assertions"]
    policy = proxy["DEFAULT_POLICY"]
    week = next(case for case in cases if case["caseId"] == "inclusive-week")["arguments"]

    # Experiment 1: visible-view collisions.
    cap_rows = []
    changed_pairs = []
    cap3_witness = None
    with tempfile.TemporaryDirectory() as spill_dir:
        for cap, (expected_chars, expected_collisions) in CAP_EXPECTATIONS.items():
            current_expected_chars = expected_chars + (1 if wrong_expectation and cap == 3 else 0)
            cap_policy = dict(policy, max_rows=cap, spill_dir=spill_dir)

            def view(rows):
                text, _ = proxy["bound_text"](json.dumps(rows), cap_policy)
                return text.split("; full output saved to ")[0]

            original_view = view(jobs)
            collisions = 0
            changed = 0
            cc4_indices = [index for index, row in enumerate(jobs) if cc4(row)]
            for left, right in itertools.combinations(cc4_indices, 2):
                rows = [row.copy() for row in jobs]
                rows[left]["actual_hours"], rows[right]["actual_hours"] = rows[right]["actual_hours"], rows[left]["actual_hours"]
                before, after = project(select(jobs, week, cc4)), project(select(rows, week, cc4))
                if after != before:
                    changed += 1
                    pair = (jobs[left]["job_id"], jobs[right]["job_id"])
                    changed_pairs.append(pair)
                    identical = view(rows) == original_view
                    collisions += int(identical)
                    if cap == 3 and set(pair) == {"J101-04", "J102-02"}:
                        cap3_witness = {
                            "swapped_job_ids": list(pair),
                            "before": before,
                            "after": after,
                            "visible_text_identical": identical,
                        }
            cap_rows.append({"row_cap": cap, "visible_characters": len(original_view), "collisions": collisions, "changed_answers": changed})
            add_assertion(assertions, "experiment1.cap%d.visible_characters" % cap, len(original_view), current_expected_chars)
            add_assertion(assertions, "experiment1.cap%d.collisions" % cap, collisions, expected_collisions)
            add_assertion(assertions, "experiment1.cap%d.denominator" % cap, changed, 18)

    original_projection = project(select(jobs, week, cc4))
    projection_text = json.dumps(original_projection)
    projection_collisions = 0
    for left, right in itertools.combinations([i for i, row in enumerate(jobs) if cc4(row)], 2):
        rows = [row.copy() for row in jobs]
        rows[left]["actual_hours"], rows[right]["actual_hours"] = rows[right]["actual_hours"], rows[left]["actual_hours"]
        changed_projection = project(select(rows, week, cc4))
        if changed_projection != original_projection and json.dumps(changed_projection) == projection_text:
            projection_collisions += 1
    add_assertion(assertions, "experiment1.changed_pairs", len(set(changed_pairs)), 18)
    add_assertion(assertions, "experiment1.projected_characters", len(projection_text), 109)
    add_assertion(assertions, "experiment1.projected_collisions", projection_collisions, 0)
    add_assertion(assertions, "experiment1.cap3_witness_hours", cap3_witness["after"]["actual_hours"], 11.25)
    add_assertion(assertions, "experiment1.cap3_witness_identical", cap3_witness["visible_text_identical"], True)
    result["experiments"]["visible_view"] = {
        "caps": cap_rows,
        "projected_characters": len(projection_text),
        "projected_collisions": projection_collisions,
        "cap_three_witness": cap3_witness,
    }

    # Experiment 2: aggregates, reachable sets and wrong predicate.
    case_rows = []
    qualifying = [row for row in jobs if cc4(row)]
    reachable = reachable_row_sets(jobs)
    for case in cases:
        case_id = case["caseId"]
        expected = case["expected"]
        chosen = select(jobs, case["arguments"], cc4)
        actual = complete(chosen)
        normalized = dict(actual)
        normalized["total_actual_hours"] = normalized.pop("actual_hours")
        add_assertion(assertions, "experiment2.%s.full_summary" % case_id, normalized, expected)
        expected_hours, expected_count, expected_subset_count = CASE_EXPECTATIONS[case_id]
        compatible = [
            subset for subset in itertools.combinations(qualifying, expected_count)
            if project(subset)["actual_hours"] == expected_hours
        ]
        expected_ids = tuple(expected["source_job_ids"])
        reachable_scalar_matches = []
        for ids in reachable:
            rows = [row for row in jobs if row["job_id"] in ids]
            if len(rows) == expected_count and project(rows)["actual_hours"] == expected_hours:
                reachable_scalar_matches.append(ids)
        add_assertion(assertions, "experiment2.%s.hours" % case_id, actual["actual_hours"], expected_hours)
        add_assertion(assertions, "experiment2.%s.jobs" % case_id, actual["job_count"], expected_count)
        add_assertion(assertions, "experiment2.%s.subsets" % case_id, len(compatible), expected_subset_count)
        add_assertion(assertions, "experiment2.%s.reachable_ids" % case_id, sorted(reachable_scalar_matches), [expected_ids])
        case_rows.append({
            "case_id": case_id,
            "hours": actual["actual_hours"],
            "jobs": actual["job_count"],
            "compatible_subset_count": len(compatible),
            "compatible_subsets_with_expected_ids": sum(tuple(sorted(row["job_id"] for row in subset)) == expected_ids for subset in compatible),
            "reachable_scalar_matches": [list(ids) for ids in reachable_scalar_matches],
        })

    predicates_agree = all(cc4(row) == mutant_predicate(row) for row in jobs)
    mutant_original_passes = all(
        complete(select(jobs, case["arguments"], mutant_predicate)) == complete(select(jobs, case["arguments"], cc4))
        for case in cases
    )
    twin = [dict(row, planned_hours=1) if row["job_id"] == "J102-03" else row.copy() for row in jobs]
    correct_twin = complete(select(twin, week, cc4))
    mutant_twin = complete(select(twin, week, mutant_predicate))
    add_assertion(assertions, "experiment2.predicates_agree_original", predicates_agree, True)
    add_assertion(assertions, "experiment2.mutant_passes_published", mutant_original_passes, True)
    add_assertion(assertions, "experiment2.correct_twin", [correct_twin["actual_hours"], correct_twin["job_count"]], [12.25, 6])
    add_assertion(assertions, "experiment2.mutant_twin", [mutant_twin["actual_hours"], mutant_twin["job_count"]], [11.5, 5])
    result["experiments"]["aggregate_oracle_gap"] = {
        "cases": case_rows,
        "reachable_row_sets": len(reachable),
        "predicates_agree_on_original": predicates_agree,
        "mutant_passes_all_published_cases": mutant_original_passes,
        "metamorphic_change": {
            "job_id": "J102-03",
            "field": "planned_hours",
            "before": 0,
            "after": 1,
            "correct": correct_twin,
            "mutant": mutant_twin,
        },
    }

    # Experiment 3: paging counters.
    schema = next(tool["inputSchema"] for tool in fake["TOOLS"] if tool["name"] == "list_items")
    direct = fake["call"]("list_items", {})
    direct_text = direct["content"][0]["text"]
    direct_rows = json.loads(direct_text)["items"]
    clamped_args = proxy["clamp_args"]({}, policy, schema)
    paged = fake["call"]("list_items", clamped_args)
    paged_text = paged["content"][0]["text"]
    paged_rows = json.loads(paged_text)["items"]
    _, raw_chars, returned_chars, truncated = proxy["bound_result"](paged, policy)
    paging_observed = {
        "direct_arguments": {},
        "direct_rows": len(direct_rows),
        "direct_text_characters": len(direct_text),
        "forwarded_arguments": clamped_args,
        "paged_rows": len(paged_rows),
        "paged_text_characters": len(paged_text),
        "proxy_raw_characters": raw_chars,
        "proxy_returned_characters": returned_chars,
        "proxy_truncated": truncated,
        "offline_paired_character_difference": len(direct_text) - len(paged_text),
        "within_page_character_difference": raw_chars - returned_chars,
        "tokens": None,
        "credits": None,
    }
    for name, observed, expected in [
        ("direct_rows", len(direct_rows), 100),
        ("direct_characters", len(direct_text), 4142),
        ("forwarded_arguments", clamped_args, {"per_page": 20}),
        ("paged_rows", len(paged_rows), 20),
        ("paged_characters", len(paged_text), 829),
        ("proxy_counters", [raw_chars, returned_chars, truncated], [829, 829, False]),
        ("counterfactual_difference", len(direct_text) - len(paged_text), 3313),
        ("within_page_difference", raw_chars - returned_chars, 0),
    ]:
        add_assertion(assertions, "experiment3.%s" % name, observed, expected)
    result["experiments"]["paging_counters"] = paging_observed

    # Experiment 4: stale results.
    groups = {"rename": [], "transfer": [], "enter": [], "irrelevant": []}
    whole_fixture_changed_irrelevant = 0
    original_digest = sha256(json.dumps(jobs, sort_keys=True).encode("utf-8"))
    for index, job in enumerate(jobs):
        rows = [row.copy() for row in jobs]
        if cc4(job):
            rows[index]["job_id"] += "-replacement"
            groups["rename"].append(compare_freshness(jobs, rows, {}))
            if not select([job], week, cc4):
                rows = [row.copy() for row in jobs]
                rows[index] = dict(job, work_date="2026-12-04")
                groups["enter"].append(compare_freshness(jobs, rows, week))
        else:
            rows[index]["actual_hours"] += 0.25
            groups["irrelevant"].append(compare_freshness(jobs, rows, {}))
            whole_fixture_changed_irrelevant += int(sha256(json.dumps(rows, sort_keys=True).encode("utf-8")) != original_digest)
    for left, right in itertools.combinations(range(len(jobs)), 2):
        a, b = jobs[left], jobs[right]
        if cc4(a) and cc4(b) and a["aircraft_id"] != b["aircraft_id"]:
            rows = [row.copy() for row in jobs]
            rows[left]["actual_hours"] -= 0.25
            rows[right]["actual_hours"] += 0.25
            groups["transfer"].append(compare_freshness(jobs, rows, {}))

    group_summary = {}
    keys = ["same_total", "same_ids", "same_full_summary", "old_rows_unchanged"]
    expected_group_values = {
        "rename": [9, 0, 0, 0],
        "transfer": [27, 27, 0, 0],
        "enter": [0, 0, 0, 3],
        "irrelevant": [3, 3, 3, 3],
    }
    for label, values in groups.items():
        counts = [sum(record[key] for record in values) for key in keys]
        group_summary[label] = {"trials": len(values), **dict(zip(keys, counts))}
        add_assertion(assertions, "experiment4.%s.counts" % label, counts, expected_group_values[label])
    answer_changing = len(groups["rename"]) + len(groups["transfer"]) + len(groups["enter"])
    total_only_stale_accepts = group_summary["rename"]["same_total"] + group_summary["transfer"]["same_total"] + group_summary["enter"]["same_total"]
    missed_entrants = group_summary["enter"]["old_rows_unchanged"]
    add_assertion(assertions, "experiment4.answer_changing_edits", answer_changing, 39)
    add_assertion(assertions, "experiment4.total_only_stale_accepts", total_only_stale_accepts, 36)
    add_assertion(assertions, "experiment4.old_row_missed_entrants", missed_entrants, 3)
    add_assertion(assertions, "experiment4.irrelevant_digest_changes", whole_fixture_changed_irrelevant, 3)
    result["experiments"]["freshness"] = {
        "families": group_summary,
        "answer_changing_edits": answer_changing,
        "total_only_stale_accepts": total_only_stale_accepts,
        "old_row_check_missed_entrants": missed_entrants,
        "irrelevant_controls_with_changed_whole_fixture_digest": whole_fixture_changed_irrelevant,
    }

    failed = [assertion for assertion in assertions if not assertion["passed"]]
    result["status"] = "PASS" if not failed else "FAIL"
    result["assertion_summary"] = {"total": len(assertions), "passed": len(assertions) - len(failed), "failed": len(failed)}
    if failed:
        result["errors"].append("%d assertion(s) failed" % len(failed))
    return result


def write_replay(result, out):
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    path = out / "replay.json"
    path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path
