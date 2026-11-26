# ai_service/test/agentic/test_p01_route_entries.py
"""P0-1 (group C): the three entry points apply one PASS acceptance condition.

The entries do different jobs and return different routes:
- route_after_travel (graph.py): after the travel department, keeps anything but an
  accepted PASS for the selected pair out of logistics and its approval pause.
- check_travel_verified (logistics_subgraph.py): the logistics department's own entry
  check, for runs resumed straight into logistics (e.g. the selection changed at the
  pause, or an old session); without an accepted PASS the logistics agent never runs.
- route_after_logistics (graph.py): keeps a run whose PASS no longer covers the pair
  out of finalize and its approval pause.

What they must share: only a verdict the system accepted as PASS (accepted_decision),
for exactly the selected flight and hotel, lets a run through. A model's proposed PASS,
an old verdict without accepted_decision, a PASS for another pair, or anything that is
not a validated VerificationVerdict, is stopped by every entry.
"""
import pytest

from ai_service.src.agentic.graph.graph import route_after_logistics, route_after_travel
from ai_service.src.agentic.graph.subgraphs.logistics_subgraph import check_travel_verified

from p01_support import BLOCK, INCOMPLETE, PASS, REVISE, HUMAN_REVIEW, system_verdict, travel_state, with_recovery_pass

PAIR = {"flight": "fl-1", "hotel": "h-1"}          # the selected pair in travel_state()

VARIANTS = {
    # name: (stored travel_verification, may pass?)
    "accepted_pass_same_pair": (lambda: with_recovery_pass(system_verdict(decision=PASS, proposed=PASS, accepted=PASS)), True),
    # S6-B1 D6: an accepted PASS for the pair without a passing recovery check is not enough.
    "accepted_pass_same_pair_without_recovery": (lambda: system_verdict(decision=PASS, proposed=PASS, accepted=PASS), False),
    "legacy_pass_without_accepted_decision": (lambda: system_verdict(decision=PASS), False),
    "proposed_pass_accepted_block": (lambda: system_verdict(decision=PASS, proposed=PASS, accepted=BLOCK), False),
    "proposed_pass_accepted_revise": (lambda: system_verdict(decision=PASS, proposed=PASS, accepted=REVISE), False),
    "proposed_pass_accepted_human_review": (
        lambda: system_verdict(decision=PASS, proposed=PASS, accepted=HUMAN_REVIEW), False),
    "proposed_pass_accepted_incomplete": (
        lambda: system_verdict(decision=PASS, proposed=PASS, accepted=INCOMPLETE), False),
    "accepted_pass_other_hotel": (lambda: with_recovery_pass(system_verdict(decision=PASS, proposed=PASS, accepted=PASS, hotel="h-2")), False),
    "accepted_pass_no_pair": (lambda: with_recovery_pass(system_verdict(decision=PASS, proposed=PASS, accepted=PASS, flight=None, hotel=None)),
                              False),
    "plain_dict": (lambda: {"decision": "pass", "accepted_decision": "pass",
                            "verified_flight_id": "fl-1", "verified_accommodation_id": "h-1"}, False),
    "plain_string": (lambda: "pass", False),
    "none": (lambda: None, False),
}


def _through_route_after_travel(state):
    return route_after_travel(state) == "logistics_dept"


def _through_check_travel_verified(state):
    return check_travel_verified(state).goto == "planner"


def _through_route_after_logistics(state):
    return route_after_logistics(state) == "finalize"


ENTRIES = {
    "route_after_travel": _through_route_after_travel,
    "check_travel_verified": _through_check_travel_verified,
    "route_after_logistics": _through_route_after_logistics,
}


@pytest.mark.parametrize("variant", list(VARIANTS))
@pytest.mark.parametrize("entry", list(ENTRIES))
def test_C_every_entry_lets_through_only_an_accepted_pass_for_the_pair(entry, variant):
    make, may_pass = VARIANTS[variant]
    state = travel_state(verdict=make())
    if state.get("travel_verification") is None:
        state["travel_verification"] = None
    assert ENTRIES[entry](state) is may_pass


# What the logistics entry check records when it stops an old PASS (an INCOMPLETE
# verdict with decision == accepted_decision) is asserted once, in
# test_p01_multi_violation.py::test_N11_system_made_verdicts_have_decision_equal_to_accepted
# [logistics_entry_check]; that it stops is asserted above.
