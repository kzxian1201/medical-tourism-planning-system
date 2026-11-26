# ai_service/test/agentic/test_w2_audit_gaps.py
"""Gaps found by the 2026-11-04 audit (R1), written before the fixes.

Same convention as test_w2_known_gaps.py: xfail(strict=True) while the gap
exists; a fix must remove its marker. Run as real failures with --runxfail.

Milestones refer to roadmap v2 (claude/w2-logistics-design-and-roadmap-v2.md):
R2 verifier, R3 approval input, R5 budget, R7 finalization.
"""
import json

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import HumanMessage
from pydantic import TypeAdapter

from ai_service.main import _prepare_stream_input
from ai_service.src.agentic.graph.workflow_state import status_of
from ai_service.src.agentic.models import NextStepRequest
from ai_service.src.agentic.models.api import StreamEvent
from ai_service.src.agentic.models.common import Money, ProposalStatus, WorkflowStatus
from ai_service.src.agentic.models.profile import UserProfile
from ai_service.src.agentic.models.verification import VerificationDecision
from p01_support import RECOVERY_PASS
from test_graph_flow import CONFIG, DATED_TRIP, agents, app, run, start, start_dated, travel_output  # noqa: F401  (fixtures)


def gap(task, why):
    return pytest.mark.xfail(strict=True, reason=f"{task}: {why}")


async def to_travel_check(app):
    """Run up to the point where travel and its verifier have finished."""
    await run(app, start_dated())
    await run(app, None)  # user approves the medical plan
    return await app.aget_state(CONFIG)


# ---------------------------------------------------------------------------
# R2: every verifier verdict must be honoured (audit E1)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_verifier_pass_lets_travel_continue(app, agents):
    # Control: with the real VerificationOutput, PASS must still go through.
    snapshot = await to_travel_check(app)

    assert agents.verifier.calls == 1
    assert snapshot.next == ("logistics_dept",)
    assert status_of(snapshot.values) == WorkflowStatus.ACTIVE


@pytest.mark.parametrize("decision", [
    VerificationDecision.REVISE,
    VerificationDecision.HUMAN_REVIEW,
])
@pytest.mark.asyncio
async def test_non_pass_verdict_stops_without_failing_the_plan(app, agents, decision):
    agents.verifier.decision = decision
    snapshot = await to_travel_check(app)
    state = snapshot.values

    # Stopped before logistics, flagged for review, and the verdict is kept.
    assert snapshot.next != ("logistics_dept",)
    assert status_of(state) == WorkflowStatus.NEEDS_REVIEW
    assert state.get("travel_verification") is not None
    assert state["travel_verification"].decision == decision
    # Needing changes or a review is not the same as "this plan is impossible".
    proposal = state.get("final_proposal")
    assert proposal is None or proposal.status not in (ProposalStatus.FAILED, ProposalStatus.PLAN_FINALIZED)


@pytest.mark.asyncio
async def test_block_verdict_fails_the_plan_with_its_reason(app, agents):
    agents.verifier.decision = VerificationDecision.BLOCK
    snapshot = await to_travel_check(app)
    state = snapshot.values

    assert snapshot.next == ()
    assert state["final_proposal"].status == ProposalStatus.FAILED
    assert "40 km" in state["workflow"].errors[-1].message


@pytest.mark.asyncio
async def test_unusable_verifier_output_is_incomplete_not_pass(app, agents):
    async def wrong_shape(**_):
        # What VerificationAgent.verify_plan raises when the model's structured
        # output doesn't parse.
        raise TypeError("Verification agent did not return VerificationOutput")
    agents.verifier.verify_plan = wrong_shape

    snapshot = await to_travel_check(app)
    state = snapshot.values

    assert snapshot.next != ("logistics_dept",)
    assert status_of(state) == WorkflowStatus.NEEDS_REVIEW
    assert state.get("travel_verification") is not None
    assert state["travel_verification"].decision.value == "incomplete"


# ---------------------------------------------------------------------------
# R3: free text while a choice is pending must not approve it (audit E2)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_free_text_while_paused_does_not_resume(app, agents):
    from types import SimpleNamespace
    server = SimpleNamespace(graph=app)
    await run(app, start())
    assert (await app.aget_state(CONFIG)).next == ("travel_dept",)

    request = NextStepRequest(user_input="can you tell me more about this hospital?", session_id="t1")
    graph_input = await _prepare_stream_input(server, CONFIG, request)
    # None means "resume the paused run", which is exactly what must not happen.
    assert graph_input is not None or (await app.aget_state(CONFIG)).next == ("travel_dept",)
    if graph_input is None:
        await run(app, None)

    snapshot = await app.aget_state(CONFIG)
    assert snapshot.next == ("travel_dept",)
    assert agents.travel.calls == 0


def test_api_free_text_never_finalizes_a_plan(monkeypatch, agents):
    from ai_service.main import app as api
    monkeypatch.setenv("GOCARE_RUN_REPORTS", "0")
    events = TypeAdapter(StreamEvent)

    def send(client, text):
        body = {"session_id": "r1-free-text", "user_input": text,
                "session_state": {"user_profile": {"originCity": "Jakarta", "departureDate": "2026-12-01"}}}
        with client.stream("POST", "/chat/stream", json=body) as r:
            lines = [l[6:] for l in r.iter_lines() if l.startswith("data: ") and l != "data: [DONE]"]
        return events.validate_python(json.loads(lines[-1]))

    with TestClient(api) as client:
        first = send(client, "I need a knee replacement in Malaysia")
        assert first.type == "interrupt" and first.data.planning_type == "medical_plans"
        replies = [send(client, t) for t in ("hmm, tell me more about the hospital", "ok thanks", "and?")]

    assert all(r.type != "result" for r in replies)
    assert all(r.type != "interrupt" or r.data.planning_type == "medical_plans" for r in replies)


# ---------------------------------------------------------------------------
# R5: budget facts the final plan gets wrong (audit E5, E6)
# ---------------------------------------------------------------------------

async def run_to_proposal(app, graph_input):
    await run(app, graph_input)
    for _ in range(3):
        await run(app, None)
    return (await app.aget_state(CONFIG)).values["final_proposal"]


# R5 closed by E-2 (Budget Lite): marker removed.
@pytest.mark.asyncio
async def test_trip_total_over_budget_is_reported(app, agents):
    # Medical 3,000 fits a 3,100 budget, the whole trip (about 4,510) does not.
    proposal = await run_to_proposal(app, start_dated(budget=3100))

    assert proposal.total_estimated_budget.amount > 3100   # precondition
    assert proposal.financial_summary.within_budget is False


# R5 closed by E-2 (Budget Lite): marker removed.
@pytest.mark.asyncio
async def test_unconvertible_currency_does_not_zero_the_total(app, agents):
    out = travel_output()
    out.accommodation_suggestions[0].cost_per_night = Money(amount=250, currency="MYR")
    agents.travel.response = out

    proposal = await run_to_proposal(app, start_dated(budget=5000))

    assert proposal.total_estimated_budget.amount > 0
    assert proposal.financial_summary.within_budget is None
    assert any("incomplete" in note.lower() for note in proposal.financial_summary.notes)


# ---------------------------------------------------------------------------
# R7: a failed logistics step must not be sent for approval (audit E7)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_failed_logistics_is_not_offered_for_approval(app, agents):
    agents.logistics.error = RuntimeError("logistics provider down")
    profile = UserProfile.from_legacy({
        "user_id": "u1", "originCity": "Jakarta", "departureDate": "2026-12-01",
        "estimatedBudget": 9000, "dietaryNeeds": ["Halal"],   # so logistics actually runs
        **DATED_TRIP,                                           # and travel verification passes (S6-B1)
    })
    await run(app, {"messages": [HumanMessage(content="knee replacement")], "user_input": "x",
                    "user_profile": profile})
    await run(app, None)   # approve medical
    nodes = [node for node, _ in await run(app, None)]   # approve travel -> logistics fails
    snapshot = await app.aget_state(CONFIG)

    assert agents.logistics.calls == 1            # precondition: logistics really ran
    assert snapshot.next != ("finalize",)
    assert "close_early" in nodes


# ---------------------------------------------------------------------------
# R2: what the user is offered after each verdict, and how redo behaves
# ---------------------------------------------------------------------------

def _api_after_travel(agents, monkeypatch, session):
    """Drive the real API: ask, pick the medical plan, return the closing event."""
    from ai_service.main import app as api
    monkeypatch.setenv("GOCARE_RUN_REPORTS", "0")
    events = TypeAdapter(StreamEvent)

    def send(client, text):
        body = {"session_id": session, "user_input": text,
                "session_state": {"user_profile": {"originCity": "Jakarta", "departureDate": "2026-12-01", **DATED_TRIP}}}
        with client.stream("POST", "/chat/stream", json=body) as r:
            lines = [l[6:] for l in r.iter_lines() if l.startswith("data: ") and l != "data: [DONE]"]
        return events.validate_python(json.loads(lines[-1]))

    with TestClient(api) as client:
        send(client, "I need a knee replacement in Malaysia")
        return send(client, json.dumps({"type": "select", "selected_id": "kl-1"}))


def test_api_revise_returns_to_travel_choice_with_reason(monkeypatch, agents):
    agents.verifier.decision = VerificationDecision.REVISE
    closing = _api_after_travel(agents, monkeypatch, "r2-revise")

    assert closing.type == "interrupt"
    assert closing.data.planning_type == "travel_arrangements"
    assert {o.id for o in closing.data.output} >= {"fl-1", "h-1"}
    assert "40 km" in (closing.data.message or "")


def test_api_human_review_stops_for_review(monkeypatch, agents):
    agents.verifier.decision = VerificationDecision.HUMAN_REVIEW
    closing = _api_after_travel(agents, monkeypatch, "r2-human-review")

    # A result, not a travel-choice interrupt: clicking "regenerate" is not a review.
    assert closing.type == "result"
    assert closing.data.status == ProposalStatus.NEEDS_REVIEW
    assert closing.data.human_approval_required is True
    assert any("40 km" in step for step in closing.data.next_steps)


def test_api_incomplete_offers_retry_not_approval(monkeypatch, agents):
    async def times_out(**_):
        raise TimeoutError("verifier model timed out")
    agents.verifier.verify_plan = times_out
    closing = _api_after_travel(agents, monkeypatch, "r2-incomplete")

    assert closing.type == "interrupt"
    assert closing.data.planning_type == "travel_arrangements"
    assert "verif" in (closing.data.message or "").lower()


@pytest.mark.asyncio
async def test_redo_after_revise_clears_travel_only_and_reverifies(app, agents):
    from types import SimpleNamespace
    from ai_service.main import _redo
    server = SimpleNamespace(graph=app)
    agents.verifier.decision = VerificationDecision.REVISE
    before = await to_travel_check(app)
    medical_plan = before.values["final_selected_medical_plan"]
    medical_ids = [o.id for o in before.values["medical_plan_options"]]
    assert before.values["travel_verification"].decision == VerificationDecision.REVISE

    agents.verifier.decision = VerificationDecision.PASS
    await _redo(server, CONFIG, "travel_dept", None)
    cleared = (await app.aget_state(CONFIG)).values

    # Old travel verdict, selections and travel-stage errors are gone ...
    assert cleared.get("travel_verification") is None
    assert cleared.get("final_selected_flight") is None
    assert cleared.get("final_selected_accommodation") is None
    assert not [e for e in cleared["workflow"].errors if e.stage.value.startswith("travel")]
    # ... but the medical stage is untouched.
    assert cleared["final_selected_medical_plan"] == medical_plan
    assert [o.id for o in cleared["medical_plan_options"]] == medical_ids

    await run(app, None)
    after = await app.aget_state(CONFIG)
    assert agents.verifier.calls == 2                       # verified again
    assert after.values["travel_verification"].decision == VerificationDecision.PASS
    assert after.next == ("logistics_dept",)


@pytest.mark.asyncio
async def test_picking_an_option_during_revise_is_rejected(app, agents):
    from types import SimpleNamespace
    from ai_service.main import _select
    agents.verifier.decision = VerificationDecision.REVISE
    before = await to_travel_check(app)

    # The flight/hotel shown with the REVISE note have not passed verification,
    # so choosing one must not move the plan on.
    with pytest.raises(ValueError):
        await _select(SimpleNamespace(graph=app), CONFIG, "fl-1")

    after = await app.aget_state(CONFIG)
    assert after.next == before.next
    assert after.values["final_selected_medical_plan"] == before.values["final_selected_medical_plan"]


@pytest.mark.asyncio
async def test_new_request_does_not_inherit_old_travel_verdict(app, agents):
    # Passes trivially before R2 (nothing stores the verdict); guards R2 from
    # carrying an old verdict into a new request on the same thread.
    agents.verifier.decision = VerificationDecision.REVISE
    await to_travel_check(app)

    agents.verifier.decision = VerificationDecision.PASS
    await run(app, start("Actually, I'd like a hip replacement instead"))
    assert (await app.aget_state(CONFIG)).values.get("travel_verification") is None


@pytest.mark.asyncio
async def test_retry_after_incomplete_reverifies_the_same_options(app, agents):
    from types import SimpleNamespace
    from ai_service.main import _redo

    async def times_out(**_):
        raise TimeoutError("verifier model timed out")
    real_verify = agents.verifier.verify_plan
    agents.verifier.verify_plan = times_out
    await to_travel_check(app)
    assert agents.travel.calls == 1

    agents.verifier.verify_plan = real_verify             # verifier is back
    await _redo(SimpleNamespace(graph=app), CONFIG, "travel_dept", None)
    await run(app, None)
    after = await app.aget_state(CONFIG)

    assert agents.travel.calls == 1                       # same options, not re-planned
    assert agents.verifier.calls == 1                     # the real verifier ran once now
    assert after.values["travel_verification"].decision == VerificationDecision.PASS
    assert after.next == ("logistics_dept",)


# ---------------------------------------------------------------------------
# R2 follow-up: unusable verifier output and missing verification data
# ---------------------------------------------------------------------------

def _malformed_outputs():
    from types import SimpleNamespace
    from ai_service.src.agentic.models.verification import VerificationOutput, VerificationVerdict
    return {
        "none": None,
        "namespace_without_verdict": SimpleNamespace(verdict=None),
        "output_with_null_verdict": VerificationOutput.model_construct(verdict=None),
        "output_with_dict_verdict": VerificationOutput.model_construct(verdict={"decision": "pass"}),
        "verdict_with_unknown_decision": VerificationOutput.model_construct(
            verdict=VerificationVerdict.model_construct(decision="approve", feedback="")),
        "plain_dict": {"verdict": {"decision": "pass"}},
        "plain_string": "PASS",
    }


@pytest.mark.parametrize("case", list(_malformed_outputs()))
@pytest.mark.asyncio
async def test_malformed_verifier_output_is_incomplete_and_stops(app, agents, case):
    bad = _malformed_outputs()[case]

    async def returns_bad(**_):
        return bad
    agents.verifier.verify_plan = returns_bad

    await run(app, start_dated())
    nodes = [node for node, _ in await run(app, None)]   # approve medical; must not raise
    snapshot = await app.aget_state(CONFIG)
    state = snapshot.values

    # The route actually taken: travel -> close_early -> output_guard.
    assert nodes == ["travel_dept", "close_early", "output_guard"]
    assert snapshot.next == ()
    assert status_of(state) == WorkflowStatus.NEEDS_REVIEW
    assert state["travel_verification"].decision == VerificationDecision.INCOMPLETE


@pytest.mark.asyncio
async def test_options_without_a_complete_selection_are_incomplete():
    # The planner produced flights and hotels, but the selection to verify is
    # missing. There is something that should have been checked, so this is
    # INCOMPLETE, not a silent END.
    from ai_service.src.agentic.graph.subgraphs.travel_subgraph import _run_verify_travel

    class MustNotBeCalled:
        async def verify_plan(self, **_):
            raise AssertionError("nothing complete to verify")

    state = {"travel_options": travel_output(), "final_selected_flight": None,
             "final_selected_accommodation": None, "workflow": None}
    command = await _run_verify_travel(state, MustNotBeCalled())

    assert command.update["travel_verification"].decision == VerificationDecision.INCOMPLETE
    assert command.update["workflow"].status == WorkflowStatus.NEEDS_REVIEW


@pytest.mark.asyncio
async def test_half_selected_plan_is_not_verified_as_a_pass():
    from ai_service.src.agentic.graph.subgraphs.travel_subgraph import _run_verify_travel
    from test_graph_flow import FakeVerifier
    out = travel_output()
    state = {"travel_options": out, "final_selected_flight": out.flight_suggestions[0],
             "final_selected_accommodation": None, "workflow": None}
    command = await _run_verify_travel(state, FakeVerifier())   # would say PASS

    assert command.update["travel_verification"].decision == VerificationDecision.INCOMPLETE


def test_travel_without_a_passing_verdict_never_routes_to_logistics():
    # Backstop in the parent graph: options exist and nothing marked the run as
    # stopped, but no PASS verdict was recorded.
    from ai_service.src.agentic.graph.graph import route_after_travel
    from ai_service.src.agentic.graph.workflow_state import update_workflow
    from ai_service.src.agentic.models.verification import VerificationVerdict

    out = travel_output()
    base = {"travel_options": out, **update_workflow({}, status=WorkflowStatus.ACTIVE),
            "final_selected_flight": out.flight_suggestions[0],
            "final_selected_accommodation": out.accommodation_suggestions[0]}
    pair = {"verified_flight_id": "fl-1", "verified_accommodation_id": "h-1"}   # R2-b: verdicts are bound to a pair
    assert route_after_travel({**base, "travel_verification": None}) == "close_early"
    # Look-alikes of PASS that were never validated must not get through.
    unvalidated = VerificationVerdict.model_construct(decision="pass", feedback="", **pair)
    assert route_after_travel({**base, "travel_verification": unvalidated}) == "close_early"
    assert route_after_travel({**base, "travel_verification": {"decision": "pass"}}) == "close_early"
    assert route_after_travel({**base, "travel_verification": "pass"}) == "close_early"
    for decision in VerificationDecision:
        expected = "logistics_dept" if decision == VerificationDecision.PASS else "close_early"
        # As stored by the system since P0-1: decision equals accepted_decision, and
        # since S6-B1 with the medical recovery check that ran before the verifier.
        verdict = VerificationVerdict(decision=decision, accepted_decision=decision, medical_recovery=RECOVERY_PASS, **pair)
        assert route_after_travel({**base, "travel_verification": verdict}) == expected, decision


@pytest.mark.asyncio
async def test_nothing_planned_keeps_the_missing_details_flow(app, agents):
    # When travel couldn't be planned at all (no origin), there is nothing to
    # verify: keep asking for the details instead of reporting a failed check.
    from ai_service.main import _early_stop_payload
    await run(app, start(origin=None))
    nodes = [node for node, _ in await run(app, None)]
    snapshot = await app.aget_state(CONFIG)
    state = snapshot.values

    # Went travel -> close_early -> output_guard, never logistics.
    assert nodes == ["travel_dept", "close_early", "output_guard"]
    assert snapshot.next == ()
    assert agents.verifier.calls == 0
    assert state.get("travel_verification") is None
    assert status_of(state) == WorkflowStatus.NEEDS_INPUT
    proposal = state["final_proposal"]
    assert proposal.status == ProposalStatus.DRAFT
    # The user is asked for the missing details, not told a check failed.
    assert proposal.next_steps == ["Tell us your departure city and preferred travel dates."]
    payload = _early_stop_payload(state, proposal)
    assert payload.planning_type == "travel_arrangements" and payload.output == []
    assert "departure city" in payload.message and "verif" not in payload.message.lower()
