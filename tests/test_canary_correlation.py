"""Scripted turn validation uses no live engine or private assets."""

from copy import deepcopy

import pytest

from benchmark.evidence.canary import reduce_acp_scenario, scripted_server_log
from benchmark.evidence.scripted_acp_agent import scenario_events


def positive():
    name = "v2-structured-success"
    fixture = {
        "datasetId": "synthetic", "dataClassification": "synthetic-demo",
        "aircraft": [{"aircraft_id": "A", "label": "A"}], "jobs": [],
    }
    events = scenario_events(name)
    answer = {"actual_hours": 0.0, "contributor_count": 0, "source_job_ids": []}
    events[-2]["result"]["structuredContent"]["answer"] = answer
    events[-1]["answer"] = deepcopy(answer)
    return name, events, fixture, scripted_server_log(name)


def test_scripted_success_and_exact_replay():
    name, events, fixture, logs = positive()
    events.insert(-1, deepcopy(events[-2]))
    outcome = reduce_acp_scenario(name, events, fixture, logs)
    assert outcome["grade"] == "correct"
    assert outcome["oracle_pass"] and outcome["answer_pass"]
    assert outcome["duplicate_tool_updates"] == 1


@pytest.mark.parametrize("mutation", [
    "no-terminal", "wrong-id", "wrong-answer", "log-query", "conflicting-update",
    "status", "no-call-id", "other-session", "late", "wrong-tool", "wrong-query",
])
def test_false_canary_success(mutation):
    name, events, fixture, logs = positive()
    tool, terminal = events[-2:]
    if mutation == "no-terminal":
        events.pop()
    elif mutation == "wrong-id":
        terminal["request_id"] = "wrong"
    elif mutation == "wrong-answer":
        terminal["answer"]["actual_hours"] = 4
    elif mutation == "log-query":
        logs[0]["query"]["end_date"] = "2020-01-01"
    elif mutation == "conflicting-update":
        update = deepcopy(tool)
        update["result"]["structuredContent"]["answer"]["actual_hours"] = 1
        events.insert(-1, update)
    elif mutation == "status":
        terminal["status"] = "failed"
    elif mutation == "no-call-id":
        del tool["tool_call_id"]
    elif mutation == "other-session":
        tool["session_id"] = "another"
    elif mutation == "late":
        events[-2:] = [terminal, tool]
    elif mutation == "wrong-tool":
        tool["tool"] = "other"
    elif mutation == "wrong-query":
        logs[0]["query"]["start_date"] = "2026-12-02"
        tool["result"]["structuredContent"]["query"] = logs[0]["query"]
    outcome = reduce_acp_scenario(name, events, fixture, logs)
    assert outcome["grade"] != "correct"
    if mutation == "wrong-answer":
        assert outcome["oracle_pass"] and not outcome["answer_pass"]
