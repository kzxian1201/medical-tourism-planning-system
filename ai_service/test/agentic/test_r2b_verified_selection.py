# ai_service/test/agentic/test_r2b_verified_selection.py
"""R2-b: a travel PASS belongs to the exact flight + hotel it verified.

Before this milestone the verifier checked the automatically selected pair,
the user could then pick a different flight or hotel at the approval step,
and the old PASS carried the unverified pair into logistics.

Written before the fix as strict xfails; the markers came off with the fix.
"""
from types import SimpleNamespace

import pytest

from ai_service.main import _select
from ai_service.src.agentic.config import AppConfig
from ai_service.src.agentic.graph import graph as graph_module
from ai_service.src.agentic.graph.checkpointing import memory_checkpointer
from ai_service.src.agentic.graph.graph import route_after_travel
from ai_service.src.agentic.graph.subgraphs import travel_subgraph
from ai_service.src.agentic.graph.workflow_state import status_of, update_workflow
from ai_service.src.agentic.models.common import Money, WorkflowStatus
from ai_service.src.agentic.models.profile import UserProfile
from ai_service.src.agentic.models.travel import AccommodationOption, FlightOptionSummary, FlightSegmentSummary
from ai_service.src.agentic.models.verification import VerificationDecision, VerificationVerdict
from p01_support import RECOVERY_PASS
from test_graph_flow import CONFIG, DATED_TRIP, agents, app, run, start, start_dated, travel_output  # noqa: F401  (fixtures)

def two_of_each():
    out = travel_output()   # fl-1 + h-1
    out.flight_suggestions.append(FlightOptionSummary(
        id="fl-2", total_cost=Money(amount=310), duration="2h", airline_names="Batik Air",
        segments=[FlightSegmentSummary(
            departure_iata="CGK", arrival_iata="KUL", departure_time="2026-12-01T13:00",
            arrival_time="2026-12-01T16:00", duration="2h", carrier_code="ID", number="7001")],
    ))
    out.accommodation_suggestions.append(AccommodationOption(
        id="h-2", name="Far Away Inn", location="Shah Alam", country="Malaysia", city="Shah Alam",
        cost_per_night=Money(amount=30),
    ))
    return out


@pytest.fixture
def verified_pairs(agents):
    """Two options of each, and a record of every (flight, hotel) the verifier saw."""
    agents.travel.response = two_of_each()
    seen = []
    real = agents.verifier.verify_plan

    async def spy(**kwargs):
        plan = kwargs["plan_data"]
        seen.append((plan["flight"]["id"], plan["hotel"]["id"]))
        return await real(**kwargs)

    agents.verifier.verify_plan = spy
    return seen


async def at_travel_approval(app):
    await run(app, start_dated())
    await run(app, None)   # approve medical -> travel planned and verified
    snapshot = await app.aget_state(CONFIG)
    assert snapshot.next == ("logistics_dept",)
    return snapshot


async def choose(app, option_id):
    """What the API does for a select: update the choice, then resume."""
    await _select(SimpleNamespace(graph=app), CONFIG, option_id)
    return [node for node, _ in await run(app, None)]


def selection(state):
    return state["final_selected_flight"].id, state["final_selected_accommodation"].id


def verified(state):
    v = state["travel_verification"]
    return v.verified_flight_id, v.verified_accommodation_id


# ---------------------------------------------------------------------------
# The verdict records what it verified; the parent graph checks it
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_pass_records_the_exact_pair_it_verified(app, agents, verified_pairs):
    snapshot = await at_travel_approval(app)

    assert verified_pairs == [("fl-1", "h-1")]
    assert verified(snapshot.values) == ("fl-1", "h-1")


def test_route_only_accepts_a_pass_for_the_current_pair():
    out = two_of_each()
    base = {"travel_options": out, **update_workflow({}, status=WorkflowStatus.ACTIVE),
            "final_selected_flight": out.flight_suggestions[0],
            "final_selected_accommodation": out.accommodation_suggestions[0]}

    def pass_for(flight_id, hotel_id):
        # A PASS the system accepted (P0-1): a bare decision=PASS is no longer enough.
        # S6-B1: and, as stored since then, with a passing medical recovery check.
        return VerificationVerdict(decision=VerificationDecision.PASS, accepted_decision=VerificationDecision.PASS,
                                   verified_flight_id=flight_id, verified_accommodation_id=hotel_id,
                                   medical_recovery=RECOVERY_PASS)

    assert route_after_travel({**base, "travel_verification": pass_for("fl-1", "h-1")}) == "logistics_dept"
    assert route_after_travel({**base, "travel_verification": pass_for("fl-1", "h-2")}) == "close_early"
    assert route_after_travel({**base, "travel_verification": pass_for("fl-2", "h-1")}) == "close_early"
    assert route_after_travel({**base, "travel_verification": pass_for(None, None)}) == "close_early"
    # A PASS without recorded ids (as stored before R2-b) is not enough either.
    legacy_pass = VerificationVerdict(decision=VerificationDecision.PASS)
    assert route_after_travel({**base, "travel_verification": legacy_pass}) == "close_early"


# ---------------------------------------------------------------------------
# Changing the selection invalidates the PASS and re-verifies, without
# re-planning travel
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_hotel_only_change_is_reverified(app, agents, verified_pairs):
    await at_travel_approval(app)

    nodes = await choose(app, "h-2")
    snapshot = await app.aget_state(CONFIG)

    assert "logistics_dept" not in nodes                     # not carried through on the old PASS
    assert verified_pairs == [("fl-1", "h-1"), ("fl-1", "h-2")]
    assert agents.travel.calls == 1                          # options kept, not re-planned
    assert selection(snapshot.values) == ("fl-1", "h-2")     # flight untouched
    assert verified(snapshot.values) == ("fl-1", "h-2")
    assert snapshot.next == ("logistics_dept",)              # back at the approval step


@pytest.mark.asyncio
async def test_flight_only_change_is_reverified(app, agents, verified_pairs):
    await at_travel_approval(app)

    nodes = await choose(app, "fl-2")
    snapshot = await app.aget_state(CONFIG)

    assert "logistics_dept" not in nodes
    assert verified_pairs[-1] == ("fl-2", "h-1")
    assert agents.travel.calls == 1
    assert selection(snapshot.values) == ("fl-2", "h-1")     # hotel untouched
    assert verified(snapshot.values) == ("fl-2", "h-1")


@pytest.mark.asyncio
async def test_changing_both_verifies_each_new_pair_then_continues(app, agents, verified_pairs):
    await at_travel_approval(app)

    await choose(app, "fl-2")
    await choose(app, "h-2")
    snapshot = await app.aget_state(CONFIG)
    assert verified_pairs == [("fl-1", "h-1"), ("fl-2", "h-1"), ("fl-2", "h-2")]
    assert verified(snapshot.values) == ("fl-2", "h-2")

    # Confirming the verified pair goes on, with no extra verification.
    nodes = await choose(app, "h-2")
    assert "logistics_dept" in nodes
    assert len(verified_pairs) == 3
    assert agents.travel.calls == 1


@pytest.mark.asyncio
async def test_switching_back_to_the_original_pair(app, agents, verified_pairs):
    await at_travel_approval(app)

    await choose(app, "h-2")                 # verified (fl-1, h-2)
    await choose(app, "h-1")                 # back to the original pair
    snapshot = await app.aget_state(CONFIG)
    # The current PASS was for h-2, so h-1 is checked again rather than
    # trusting a verdict that has since been replaced.
    assert verified_pairs == [("fl-1", "h-1"), ("fl-1", "h-2"), ("fl-1", "h-1")]
    assert verified(snapshot.values) == selection(snapshot.values) == ("fl-1", "h-1")

    nodes = await choose(app, "h-1")         # confirm: matches, goes on
    assert "logistics_dept" in nodes
    assert len(verified_pairs) == 3


@pytest.mark.asyncio
async def test_reverification_result_is_honoured(app, agents, verified_pairs):
    await at_travel_approval(app)
    agents.verifier.decision = VerificationDecision.REVISE   # the new hotel is not acceptable

    nodes = await choose(app, "h-2")
    snapshot = await app.aget_state(CONFIG)

    assert "logistics_dept" not in nodes
    assert snapshot.next == ()
    assert status_of(snapshot.values) == WorkflowStatus.NEEDS_REVIEW
    assert snapshot.values["travel_verification"].decision == VerificationDecision.REVISE
    assert verified(snapshot.values) == ("fl-1", "h-2")


# ---------------------------------------------------------------------------
# Checkpoint restoration: the binding survives a new graph instance
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_binding_survives_checkpoint_restore(agents, verified_pairs):
    saver = memory_checkpointer()
    config = AppConfig.from_env()
    first = graph_module.create_main_graph(config, checkpointer=saver, enable_interrupts=True)
    await at_travel_approval(first)

    # A new graph object over the same checkpoints, as after a restart.
    restored = graph_module.create_main_graph(config, checkpointer=saver, enable_interrupts=True)
    snapshot = await restored.aget_state(CONFIG)
    assert snapshot.next == ("logistics_dept",)
    assert verified(snapshot.values) == ("fl-1", "h-1")

    nodes = await choose(restored, "h-2")
    snapshot = await restored.aget_state(CONFIG)
    assert "logistics_dept" not in nodes
    assert verified(snapshot.values) == selection(snapshot.values) == ("fl-1", "h-2")

    nodes = await choose(restored, "h-2")
    assert "logistics_dept" in nodes


# ---------------------------------------------------------------------------
# Sessions saved before R2-b: a PASS with no recorded pair (or a pair that is
# not the current selection) must not let a plain resume into logistics.
# ---------------------------------------------------------------------------

def start_with_needs():
    # Dietary needs so the logistics department really runs; without them it
    # skips itself and "logistics never ran" would prove nothing.
    graph_input = start_dated()
    graph_input["user_profile"] = UserProfile.from_legacy({
        "user_id": "u1", "session_id": "s1", "nationality": "Indonesian", "originCity": "Jakarta",
        "departureDate": "2026-12-01", "estimatedBudget": 5000, "dietaryNeeds": ["Halal"], **DATED_TRIP,
    })
    return graph_input


LEGACY_IDS = {
    "no ids recorded": lambda option: None,                                   # saved before R2-b
    "ids of another pair": lambda option: {"h-1": "h-2"}.get(option.id, option.id),
}


async def paused_old_session(monkeypatch, saver, legacy_ids):
    """Reach the travel approval pause the way older code did, then 'restart'."""
    config = AppConfig.from_env()
    with monkeypatch.context() as old_code:
        old_code.setattr(travel_subgraph, "option_id", legacy_ids)
        old_code.setattr(VerificationVerdict, "covers", lambda self, flight, hotel: True)
        old = graph_module.create_main_graph(config, checkpointer=saver, enable_interrupts=True)
        await run(old, start_with_needs())
        await run(old, None)
        assert (await old.aget_state(CONFIG)).next == ("logistics_dept",)
    return graph_module.create_main_graph(config, checkpointer=saver, enable_interrupts=True)


def test_control_bound_pass_resumes_into_logistics(agents):
    # Control for the tests below: same profile, a PASS for the current pair,
    # and a plain resume does run logistics.
    import asyncio

    async def go():
        app = graph_module.create_main_graph(AppConfig.from_env(), checkpointer=memory_checkpointer(),
                                             enable_interrupts=True)
        await run(app, start_with_needs())
        await run(app, None)
        nodes = [node for node, _ in await run(app, None)]
        return nodes, await app.aget_state(CONFIG)

    nodes, snapshot = asyncio.run(go())
    assert agents.logistics.calls == 1
    assert "close_early" not in nodes
    assert snapshot.next == ("finalize",)


@pytest.mark.parametrize("legacy", list(LEGACY_IDS))
@pytest.mark.asyncio
async def test_plain_resume_of_old_pass_does_not_enter_logistics(monkeypatch, agents, legacy):
    restored = await paused_old_session(monkeypatch, memory_checkpointer(), LEGACY_IDS[legacy])

    nodes = [node for node, _ in await run(restored, None)]   # bare resume, no state update
    snapshot = await restored.aget_state(CONFIG)

    assert agents.logistics.calls == 0
    assert "close_early" in nodes and "finalize" not in nodes
    assert snapshot.next == ()                                 # not offered for approval
    assert status_of(snapshot.values) == WorkflowStatus.NEEDS_REVIEW
    assert snapshot.values["travel_verification"].decision == VerificationDecision.INCOMPLETE


@pytest.mark.asyncio
async def test_old_pass_stopped_at_logistics_can_be_reverified(monkeypatch, agents, verified_pairs):
    from ai_service.main import _redo
    restored = await paused_old_session(monkeypatch, memory_checkpointer(), LEGACY_IDS["no ids recorded"])
    await run(restored, None)                                  # stopped by the guard
    assert agents.logistics.calls == 0

    # "Retry the verification": same options, checked again, not re-planned.
    await _redo(SimpleNamespace(graph=restored), CONFIG, "travel_dept", None)
    await run(restored, None)
    snapshot = await restored.aget_state(CONFIG)
    assert agents.travel.calls == 1
    assert verified(snapshot.values) == selection(snapshot.values) == ("fl-1", "h-1")
    assert snapshot.next == ("logistics_dept",)

    await run(restored, None)
    assert agents.logistics.calls == 1
    assert (await restored.aget_state(CONFIG)).next == ("finalize",)


@pytest.mark.asyncio
async def test_api_select_on_an_old_pause_reverifies_first(monkeypatch, agents, verified_pairs):
    # Through the API entry (_prepare_stream_input), a choice at the pause updates
    # state before resuming. On an old session that must lead to a re-check, not to
    # logistics and not to a dead end. Only a structured choice does this: free text
    # holds and re-checks nothing (P0-1 Q1). The test below drives _select directly.
    import json
    from ai_service.main import _prepare_stream_input
    from ai_service.src.agentic.models import NextStepRequest
    restored = await paused_old_session(monkeypatch, memory_checkpointer(), LEGACY_IDS["no ids recorded"])

    request = NextStepRequest(session_id="s1", user_input=json.dumps({"type": "select", "selected_id": "h-1"}))
    assert await _prepare_stream_input(SimpleNamespace(graph=restored), CONFIG, request) is None
    nodes = [node for node, _ in await run(restored, None)]
    snapshot = await restored.aget_state(CONFIG)

    assert agents.logistics.calls == 0
    assert "close_early" not in nodes
    assert agents.travel.calls == 1
    assert verified_pairs[-1] == ("fl-1", "h-1")
    assert verified(snapshot.values) == selection(snapshot.values) == ("fl-1", "h-1")
    assert snapshot.next == ("logistics_dept",)


@pytest.mark.asyncio
async def test_selecting_on_an_old_pause_reverifies_first(monkeypatch, agents, verified_pairs):
    # Covered by the selection change above: an old PASS covers no pair, so
    # even re-picking the same hotel is checked again.
    restored = await paused_old_session(monkeypatch, memory_checkpointer(), LEGACY_IDS["no ids recorded"])

    nodes = await choose(restored, "h-1")
    snapshot = await restored.aget_state(CONFIG)

    assert agents.logistics.calls == 0 and "logistics_dept" not in nodes
    assert verified(snapshot.values) == selection(snapshot.values) == ("fl-1", "h-1")
    assert snapshot.next == ("logistics_dept",)
