# ai_service/test/agentic/test_p01_reapproval_and_finalize.py
"""P0-1 (group R): approving an old session before finalize, and the finalize guard.

Approved design (2026-11-08):
- M5-B / K11: when the user approves the logistics step (the only API path into
  finalize: `_select` step "logistics") and the stored travel verdict has no
  accepted_decision (an old session), the travel pair is verified again first.
  If that is accepted as PASS, logistics runs again and the run pauses before
  finalize once more, so the user approves the new result. If it is not a PASS,
  nothing runs after the travel department: the run stops for review, keeping
  the medical and travel content.
- M5-A: finalize never produces PLAN_FINALIZED without a PASS accepted for the
  selected pair, whatever path reached it. It stops with NEEDS_REVIEW, keeps the
  plan content, does not change the stored verdict, and records `not_verified`.

The old session comes from p01_legacy_fixtures/legacy_reapproval_checkpoints.json,
written by the pre-P0-1 code (see generate_p01_reapproval_fixture.py). Unlike the
session in legacy_checkpoints.json it has a logistics card, so it can be approved.

Q1 (2026-11-11): only the structured select used here re-verifies; free text at the
same pause returns HOLD (test_p01_legacy_checkpoints.py::test_D6_...). Tests of
approved behaviour that is not implemented yet are strict xfail (Q7).
"""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from ai_service.main import HOLD, _prepare_stream_input
from ai_service.src.agentic.config import AppConfig
from ai_service.src.agentic.graph import graph as graph_module
from ai_service.src.agentic.graph.checkpointing import memory_checkpointer
from ai_service.src.agentic.graph.graph import make_finalize_node
from ai_service.src.agentic.graph.workflow_state import status_of
from ai_service.src.agentic.models.api import NextStepRequest
from ai_service.src.agentic.models.common import ProposalStatus, WorkflowStatus
from ai_service.src.agentic.models.logistics import TravelLogisticsOutput
from ai_service.src.agentic.models.medical_recovery import RecoveryOutcome
from ai_service.src.agentic.models.verification import ReasonCategory, VerificationDecision
from ai_service.src.agentic.tools.calculate_budget_tool import create_calculate_budget_tool

from p01_support import (
    BLOCK, PASS, field, plain, system_verdict, travel_state, with_recovery_pass,
)
from test_graph_flow import agents, medical_option  # noqa: F401  (fixture)
from test_p01_legacy_checkpoints import BASELINE_AI_SERVICE_TREE, BASELINE_COMMIT, decode
from test_r2b_verified_selection import start_with_needs

FIXTURE = json.loads((Path(__file__).parent / "p01_legacy_fixtures" / "legacy_reapproval_checkpoints.json")
                     .read_text(encoding="utf-8"))
THREAD = FIXTURE["threads"]["at_finalize_with_card"]
NEW_LOGISTICS = TravelLogisticsOutput(
    dietary_recommendations=[{"id": "diet-2", "name": "Halal food court next to the clinic"}])


def legacy_app():
    saver = memory_checkpointer()
    raw = decode(FIXTURE["saver"])
    for thread, namespaces in raw["storage"].items():
        for ns, checkpoints in namespaces.items():
            saver.storage[thread][ns].update(checkpoints)
    for key, writes in raw["writes"].items():
        saver.writes[key].update(writes)
    saver.blobs.update(raw["blobs"])
    return graph_module.create_main_graph(AppConfig.from_env(), checkpointer=saver, enable_interrupts=True)


def approve(config, card_id):
    return NextStepRequest(user_input=json.dumps({"type": "select", "selected_id": card_id}),
                           session_id=config["configurable"]["thread_id"])


async def run_api_step(app, config, request):
    graph_input = await _prepare_stream_input(SimpleNamespace(graph=app), config, request)
    assert graph_input is not HOLD
    nodes = []
    async for chunk in app.astream(graph_input, config, stream_mode="updates"):
        nodes.extend(node for node in chunk if node != "__interrupt__")
    return nodes, await app.aget_state(config)


def test_R0_fixture_comes_from_the_pre_p01_baseline():
    meta = FIXTURE["meta"]
    assert (meta["baseline_commit"], meta["baseline_ai_service_tree"]) == (BASELINE_COMMIT, BASELINE_AI_SERVICE_TREE)
    assert THREAD["next"] == ["finalize"]
    assert THREAD["travel_verification"]["decision"] == "pass"


# ---------------------------------------------------------------------------
# M5-B: approving an old session through the API
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_N4_approving_an_old_session_reverifies_reruns_logistics_and_pauses_again(agents):
    agents.logistics.response = NEW_LOGISTICS
    app = legacy_app()
    config = {"configurable": {"thread_id": THREAD["thread_id"], "max_retries": 1}}

    nodes, snapshot = await run_api_step(app, config, approve(config, THREAD["card_id"]))
    values = snapshot.values

    # S6-B1 D7 (approved 2026-11-11): this 045948d session has no return or treatment
    # date and its plan predates recovery attestation, so re-approval stops at the
    # medical recovery check (INCOMPLETE, evidence gap): the verifier is not called,
    # logistics does not run and the plan is never finalized. A new plan is the remedy.
    verdict = values["travel_verification"]
    assert agents.verifier.calls == 0
    assert agents.logistics.calls == 0 and "logistics_dept" not in nodes
    assert "close_early" in nodes and snapshot.next == ()
    assert plain(field(verdict, "accepted_decision")) == plain(VerificationDecision.INCOMPLETE)
    assert verdict.reason_category is ReasonCategory.EVIDENCE_GAP
    assert verdict.medical_recovery.outcome is RecoveryOutcome.INCOMPLETE
    assert values["final_proposal"].status != ProposalStatus.PLAN_FINALIZED
    assert values["final_selected_medical_plan"].id == "kl-1"


@pytest.mark.asyncio
async def test_N4b_old_session_that_fails_reverification_stops_for_review(agents):
    agents.verifier.decision = VerificationDecision.REVISE
    app = legacy_app()
    config = {"configurable": {"thread_id": THREAD["thread_id"], "max_retries": 1}}

    nodes, snapshot = await run_api_step(app, config, approve(config, THREAD["card_id"]))
    values = snapshot.values

    # S6-B1 D7 (approved 2026-11-11): this 045948d session has no return or treatment
    # date and its plan predates recovery attestation, so re-approval stops at the
    # medical recovery check (INCOMPLETE, evidence gap): the verifier is not called,
    # logistics does not run and the plan is never finalized. A new plan is the remedy.
    assert agents.verifier.calls == 0                                     # its REVISE is never reached
    assert agents.logistics.calls == 0 and "logistics_dept" not in nodes
    assert "close_early" in nodes and snapshot.next == ()
    assert status_of(values) == WorkflowStatus.NEEDS_REVIEW
    proposal = values["final_proposal"]
    assert proposal.status == ProposalStatus.NEEDS_REVIEW
    assert proposal.medical_plan.selected_plan.id == "kl-1"               # content kept
    assert plain(field(values["travel_verification"], "accepted_decision")) == plain(VerificationDecision.INCOMPLETE)


@pytest.mark.asyncio
async def test_N5_control_a_new_accepted_pass_is_approved_without_reverification(agents):
    agents.logistics.response = TravelLogisticsOutput(
        dietary_recommendations=[{"id": "diet-1", "name": "Halal restaurants near the hospital"}])
    app = graph_module.create_main_graph(AppConfig.from_env(), checkpointer=memory_checkpointer(),
                                         enable_interrupts=True)
    config = {"configurable": {"thread_id": "p01-new-session", "max_retries": 1}}
    for graph_input in (start_with_needs(), None, None):       # medical, travel, logistics approvals
        async for _ in app.astream(graph_input, config, stream_mode="updates"):
            pass
    assert (await app.aget_state(config)).next == ("finalize",)
    verifier_calls, logistics_calls = agents.verifier.calls, agents.logistics.calls

    nodes, snapshot = await run_api_step(app, config, approve(config, "diet-1"))

    assert agents.verifier.calls == verifier_calls and agents.logistics.calls == logistics_calls
    assert "finalize" in nodes
    assert snapshot.values["final_proposal"].status == ProposalStatus.PLAN_FINALIZED


# ---------------------------------------------------------------------------
# M5-A: the finalize guard
# ---------------------------------------------------------------------------

def finalize_state(verdict):
    state = travel_state(verdict=verdict)
    if verdict is None:
        state["travel_verification"] = None
    state["medical_plan_options"] = [medical_option()]
    state["final_selected_medical_plan"] = medical_option()
    state["logistics_plan"] = TravelLogisticsOutput()
    return state


GUARD_CASES = {
    "N6_old_pass_without_accepted_decision": lambda: system_verdict(decision=PASS),
    "N7_no_verdict": lambda: None,
    "N8_accepted_pass_for_another_hotel": lambda: with_recovery_pass(system_verdict(decision=PASS, proposed=PASS, accepted=PASS,
                                                                 hotel="h-2")),
    "N9_decision_pass_but_accepted_block": lambda: system_verdict(decision=PASS, proposed=PASS, accepted=BLOCK),
}


@pytest.mark.parametrize("case", list(GUARD_CASES))
@pytest.mark.asyncio
async def test_N6_to_N9_finalize_never_finalizes_without_an_accepted_pass(case):
    verdict = GUARD_CASES[case]()
    state = finalize_state(verdict)
    node = make_finalize_node(create_calculate_budget_tool(AppConfig.from_env()))

    update = await node(state)
    proposal = update["final_proposal"]

    assert proposal.status != ProposalStatus.PLAN_FINALIZED, "finalized without an accepted PASS for the pair"
    assert proposal.status == ProposalStatus.NEEDS_REVIEW
    assert proposal.human_approval_required is True
    assert proposal.medical_plan.selected_plan.id == "kl-1"                 # content kept
    assert proposal.flights.selected_flight.id == "fl-1"
    assert update["workflow"].status == WorkflowStatus.NEEDS_REVIEW
    assert any("not_verified" in error.message for error in update["workflow"].errors)
    assert update.get("travel_verification", verdict) is verdict            # the stored verdict is not rewritten


@pytest.mark.asyncio
async def test_N6c_control_finalize_with_an_accepted_pass_for_the_pair():
    state = finalize_state(with_recovery_pass(system_verdict(decision=PASS, proposed=PASS, accepted=PASS)))
    node = make_finalize_node(create_calculate_budget_tool(AppConfig.from_env()))
    update = await node(state)
    assert update["final_proposal"].status == ProposalStatus.PLAN_FINALIZED
