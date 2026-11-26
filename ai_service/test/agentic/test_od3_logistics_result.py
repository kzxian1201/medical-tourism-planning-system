# ai_service/test/agentic/test_od3_logistics_result.py
"""OD-3 (owner decision 2026-11-14): required logistics with no usable result is never a success.

Through the real graph with scripted agents (no model call):
- required logistics returning None, an empty plan, a malformed dict, a
  non-success status or an error field ends FAILED at close_early, never at the
  finalize approval, and is not retried (deterministic, OD-4);
- an exception ends the same way (R7a);
- logistics that is not required is still skipped and still pauses before finalize;
- a valid plan still pauses before finalize;
- the travel step's Medical Recovery PASS never stands in for a logistics result.
"""
import pytest

from ai_service.src.agentic.graph.subgraphs.logistics_subgraph import unusable_logistics_result
from ai_service.src.agentic.models.common import OperationStatus, ProposalStatus, WorkflowStatus
from ai_service.src.agentic.models.logistics import TravelLogisticsOutput
from ai_service.src.agentic.models.verification import VerificationVerdict, is_pass_for
from test_graph_flow import CONFIG, agents, app, run, usable_logistics  # noqa: F401  (fixtures)
from test_r7a_logistics_routing import _logistics_start, _through_travel_approval

UNUSABLE = {
    "none": None,
    "empty plan": TravelLogisticsOutput(),
    "malformed dict": {"dietary_recommendations": "not a list"},
    "not a plan": "Halal food is available.",
    "status failed": TravelLogisticsOutput(status=OperationStatus.FAILED,
                                           dietary_recommendations=[{"name": "x"}]),
    "status partial": TravelLogisticsOutput(status=OperationStatus.PARTIAL,
                                            dietary_recommendations=[{"name": "x"}]),
    "error field": TravelLogisticsOutput(error="search failed", dietary_recommendations=[{"name": "x"}]),
}


@pytest.mark.parametrize("result", UNUSABLE.values(), ids=UNUSABLE.keys())
def test_OD3_1_unusable_results_are_named(result):
    assert unusable_logistics_result(result) is not None


@pytest.mark.parametrize("result", [usable_logistics(), usable_logistics().model_dump(),
                                    TravelLogisticsOutput(sim_card_assistance_info={"provider": "x"})])
def test_OD3_1b_a_plan_with_content_is_usable(result):
    assert unusable_logistics_result(result) is None


@pytest.mark.asyncio
@pytest.mark.parametrize("result", UNUSABLE.values(), ids=UNUSABLE.keys())
async def test_OD3_2_required_logistics_without_a_usable_result_ends_failed(app, agents, result):
    agents.logistics.response = result

    nodes = await _through_travel_approval(app, _logistics_start())
    snapshot = await app.aget_state(CONFIG)
    proposal = snapshot.values["final_proposal"]

    assert agents.logistics.calls == 1                              # ran once, not retried
    assert "close_early" in nodes and "finalize" not in nodes
    assert snapshot.next == ()                                      # nothing to approve
    assert proposal.status is ProposalStatus.FAILED
    assert "Logistics planning failed: the logistics planner" in proposal.disclaimer
    assert snapshot.values.get("logistics_plan") is None            # nothing stored as a plan
    assert snapshot.values["retry_ledger"]["logistics"].outcome == "failed"


@pytest.mark.asyncio
async def test_OD3_3_an_exception_ends_failed(app, agents):
    agents.logistics.error = RuntimeError("provider down")
    await _through_travel_approval(app, _logistics_start())
    snapshot = await app.aget_state(CONFIG)
    assert snapshot.next == () and snapshot.values["final_proposal"].status is ProposalStatus.FAILED


@pytest.mark.asyncio
async def test_OD3_4_logistics_that_is_not_required_is_still_skipped(app, agents):
    graph_input = _logistics_start()
    graph_input["user_profile"].preferences.dietary_needs = []
    agents.logistics.response = None                                # would fail if it ran

    await _through_travel_approval(app, graph_input)
    snapshot = await app.aget_state(CONFIG)

    assert agents.logistics.calls == 0
    assert snapshot.next == ("finalize",)
    assert "logistics" not in (snapshot.values.get("retry_ledger") or {})   # no attempt counted


@pytest.mark.asyncio
async def test_OD3_5_a_valid_plan_still_pauses_before_finalize(app, agents):
    await _through_travel_approval(app, _logistics_start())
    snapshot = await app.aget_state(CONFIG)
    assert snapshot.next == ("finalize",)
    assert snapshot.values["logistics_plan"] == usable_logistics()
    assert snapshot.values["retry_ledger"]["logistics"].outcome == "success"


@pytest.mark.asyncio
async def test_OD3_6_the_recovery_pass_is_not_a_logistics_result(app, agents):
    agents.logistics.response = TravelLogisticsOutput()

    await _through_travel_approval(app, _logistics_start())
    values = (await app.aget_state(CONFIG)).values
    verdict = VerificationVerdict.model_validate(values["travel_verification"])

    # The travel verdict (with its passing recovery check) still covers the
    # selected flight and hotel, yet the plan failed on logistics alone.
    assert is_pass_for(verdict, values["final_selected_flight"], values["final_selected_accommodation"])
    assert values["workflow"].status is WorkflowStatus.ERROR
    assert values["final_proposal"].status is ProposalStatus.FAILED
    assert "recovery" not in " ".join(values["final_proposal"].next_steps).lower()
