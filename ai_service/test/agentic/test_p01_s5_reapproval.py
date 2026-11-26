# ai_service/test/agentic/test_p01_s5_reapproval.py
"""P0-1 S5: focused checks around M5-A (finalize guard) and M5-B (old-session reapproval).

N4/N4b and N6-N9/D7 (test_p01_reapproval_and_finalize.py, test_p01_legacy_checkpoints.py)
hold the approved behaviour. These add what they leave open:
- the re-verification placeholder is a system INCOMPLETE with not_verified and its rule (E6);
- an invalid card at the logistics step of an old session still changes nothing;
- free text at that step still only holds (S1, Q1);
- a re-check that errors stops for review and never finalizes;
- after a successful re-verification the plan is finalized only by a new approval,
  and only because the new PASS is accepted for the pair (M5-A still applies).
"""
from types import SimpleNamespace

import pytest

from ai_service.main import (
    HOLD, REVIEW_PENDING, InvalidDecision, _closing_event, _early_stop_payload, _pending_step, _prepare_stream_input,
    _reverify_travel, _select,
)
from ai_service.src.agentic.graph.workflow_state import update_workflow
from ai_service.src.agentic.models.api import NextStepRequest
from ai_service.src.agentic.models.common import ProposalStatus, WorkflowStatus
from ai_service.src.agentic.models.proposal import FinalProposal
from ai_service.src.agentic.models.workflow import WorkflowStage
from ai_service.src.agentic.models.verification import ReasonCategory, TriggeredRule, VerificationDecision, is_pass_for

from p01_support import BLOCK, PASS, system_verdict, travel_state, with_recovery_pass
from test_graph_flow import agents, medical_option  # noqa: F401  (fixture)
from test_p01_legacy_checkpoints import restored_app, thread_config
from test_p01_reapproval_and_finalize import NEW_LOGISTICS, THREAD, approve, legacy_app, run_api_step


def _config():
    return {"configurable": {"thread_id": THREAD["thread_id"], "max_retries": 1}}


def _counts(agents):
    return agents.verifier.calls, agents.logistics.calls


@pytest.mark.asyncio
async def test_S5_reverification_placeholder_is_not_verified_with_its_rule(agents):
    app, config = legacy_app(), _config()
    await _reverify_travel(SimpleNamespace(graph=app), config, {})
    verdict = (await app.aget_state(config)).values["travel_verification"]

    assert verdict.decision is verdict.accepted_decision is VerificationDecision.INCOMPLETE
    assert verdict.reason_category is ReasonCategory.NOT_VERIFIED
    assert verdict.triggered_rules == [TriggeredRule.NOT_VERIFIED]


@pytest.mark.asyncio
async def test_S5_invalid_card_at_the_old_logistics_step_changes_nothing(agents):
    app, config = legacy_app(), _config()
    before = (await app.aget_state(config)).config["configurable"]["checkpoint_id"]

    with pytest.raises(InvalidDecision):
        await _prepare_stream_input(SimpleNamespace(graph=app), config, approve(config, "not-a-card"))

    assert (await app.aget_state(config)).config["configurable"]["checkpoint_id"] == before
    assert _counts(agents) == (0, 0)


@pytest.mark.asyncio
async def test_S5_free_text_at_the_old_logistics_step_still_only_holds(agents):
    app, config = legacy_app(), _config()
    before = (await app.aget_state(config)).config["configurable"]["checkpoint_id"]
    request = NextStepRequest(user_input="looks good, finish it", session_id=THREAD["thread_id"])

    assert await _prepare_stream_input(SimpleNamespace(graph=app), config, request) is HOLD
    assert (await app.aget_state(config)).config["configurable"]["checkpoint_id"] == before
    assert _counts(agents) == (0, 0)


@pytest.mark.asyncio
async def test_S5_old_session_whose_recheck_errors_stops_and_is_not_finalized(agents):
    async def down(**_):
        raise RuntimeError("provider down")
    agents.verifier.verify_plan = down
    app, config = legacy_app(), _config()

    nodes, snapshot = await run_api_step(app, config, approve(config, THREAD["card_id"]))
    values = snapshot.values

    # S6-B1 D7 (approved 2026-11-11): this 045948d session has no return or treatment
    # date and its plan predates recovery attestation, so re-approval stops at the
    # medical recovery check (INCOMPLETE, evidence gap): the verifier is not called,
    # logistics does not run and the plan is never finalized. A new plan is the remedy.
    assert agents.logistics.calls == 0 and "logistics_dept" not in nodes and "finalize" not in nodes
    assert snapshot.next == ()
    assert values["travel_verification"].reason_category is ReasonCategory.EVIDENCE_GAP   # never reached the verifier
    assert values["final_proposal"].status != ProposalStatus.PLAN_FINALIZED


@pytest.mark.asyncio
async def test_S5_reverified_old_session_finalizes_only_on_the_next_approval(agents):
    agents.logistics.response = NEW_LOGISTICS
    app, config = legacy_app(), _config()

    nodes, stopped = await run_api_step(app, config, approve(config, THREAD["card_id"]))
    # S6-B1 D7 (approved 2026-11-11): this 045948d session has no return or treatment
    # date and its plan predates recovery attestation, so re-approval stops at the
    # medical recovery check (INCOMPLETE, evidence gap): the verifier is not called,
    # logistics does not run and the plan is never finalized. A new plan is the remedy.
    values = stopped.values
    assert stopped.next == () and "finalize" not in nodes
    assert not is_pass_for(values["travel_verification"], values["final_selected_flight"],
                           values["final_selected_accommodation"])
    assert agents.verifier.calls == 0 and agents.logistics.calls == 0
    assert values["final_proposal"].status != ProposalStatus.PLAN_FINALIZED
    assert values["workflow"].status != WorkflowStatus.COMPLETED


# ---------------------------------------------------------------------------
# Follow-up: what the API shows after the finalize guard stops a run
# (_pending_travel_verdict, approved 2026-11-11). A verdict that is not an
# accepted PASS for the selected pair is a pending travel review; no verdict at
# all keeps today's presentation (decision: "unchanged").
# ---------------------------------------------------------------------------

OVER_BUDGET_TEXT = "The selected treatment is well above your budget."


def _stopped_for_review(verdict):
    """A run that stopped with NEEDS_REVIEW and a NEEDS_REVIEW proposal, as the finalize guard leaves it."""
    state = travel_state(verdict=verdict)
    if verdict is None:
        state.pop("travel_verification", None)
    state["medical_plan_options"] = [medical_option()]
    state["final_selected_medical_plan"] = medical_option()
    # P7-RM-24 (N-2): an over-budget stop is recognised by its budget_review
    # code, not by NEEDS_REVIEW alone, so the synthetic stop carries it as the
    # medical planner writes it.
    state.update(update_workflow(state, status=WorkflowStatus.NEEDS_REVIEW, stage=WorkflowStage.MEDICAL_PLANNING,
                                 error="over budget", recoverable=True, details={"code": "budget_review"}))
    proposal = FinalProposal(document_title="t", status=ProposalStatus.NEEDS_REVIEW, disclaimer="")
    return state, proposal


UNACCEPTED_VERDICTS = {
    "legacy_pass_without_accepted_decision": lambda: system_verdict(decision=PASS),
    "pass_with_accepted_block": lambda: system_verdict(decision=PASS, proposed=PASS, accepted=BLOCK),
    "accepted_pass_for_another_hotel": lambda: with_recovery_pass(system_verdict(decision=PASS, proposed=PASS, accepted=PASS, hotel="h-2")),
}


@pytest.mark.parametrize("case", list(UNACCEPTED_VERDICTS))
def test_S5_unaccepted_pass_is_presented_as_pending_travel_review(case):
    verdict = UNACCEPTED_VERDICTS[case]()
    state, proposal = _stopped_for_review(verdict)

    payload = _early_stop_payload(state, proposal)

    assert payload.planning_type == "travel_arrangements"
    assert "retry the verification" in payload.message.lower()
    assert "nothing has been approved" in payload.message.lower()
    assert "budget" not in payload.message.lower()
    assert {o.id for o in payload.output} >= {"fl-1", "h-1"}
    assert _pending_step(state, ()) == "travel_review"
    assert state["travel_verification"] is verdict                       # presentation only: nothing rewritten


def test_S5_no_verdict_keeps_the_existing_presentation():
    # Decision "unchanged": no travel verdict is not a pending travel review.
    state, proposal = _stopped_for_review(None)
    payload = _early_stop_payload(state, proposal)
    assert payload.planning_type == "medical_plans"
    assert payload.message == OVER_BUDGET_TEXT
    assert _pending_step(state, ()) == "over_budget"


def test_S5_control_accepted_pass_for_the_pair_keeps_the_over_budget_presentation():
    state, proposal = _stopped_for_review(with_recovery_pass(system_verdict(decision=PASS, proposed=PASS, accepted=PASS)))
    payload = _early_stop_payload(state, proposal)
    assert payload.planning_type == "medical_plans"
    assert payload.message == OVER_BUDGET_TEXT
    assert _pending_step(state, ()) == "over_budget"


@pytest.mark.asyncio
async def test_S5_old_pass_stopped_by_the_finalize_guard_asks_to_retry_the_check_through_the_api(agents):
    # The case that was misleading: an old session resumed straight into finalize (D7).
    app, config = restored_app(), thread_config("at_finalize")
    async for _ in app.astream(None, config, stream_mode="updates"):
        pass
    server = SimpleNamespace(graph=app)
    snapshot = await app.aget_state(config)
    assert snapshot.values["final_proposal"].status == ProposalStatus.NEEDS_REVIEW

    closing = await _closing_event(server, config)
    assert closing.type == "interrupt" and closing.data.planning_type == "travel_arrangements"
    assert "retry the verification" in closing.data.message.lower()
    assert _pending_step(snapshot.values, snapshot.next) == "travel_review"

    # Picking a card does not move the plan on: the check has to be retried first.
    before = snapshot.config["configurable"]["checkpoint_id"]
    with pytest.raises(InvalidDecision, match="retry the check"):
        await _select(server, config, "h-1")
    assert (await app.aget_state(config)).config["configurable"]["checkpoint_id"] == before
    assert REVIEW_PENDING.startswith("The travel options are waiting on review")
