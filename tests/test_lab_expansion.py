"""Stage 03 expansion: historical control, handles, premise checks and safe fallback."""

import os
import re
import sys
from pathlib import Path

import pytest

from benchmark.lab import expansion
from benchmark.lab.canonical import loads
from benchmark.lab.mcp import Reply, _line

ROOT = Path(__file__).resolve().parents[1]
PLAN = loads(re.search(r"^```json\n(.*?)^```", (ROOT / "docs/research/kiro-evidence-lab/plans/03-expansion.md")
                       .read_text(), re.M | re.S).group(1))
SETS = expansion.task_sets()


class Local:
    """In-process stand-in for an MCP session, with the same line framing for byte counts."""

    def __init__(self, tasks, server="honest", **data):
        config = {"data": {"tasks": tasks + expansion.probe_tasks(), "variant": expansion.SERVERS[server],
                           "principal": list(expansion.PRINCIPAL), "handle_expiry_calls": 3, **data}}
        self.handler, self.tasks, self.next_id = expansion.McpHandler(config), tasks, 0

    def request(self, method, params):
        self.next_id += 1
        result = self.handler.call(params["name"], params["arguments"])
        message = {"jsonrpc": "2.0", "id": self.next_id, "method": method, "params": params}
        return Reply(result, None, len(_line(message)), len(_line({"jsonrpc": "2.0", "id": self.next_id,
                                                                    "result": result})))


def run(arm, tasks, server="honest", index=0, **data):
    local = Local(tasks, server, **data)
    rules = expansion.compile_rules(expansion.original_states())
    premise = expansion.probe(expansion.Client(local, ""), len(tasks), rules)
    client = expansion.Client(local, "")
    outcome = expansion.POLICIES[arm](client, {"fixture": index, "session": "s"}, premise, PLAN["call_ceiling"])
    correct = outcome["claim"] is not None and expansion.grade(tasks[index], outcome["claim"], outcome["revision"])
    return outcome, correct, client.calls, premise


def test_task_sets_match_the_frozen_plan():
    assert {name: len(tasks) for name, tasks in SETS.items()} == {n: s["tasks"] for n, s in PLAN["task_sets"].items()}


def test_historical_reader_matches_the_paper_code_exactly():
    assert expansion.historical(expansion.original_states()) == {"early_stops": 35, "expansions": 46,
                                                                 "moves_early_errors": 72}
    sys.path.insert(0, str(ROOT / "tests/review"))
    try:
        import limits
        import warehouse
    finally:
        sys.path.remove(str(ROOT / "tests/review"))
    for rows in warehouse.states():
        fields = limits.features(rows)
        lo, hi = expansion.parity_interval(fields["ids"], fields["total"])
        decoded = limits.unpack({"ids": fields["ids"], "total": fields["total"]})
        assert (decoded is None) == (lo != hi)
        if decoded is not None:
            assert decoded == {"ids": fields["ids"], "zones": expansion._zones(lo, fields["total"])}


def test_ambiguity_rule_is_compiled_from_development_states():
    rules = expansion.compile_rules(expansion.original_states())
    assert rules == {**rules, "ambiguous_classes": 15, "separated_by_east": 15, "expand_claim": "east", "depth": 1}


def test_handles_refuse_scope_session_staleness_malformed_expiry_permission_and_claims():
    ones = [1, 1, 1, 1]
    tasks = [expansion._task(expansion.warehouse_rows(ones)),
             expansion._task(expansion.warehouse_rows(ones), after=expansion._task(expansion.moved_rows(ones, 0))),
             expansion._task(expansion.warehouse_rows(ones))]
    local = Local(tasks, revoke_after_start=[2])
    client = expansion.Client(local, "")

    def start(fixture, session="s"):
        return client.call("start", {"fixture": fixture, "session": session, "query": expansion.QUERY})["handle"]

    def expand(fixture, handle, session="s", claim="east", query=expansion.QUERY):
        return client.call("expand", {"fixture": fixture, "session": session, "handle": handle, "claim": claim,
                                      "query": query}).get("error")

    assert expand(0, start(0), query={"contract": "warehouse-ready-v2"}) == "scope_change"
    assert expand(0, start(0), session="t") == "other_session"
    assert expand(1, start(1)) == "stale_snapshot"
    assert expand(0, "f" * 63) == "malformed_receipt" and expand(0, "f" * 64) == "unknown_handle"
    token = start(0)
    for _ in range(4):
        client.call("summary", {"fixture": 0, "session": "s"})
    assert expand(0, token) == "expired"
    assert expand(2, start(2)) == "permission_revoked"
    assert expand(0, start(0), claim="west") == "unbound_claim"
    assert expand(0, start(0)) is None


def test_premise_checked_stops_expands_or_refreshes_for_the_recorded_reason():
    original = SETS["original"]
    determined = next(i for i, t in enumerate(original) if not any(r["ready"] for r in t["rows"][1:]))
    outcome, correct, calls, premise = run("premise_checked", original, index=determined)
    assert premise["probe_safe"] and outcome["decision"] == "stop" and correct and calls == 1
    ambiguous = next(i for i, t in enumerate(original) if [r["units"] for r in t["rows"]] == [1, 2, 2, 1])
    outcome, correct, calls, _ = run("premise_checked", original, index=ambiguous)
    assert outcome["decision"] == "expand" and correct and calls == 2
    moved, correct, calls, _ = run("premise_checked", SETS["moves"])
    assert moved["decision"] == "fallback" and "premise" in moved["reason"] and correct and calls == 2


@pytest.mark.parametrize("name,server", [("invisible_moves", "invisible"), ("zero_units", "honest"),
                                         ("new_zones", "honest"), ("out_of_range", "honest"),
                                         ("repeated_cursors", "paged"), ("mixed_snapshots", "unenforced"),
                                         ("contradictory", "contradictory")])
def test_challenges_never_yield_an_erroneous_verified_claim(name, server):
    tasks = SETS[name]
    for index in range(0, len(tasks), max(1, len(tasks) // 12)):
        outcome, correct, calls, premise = run("premise_checked", tasks, server, index)
        assert outcome["claim"] is None or correct, (name, index, outcome["reason"])
        assert calls <= PLAN["call_ceiling"]
    if name == "invisible_moves":
        assert premise["probe_safe"] is False


def test_unavailable_fallback_abstains_instead_of_guessing():
    outcome, correct, calls, _ = run("premise_checked", SETS["unavailable_fallback"], "no_summary")
    assert outcome["decision"] == "abstain" and "fallback unavailable" in outcome["reason"]


def test_historical_and_fixed_readers_fail_where_premises_expire():
    moves = SETS["moves"]
    errors = sum(1 for i in range(len(moves)) if (lambda o: o[0]["claim"] is not None and not o[1])(
        run("selective_original", moves, index=i)))
    assert errors == 72
    merged, correct, _, _ = run("fixed_expansion", SETS["mixed_snapshots"], "unenforced")
    assert merged["claim"] is not None and not correct
    north, correct, _, _ = run("fixed_expansion", SETS["new_zones"])
    assert north["claim"] is not None and not correct


def test_grading_requires_a_known_snapshot():
    task = SETS["original"][5]
    assert not expansion.grade(task, {"ids": [], "zones": {}}, "d-unknown")


@pytest.mark.parametrize("route", ["direct", "proxy"])
def test_stdio_routes_run_every_arm_with_restarts(route, tmp_path):
    tasks = SETS["mixed_snapshots"][:2] + SETS["original"][:2]
    env = {"PATH": os.environ["PATH"], "PYTHONPATH": str(ROOT)}
    rules = expansion.compile_rules(expansion.original_states())
    result, ledger = expansion.run_set("mini", tasks, "unenforced", route, tmp_path, ROOT, env, PLAN, rules)
    arms = result["arms"]
    assert arms["premise_checked"].get("erroneous", 0) == 0 and arms["premise_checked"]["accepted"] == 4
    assert arms["selective_original"].get("erroneous", 0) == 2
    assert result["premise"]["probe_safe"] and result["setup"]["probe_calls"] == 5
    assert len(ledger) == 20 and all("rows" not in row for row in ledger)
