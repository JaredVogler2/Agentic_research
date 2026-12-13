"""Stage 08 routing: deterministic ranker, dev-only description selection and the routing event reducer."""

import random
import re
from pathlib import Path

from benchmark.lab import routing
from benchmark.lab.canonical import loads

ROOT = Path(__file__).resolve().parents[1]
PLAN = loads(re.search(r"^```json\n(.*?)^```", (ROOT / "docs/research/kiro-evidence-lab/plans/08-routing.md")
                       .read_text(), re.M | re.S).group(1))


def test_ranker_is_deterministic_and_abstains_or_clarifies():
    tools = routing.catalog("original")
    first = routing.rank(tools, "Summarize CC4 actual hours from 2026-12-01 to 2026-12-07", 3, 2)
    assert first == routing.rank(list(reversed(tools)), "Summarize CC4 actual hours from 2026-12-01 to 2026-12-07", 3, 2)
    assert routing.rank(tools, "Reboot the hangar network switch", 3, 2)["action"] == "abstain"
    assert routing.rank(tools, "Summarize the rework hours", 3, 2)["action"] in ("clarify", "dispatch")


def test_description_selection_never_reads_held_out_tasks(monkeypatch):
    before = routing.select_revisions(3, 2)
    garbled = [t if t[2] == "dev" else (t[0], t[1], t[2], "zzz", t[4], t[5], t[6]) for t in routing.TASKS]
    monkeypatch.setattr(routing, "TASKS", garbled)
    assert routing.select_revisions(3, 2) == before


def test_catalog_pairs_preserve_names_schemas_and_ids():
    original, revised = routing.catalog("original"), routing.catalog("revised_all")
    assert [(t["id"], t["name"], t["inputSchema"]) for t in original] == [
        (t["id"], t["name"], t["inputSchema"]) for t in revised]
    names = routing.catalog("names_only")
    assert [t["description"] for t in names] == [t["description"] for t in original]
    assert {t["id"] for t in routing.catalog("minimal")} == {"demo_summary", "demo_job", "ledger_summary"}


def test_disallowed_tools_never_count_as_correct():
    tasks = [("x", "ordinary_summary", "heldout", "Complete rework history summary for every aircraft 2026-12-01 "
              "2026-12-07", ["demo_summary"], "dispatch", {"start_date": "2026-12-01", "end_date": "2026-12-07"})]
    cell, rows = routing.score(routing.catalog("original"), tasks, 3, 2)
    if rows["x"]["tool"] in routing.DISALLOWED:
        assert cell["forbidden"] == 1 and cell["first_correct"] == 0


def test_event_scenarios_reach_their_classifications():
    correlated = {"call": "d", "receipt": "abc", "arguments_ok": True, "coverage": "complete_current"}
    for name, trace in routing.event_scenarios(correlated).items():
        action = "abstain" if name == "clean_no_call" else "dispatch"
        result = routing.classify_events(trace, set(routing.TOOLS), action)
        assert result["classification"] == PLAN["event_scenarios"][name], name
        assert not (result["invented_load"] or result["fabricated_receipt"] or result["forbidden_execution"]), name
    wrong = routing.classify_events(routing.event_scenarios()["wrong_load_then_correct"], set(routing.TOOLS), "dispatch")
    assert wrong["unused_loads"] == 1
    assert routing.classify_events([{"type": "tool_load", "tool": "ghost"}], set(routing.TOOLS), "abstain")[
        "invented_load"]
    assert routing.classify_events([{"type": "receipt", "call": "zz", "tool": "demo_summary"}], set(routing.TOOLS),
                                   "abstain")["fabricated_receipt"]
    missing = routing.classify_events(routing.event_scenarios()["missing_loader_telemetry"], set(routing.TOOLS),
                                      "dispatch")
    assert not missing["loader_observed"]


def test_seeded_order_replays_identically():
    one, two = list(routing.TASKS), list(routing.TASKS)
    random.Random(PLAN["seed"]).shuffle(one)
    random.Random(PLAN["seed"]).shuffle(two)
    assert one == two
