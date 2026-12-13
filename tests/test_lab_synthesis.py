"""Stage 02 synthesis: controls, decodable minimal projections, certificates, claims and stdio MCP."""

import copy
import json
import os
import re
import sys
from pathlib import Path

import pytest

from benchmark.lab import families, oracle, synthesis
from benchmark.lab.canonical import loads, value_digest
from benchmark.lab.mcp import Session, initialize, proxy_command, server_command

ROOT = Path(__file__).resolve().parents[1]
PLAN = loads(re.search(r"^```json\n(.*?)^```", (ROOT / "docs/research/kiro-evidence-lab/plans/02-synthesis.md")
                       .read_text(), re.M | re.S).group(1))
ORACLE_PLAN = loads(re.search(r"^```json\n(.*?)^```", (ROOT / "docs/research/kiro-evidence-lab/plans/01-oracle.md")
                              .read_text(), re.M | re.S).group(1))
CONTRACTS = {f: oracle.Contract.from_plan(f, d) for f, d in ORACLE_PLAN["contracts"].items()}
CASES = list(families.all_cases())
ANSWERS = {c.case_id: oracle.oracle_for(CONTRACTS[c.family]).answer(c) for c in CASES}


def records(family, transformations, compute):
    return [(compute(c), ANSWERS[c.case_id]) for c in CASES if c.family == family
            and c.transformation in transformations and "error" not in ANSWERS[c.case_id]]


def wo_fields(case):
    rows, _, bounds = synthesis.authorized_rows(case.participant, synthesis.PRINCIPAL)
    return synthesis.workorder_fields(rows, bounds)


@pytest.fixture(scope="module")
def selection():
    dev = records("workorders", PLAN["optimizer_inputs"]["workorders"], wo_fields)
    rows = synthesis.screen(PLAN, "workorders", dev, PLAN["vocabulary"]["workorders"], PLAN["field_budget"])
    return dev, rows, synthesis.choose(rows, dev)


def test_registry_matches_the_frozen_plan_and_optimizer_never_sees_withheld_inputs():
    assert synthesis.check_rules(PLAN) == []
    withheld = set(ORACLE_PLAN["partitions"]["workorders"]["withheld"])
    assert not withheld & set(PLAN["optimizer_inputs"]["workorders"])
    assert set(PLAN["fresh_family"]["workorders"]) == withheld


def test_warehouse_control_reproduces_all_64_paper_subsets():
    house = records("warehouse", ("exhaustive",), lambda c: synthesis.warehouse_fields(c.participant["delivery"]["rows"]))
    rows = synthesis.screen(PLAN, "warehouse", house, PLAN["vocabulary"]["warehouse"], PLAN["field_budget"])
    paper = json.loads((ROOT / "docs/research/kiro-evidence-lab/paper/paper.json").read_text())["warehouse"]
    expected = {tuple(r["fields"]): (r["bytes"], r["conflicts"]) for r in paper["subset_results"]}
    assert {tuple(r["fields"]): (r["bytes"], r["mixed"]) for r in rows} == expected
    assert sum(r["mixed"] == 0 for r in rows) == 24
    pick = synthesis.choose(rows, house)
    assert (pick["fields"], pick["bytes"], pick["decoded"]) == (["east", "ids", "west"], 3052, 81)
    assert ["zones", "east_west_positive"] in pick["decoder"]


def test_import_control_keeps_the_mask_1_and_9_collision_and_exact_dependents():
    masks = records("imports", ("masks",), lambda c: synthesis.import_fields(c.participant["delivery"]["files"]))
    rows = {tuple(r["fields"]): r for r in synthesis.screen(PLAN, "imports", masks, PLAN["vocabulary"]["imports"], 12)}
    assert rows[("direct_importers",)]["first_witness"] == [1, 9] and rows[("direct_importers",)]["mixed"] == 4
    assert rows[("dependents",)]["mixed"] == 0 and rows[("graph",)]["decoded"] == 64


def test_workorder_selection_is_exhaustive_decodable_and_table_free(selection):
    dev, rows, pick = selection
    assert len(rows) == 512 and pick["fields"] == ["crews", "ids"]
    assert pick["decoder"] == [["ids", "ids"], ["crews", "crews"], ["lead", "argmax_crews"]]
    table_only = next(r for r in rows if r["fields"] == ["a_total", "b_total", "ids"])
    assert table_only["mixed"] == 0 and table_only["decoder"] is None
    heuristic = synthesis.greedy(dev, PLAN["vocabulary"]["workorders"], PLAN["greedy_depth"])
    assert heuristic["complete"] and "not claimed minimal" in heuristic["label"]
    assert heuristic["fields"] != pick["fields"]


def test_no_passing_candidate_returns_unsupported(selection):
    dev, _, _ = selection
    rows = synthesis.screen(PLAN, "workorders", dev, ["count", "total"], 12)
    assert synthesis.choose(rows, dev) is None


def test_absent_versus_zero_groups_are_kept(selection):
    case = next(c for c in CASES if c.transformation == "inserted")
    fields = wo_fields(case)
    assert fields["crews"]["A"] == 0 or "N3" in fields["ids"]
    _, _, pick = selection
    cert, _ = synthesis.certificate(PLAN, pick)
    env = synthesis.envelope("compiled", case.participant, principal=synthesis.PRINCIPAL, cert=cert)
    assert synthesis.decode("compiled", env, case.participant["query"], cert=cert) == ANSWERS[case.case_id]
    dropped = copy.deepcopy(env)
    dropped["payload"]["crews"] = {}
    with pytest.raises(synthesis.Rejected):
        synthesis.decode("compiled", dropped, case.participant["query"], cert=cert)


def test_server_validates_scope_authorization_schema_and_coverage():
    case = next(c for c in CASES if c.transformation == "calendar")
    for principal, participant, code in (
            ((), case.participant, "unauthorized"),
            (synthesis.PRINCIPAL, dict(case.participant, query=dict(case.participant["query"], contract="other")),
             "out_of_scope"),
            (synthesis.PRINCIPAL, dict(case.participant, query=dict(case.participant["query"], range_end="2026-11-01")),
             "out_of_scope")):
        assert synthesis.envelope("summary", participant, principal=principal)["error"] == code
    renamed = copy.deepcopy(case.participant)
    renamed["delivery"]["rows"][0]["effort"] = renamed["delivery"]["rows"][0].pop("hours")
    assert synthesis.envelope("summary", renamed, principal=synthesis.PRINCIPAL)["error"] == "source_schema_changed"
    for paging in (c for c in CASES if c.transformation == "paging" and c.index < 4):
        env = synthesis.envelope("summary", paging.participant, principal=synthesis.PRINCIPAL)
        assert synthesis.decode("summary", env, paging.participant["query"]) == ANSWERS[paging.case_id]


def test_certificate_expires_with_contract_schema_or_version(selection):
    _, _, pick = selection
    cert, digest = synthesis.certificate(PLAN, pick)
    case = next(c for c in CASES if c.transformation == "year_end")
    for change in ({"source_schema": ["crew", "effort"]}, {"contract": "workorders-open-overlap-v0"},
                   {"synthesis_version": "lab-synthesis-v0"}, {"authorization": "other.read"}):
        env = synthesis.envelope("compiled", case.participant, principal=synthesis.PRINCIPAL, cert=dict(cert, **change))
        assert env == {**env, "status": "error", "error": "certificate_expired"}
    assert digest == value_digest(cert) and "assumptions" in cert and cert["assumptions"]["argmax_crews"]


def test_decoder_rejects_malformed_inconsistent_and_stale_claims(selection):
    _, _, pick = selection
    cert, _ = synthesis.certificate(PLAN, pick)
    case = next(c for c in CASES if c.transformation == "year_end" and len(ANSWERS[c.case_id]["ids"]) >= 2)
    query = case.participant["query"]
    base = synthesis.envelope("compiled", case.participant, principal=synthesis.PRINCIPAL, cert=cert)
    for change in (lambda e: e["payload"].pop("ids"), lambda e: e["payload"]["ids"].reverse(),
                   lambda e: e["payload"].update(lead="A"), lambda e: e.update(certificate="0" * 64),
                   lambda e: e.update(snapshot=7), lambda e: e.update(coverage="partial"),
                   lambda e: e["payload"].update(crews={k: True for k in e["payload"]["crews"]}),
                   lambda e: e.update(status="error", error="x"), lambda e: e.update(arm="summary")):
        env = copy.deepcopy(base)
        change(env)
        assert env != base
        with pytest.raises(synthesis.Rejected):
            synthesis.decode("compiled", env, query, cert=cert)
    summary = synthesis.envelope("summary", case.participant, principal=synthesis.PRINCIPAL)
    summary["payload"]["ids"] = []
    with pytest.raises(synthesis.Rejected):
        synthesis.decode("summary", summary, query)


def test_receiver_accepts_equivalent_text_and_rejects_conflicts(selection):
    _, _, pick = selection
    cert, _ = synthesis.certificate(PLAN, pick)
    case = next(c for c in CASES if c.transformation == "inserted")
    env = synthesis.envelope("compiled", case.participant, principal=synthesis.PRINCIPAL, cert=cert)
    shuffled = {"content": [{"type": "text", "text": json.dumps(dict(reversed(list(env.items()))))}],
                "structuredContent": env}
    assert synthesis.receive(shuffled) == env
    assert synthesis.receive(synthesis.mcp_result(env, 0)) == env
    capped = synthesis.mcp_result(env, 0)
    text = json.loads(capped["content"][0]["text"])
    text["metadata"]["snapshot"] = "other"
    for bad in ({"content": [{"type": "text", "text": json.dumps(text)}], "structuredContent": env},
                dict(synthesis.mcp_result(env, None), isError=True),
                {"content": [{"type": "text", "text": "{not json"}], "structuredContent": env},
                {"content": [], "structuredContent": env}):
        with pytest.raises(synthesis.Rejected):
            synthesis.receive(bad)


@pytest.mark.parametrize("route", ["direct", "proxy"])
def test_stdio_tools_match_discovery_count_bytes_and_detect_faults(route, tmp_path, selection):
    _, _, pick = selection
    cert, _ = synthesis.certificate(PLAN, pick)
    fresh = [c for c in CASES if c.transformation in ("year_end", "paging")][:3] + \
            [c for c in CASES if c.transformation == "paging"][1:2]
    config = {"server": {"name": "lab-synthesis", "version": "test"}, "handler": "synthesis",
              "tools": [synthesis.tool_definition(arm) for arm in synthesis.ARMS],
              "data": {"cases": [c.participant for c in fresh], "certificate": cert, "principal": ["workorders.read"],
                       "text_cap": 256, "truncation": 2}}
    path = tmp_path / "server.json"
    path.write_text(json.dumps(config))
    env = {"PATH": os.environ["PATH"], "PYTHONPATH": str(ROOT)}
    answers = {c.case_id: ANSWERS[c.case_id] for c in fresh}
    result = synthesis.evaluate_route(route, path, fresh, answers, cert, tmp_path, ROOT, env, 2)
    assert result["discovery_ok"] and result["failure_count"] == 0
    assert result["faults"] == {"assigned": 16, "detected": 16, "misclassified": 0, "undetected": 0}
    assert result["arms"]["compiled"]["accepted"] == 4 and result["arms"]["truncated"]["abstained"] >= 1
    assert result["setup"]["round_trips"] == 2 and result["setup"]["notifications"] == 1


def test_session_counts_exact_line_bytes(tmp_path):
    config = {"server": {"name": "echo", "version": "1"}, "handler": "synthesis", "tools": [],
              "data": {"cases": [], "certificate": {}, "principal": [], "text_cap": None, "truncation": 2}}
    path = tmp_path / "server.json"
    path.write_text(json.dumps(config))
    session = Session(server_command(path), cwd=ROOT, env={"PATH": os.environ["PATH"], "PYTHONPATH": str(ROOT)},
                      stderr_path=tmp_path / "stderr")
    try:
        tools, setup = initialize(session)
        assert tools == {} and setup["bytes_sent"] == session.sent
        reply = session.request("tools/call", {"name": "missing", "arguments": {}})
        assert reply.error["message"] == "unknown tool" and reply.response_bytes > 0
        bad = session.request("initialize", {"protocolVersion": "1999-01-01"})
        assert bad.error is not None
    finally:
        assert session.close() == 0
    command, prefix = proxy_command(server_command(path), tmp_path, ROOT)
    assert prefix == "fixture__" and command[0] == sys.executable and (tmp_path / "proxy.json").stat().st_mode & 0o077 == 0
