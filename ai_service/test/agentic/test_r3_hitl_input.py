# ai_service/test/agentic/test_r3_hitl_input.py
"""R3: approval input guard.

While the plan waits for the user's choice, only a valid choice for that step
may move it on. Free text must not approve anything, and unknown, stale or
ambiguous option IDs are rejected before any state is written.

Written before the fix as strict xfails (controls as plain tests); the markers
came off with the fix. Test IDs (HL1, S-M1, ...) refer to
checkpoint_r3_test_matrix.txt.

"No mutation" is checked with the checkpoint id: any aupdate_state call or node
run writes a new checkpoint, so an unchanged id means nothing was written.
"""
import json
import uuid
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from pydantic import TypeAdapter

from ai_service.main import HOLD, HOLD_NOTE, _closing_event, _prepare_stream_input, _select
from ai_service.src.agentic.graph.subgraphs import travel_subgraph
from ai_service.src.agentic.graph.workflow_state import status_of
from ai_service.src.agentic.models import NextStepRequest
from ai_service.src.agentic.models.api import StreamEvent
from ai_service.src.agentic.models.common import ProposalStatus, WorkflowStatus
from ai_service.src.agentic.models.logistics import TravelLogisticsOutput
from ai_service.src.agentic.models.medical import MedicalPlanningOutput
from ai_service.src.agentic.models.travel import AccommodationOption
from ai_service.src.agentic.models.common import Money
from ai_service.src.agentic.models.verification import VerificationDecision
from test_graph_flow import CONFIG, DATED_TRIP, agents, app, medical_option, run, start, start_dated  # noqa: F401  (fixtures)
from test_r2b_persistence_and_api import (  # noqa: F401  (fixture)
    api,
    pause_old_session,
    send as send_r2b,
    state_of,
)
from test_r2b_verified_selection import (  # noqa: F401  (fixture)
    LEGACY_IDS,
    paused_old_session,
    start_with_needs,
    two_of_each,
    verified_pairs,
)
from ai_service.src.agentic.graph.checkpointing import memory_checkpointer

REQUEST = "I need a knee replacement in Malaysia"
GENERIC_ERROR = "Something went wrong"
EVENTS = TypeAdapter(StreamEvent)
API_PROFILE = {"originCity": "Jakarta", "departureDate": "2026-12-01", "estimatedBudget": 5000,
               "dietaryNeeds": ["Halal"]}   # so the logistics department really runs
# S6-B1: API_PROFILE plus synthetic trip dates that pass the medical recovery check;
# every API flow in this module goes past travel verification.
DATED_API_PROFILE = {**API_PROFILE, **DATED_TRIP}

# Offered at the logistics step. Derived card IDs, frontend rule
# id || name || title || service_name || "option-<position>":
#   svc-sim, Airport pickup, Halal meals, Food court, option-5
LOGISTICS_ITEMS = TravelLogisticsOutput(
    additional_local_services_suggestions=[
        {"id": "svc-sim", "name": "Local SIM card"},
        {"service_name": "Airport pickup"},
    ],
    dietary_recommendations=[{"name": "Halal meals"}, {"title": "Food court"}],
    leisure_activity_suggestions=[{"description": "Short walk in the hotel garden"}],
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

async def checkpoint(app):
    snapshot = await app.aget_state(CONFIG)
    return snapshot.config["configurable"]["checkpoint_id"]


def calls(agents):
    return (agents.medical.calls, agents.travel.calls, agents.logistics.calls, agents.verifier.calls)


async def say(app, text):
    """What /chat/stream does with a message: prepare, then run the graph if asked to.

    None means "resume the paused run", a dict starts a new run, anything else
    means the graph is not run.
    """
    graph_input = await _prepare_stream_input(SimpleNamespace(graph=app), CONFIG,
                                              NextStepRequest(session_id="t1", user_input=text))
    if graph_input is None or isinstance(graph_input, dict):
        await run(app, graph_input)
    return graph_input


async def decide(app, decision):
    """Same as say() for a JSON decision (select / redo)."""
    return await say(app, json.dumps(decision))


async def at_medical(app):
    await run(app, start_dated(REQUEST))
    assert (await app.aget_state(CONFIG)).next == ("travel_dept",)


async def at_travel(app, graph_input=None):
    await run(app, graph_input or start_dated(REQUEST))
    await run(app, None)
    assert (await app.aget_state(CONFIG)).next == ("logistics_dept",)


async def at_logistics(app, agents, items=LOGISTICS_ITEMS):
    agents.logistics.response = items
    graph_input = start_with_needs()
    graph_input["user_input"] = REQUEST
    await at_travel(app, graph_input)
    await run(app, None)
    snapshot = await app.aget_state(CONFIG)
    assert snapshot.next == ("finalize",)
    assert agents.logistics.calls == 1
    return snapshot


async def finished(app):
    await run(app, start_dated(REQUEST))
    for _ in range(3):
        await run(app, None)
    snapshot = await app.aget_state(CONFIG)
    assert snapshot.next == ()
    assert snapshot.values["final_proposal"].status == ProposalStatus.PLAN_FINALIZED


def finalized(snapshot):
    proposal = snapshot.values.get("final_proposal")
    return proposal is not None and proposal.status == ProposalStatus.PLAN_FINALIZED


def texts(state):
    return [str(getattr(m, "content", "")) for m in state.get("messages") or []]


async def assert_rejected_without_change(app, agents, coro):
    """The decision raises and leaves the checkpoint and every agent untouched."""
    before, counts = await checkpoint(app), calls(agents)
    with pytest.raises(ValueError):
        await coro
    assert await checkpoint(app) == before
    assert calls(agents) == counts


def api_send(client, session, text):
    body = {"session_id": session, "user_input": text, "session_state": {"user_profile": DATED_API_PROFILE}}
    with client.stream("POST", "/chat/stream", json=body) as response:
        assert response.status_code == 200
        lines = [l[6:] for l in response.iter_lines() if l.startswith("data: ") and l != "data: [DONE]"]
    return [EVENTS.validate_python(json.loads(l)) for l in lines]


def select_json(option_id):
    return json.dumps({"type": "select", "selected_id": option_id})


def ids(payload):
    return [getattr(o, "id", None) or (o.get("id") if isinstance(o, dict) else None) for o in payload.output]


# ---------------------------------------------------------------------------
# B. Free text while paused (HOLD)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_HL1_free_text_at_medical_pause_changes_nothing(app, agents):
    await at_medical(app)
    before, counts = await checkpoint(app), calls(agents)

    graph_input = await say(app, "can you tell me more about this hospital?")
    snapshot = await app.aget_state(CONFIG)

    assert not isinstance(graph_input, dict)          # not treated as a new request
    assert snapshot.next == ("travel_dept",)
    assert await checkpoint(app) == before
    assert calls(agents) == counts
    assert snapshot.values["user_input"] == REQUEST


@pytest.mark.asyncio
async def test_HL2_free_text_at_verified_travel_pause_changes_nothing(app, agents):
    graph_input = start_with_needs()
    graph_input["user_input"] = REQUEST
    await at_travel(app, graph_input)                  # PASS covers the selected pair
    before, counts = await checkpoint(app), calls(agents)

    await say(app, "is the hotel close to the hospital?")
    snapshot = await app.aget_state(CONFIG)

    assert snapshot.next == ("logistics_dept",)
    assert agents.logistics.calls == 0
    assert await checkpoint(app) == before
    assert calls(agents) == counts


@pytest.mark.asyncio
async def test_HL3_free_text_at_logistics_pause_does_not_finalize(app, agents):
    await at_logistics(app, agents)
    before = await checkpoint(app)

    await say(app, "what is a SIM card?")
    snapshot = await app.aget_state(CONFIG)

    assert snapshot.next == ("finalize",)
    assert not finalized(snapshot)
    assert await checkpoint(app) == before


@pytest.mark.parametrize("step", ["medical_plans", "travel_arrangements", "travel_logistics"])
def test_HL4_api_free_text_resends_the_same_pause(api, agents, step):
    agents.logistics.response = LOGISTICS_ITEMS
    session = f"r3-hold-{uuid.uuid4().hex[:8]}"
    with TestClient(api) as client:
        pause = api_send(client, session, REQUEST)[-1]
        if step != "medical_plans":
            pause = api_send(client, session, select_json("kl-1"))[-1]
        if step == "travel_logistics":
            pause = api_send(client, session, select_json("fl-1"))[-1]
        assert pause.type == "interrupt" and pause.data.planning_type == step
        before = state_of(client, session).config["configurable"]["checkpoint_id"]
        counts = calls(agents)

        events = api_send(client, session, "hmm, not sure yet")
        after = state_of(client, session)

    assert len(events) == 1                            # only the closing event: no node ran
    closing = events[0]
    assert closing.type == "interrupt"
    assert closing.data.planning_type == step
    assert ids(closing.data) == ids(pause.data)
    assert closing.data.message                        # tells the user why nothing happened
    assert after.config["configurable"]["checkpoint_id"] == before
    assert calls(agents) == counts


def test_HL5_api_valid_choice_still_works_after_free_text(api, agents):
    session = f"r3-hold-{uuid.uuid4().hex[:8]}"
    with TestClient(api) as client:
        api_send(client, session, REQUEST)
        api_send(client, session, "tell me more first")
        closing = api_send(client, session, select_json("kl-1"))[-1]
        snapshot = state_of(client, session)

    assert closing.type == "interrupt" and closing.data.planning_type == "travel_arrangements"
    assert snapshot.values["final_selected_medical_plan"].id == "kl-1"
    assert agents.travel.calls == 1


@pytest.mark.asyncio
async def test_HL6_free_text_does_not_replace_the_request_in_later_prompts(app, agents):
    await at_medical(app)
    await say(app, "can you tell me more about this hospital?")
    state = (await app.aget_state(CONFIG)).values

    prompt = travel_subgraph._build_travel_prompt(state)["messages"][0].content
    assert state["user_input"] == REQUEST
    assert REQUEST in prompt
    assert "more about this hospital" not in prompt


# ---------------------------------------------------------------------------
# C. U1: an old/unbound travel pause is re-verified, without writing the
#    message and without approving anything.
#    P0-1 Q1 (2026-11-11): free text never re-verifies; it holds (R1). The
#    re-check is reached through a structured choice (re-picking the hotel shown).
# ---------------------------------------------------------------------------

CHAT = "looks good, please continue"
REPICK = {"type": "select", "selected_id": "h-1"}     # the hotel already selected


@pytest.mark.asyncio
async def test_R1_free_text_on_a_legacy_pause_without_pair_ids_holds(monkeypatch, agents, verified_pairs):
    # A session saved before verdicts recorded their flight/hotel pair: its PASS
    # covers no pair, and free text still re-checks nothing. No verifier or
    # logistics call, no checkpoint written, and the user is shown HOLD_NOTE.
    restored = await paused_old_session(monkeypatch, memory_checkpointer(), LEGACY_IDS["no ids recorded"])
    server = SimpleNamespace(graph=restored)
    paused = await restored.aget_state(CONFIG)
    verdict = paused.values["travel_verification"]
    assert (verdict.verified_flight_id, verdict.verified_accommodation_id) == (None, None)   # really unbound
    before, counts, checks = await checkpoint(restored), calls(agents), len(verified_pairs)

    graph_input = await _prepare_stream_input(server, CONFIG, NextStepRequest(session_id="t1", user_input=CHAT))
    closing = await _closing_event(server, CONFIG, note=HOLD_NOTE)
    after = await restored.aget_state(CONFIG)

    assert graph_input is HOLD, "free text re-verified or resumed a legacy pause"
    assert verified_pairs[checks:] == [] and calls(agents) == counts
    assert after.config["configurable"]["checkpoint_id"] == before
    assert after.next == ("logistics_dept",)
    assert closing.type == "interrupt" and closing.data.planning_type == "travel_arrangements"
    assert closing.data.message == HOLD_NOTE


@pytest.mark.asyncio
async def test_TU1a_old_pause_reverifies_without_writing_the_message(monkeypatch, agents, verified_pairs):
    restored = await paused_old_session(monkeypatch, memory_checkpointer(), LEGACY_IDS["no ids recorded"])
    original = (await restored.aget_state(CONFIG)).values["user_input"]
    checks = len(verified_pairs)

    assert await say(restored, CHAT) is HOLD                  # the message alone re-checks nothing
    assert verified_pairs[checks:] == []
    await decide(restored, REPICK)
    snapshot = await restored.aget_state(CONFIG)

    assert verified_pairs[checks:] == [("fl-1", "h-1")]       # the same pair checked again
    assert agents.travel.calls == 1                           # not re-planned
    assert snapshot.next == ("logistics_dept",)               # still waiting for approval
    assert agents.logistics.calls == 0
    assert not finalized(snapshot)
    assert snapshot.values["user_input"] == original
    assert not any(CHAT in t for t in texts(snapshot.values))


def test_TU1b_api_old_pause_reverifies_without_writing_the_message(api, monkeypatch, agents, verified_pairs):
    session = f"r3-u1-{uuid.uuid4().hex[:8]}"
    with TestClient(api) as client:
        pause_old_session(client, session, monkeypatch)
        original = state_of(client, session).values["user_input"]
        checks = len(verified_pairs)

        held = send_r2b(client, session, CHAT)[-1]            # free text: held, nothing re-checked
        checks_after_chat = len(verified_pairs)
        closing = send_r2b(client, session, select_json(REPICK["selected_id"]))[-1]
        snapshot = state_of(client, session)

    assert held.type == "interrupt" and held.data.message == HOLD_NOTE
    assert checks_after_chat == checks
    assert closing.type == "interrupt" and closing.data.planning_type == "travel_arrangements"
    assert verified_pairs[checks:] == [("fl-1", "h-1")]
    assert agents.logistics.calls == 0
    assert snapshot.next == ("logistics_dept",)
    assert snapshot.values["user_input"] == original
    assert not any(CHAT in t for t in texts(snapshot.values))


@pytest.mark.asyncio
async def test_TU1c_control_old_pause_recheck_failing_is_not_an_approval(monkeypatch, agents, verified_pairs):
    restored = await paused_old_session(monkeypatch, memory_checkpointer(), LEGACY_IDS["no ids recorded"])
    agents.verifier.decision = VerificationDecision.REVISE

    assert await say(restored, CHAT) is HOLD                  # free text: no re-check at all
    await decide(restored, REPICK)                            # the re-check, which fails
    snapshot = await restored.aget_state(CONFIG)

    assert snapshot.next == ()
    assert status_of(snapshot.values) == WorkflowStatus.NEEDS_REVIEW
    assert agents.logistics.calls == 0
    assert not finalized(snapshot)


# ---------------------------------------------------------------------------
# D. Selections
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_SM1_flight_id_at_medical_pause_is_rejected(app, agents):
    await at_medical(app)
    await assert_rejected_without_change(app, agents, _select(SimpleNamespace(graph=app), CONFIG, "fl-1"))


@pytest.mark.asyncio
async def test_SM2_clinic_name_is_not_a_selector_for_a_plan_with_an_id(app, agents):
    # O-2: the card for a plan with an id is "pg-1" (frontend id || clinic_name), so
    # "Penang Joint Clinic" is not an offered card id. Before O-2 this was accepted
    # through a second lookup on clinic_name, which also let ids collide across fields.
    second = medical_option(plan_id="pg-1")
    second.clinic_name = "Penang Joint Clinic"
    agents.medical.response = MedicalPlanningOutput(medical_plan_options=[medical_option(), second])
    await at_medical(app)

    await assert_rejected_without_change(
        app, agents, _select(SimpleNamespace(graph=app), CONFIG, "Penang Joint Clinic"))
    await _select(SimpleNamespace(graph=app), CONFIG, "pg-1")          # the id the card sends
    assert (await app.aget_state(CONFIG)).values["final_selected_medical_plan"].id == "pg-1"


@pytest.mark.asyncio
async def test_SM3_clinic_name_shared_by_two_plans_is_rejected(app, agents):
    # Same clinic, two treatments: the name alone cannot say which one.
    agents.medical.response = MedicalPlanningOutput(
        medical_plan_options=[medical_option(), medical_option(cost=4000, plan_id="kl-2")])
    await at_medical(app)
    await assert_rejected_without_change(
        app, agents, _select(SimpleNamespace(graph=app), CONFIG, "KL Ortho Centre"))


@pytest.mark.parametrize("missing", [None, ""])
@pytest.mark.asyncio
async def test_SM4_missing_selected_id_is_rejected(app, agents, missing):
    await at_medical(app)
    await assert_rejected_without_change(app, agents, _select(SimpleNamespace(graph=app), CONFIG, missing))


@pytest.mark.asyncio
async def test_ST1_unknown_id_at_travel_pause_changes_nothing(app, agents):
    agents.travel.response = two_of_each()
    await at_travel(app)
    state = (await app.aget_state(CONFIG)).values
    verdict = state["travel_verification"]

    await assert_rejected_without_change(app, agents, _select(SimpleNamespace(graph=app), CONFIG, "no-such-option"))

    after = (await app.aget_state(CONFIG)).values
    assert after["final_selected_flight"].id == state["final_selected_flight"].id
    assert after["final_selected_accommodation"].id == state["final_selected_accommodation"].id
    assert after["travel_verification"] == verdict


@pytest.mark.asyncio
async def test_ST2_hotel_card_id_selects_and_reverifies_name_is_not_a_selector(app, agents, verified_pairs):
    # O-2: hotel h-2 has an id, so its card id is "h-2"; its name is not an offered id.
    await at_travel(app)
    await assert_rejected_without_change(app, agents, _select(SimpleNamespace(graph=app), CONFIG, "Far Away Inn"))

    await decide(app, {"type": "select", "selected_id": "h-2"})
    snapshot = await app.aget_state(CONFIG)

    assert snapshot.values["final_selected_accommodation"].id == "h-2"
    assert verified_pairs[-1] == ("fl-1", "h-2")              # R2-b: changed pair re-verified
    assert snapshot.next == ("logistics_dept",)


@pytest.mark.asyncio
async def test_ST3_hotel_name_shared_by_two_hotels_is_rejected(app, agents):
    out = two_of_each()
    out.accommodation_suggestions.append(AccommodationOption(
        id="h-3", name="Far Away Inn", location="Klang", country="Malaysia", city="Klang",
        cost_per_night=Money(amount=35)))
    agents.travel.response = out
    await at_travel(app)
    await assert_rejected_without_change(app, agents, _select(SimpleNamespace(graph=app), CONFIG, "Far Away Inn"))


@pytest.mark.asyncio
async def test_SN1_select_on_a_finished_plan_is_rejected(app, agents):
    await finished(app)
    await assert_rejected_without_change(app, agents, _select(SimpleNamespace(graph=app), CONFIG, "kl-1"))


@pytest.mark.asyncio
async def test_SN2_second_identical_submit_is_rejected(app, agents):
    await at_travel(app)
    await decide(app, {"type": "select", "selected_id": "fl-1"})     # first click: moves on
    assert (await app.aget_state(CONFIG)).next == ("finalize",)

    await assert_rejected_without_change(app, agents, _select(SimpleNamespace(graph=app), CONFIG, "fl-1"))


@pytest.mark.asyncio
async def test_SN3_control_select_after_a_review_stop_is_rejected(app, agents):
    agents.verifier.decision = VerificationDecision.REVISE
    await run(app, start_dated(REQUEST))
    await run(app, None)
    assert (await app.aget_state(CONFIG)).next == ()

    with pytest.raises(ValueError, match="review"):
        await _select(SimpleNamespace(graph=app), CONFIG, "fl-1")


@pytest.mark.asyncio
async def test_SO1_control_over_budget_stop_accepts_a_listed_plan(app, agents):
    await run(app, start_dated(REQUEST, budget=2000))
    await decide(app, {"type": "select", "selected_id": "kl-1"})

    assert agents.travel.calls == 1
    assert (await app.aget_state(CONFIG)).next == ("logistics_dept",)


@pytest.mark.asyncio
async def test_SO2_over_budget_stop_rejects_an_unknown_plan(app, agents):
    await run(app, start_dated(REQUEST, budget=2000))
    assert (await app.aget_state(CONFIG)).next == ()
    await assert_rejected_without_change(app, agents, _select(SimpleNamespace(graph=app), CONFIG, "no-such-plan"))


# ---------------------------------------------------------------------------
# E. Final logistics approval
# A duplicated or ambiguous card ID is rejected on its own; the step can still
# be approved through any card whose ID is unique (decision U2).
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_L1_unknown_id_does_not_finalize(app, agents):
    await at_logistics(app, agents)
    await assert_rejected_without_change(app, agents, _select(SimpleNamespace(graph=app), CONFIG, "no-such-item"))
    assert not finalized(await app.aget_state(CONFIG))


@pytest.mark.parametrize("card_id", ["svc-sim", "Airport pickup", "Halal meals", "Food court", "option-5"])
@pytest.mark.asyncio
async def test_L2_control_each_offered_card_id_approves(app, agents, card_id):
    await at_logistics(app, agents)

    await decide(app, {"type": "select", "selected_id": card_id})

    assert finalized(await app.aget_state(CONFIG))


DUPLICATED = TravelLogisticsOutput(
    additional_local_services_suggestions=[{"id": "svc-sim", "name": "Local SIM card"}],
    dietary_recommendations=[{"name": "Halal meals"}, {"name": "Halal meals", "description": "near the hotel"}],
)


@pytest.mark.asyncio
async def test_L3_duplicated_card_id_is_rejected(app, agents):
    await at_logistics(app, agents, DUPLICATED)
    await assert_rejected_without_change(app, agents, _select(SimpleNamespace(graph=app), CONFIG, "Halal meals"))
    assert not finalized(await app.aget_state(CONFIG))


@pytest.mark.asyncio
async def test_L3b_control_unique_card_still_approves_when_others_are_duplicated(app, agents):
    await at_logistics(app, agents, DUPLICATED)

    await decide(app, {"type": "select", "selected_id": "svc-sim"})

    assert finalized(await app.aget_state(CONFIG))


@pytest.mark.asyncio
async def test_L4_position_id_is_not_offered_when_the_item_has_its_own_id(app, agents):
    await at_logistics(app, agents)                    # item 2 is shown as "Airport pickup"
    await assert_rejected_without_change(app, agents, _select(SimpleNamespace(graph=app), CONFIG, "option-2"))


@pytest.mark.parametrize("other_step_id", ["kl-1", "fl-1", "h-1"])
@pytest.mark.asyncio
async def test_L5_id_from_another_step_is_rejected(app, agents, other_step_id):
    await at_logistics(app, agents)
    await assert_rejected_without_change(app, agents, _select(SimpleNamespace(graph=app), CONFIG, other_step_id))


def test_L6_api_unknown_logistics_id_returns_an_error(api, agents):
    agents.logistics.response = LOGISTICS_ITEMS
    session = f"r3-logi-{uuid.uuid4().hex[:8]}"
    with TestClient(api) as client:
        api_send(client, session, REQUEST)
        api_send(client, session, select_json("kl-1"))
        assert api_send(client, session, select_json("fl-1"))[-1].data.planning_type == "travel_logistics"

        closing = api_send(client, session, select_json("no-such-item"))[-1]
        snapshot = state_of(client, session)

    assert closing.type == "error"
    assert GENERIC_ERROR not in closing.content           # a specific reason, not a crash message
    assert snapshot.next == ("finalize",)
    assert not finalized(snapshot)


# ---------------------------------------------------------------------------
# F. Redo
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("decision", [
    {"type": "redo", "target_node": "nonsense"},
    {"type": "redo"},
    {"type": "redo", "target_node": ["travel_dept"]},           # A-2: not hashable
    {"type": "redo", "target_node": {"node": "travel_dept"}},   # A-2: not hashable
])
@pytest.mark.asyncio
async def test_R1_R2_unknown_redo_target_never_restarts_medical(app, agents, decision):
    await at_travel(app)
    await assert_rejected_without_change(app, agents, decide(app, decision))
    assert agents.medical.calls == 1


@pytest.mark.parametrize("target", ["nonsense", ["travel_dept"], {"node": "travel_dept"}])
def test_R3_api_unknown_redo_target_returns_an_error(api, agents, target):
    session = f"r3-redo-{uuid.uuid4().hex[:8]}"
    with TestClient(api) as client:
        api_send(client, session, REQUEST)
        api_send(client, session, select_json("kl-1"))
        before = state_of(client, session).config["configurable"]["checkpoint_id"]
        events = api_send(client, session, json.dumps({"type": "redo", "target_node": target}))
        after = state_of(client, session).config["configurable"]["checkpoint_id"]

    assert agents.medical.calls == 1
    assert len(events) == 1
    assert events[0].type == "error"
    assert GENERIC_ERROR not in events[0].content     # the specific rejection, not a crash
    assert after == before


# ---------------------------------------------------------------------------
# G. O-1: logistics cards reach the frontend unchanged, and the backend derives
#    exactly the card IDs the frontend's toOptionCard() derives.
# The expected IDs below were recorded by running the real
# frontend/lib/planView.ts toOptionCard() in Node on these exact lists, so a
# change on either side shows up here.
# ---------------------------------------------------------------------------

AUDITED_SHAPES = [
    {"id": "svc-1", "name": "SIM"},                    # generic: id
    {"name": "Halal meals"},                           # generic: name
    {"title": "Food court"},                           # generic: title
    {"service_name": "Airport pickup"},                # generic: service_name
    {"description": "walk"},                           # generic: position fallback
    {"name": "   ", "title": "T"},                     # blank string skipped
    {"name": " Halal "},                               # kept as is, not trimmed
    {"id": 7, "name": "N"},                            # non-string id skipped (generic)
    {"id": "", "name": "N"},                           # empty id skipped -> duplicates "N"
    {"clinic_name": "KL Ortho", "name": "Physio session"},   # medical rule
    {"clinic_name": "KL Ortho"},                       # medical rule -> duplicates "KL Ortho"
    {"clinic_name": None, "name": "Physio"},           # medical rule, null -> fallback
    {"clinic_name": "X", "id": 5},                     # medical rule keeps the number 5
    {"segments": [], "name": "Shuttle bus"},           # flight rule: id only
    {"airline_names": "AirAsia", "title": "Transfer"}, # flight rule: id only
    {"cost_per_night": 50, "title": "Homestay"},       # hotel rule: id, name
    {"total_cost_estimate": 100, "name": "Serviced apt"},
    {"cost_per_night": 50, "service_name": "Night nurse"},
    {"estimate": {"amount": 40}, "coverage_summary": "basic", "provider_status": "ESTIMATE_ONLY"},
]
AUDITED_FRONTEND_IDS = ["svc-1", "Halal meals", "Food court", "Airport pickup", "option-5", "T", " Halal ",
                        "N", "N", "KL Ortho", "KL Ortho", "option-12", 5, "option-14", "option-15",
                        "option-16", "Serviced apt", "option-18", "option-19"]

EDGE_SHAPES = [
    {}, {"id": "", "clinic_name": ""}, {"id": 0, "name": "zero"}, {"id": "a", "segments": None},
    {"segments": [], "id": ""}, {"cost_per_night": None, "name": ""}, {"name": 5, "title": "t"},
    {"id": True, "clinic_name": "C"}, {"clinic_name": ["x"]}, {"id": [], "airline_names": "x"},
    {"id": "0", "clinic_name": "Z"}, {"clinic_name": "", "name": "N2"},
]
EDGE_FRONTEND_IDS = ["option-1", "option-2", "zero", "a", "option-5", "option-6", "t", True, ["x"], [],
                     "0", "option-12"]

ID_VECTORS = {
    "audited 19 shapes": (AUDITED_SHAPES, AUDITED_FRONTEND_IDS),
    "edge cases": (EDGE_SHAPES, EDGE_FRONTEND_IDS),
    "order B, unlabelled, A": ([{"title": "B"}, {"description": "no label"}, {"title": "A"}], ["B", "option-2", "A"]),
    "order A, B, unlabelled": ([{"title": "A"}, {"title": "B"}, {"description": "no label"}], ["A", "B", "option-3"]),
    "empty list": ([], []),
}


def raw_send(client, session, text, profile=DATED_API_PROFILE):
    """POST /chat/stream and return the SSE events as plain JSON (no model re-validation)."""
    body = {"session_id": session, "user_input": text, "session_state": {"user_profile": profile}}
    with client.stream("POST", "/chat/stream", json=body) as response:
        assert response.status_code == 200
        return [json.loads(l[6:]) for l in response.iter_lines() if l.startswith("data: ") and l != "data: [DONE]"]


def to_logistics_pause(client, session):
    raw_send(client, session, REQUEST)
    raw_send(client, session, select_json("kl-1"))
    pause = raw_send(client, session, select_json("fl-1"))[-1]
    assert pause["type"] == "interrupt" and pause["data"]["planning_type"] == "travel_logistics"
    return pause


@pytest.mark.parametrize("vector", list(ID_VECTORS))
def test_O1_backend_card_ids_equal_the_frontend_ids(vector):
    from ai_service.main import _logistics_card_ids
    items, frontend_ids = ID_VECTORS[vector]
    state = {"logistics_plan": TravelLogisticsOutput(additional_local_services_suggestions=items)}

    # json.dumps keeps types apart (5 vs "5", true vs 1, [] vs "").
    assert json.dumps(_logistics_card_ids(state)) == json.dumps(frontend_ids)


def test_O1_card_ids_follow_the_order_cards_are_shown():
    from ai_service.main import _logistics_card_ids
    state = {"logistics_plan": TravelLogisticsOutput(
        additional_local_services_suggestions=[{"description": "a"}],
        dietary_recommendations=[{"name": "Halal meals"}],
        leisure_activity_suggestions=[{"description": "b"}])}
    # services, then dietary, then leisure - the order of the payload; no sorting.
    assert _logistics_card_ids(state) == ["option-1", "Halal meals", "option-3"]


def test_O1_sse_payload_carries_the_logistics_items_unchanged(api, agents):
    agents.logistics.response = TravelLogisticsOutput(additional_local_services_suggestions=AUDITED_SHAPES)
    with TestClient(api) as client:
        pause = to_logistics_pause(client, f"r3-o1-{uuid.uuid4().hex[:8]}")

    sent = pause["data"]["output"]
    assert sent == AUDITED_SHAPES                                # every field survives, nothing added
    assert not any("treatment_name" in item for item in sent)    # not turned into MedicalPlanOption


@pytest.mark.parametrize("position", range(len(AUDITED_SHAPES)))
def test_O1_clicking_each_card_over_sse(api, agents, position):
    """Send exactly what the frontend sends for card <position>."""
    agents.logistics.response = TravelLogisticsOutput(additional_local_services_suggestions=AUDITED_SHAPES)
    card_id = AUDITED_FRONTEND_IDS[position]
    unique_string = isinstance(card_id, str) and AUDITED_FRONTEND_IDS.count(card_id) == 1
    session = f"r3-o1-{uuid.uuid4().hex[:8]}"
    with TestClient(api) as client:
        pause = to_logistics_pause(client, session)
        # The recorded frontend id is only valid if the card arrived exactly as recorded.
        assert pause["data"]["output"][position] == AUDITED_SHAPES[position]
        before = state_of(client, session).config["configurable"]["checkpoint_id"]
        closing = raw_send(client, session, json.dumps({"type": "select", "selected_id": card_id}))[-1]
        after = state_of(client, session)

    if unique_string:
        assert closing["type"] == "result" and closing["data"]["status"] == "plan_finalized"
    else:
        # Duplicated ("N", "KL Ortho") or not a string (5): rejected, nothing written.
        assert closing["type"] == "error"
        assert GENERIC_ERROR not in closing["content"]
        assert after.config["configurable"]["checkpoint_id"] == before
        assert after.next == ("finalize",)


@pytest.mark.asyncio
async def test_O1_empty_logistics_list_has_nothing_to_approve(app, agents):
    graph_input = start_with_needs()
    graph_input["user_input"] = REQUEST
    # A usable plan (OD-3, 2026-11-14: an empty TravelLogisticsOutput() is now a
    # failed logistics step) that still has no selectable logistics option.
    agents.logistics.response = TravelLogisticsOutput(dietary_recommendations=[{"name": "Halal food court"}])
    await at_travel(app, graph_input)
    await run(app, None)
    assert (await app.aget_state(CONFIG)).next == ("finalize",)
    await assert_rejected_without_change(app, agents, _select(SimpleNamespace(graph=app), CONFIG, "option-1"))


def test_O1_medical_and_travel_payloads_are_unchanged(api, agents):
    with TestClient(api) as client:
        session = f"r3-o1-{uuid.uuid4().hex[:8]}"
        medical = raw_send(client, session, REQUEST)[-1]["data"]["output"]
        travel = raw_send(client, session, select_json("kl-1"))[-1]["data"]["output"]

    assert medical[0]["id"] == "kl-1" and medical[0]["clinic_name"] == "KL Ortho Centre"
    assert "treatment_name" in medical[0]                        # still a full MedicalPlanOption
    assert [o["id"] for o in travel] == ["fl-1", "h-1"]
    assert travel[0]["airline_names"] == "AirAsia" and "segments" in travel[0]
    assert travel[1]["name"] == "Bukit Bintang Suites" and "cost_per_night" in travel[1]


# ---------------------------------------------------------------------------
# H. O-2: medical and travel choices are matched against the card ids the
#    frontend actually shows (toOptionCard on the sent payload), all at once.
# The FRONTEND_IDS below were recorded by running the real
# frontend/lib/planView.ts toOptionCard() on the SSE payload of each vector.
# ---------------------------------------------------------------------------

from ai_service.src.agentic.models.medical import MedicalPlanOption  # noqa: E402
from ai_service.src.agentic.models.common import MoneyRange  # noqa: E402
from ai_service.src.agentic.models.travel import (  # noqa: E402
    FlightOptionSummary, FlightSegmentSummary, TravelArrangementOutput)


def plan(plan_id, clinic, cost=3000):
    return MedicalPlanOption(id=plan_id, treatment_name="Knee", clinic_name=clinic, clinic_location="KL",
                             estimated_cost=MoneyRange(min=cost, max=cost), required_recovery_days=7)


def flight(flight_id):
    return FlightOptionSummary(
        id=flight_id, total_cost=Money(amount=250), duration="3h", airline_names="AirAsia",
        segments=[FlightSegmentSummary(departure_iata="CGK", arrival_iata="KUL", departure_time="2026-12-01T08:00",
                                       arrival_time="2026-12-01T11:00", duration="3h", carrier_code="AK", number="381")])


def hotel(hotel_id, name):
    return AccommodationOption(id=hotel_id, name=name, location="KL", country="Malaysia", city="KL",
                               cost_per_night=Money(amount=60))


# name: (options, recorded frontend card ids, {card number: expected result})
#   expected result: an int = position of the option that must be selected; "reject" = rejected
MEDICAL_VECTORS = {
    "M1 id vs clinic_name, second plan has no id": (
        [plan("KL Ortho", "Alpha Clinic"), plan(None, "KL Ortho", 3100)],
        ["KL Ortho", "KL Ortho"], {1: "reject", 2: "reject"}),
    "M2 id vs clinic_name, both have ids": (
        [plan("KL Ortho", "Alpha Clinic"), plan("kl-2", "KL Ortho", 3100)],
        ["KL Ortho", "kl-2"], {1: 1, 2: 2}),
    "M3 two plans without ids, same clinic": (
        [plan(None, "KL Ortho"), plan(None, "KL Ortho", 3100)],
        ["KL Ortho", "KL Ortho"], {1: "reject", 2: "reject"}),
    "M4 empty id falls back to clinic_name": (
        [plan("", "KL Ortho"), plan("kl-2", "Other")],
        ["KL Ortho", "kl-2"], {1: 1, 2: 2}),
}
TRAVEL_VECTORS = {
    "T1 hotel id vs other hotel's name, second hotel id empty": (
        [flight("fl-1")], [hotel("hotel-1", "Inn A"), hotel("", "hotel-1")],
        ["fl-1", "hotel-1", "hotel-1"], {2: "reject", 3: "reject"}),
    "T2 flight id equals a hotel's name, hotel has its own id": (
        [flight("x")], [hotel("h-1", "Inn"), hotel("h-9", "x")],
        ["x", "h-1", "h-9"], {1: 1, 3: 3}),
    "T3 flight id equals a hotel id": (
        [flight("dup")], [hotel("dup", "Inn")],
        ["dup", "dup"], {1: "reject", 2: "reject"}),
    "T4 two hotels with the same name, distinct ids": (
        [flight("fl-1")], [hotel("h-1", "Inn"), hotel("h-2", "Inn")],
        ["fl-1", "h-1", "h-2"], {2: 2, 3: 3}),
}
MEDICAL_CLICKS = [(name, card) for name, (_, _, expect) in MEDICAL_VECTORS.items() for card in expect]
TRAVEL_CLICKS = [(name, card) for name, (_, _, _, expect) in TRAVEL_VECTORS.items() for card in expect]


@pytest.mark.parametrize("name", list(MEDICAL_VECTORS))
def test_O2_medical_card_ids_equal_the_frontend_ids(name):
    from ai_service.main import _card_ids, _paused_payload
    options, frontend_ids, _ = MEDICAL_VECTORS[name]
    payload = _paused_payload("travel_dept", {"medical_plan_options": options})
    assert json.dumps(_card_ids(payload)) == json.dumps(frontend_ids)


@pytest.mark.parametrize("name", list(TRAVEL_VECTORS))
def test_O2_travel_card_ids_equal_the_frontend_ids(name):
    from ai_service.main import _card_ids, _paused_payload
    flights, hotels, frontend_ids, _ = TRAVEL_VECTORS[name]
    state = {"travel_options": TravelArrangementOutput(flight_suggestions=flights, accommodation_suggestions=hotels)}
    payload = _paused_payload("logistics_dept", state)
    assert json.dumps(_card_ids(payload)) == json.dumps(frontend_ids)


@pytest.mark.parametrize("name, card", MEDICAL_CLICKS)
@pytest.mark.asyncio
async def test_O2_medical_click(app, agents, name, card):
    options, frontend_ids, expect = MEDICAL_VECTORS[name]
    agents.medical.response = MedicalPlanningOutput(medical_plan_options=options)
    # P7-RM-24 (N-1): these plans state no cost currency and some have no id, so
    # against a budget the gate would rightly stop them as "currency unknown".
    # Card-id matching is under test here, not the budget: no budget is given.
    await run(app, start_dated(REQUEST, budget=None))
    assert (await app.aget_state(CONFIG)).next == ("travel_dept",)
    sent = frontend_ids[card - 1]

    if expect[card] == "reject":
        await assert_rejected_without_change(app, agents, _select(SimpleNamespace(graph=app), CONFIG, sent))
    else:
        await _select(SimpleNamespace(graph=app), CONFIG, sent)
        assert (await app.aget_state(CONFIG)).values["final_selected_medical_plan"] == options[expect[card] - 1]


@pytest.mark.parametrize("name, card", TRAVEL_CLICKS)
@pytest.mark.asyncio
async def test_O2_travel_click(app, agents, verified_pairs, name, card):
    flights, hotels, frontend_ids, expect = TRAVEL_VECTORS[name]
    agents.travel.response = TravelArrangementOutput(flight_suggestions=flights, accommodation_suggestions=hotels)
    await at_travel(app)
    before = (await app.aget_state(CONFIG)).values
    sent = frontend_ids[card - 1]

    if expect[card] == "reject":
        await assert_rejected_without_change(app, agents, _select(SimpleNamespace(graph=app), CONFIG, sent))
        return

    checks = len(verified_pairs)
    await decide(app, {"type": "select", "selected_id": sent})
    after = await app.aget_state(CONFIG)
    target = [*flights, *hotels][expect[card] - 1]
    if expect[card] <= len(flights):
        assert after.values["final_selected_flight"] == target
        assert after.values["final_selected_accommodation"] == before["final_selected_accommodation"]
    else:
        assert after.values["final_selected_accommodation"] == target
        assert after.values["final_selected_flight"] == before["final_selected_flight"]
    # R2-b unchanged: a different pair is re-verified and waits for approval again;
    # choosing the already verified pair approves it and the run moves on.
    pair = (after.values["final_selected_flight"].id, after.values["final_selected_accommodation"].id)
    changed = pair != (before["final_selected_flight"].id, before["final_selected_accommodation"].id)
    assert verified_pairs[checks:] == ([pair] if changed else [])
    assert after.next == (("logistics_dept",) if changed else ("finalize",))


API_CLICKS = [("M1 id vs clinic_name, second plan has no id", 2), ("M2 id vs clinic_name, both have ids", 2),
              ("T1 hotel id vs other hotel's name, second hotel id empty", 3),
              ("T2 flight id equals a hotel's name, hotel has its own id", 1)]


@pytest.mark.parametrize("name, card", API_CLICKS)
def test_O2_api_click_with_the_real_frontend_id(api, agents, name, card):
    session = f"r3-o2-{uuid.uuid4().hex[:8]}"
    profile = {**DATED_API_PROFILE, "estimatedBudget": 10000}
    if name in MEDICAL_VECTORS:
        # P7-RM-24 (N-1): these plans state no cost currency (and some have no
        # id), so against a budget they would rightly stop as "currency unknown".
        # Card-id matching is under test here, not the budget: no budget is given.
        profile["estimatedBudget"] = None
    with TestClient(api) as client:
        if name in MEDICAL_VECTORS:
            options, frontend_ids, expect = MEDICAL_VECTORS[name]
            agents.medical.response = MedicalPlanningOutput(medical_plan_options=options)
            pause = raw_send(client, session, REQUEST, profile)[-1]
        else:
            flights, hotels, frontend_ids, expect = TRAVEL_VECTORS[name]
            options = [*flights, *hotels]
            agents.travel.response = TravelArrangementOutput(flight_suggestions=flights, accommodation_suggestions=hotels)
            raw_send(client, session, REQUEST, profile)
            pause = raw_send(client, session, select_json("kl-1"), profile)[-1]
        # The recorded ids belong to exactly this payload.
        from ai_service.main import _frontend_card_id
        sent_ids = [_frontend_card_id(item, i) for i, item in enumerate(pause["data"]["output"], start=1)]
        assert sent_ids == frontend_ids
        before = state_of(client, session)

        closing = raw_send(client, session, select_json(frontend_ids[card - 1]), profile)[-1]
        after = state_of(client, session)

    if expect[card] == "reject":
        assert closing["type"] == "error" and GENERIC_ERROR not in closing["content"]
        assert after.config["configurable"]["checkpoint_id"] == before.config["configurable"]["checkpoint_id"]
    else:
        assert closing["type"] == "interrupt"
        target = options[expect[card] - 1]
        key = "final_selected_medical_plan" if name in MEDICAL_VECTORS else (
            "final_selected_flight" if isinstance(target, FlightOptionSummary) else "final_selected_accommodation")
        assert after.values[key] == target
