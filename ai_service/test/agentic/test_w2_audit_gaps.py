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
from test_graph_flow import CONFIG, agents, app, run, start, travel_output  # noqa: F401  (fixtures)


def gap(task, why):
    return pytest.mark.xfail(strict=True, reason=f"{task}: {why}")


async def to_travel_check(app):
    """Run up to the point where travel and its verifier have finished."""
    await run(app, start())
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
@gap("R2", "a non-PASS verdict raises on result.feedback, is swallowed, and travel moves on")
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


@gap("R2", "a BLOCK verdict is swallowed the same way and the plan is offered for approval")
@pytest.mark.asyncio
async def test_block_verdict_fails_the_plan_with_its_reason(app, agents):
    agents.verifier.decision = VerificationDecision.BLOCK
    snapshot = await to_travel_check(app)
    state = snapshot.values

    assert snapshot.next == ()
    assert state["final_proposal"].status == ProposalStatus.FAILED
    assert "40 km" in state["workflow"].errors[-1].message


@gap("R2", "verifier output that isn't a VerificationOutput is treated as a pass")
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

@gap("R3", "free text while paused is written to state and the graph resumes past the approval")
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


@gap("R3", "three chat messages walk through all three approvals to a finalized plan")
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


@gap("R5", "only the medical cost is compared with the budget; a 45% overrun on the trip total goes unreported")
@pytest.mark.asyncio
async def test_trip_total_over_budget_is_reported(app, agents):
    # Medical 3,000 fits a 3,100 budget, the whole trip (about 4,510) does not.
    proposal = await run_to_proposal(app, start(budget=3100))

    assert proposal.total_estimated_budget.amount > 3100   # precondition
    assert proposal.financial_summary.within_budget is False


@gap("R5", "one non-USD price turns the trip total into 0")
@pytest.mark.asyncio
async def test_unconvertible_currency_does_not_zero_the_total(app, agents):
    out = travel_output()
    out.accommodation_suggestions[0].cost_per_night = Money(amount=250, currency="MYR")
    agents.travel.response = out

    proposal = await run_to_proposal(app, start(budget=5000))

    assert proposal.total_estimated_budget.amount > 0
    assert proposal.financial_summary.within_budget is None
    assert any("incomplete" in note.lower() for note in proposal.financial_summary.notes)


# ---------------------------------------------------------------------------
# R7: a failed logistics step must not be sent for approval (audit E7)
# ---------------------------------------------------------------------------

@gap("R7", "logistics_dept -> finalize is unconditional, so a failed logistics step still asks for approval")
@pytest.mark.asyncio
async def test_failed_logistics_is_not_offered_for_approval(app, agents):
    agents.logistics.error = RuntimeError("logistics provider down")
    profile = UserProfile.from_legacy({
        "user_id": "u1", "originCity": "Jakarta", "departureDate": "2026-12-01",
        "estimatedBudget": 9000, "dietaryNeeds": ["Halal"],   # so logistics actually runs
    })
    await run(app, {"messages": [HumanMessage(content="knee replacement")], "user_input": "x",
                    "user_profile": profile})
    await run(app, None)   # approve medical
    nodes = [node for node, _ in await run(app, None)]   # approve travel -> logistics fails
    snapshot = await app.aget_state(CONFIG)

    assert agents.logistics.calls == 1            # precondition: logistics really ran
    assert snapshot.next != ("finalize",)
    assert "close_early" in nodes
