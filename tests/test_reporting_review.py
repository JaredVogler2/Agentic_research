from benchmark.evidence.trial import build_manifest, participant_outcome, independent_grade
from benchmark.evidence.report import behavioral_metrics


def grade(arm, family, change=None):
    fixture = {"dataClassification": "synthetic-demo", "datasetId": "test", "aircraft": [{"aircraft_id": "A", "label": "Alpha"}], "jobs": []}
    assignment = next(a for a in build_manifest("test")["assignments"]
                      if a["arm"] == arm and a["family"] == family
                      and a["kind"] in ("exact_query", "value_and_rows"))
    outcome = participant_outcome(assignment, 1, fixture)
    if change:
        change(outcome["artifact"])
    return independent_grade(assignment, outcome, fixture)


def test_omitted_observations_and_wrong_groups():
    ordinary = grade("ordinary-summary", "acp")
    assert ordinary["checks"]["fresh"] is None
    assert ordinary["accepted"]
    wrong = grade("ordinary-summary", "acp", lambda a: a["content"].update(by_aircraft=[{}]))
    assert not wrong["accepted"]
    stale = grade("exact-with-expansion", "acp", lambda a: a.update(snapshot_id="stale"))
    assert stale["checks"]["fresh"] is False
    assert not stale["accepted"]
    sql = grade("ordinary-summary", "sql-read")
    assert sql["checks"]["grouping_correct"] is None
    assert sql["checks"]["coverage_complete"] is None


def test_completion_is_not_verification_and_missing_pairs_are_unknown():
    grades = [dict(assignment_key=i, attempt_id=i, checks={"blind_review": review, "hidden_tests_pass": tests},
                   complete_commitment=i == 1, accepted=False)
              for i, (review, tests) in enumerate([(None, None), ("accept", False), ("reject", False)])]
    rows = [dict(assignment_key=i, attempt_ids=[i], family="coding") for i in range(3)]
    summary = behavioral_metrics(rows, [], grades)
    assert summary["patches"]["test_review_agreement"] == 1
    assert summary["patches"]["paired_decisions"] == 2
    assert summary["verification"]["verified_commitments"] is None
    assert summary["verification"]["rejected_complete"] == 1
