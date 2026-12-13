"""Stage 12 handoff: packet validation, receivers, controls and transport outcomes."""

import pytest

from benchmark.lab import handoff, specs
from benchmark.lab.canonical import EvidenceError

GRAPH = specs.compile_specs()
HANDLES = [{"id": "h", "revision": "rev-1", "owner": "operator"}]
REQUIRED = {"R1", "R2", "R3", "R4", "M1", "M2", "M3"}


def test_packet_round_trips_and_validation_rejects_bad_packets():
    built = handoff.packet(GRAPH, HANDLES)
    handoff.validate(built["json"], "rev-1", REQUIRED)
    for change in ({"version": "lab-packet-v0"}, {"dependencies": [["R1", "R9"]]},
                   {"handles": [{"id": "h", "revision": "rev-0", "owner": "operator"}]},
                   {"handles": [{"id": "h", "revision": "rev-1", "owner": "someone-else"}]},
                   {"rules": [r for r in built["json"]["rules"] if r["id"] != "M3"]}):
        with pytest.raises(EvidenceError):
            handoff.validate(dict(built["json"], **change), "rev-1", REQUIRED)
    units = [dict(r, unit="minutes") if r["id"] == "R2" else r for r in built["json"]["rules"]]
    with pytest.raises(EvidenceError):
        handoff.validate(dict(built["json"], rules=units), "rev-1", REQUIRED)
    assert "private" not in str(built["json"]) and "/" not in "".join(h["id"] for h in built["json"]["handles"])


@pytest.mark.parametrize("receiver", ["structured", "text_only"])
@pytest.mark.parametrize("fmt", ["full_bundle", "packet"])
def test_both_receivers_accept_both_formats_on_both_families(receiver, fmt):
    payload = handoff.bundle() if fmt == "full_bundle" else handoff.packet(GRAPH, HANDLES)
    for family in ("endpoint_attribution", "impacted_modules"):
        assert handoff.run_case(receiver, fmt, family, payload)["accepted"], family


def test_controls_separate_rejection_from_misunderstanding():
    renamed = handoff.packet(GRAPH, HANDLES, rename={"R1": "Q1", "R2": "Q2"})
    assert handoff.run_case("structured", "packet", "endpoint_attribution", renamed)["accepted"]
    for broken in (handoff.packet(GRAPH, HANDLES, drop_edge=["R1", "R2"]),
                   handoff.packet(GRAPH, HANDLES, boundary="exclusive")):
        result = handoff.run_case("structured", "packet", "endpoint_attribution", broken)
        assert result["parsed_ok"] and result["claimed_complete"] and not result["accepted"]


def test_composition_double_count_and_two_correct_implementations():
    graph, edited = handoff.MODULE_CASES[0]
    assert handoff.impacted_bfs(graph, edited) == handoff.impacted_fixpoint(graph, edited) == ["a", "b", "c"]
    assert handoff.impacted_double_count(graph, edited) != ["a", "b", "c"]


@pytest.mark.parametrize("event,status,accepted", [("ack_then_wrong_patch", "completed", False),
                                                   ("dropped_response", "completed", True),
                                                   ("failed_launch", "failed", False),
                                                   ("timeout_partial_patch", "timeout", False),
                                                   ("reviewer_disagreement", "completed", True)])
def test_transport_outcomes_keep_every_case(event, status, accepted):
    result = handoff.run_case("structured", "packet", "endpoint_attribution", handoff.packet(GRAPH, HANDLES), event)
    assert (result["status"], result["accepted"]) == (status, accepted) and result["attempts"] >= 1
