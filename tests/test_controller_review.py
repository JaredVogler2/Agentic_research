from benchmark.evidence.controller import decide, development_cases, run_controller_arms, summarize_ledger


def test_budget_and_price():
    state = dict(budget_remaining=0, coverage="partial", handle="stale")
    assert decide(state)["action"] == "abstain"
    for price in (None, -1, True, float("nan"), float("inf")):
        assert decide(dict(state, budget_remaining=5, requery_cost=price))["action"] != "requery"
    state = dict(budget_remaining=5, coverage="complete", verified=True, optional_review=True,
                 estimated_rescue_probability=.30, review_cost=4, expansion_net=-1)
    assert decide(state)["action"] == "stop_verified"
    assert decide(state)["estimated_net"] == -1.5
    assert decide(dict(state, expansion_net=5))["action"] != "expand"
    assert decide(dict(state, coverage="partial", handle="valid"))["action"] != "expand"


def test_all_arms_respect_budgets():
    for row in run_controller_arms(development_cases()):
        assert row["hypothetical_credits"] <= (row["pre_action"]["budget_remaining"] or 0)


def test_shadow_blind_and_draw_probabilities():
    cases = development_cases()
    rows = run_controller_arms(cases)
    assert rows == run_controller_arms(cases)
    cases[0]["pre_grade"] = "unresolved"
    again = run_controller_arms(cases)
    assert [r["actual_action"] for r in rows] == [r["actual_action"] for r in again]
    assert any(r["arm"] == "development-draw" and r["assignment_probability"] < 1 for r in rows)
    for row in rows:
        assert not (row["accepted"] and row["unresolved_or_abstained"])
        assert row["actual_action"] in row["eligible_actions"]
        expected = 1 / len(row["eligible_actions"]) if row["arm"] == "development-draw" else 1
        assert row["assignment_probability"] == expected
    assert summarize_ledger(rows)["active"]["assigned"] == len(cases)
    sample = [dict(rows[0], latency_ms=i) for i in range(10)]
    assert summarize_ledger(sample)[sample[0]["arm"]]["tail_latency_ms_p95_nearest_rank"] == 9
