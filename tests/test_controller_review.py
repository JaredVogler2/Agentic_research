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
