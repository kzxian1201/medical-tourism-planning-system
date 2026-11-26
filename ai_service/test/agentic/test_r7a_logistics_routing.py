# ai_service/test/agentic/test_r7a_logistics_routing.py
"""R7a: a failed logistics step is never offered for approval.

The requirement is the W2-0/R1 audit gap E7 (test_w2_audit_gaps.py::
test_failed_logistics_is_not_offered_for_approval, written before the fix as a
strict xfail; its marker came off with the fix). These tests pin down the rest
of the behaviour around it, through the real graph with scripted agents:

- R7a-1 a failed logistics step ends as a FAILED proposal at close_early, with
  the logistics error as its reason, never PLAN_FINALIZED;
- R7a-2 that FAILED proposal does not repeat a medical recovery message (S6-B1
  review F4: _failed_proposal is now reached with a full state whose travel
  verdict carries a passing recovery check);
- R7a-3 control: logistics that runs and succeeds still pauses before finalize;
- R7a-4 control: logistics that is skipped (no needs recorded) still pauses
  before finalize;
- R7a-5 routing unit: a stopped workflow goes to close_early even when the
  travel verdict would otherwise allow finalize (ERROR and BLOCKED).

Not covered here (R7b / L-series, not specified): what a partial or empty
logistics result means for the final plan, retrying logistics.
"""
import pytest
from langchain_core.messages import HumanMessage

from ai_service.src.agentic.graph import graph as graph_module
from ai_service.src.agentic.graph.workflow_state import update_workflow
from ai_service.src.agentic.models.common import ProposalStatus, WorkflowStatus
from ai_service.src.agentic.models.profile import UserProfile
from ai_service.src.agentic.models.workflow import WorkflowStage
from test_graph_flow import CONFIG, DATED_TRIP, agents, app, run  # noqa: F401  (fixtures)


def _logistics_start():
    """A dated request whose profile makes logistics actually run (a dietary need)."""
    profile = UserProfile.from_legacy({
        "user_id": "u1", "originCity": "Jakarta", "departureDate": "2026-12-01",
        "estimatedBudget": 9000, "dietaryNeeds": ["Halal"], **DATED_TRIP,
    })
    return {"messages": [HumanMessage(content="knee replacement")], "user_input": "x",
            "user_profile": profile}


async def _through_travel_approval(app, graph_input):
    await run(app, graph_input)        # pause before travel (medical choice)
    await run(app, None)               # approve medical -> travel, pause before logistics
    return [node for node, _ in await run(app, None)]   # approve travel -> logistics


@pytest.mark.asyncio
async def test_R7a_1_failed_logistics_ends_failed_with_its_reason(app, agents):
    agents.logistics.error = RuntimeError("logistics provider down")

    nodes = await _through_travel_approval(app, _logistics_start())
    snapshot = await app.aget_state(CONFIG)
    proposal = snapshot.values["final_proposal"]

    assert agents.logistics.calls == 1                       # precondition: it really ran
    assert "close_early" in nodes and "finalize" not in nodes
    assert snapshot.next == ()                               # nothing left to approve
    assert proposal.status is ProposalStatus.FAILED
    assert proposal.status is not ProposalStatus.PLAN_FINALIZED
    assert "Logistics planning failed: logistics provider down" in proposal.model_dump_json()


@pytest.mark.asyncio
async def test_R7a_2_failed_logistics_has_no_recovery_message(app, agents):
    agents.logistics.error = RuntimeError("logistics provider down")

    await _through_travel_approval(app, _logistics_start())
    proposal = (await app.aget_state(CONFIG)).values["final_proposal"]

    assert proposal.status is ProposalStatus.FAILED
    assert proposal.next_steps == ["Check the missing details and try again."]
    assert "recovery" not in " ".join(proposal.next_steps).lower()


@pytest.mark.asyncio
async def test_R7a_3_successful_logistics_still_pauses_before_finalize(app, agents):
    nodes = await _through_travel_approval(app, _logistics_start())

    assert agents.logistics.calls == 1
    assert "logistics_dept" in nodes and "close_early" not in nodes
    assert (await app.aget_state(CONFIG)).next == ("finalize",)


@pytest.mark.asyncio
async def test_R7a_4_skipped_logistics_still_pauses_before_finalize(app, agents):
    graph_input = _logistics_start()
    graph_input["user_profile"] = UserProfile.from_legacy({
        "user_id": "u1", "originCity": "Jakarta", "departureDate": "2026-12-01",
        "estimatedBudget": 9000, **DATED_TRIP,              # no dietary/accessibility needs
    })

    nodes = await _through_travel_approval(app, graph_input)

    assert agents.logistics.calls == 0                      # skipped, not failed
    assert "close_early" not in nodes
    assert (await app.aget_state(CONFIG)).next == ("finalize",)


@pytest.mark.parametrize("status", [WorkflowStatus.ERROR, WorkflowStatus.BLOCKED])
def test_R7a_5_stopped_workflow_routes_to_close_early(monkeypatch, status):
    # Even if the verification binding would allow finalize, a stopped workflow wins.
    monkeypatch.setattr(graph_module, "is_pass_for", lambda *args: True)
    state = update_workflow({}, stage=WorkflowStage.LOGISTICS_PLANNING, status=status)

    assert graph_module.route_after_logistics(state) == "close_early"


def test_R7a_5_active_workflow_with_accepted_pass_routes_to_finalize(monkeypatch):
    monkeypatch.setattr(graph_module, "is_pass_for", lambda *args: True)
    state = update_workflow({}, stage=WorkflowStage.LOGISTICS_PLANNING, status=WorkflowStatus.ACTIVE)

    assert graph_module.route_after_logistics(state) == "finalize"


# R7a review (2026-11-14) found that a logistics run that was needed but
# returned no structured result (e.g. the agent's model-call limit ending the
# run with no output) was recorded like a skipped run and still asked for
# approval. Fixed by owner decision OD-3 (2026-11-14); the strict-xfail marker
# came off with the fix. More OD-3 cases: test_od3_logistics_result.py.
@pytest.mark.asyncio
async def test_R7a_6_needed_logistics_with_no_result_is_not_offered_for_approval(app, agents):
    agents.logistics.response = None                         # ran, raised nothing, produced nothing

    nodes = await _through_travel_approval(app, _logistics_start())

    assert agents.logistics.calls == 1
    assert "close_early" in nodes and "finalize" not in nodes
    assert (await app.aget_state(CONFIG)).next == ()
