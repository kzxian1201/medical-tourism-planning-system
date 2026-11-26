# ai_service/test/agentic/test_e3_recovery_disclosure.py
"""E-3: the final proposal discloses the medical recovery check (Strict A).

The proposal carries the S6-B1 MedicalRecoveryCheck behind the travel verdict,
exactly as decided: PASS only with an actual treatment date and attested
required recovery days, available days = return date - treatment date, and any
missing evidence INCOMPLETE. Nothing here recomputes the check; these tests
pin that the right result reaches the proposal, and only for the selected plan.

Fixtures (test_graph_flow): departure 2026-12-01, the plan needs 7 recovery days.
"""
import json

import pytest

from ai_service.src.agentic.graph.checkpointing import make_serializer
from ai_service.src.agentic.graph.graph import _recovery_for_proposal
from ai_service.src.agentic.models.common import ProposalStatus
from ai_service.src.agentic.models.medical_recovery import MedicalRecoveryCheck, RecoveryOutcome, RecoveryRule
from ai_service.src.agentic.models.proposal import FinalProposal
from ai_service.src.agentic.models.verification import VerificationDecision, VerificationVerdict
from test_graph_flow import CONFIG, agents, app, medical_option, run, start  # noqa: F401


async def proposal_for(app, **profile_kw):
    """Run until the graph stops on its own (finalized, or stopped by recovery)."""
    await run(app, start(**profile_kw))
    for _ in range(3):
        if (await app.aget_state(CONFIG)).next == ():
            break
        await run(app, None)
    state = (await app.aget_state(CONFIG)).values
    return state["final_proposal"], state


def recovery(proposal) -> MedicalRecoveryCheck:
    assert isinstance(proposal.medical_recovery, MedicalRecoveryCheck)
    return proposal.medical_recovery


# ---------------------------------------------------------------------------
# 1. treatment date + required recovery days
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_a_passing_check_is_disclosed_with_its_basis(app, agents):
    proposal, _ = await proposal_for(app, returnDate="2026-12-20", treatmentDate="2026-12-03")
    check = recovery(proposal)

    assert proposal.status == ProposalStatus.PLAN_FINALIZED
    assert check.outcome is RecoveryOutcome.PASS and check.rule is RecoveryRule.RECOVERY_WINDOW_OK
    assert (check.departure_date, check.treatment_date, check.return_date) == ("2026-12-01", "2026-12-03", "2026-12-20")
    assert (check.required_days, check.available_days) == (7, 17)          # 20 Dec - 3 Dec
    assert check.medical_plan_id == "kl-1" and check.gaps == []


# ---------------------------------------------------------------------------
# 2-4. missing evidence is INCOMPLETE, never PASS
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_a_missing_treatment_date_is_incomplete(app, agents):
    proposal, _ = await proposal_for(app, returnDate="2026-12-20")
    check = recovery(proposal)

    assert check.outcome is RecoveryOutcome.INCOMPLETE
    assert check.rule is RecoveryRule.TREATMENT_DATE_MISSING and check.treatment_date is None
    assert any("treatment date" in gap for gap in check.gaps)
    assert check.available_days is None
    assert proposal.status != ProposalStatus.PLAN_FINALIZED


@pytest.mark.asyncio
async def test_missing_required_recovery_days_are_incomplete(app, agents):
    option = medical_option()
    option.required_recovery_days = None
    agents.medical.response.medical_plan_options = [option]
    proposal, _ = await proposal_for(app, returnDate="2026-12-20", treatmentDate="2026-12-03")
    check = recovery(proposal)

    assert check.outcome is RecoveryOutcome.INCOMPLETE
    assert RecoveryRule.RECOVERY_EVIDENCE_UNAVAILABLE in check.gap_rules and check.required_days is None
    assert proposal.status != ProposalStatus.PLAN_FINALIZED


@pytest.mark.asyncio
async def test_every_missing_piece_of_evidence_is_listed(app, agents):
    option = medical_option()
    option.required_recovery_days = None
    agents.medical.response.medical_plan_options = [option]
    proposal, _ = await proposal_for(app)                   # no return or treatment date either
    check = recovery(proposal)

    assert check.outcome is RecoveryOutcome.INCOMPLETE
    assert set(check.gap_rules) == {RecoveryRule.TREATMENT_DATE_MISSING, RecoveryRule.RETURN_DATE_MISSING,
                                    RecoveryRule.RECOVERY_EVIDENCE_UNAVAILABLE}
    assert len(check.gaps) == 3


# ---------------------------------------------------------------------------
# 5-7. the result follows the treatment, departure and return dates
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
@pytest.mark.parametrize("dates, outcome, rule, available", [
    # Treatment later: only 5 days left before return, although the trip is 19 days long
    # (the trip length is never used as the recovery period).
    ({"returnDate": "2026-12-20", "treatmentDate": "2026-12-15"}, RecoveryOutcome.BLOCK,
     RecoveryRule.RECOVERY_WINDOW_SHORT, 5),
    # Return earlier: 3 days after treatment.
    ({"returnDate": "2026-12-06", "treatmentDate": "2026-12-03"}, RecoveryOutcome.BLOCK,
     RecoveryRule.RECOVERY_WINDOW_SHORT, 3),
    # Return later: 22 days.
    ({"returnDate": "2026-12-25", "treatmentDate": "2026-12-03"}, RecoveryOutcome.PASS,
     RecoveryRule.RECOVERY_WINDOW_OK, 22),
    # Departure after the treatment date: the treatment is outside the trip.
    ({"departure": "2026-12-04", "returnDate": "2026-12-25", "treatmentDate": "2026-12-03"}, RecoveryOutcome.BLOCK,
     RecoveryRule.TREATMENT_OUTSIDE_TRIP, None),
])
async def test_the_disclosed_result_follows_the_dates(app, agents, dates, outcome, rule, available):
    proposal, _ = await proposal_for(app, **dates)
    check = recovery(proposal)

    assert (check.outcome, check.rule, check.available_days) == (outcome, rule, available)
    if outcome is RecoveryOutcome.PASS:
        assert proposal.status == ProposalStatus.PLAN_FINALIZED
    else:
        assert proposal.status != ProposalStatus.PLAN_FINALIZED


# ---------------------------------------------------------------------------
# 8-9. checkpoint round-trip and serialisation
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_the_disclosure_survives_checkpoints_and_serialisation(app, agents):
    proposal, _ = await proposal_for(app, returnDate="2026-12-20", treatmentDate="2026-12-03")
    # proposal was read back from the checkpointer; the output guard also rebuilt it from JSON.
    serde = make_serializer()
    assert serde.loads_typed(serde.dumps_typed(proposal)).medical_recovery == proposal.medical_recovery

    payload = json.loads(proposal.model_dump_json())
    assert payload["medical_recovery"]["outcome"] == "pass"
    assert payload["medical_recovery"]["available_days"] == 17
    assert FinalProposal.model_validate(payload).medical_recovery == proposal.medical_recovery


def test_a_proposal_saved_before_E3_still_loads():
    old = {"document_title": "t", "status": "plan_finalized", "disclaimer": ""}
    assert FinalProposal.model_validate(old).medical_recovery is None


# ---------------------------------------------------------------------------
# Which check is shown
# ---------------------------------------------------------------------------

def _check(plan_id="kl-1", outcome=RecoveryOutcome.PASS):
    return MedicalRecoveryCheck(outcome=outcome, rule=RecoveryRule.RECOVERY_WINDOW_OK, message="m",
                                medical_plan_id=plan_id, treatment_date="2026-12-03", required_days=7)


def _verdict(check):
    return VerificationVerdict(decision=VerificationDecision.PASS, medical_recovery=check)


@pytest.mark.parametrize("state, shown", [
    ({"travel_verification": _verdict(_check()), "final_selected_medical_plan": medical_option()}, True),
    # The plan selected now is not the one the check was made for.
    ({"travel_verification": _verdict(_check()), "final_selected_medical_plan": medical_option(plan_id="kl-2")}, False),
    ({"travel_verification": _verdict(_check(plan_id=None)), "final_selected_medical_plan": medical_option()}, False),
    # No check ran: no verdict, or a verdict stored before S6-B1.
    ({"final_selected_medical_plan": medical_option()}, False),
    ({"travel_verification": _verdict(None), "final_selected_medical_plan": medical_option()}, False),
    # The dict form main.py may store on resume.
    ({"travel_verification": _verdict(_check()).model_dump(mode="json"),
      "final_selected_medical_plan": medical_option().model_dump(mode="json")}, True),
])
def test_only_the_check_for_the_selected_plan_is_shown(state, shown):
    result = _recovery_for_proposal(state)
    assert (result is not None) is shown
    if shown:
        assert result.medical_plan_id == "kl-1"


@pytest.mark.asyncio
async def test_without_a_recovery_check_the_proposal_says_nothing(app, agents):
    proposal, _ = await proposal_for(app, budget=2000)       # stops at the medical step: travel never runs
    assert proposal.medical_recovery is None

    await run(app, start("I want to sell kidney for money"))
    assert (await app.aget_state(CONFIG)).values["final_proposal"].medical_recovery is None


@pytest.mark.asyncio
async def test_the_disclosed_check_is_the_one_that_gated_finalize(app, agents):
    # The proposal shows the same object the travel verdict holds (the one
    # is_pass_for used), not a fresh recomputation.
    proposal, state = await proposal_for(app, returnDate="2026-12-20", treatmentDate="2026-12-03")
    assert proposal.medical_recovery == state["travel_verification"].medical_recovery
