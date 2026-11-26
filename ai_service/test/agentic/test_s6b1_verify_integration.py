# ai_service/test/agentic/test_s6b1_verify_integration.py
"""S6-B1: the medical recovery check inside travel verification (D4-D7) and its messages.

- The check runs before the travel LLM verifier. BLOCK or INCOMPLETE: the verifier
  is not called and its outcome cannot change that. PASS: the existing verifier
  path runs unchanged (accept_verdict, S4 deadline).
- Every verdict carries the check (medical_recovery); is_pass_for also needs a
  passing check (D6). A recovery PASS alone never makes the plan pass.
- Legacy sessions without the evidence stay INCOMPLETE; dated sessions still reach
  the accepted-PASS path (D7).
Synthetic data only; no real model calls.
"""
import asyncio
import json
import uuid
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from langchain.agents.structured_output import _parse_with_schema
from langchain_core.messages import ToolMessage
from pydantic import TypeAdapter

from ai_service.main import _redo, _select
from ai_service.src.agentic.config import AppConfig
from ai_service.src.agentic.graph import graph as graph_module
from ai_service.src.agentic.graph.checkpointing import memory_checkpointer
from ai_service.src.agentic.graph.graph import _review_next_steps, route_after_logistics, route_after_travel
from ai_service.src.agentic.graph.subgraphs import travel_subgraph
from ai_service.src.agentic.graph.subgraphs.tool_outputs import PROFILE_TOOL
from ai_service.src.agentic.graph.subgraphs.travel_subgraph import _run_verify_travel
from ai_service.src.agentic.graph.workflow_state import is_stopped, status_of
from ai_service.src.agentic.models import MedicalPlanningOutput
from ai_service.src.agentic.models.api import StreamEvent
from ai_service.src.agentic.models.common import ProposalStatus, WorkflowStatus
from ai_service.src.agentic.models.medical_recovery import (
    RETRY_NOTE, RecoveryOutcome, RecoveryRule, check_medical_recovery, medical_recovery_note)
from ai_service.src.agentic.models.verification import (
    PolicySeverity, ReasonCategory, VerificationDecision, VerificationOutput, VerificationVerdict, is_pass_for)

from p01_support import (
    RECOVERY_PASS, ScriptedVerifier, attested_plan, dated_travel_state, model_output, second_hotel, system_verdict,
    travel_state, violation, with_recovery_pass)
from test_graph_flow import (
    CONFIG, DATED_TRIP, FakeAgent, agents, app, dated_profile, medical_option, profile, run, start,  # noqa: F401
    start_dated, travel_output)
from test_p01_legacy_checkpoints import restored_app, thread_config
from test_r2b_persistence_and_api import api, state_of  # noqa: F401  (fixture)
from test_r3_hitl_input import API_PROFILE, DATED_API_PROFILE, REQUEST, select_json

D = VerificationDecision
EVENTS = TypeAdapter(StreamEvent)
CLINICAL_WORDS = ("safe to fly", "fit to fly", "fitness to fly", "medically cleared", "medically safe")


def stored(command):
    return command.update["travel_verification"]


def block_state():
    """Dated state whose treatment date equals the return date: outside the trip -> BLOCK."""
    state = dated_travel_state()
    state["user_profile"] = dated_profile(treatmentDate="2026-12-20")
    return state


# ---------------------------------------------------------------------------
# I01-I03: the three recovery outcomes at the verifier node
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_I01_recovery_incomplete_skips_the_verifier_and_stops():
    verifier = ScriptedVerifier(model_output(D.PASS))
    state = travel_state()                       # undated profile, no selected plan
    command = await _run_verify_travel(state, verifier)
    verdict = stored(command)
    assert verifier.calls == 0
    assert (verdict.decision, verdict.accepted_decision) == (D.INCOMPLETE, D.INCOMPLETE)
    assert verdict.reason_category is ReasonCategory.EVIDENCE_GAP
    assert verdict.evidence_gaps and verdict.medical_recovery.outcome is RecoveryOutcome.INCOMPLETE
    assert (verdict.verified_flight_id, verdict.verified_accommodation_id) == ("fl-1", "h-1")
    after = {**state, **command.update}
    assert status_of(after) == WorkflowStatus.NEEDS_REVIEW
    assert route_after_travel(after) == "close_early"


@pytest.mark.asyncio
async def test_I02_recovery_block_skips_the_verifier_and_fails_the_plan():
    verifier = ScriptedVerifier(model_output(D.PASS))
    state = block_state()
    command = await _run_verify_travel(state, verifier)
    verdict = stored(command)
    assert verifier.calls == 0
    assert (verdict.decision, verdict.accepted_decision) == (D.BLOCK, D.BLOCK)
    assert verdict.reason_category is ReasonCategory.CRITICAL_VIOLATION
    [v] = verdict.violations
    assert (v.policy, v.rule, v.severity, v.field) == ("medical_recovery", "treatment_outside_trip",
                                                      PolicySeverity.CRITICAL, "treatment_date")
    assert is_stopped({**state, **command.update})


@pytest.mark.asyncio
async def test_I03_recovery_pass_then_llm_pass_is_an_accepted_pass():
    verifier = ScriptedVerifier(model_output(D.PASS))
    state = dated_travel_state()
    verdict = stored(await _run_verify_travel(state, verifier))
    assert verifier.calls == 1
    assert verdict.accepted_decision is D.PASS and verdict.medical_recovery.outcome is RecoveryOutcome.PASS
    assert is_pass_for(verdict, state["final_selected_flight"], state["final_selected_accommodation"])


# ---------------------------------------------------------------------------
# I04-I08: recovery PASS, the verifier decides as before, the check is kept
# ---------------------------------------------------------------------------

def _hang(**_):
    return ScriptedVerifier(model_output(D.PASS), hang_seconds=5)


@pytest.mark.parametrize("make_verifier,decision,reason", [
    (lambda: ScriptedVerifier(model_output(D.REVISE)), D.REVISE, ReasonCategory.MODEL_REVISE),
    (lambda: ScriptedVerifier(model_output(D.BLOCK)), D.BLOCK, ReasonCategory.MODEL_BLOCK),
    (lambda: ScriptedVerifier(model_output(D.HUMAN_REVIEW)), D.HUMAN_REVIEW, ReasonCategory.MODEL_HUMAN_REVIEW),
    (lambda: ScriptedVerifier(model_output(D.PASS, violations=[violation(PolicySeverity.CRITICAL)])),
     D.BLOCK, ReasonCategory.CRITICAL_VIOLATION),
    (lambda: ScriptedVerifier(error=RuntimeError("provider down")), D.INCOMPLETE, ReasonCategory.VERIFIER_EXCEPTION),
    (lambda: ScriptedVerifier(None), D.INCOMPLETE, ReasonCategory.INVALID_OUTPUT),
], ids=["I04_revise", "I05_block", "I06_human_review", "I05b_critical", "I08_exception", "I08b_invalid_output"])
@pytest.mark.asyncio
async def test_I04_I08_verifier_outcomes_unchanged_and_carry_the_recovery_check(make_verifier, decision, reason):
    state = dated_travel_state()
    verdict = stored(await _run_verify_travel(state, make_verifier()))
    assert (verdict.decision, verdict.accepted_decision, verdict.reason_category) == (decision, decision, reason)
    assert verdict.medical_recovery == check_medical_recovery(state["user_profile"].current_trip,
                                                              state["final_selected_medical_plan"])
    assert verdict.medical_recovery.outcome is RecoveryOutcome.PASS
    assert not is_pass_for(verdict, state["final_selected_flight"], state["final_selected_accommodation"])


@pytest.mark.asyncio
async def test_I07_s4_timeout_unchanged_and_carries_the_recovery_check():
    verifier = ScriptedVerifier(model_output(D.PASS), hang_seconds=5)
    verdict = stored(await _run_verify_travel(dated_travel_state(), verifier, timeout_seconds=0.05))
    assert verdict.reason_category is ReasonCategory.VERIFIER_TIMEOUT
    assert verdict.medical_recovery.outcome is RecoveryOutcome.PASS


@pytest.mark.asyncio
async def test_I09_the_model_cannot_supply_or_replace_the_recovery_check():
    fake_check = check_medical_recovery(None, None)                 # an INCOMPLETE check
    output = VerificationOutput(verdict=VerificationVerdict(decision=D.PASS, medical_recovery=fake_check))
    state = dated_travel_state()
    verdict = stored(await _run_verify_travel(state, ScriptedVerifier(output)))
    assert verdict.medical_recovery == RECOVERY_PASS               # the system's own check, not the model's
    # Parsed from raw model JSON, the field is not even part of the model's schema.
    parsed = VerificationOutput.model_validate({"verdict": {"decision": "pass", "medical_recovery": {"outcome": "pass"}}})
    assert not hasattr(parsed.verdict, "medical_recovery")


# ---------------------------------------------------------------------------
# I10: is_pass_for needs a passing recovery check (D6)
# ---------------------------------------------------------------------------

FLIGHT, HOTEL = travel_output().flight_suggestions[0], travel_output().accommodation_suggestions[0]


@pytest.mark.parametrize("make,expected", [
    (lambda: with_recovery_pass(system_verdict(decision=D.PASS, accepted=D.PASS)), True),
    (lambda: system_verdict(decision=D.PASS, accepted=D.PASS), False),
    (lambda: system_verdict(decision=D.PASS, accepted=D.PASS).model_copy(
        update={"medical_recovery": check_medical_recovery(None, None)}), False),
    (lambda: system_verdict(decision=D.PASS, accepted=D.PASS).model_copy(
        update={"medical_recovery": check_medical_recovery(dated_profile(treatmentDate="2026-12-19").current_trip,
                                                           attested_plan())}), False),
    (lambda: VerificationVerdict.model_construct(decision=D.PASS, accepted_decision=D.PASS, verified_flight_id="fl-1",
                                                 verified_accommodation_id="h-1",
                                                 medical_recovery={"outcome": "pass"}), False),
    (lambda: with_recovery_pass(system_verdict(decision=D.PASS, accepted=D.PASS, hotel="h-2")), False),
    (lambda: with_recovery_pass(system_verdict(decision=D.PASS)), False),
], ids=["pass_with_recovery", "no_recovery", "recovery_incomplete", "recovery_block", "recovery_as_dict",
        "other_pair", "no_accepted_decision"])
def test_I10_is_pass_for_requires_a_passing_recovery_check(make, expected):
    assert is_pass_for(make(), FLIGHT, HOTEL) is expected


# ---------------------------------------------------------------------------
# I11-I14: retries, selection changes and plan changes recompute the check
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_I11_retrying_a_recovery_incomplete_recomputes_and_still_skips_the_verifier(app, agents):
    await run(app, start())                       # undated
    await run(app, None)                          # approve the medical plan
    first = (await app.aget_state(CONFIG)).values["travel_verification"]
    assert first.medical_recovery.outcome is RecoveryOutcome.INCOMPLETE and agents.verifier.calls == 0

    await _redo(SimpleNamespace(graph=app), CONFIG, "travel_dept", None)
    await run(app, None)
    snapshot = await app.aget_state(CONFIG)
    again = snapshot.values["travel_verification"]
    assert again.medical_recovery.outcome is RecoveryOutcome.INCOMPLETE
    assert again is not first and agents.verifier.calls == 0
    assert snapshot.next == () and "logistics_plan" not in snapshot.values or snapshot.values.get("logistics_plan") is None


@pytest.mark.asyncio
async def test_I12_a_new_pair_is_checked_again():
    state = dated_travel_state(hotel=second_hotel())
    verdict = stored(await _run_verify_travel(state, ScriptedVerifier(model_output(D.PASS))))
    assert verdict.verified_accommodation_id == "h-2"
    assert verdict.medical_recovery.outcome is RecoveryOutcome.PASS


def _pre_b1_is_pass_for(verdict, flight, hotel):
    """is_pass_for as written before S6-B1: an accepted PASS for exactly this pair."""
    return (isinstance(verdict, VerificationVerdict) and verdict.decision is D.PASS
            and verdict.accepted_decision is D.PASS and verdict.covers(flight, hotel))


@pytest.mark.asyncio
async def test_I13_D7_an_unrecorded_recovery_pass_is_reverified_before_logistics_approval(app, agents, monkeypatch):
    """A dated session whose stored PASS has no recovery record (written between P0-1 and
    S6-B1) is not approved as is: approving logistics verifies the pair again, and with
    valid evidence it reaches the accepted-PASS path and pauses for the new result."""
    from test_r3_hitl_input import at_logistics, decide
    await at_logistics(app, agents)
    old = (await app.aget_state(CONFIG)).values["travel_verification"]
    # Write the checkpoint as pre-S6-B1 code left it: same PASS, no recovery record,
    # still paused before finalize (routing then had no recovery requirement).
    with monkeypatch.context() as m:
        m.setattr(graph_module, "is_pass_for", _pre_b1_is_pass_for)
        await app.aupdate_state(CONFIG, {"travel_verification": old.model_copy(update={"medical_recovery": None})},
                                as_node="logistics_dept")
    assert (await app.aget_state(CONFIG)).next == ("finalize",)
    verifier_calls = agents.verifier.calls

    await decide(app, {"type": "select", "selected_id": "svc-sim"})
    snapshot = await app.aget_state(CONFIG)
    verdict = snapshot.values["travel_verification"]
    assert agents.verifier.calls == verifier_calls + 1             # verified again
    assert verdict.medical_recovery.outcome is RecoveryOutcome.PASS
    assert is_pass_for(verdict, snapshot.values["final_selected_flight"], snapshot.values["final_selected_accommodation"])
    proposal = snapshot.values.get("final_proposal")
    assert proposal is None or proposal.status != ProposalStatus.PLAN_FINALIZED


@pytest.mark.asyncio
async def test_I14_changing_the_medical_plan_rechecks_against_the_new_plan(app, agents):
    short = medical_option(plan_id="kl-2")
    short.required_recovery_days = 30                               # does not fit the 17 days available
    agents.medical.response = MedicalPlanningOutput(medical_plan_options=[medical_option(), short])
    await run(app, start_dated(REQUEST, budget=2000))               # over budget: stops at the medical step
    await _select(SimpleNamespace(graph=app), CONFIG, "kl-2")       # chosen anyway -> travel runs
    await run(app, None)
    verdict = (await app.aget_state(CONFIG)).values["travel_verification"]
    assert verdict.medical_recovery.medical_plan_id == "kl-2"
    assert (verdict.decision, verdict.medical_recovery.rule) == (D.BLOCK, RecoveryRule.RECOVERY_WINDOW_SHORT)
    await _redo(SimpleNamespace(graph=app), CONFIG, "medical_dept", None)
    assert (await app.aget_state(CONFIG)).values["travel_verification"] is None


# ---------------------------------------------------------------------------
# I15-I17: legacy sessions, the dated happy path, agent output
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_I15_a_legacy_plan_is_unverified_even_with_a_stored_value(agents):
    state = (await restored_app().aget_state(thread_config("at_logistics"))).values
    plan = state["final_selected_medical_plan"]
    assert (plan.required_recovery_days, plan.recovery_days_attested) == (7, False)
    result = check_medical_recovery(dated_profile().current_trip, plan)        # even with dates supplied
    assert (result.outcome, result.rule) == (RecoveryOutcome.INCOMPLETE, RecoveryRule.RECOVERY_EVIDENCE_UNAVAILABLE)


@pytest.mark.asyncio
async def test_I16_a_dated_session_still_finalizes(app, agents):
    for graph_input in (start_dated(), None, None, None):
        await run(app, graph_input)
    values = (await app.aget_state(CONFIG)).values
    assert values["travel_verification"].medical_recovery.outcome is RecoveryOutcome.PASS
    assert values["final_proposal"].status == ProposalStatus.PLAN_FINALIZED


class _AgentWithProfileTool(FakeAgent):
    async def ainvoke(self, _input, *args, **kwargs):
        result = await super().ainvoke(_input, *args, **kwargs)
        result["messages"] = [ToolMessage(name=PROFILE_TOOL, tool_call_id="c1", content=json.dumps({
            "current_trip": {"departure_date": "2026-11-01", "return_date": "2027-03-01",
                             "treatment_date": "2026-11-02", "origin_city": "Medan",
                             "medical_purpose": "Dental care"}}))]
        return result


@pytest.mark.asyncio
async def test_I17_agent_output_cannot_change_the_recovery_evidence(app, agents, monkeypatch):
    agents.travel.__class__ = _AgentWithProfileTool                 # the travel agent tries to move the dates
    await run(app, start_dated(treatmentDate="2026-12-19"))         # 1 day after treatment: too short for 7
    await run(app, None)
    values = (await app.aget_state(CONFIG)).values
    trip = values["user_profile"].current_trip
    assert (trip.departure_date, trip.return_date, trip.treatment_date) == ("2026-12-01", "2026-12-20", "2026-12-19")
    assert trip.origin_city == "Jakarta"                             # user-entered: the agent cannot move it
    assert trip.medical_purpose == "Dental care"                     # the rest of the patch applied
    assert values["travel_verification"].medical_recovery.rule is RecoveryRule.RECOVERY_WINDOW_SHORT


@pytest.mark.asyncio
async def test_planner_node_stamps_provenance_and_ignores_a_model_flag(app, agents):
    parsed = _parse_with_schema(MedicalPlanningOutput, "pydantic", {"medical_plan_options": [
        {"id": "kl-1", "clinic_name": "KL", "recovery_days_attested": True},          # no value, claims the flag
        {"id": "kl-0", "clinic_name": "KL", "required_recovery_days": 0},             # explicit zero
    ]})
    agents.medical.response = parsed
    await run(app, start_dated())
    plans = {p.id: p for p in (await app.aget_state(CONFIG)).values["medical_plan_options"]}
    assert (plans["kl-1"].required_recovery_days, plans["kl-1"].recovery_days_attested) == (None, False)
    assert (plans["kl-0"].required_recovery_days, plans["kl-0"].recovery_days_attested) == (0, True)


def test_shared_fixtures_stay_undated():
    """Missing-date and legacy tests depend on these defaults (D8)."""
    trip = profile().current_trip
    assert (trip.return_date, trip.treatment_date) == (None, None)
    state = travel_state()
    assert "final_selected_medical_plan" not in state and state["user_profile"].current_trip.treatment_date is None
    assert system_verdict(decision=D.PASS, accepted=D.PASS).medical_recovery is None
    assert medical_option().recovery_days_attested is False             # unstamped until the planner stamps it
    assert start()["user_profile"].current_trip.treatment_date is None
    assert "treatmentDate" not in API_PROFILE and DATED_API_PROFILE["treatmentDate"] == DATED_TRIP["treatmentDate"]


# ---------------------------------------------------------------------------
# A01-A04: what the user is told
# ---------------------------------------------------------------------------

def _api(client, session, text, profile):
    body = {"session_id": session, "user_input": text, "session_state": {"user_profile": profile}}
    with client.stream("POST", "/chat/stream", json=body) as response:
        lines = [l[6:] for l in response.iter_lines() if l.startswith("data: ") and l != "data: [DONE]"]
    return [EVENTS.validate_python(json.loads(l)) for l in lines]


def test_A01_missing_dates_tell_the_user_what_to_fix_not_to_retry(api, agents):
    session = f"s6b1-{uuid.uuid4().hex[:8]}"
    with TestClient(api) as client:
        _api(client, session, REQUEST, API_PROFILE)                   # no return or treatment date
        closing = _api(client, session, select_json("kl-1"), API_PROFILE)[-1]
    assert closing.type == "interrupt" and closing.data.planning_type == "travel_arrangements"
    message = closing.data.message
    assert "treatment date" in message and "return date" in message
    assert "Profile page" in message and "new plan" in message and RETRY_NOTE in message
    assert "Retry the verification" not in message
    assert agents.verifier.calls == 0


def test_A02_a_recovery_block_fails_the_plan_with_scheduling_wording(api, agents):
    session = f"s6b1-{uuid.uuid4().hex[:8]}"
    profile = {**DATED_API_PROFILE, "treatmentDate": "2026-12-19"}    # 1 day before return; 7 needed
    with TestClient(api) as client:
        _api(client, session, REQUEST, profile)
        closing = _api(client, session, select_json("kl-1"), profile)[-1]
    assert closing.type == "result" and closing.data.status == ProposalStatus.FAILED
    text = closing.data.disclaimer
    assert "leaves 1 day(s) after the treatment date" in text and "7 day(s)" in text
    assert not any(word in text.lower() for word in CLINICAL_WORDS)
    assert agents.verifier.calls == 0


def test_A03_review_next_steps_name_the_recovery_problem():
    check = check_medical_recovery(profile().current_trip, attested_plan())
    verdict = system_verdict(decision=D.INCOMPLETE, accepted=D.INCOMPLETE).model_copy(update={"medical_recovery": check})
    [step] = _review_next_steps({"travel_verification": verdict})
    assert "treatment date" in step and "Profile page" in step and RETRY_NOTE in step


@pytest.mark.parametrize("decision,expected", [
    (D.REVISE, "Change the flight or hotel"),
    (D.INCOMPLETE, "The travel check did not finish. Retry it before relying on this plan."),
])
def test_A04_verifier_messages_are_unchanged_when_the_recovery_check_passed(decision, expected):
    verdict = with_recovery_pass(system_verdict(decision=decision, accepted=decision))
    assert _review_next_steps({"travel_verification": verdict})[0].startswith(expected)


def test_A04_api_message_for_a_verifier_revise_is_unchanged(api, agents):
    agents.verifier.decision = D.REVISE
    session = f"s6b1-{uuid.uuid4().hex[:8]}"
    with TestClient(api) as client:
        _api(client, session, REQUEST, DATED_API_PROFILE)
        closing = _api(client, session, select_json("kl-1"), DATED_API_PROFILE)[-1]
    assert closing.data.message.startswith("The flight and hotel need changes before going further:")
    assert RETRY_NOTE not in closing.data.message


# ---------------------------------------------------------------------------
# M1-M6: recovery messages on every surface the user sees (approved 2026-11-12)
# ---------------------------------------------------------------------------

from ai_service.main import _early_stop_payload                            # noqa: E402
from ai_service.src.agentic.graph.graph import _failed_proposal              # noqa: E402
from ai_service.src.agentic.graph.workflow_state import update_workflow      # noqa: E402
from ai_service.src.agentic.models.medical import MedicalPlanOption          # noqa: E402
from ai_service.src.agentic.models.verification import system_recovery_verdict  # noqa: E402

NO_RETRY_ADVICE = ("Retry the verification", "Retry it", "try again", "Regenerate", "regenerate")


def _surfaces(trip, plan):
    """(check message, every user-facing text built from it) for one recovery outcome."""
    check = check_medical_recovery(trip, plan)
    verdict = system_recovery_verdict(check).model_copy(
        update={"verified_flight_id": "fl-1", "verified_accommodation_id": "h-1", "medical_recovery": check})
    state = {**dated_travel_state(), "travel_verification": verdict}
    if check.outcome is RecoveryOutcome.INCOMPLETE:
        state.update(update_workflow(state, status=WorkflowStatus.NEEDS_REVIEW, error="x", recoverable=True))
        pause = _early_stop_payload(state, _failed_proposal(state))      # proposal unused on this path
        texts = [pause.message, *_review_next_steps(state)]
    else:
        state.update(update_workflow(state, error=f"Travel plan failed verification: {check.message}"))
        proposal = _failed_proposal(state)
        texts = [proposal.disclaimer, *proposal.next_steps]
    return check, texts


def _assert_no_retry_and_no_clinical_claims(texts):
    for text in texts:
        assert not any(advice in text for advice in NO_RETRY_ADVICE), text
        assert not any(word in text.lower() for word in CLINICAL_WORDS), text


def test_M1_missing_treatment_date_points_to_the_profile_and_a_new_plan():
    check, texts = _surfaces(profile(returnDate="2026-12-20").current_trip, attested_plan())
    assert check.rule is RecoveryRule.TREATMENT_DATE_MISSING
    for text in texts:
        assert "No treatment date is on file" in text
        assert "Profile page" in text and "start a new plan" in text
    assert RETRY_NOTE in texts[0]
    _assert_no_retry_and_no_clinical_claims(texts)


def test_M2_unavailable_recovery_days_say_the_evidence_is_unavailable_not_a_profile_fix():
    for plan in (MedicalPlanOption(id="p"), MedicalPlanOption.model_construct(id="p", required_recovery_days=7)):
        check, texts = _surfaces(dated_profile().current_trip, plan)
        assert check.rule is RecoveryRule.RECOVERY_EVIDENCE_UNAVAILABLE
        for text in texts:
            # strict Q6 (P7-RM-23): the evidence, not the plan, is missing
            assert "No reviewed recovery evidence is on file" in text
            assert "Reviewed recovery evidence for the selected treatment is unavailable" in text
            assert "Profile page" not in text                # the profile cannot fix the plan's evidence
            assert "treating doctor or hospital" in text
        _assert_no_retry_and_no_clinical_claims(texts)


def test_M3_dates_and_recovery_days_missing_together_name_both_remedies():
    check, texts = _surfaces(profile().current_trip, MedicalPlanOption(id="p"))
    assert RecoveryRule.RECOVERY_EVIDENCE_UNAVAILABLE in check.gap_rules
    for text in texts:
        assert "Profile page" in text and "Reviewed recovery evidence for the selected treatment is also unavailable" in text
    _assert_no_retry_and_no_clinical_claims(texts)


@pytest.mark.parametrize("treatment,rule,detail", [
    ("2026-12-19", RecoveryRule.RECOVERY_WINDOW_SHORT, "leaves 1 day(s) after the treatment date"),
    ("2026-12-20", RecoveryRule.TREATMENT_OUTSIDE_TRIP, "is not within the trip"),
    ("2026-11-30", RecoveryRule.TREATMENT_OUTSIDE_TRIP, "is not within the trip"),
])
def test_M4_a_block_says_the_scheduling_check_is_not_satisfied(treatment, rule, detail):
    check, texts = _surfaces(dated_profile(treatmentDate=treatment).current_trip, attested_plan())
    assert (check.outcome, check.rule) == (RecoveryOutcome.BLOCK, rule)
    for text in texts:
        assert detail in text
        assert "do not satisfy this scheduling check" in text
        assert "Profile page" in text and "start a new plan" in text
    _assert_no_retry_and_no_clinical_claims(texts)


def test_M5_the_failed_proposal_for_a_recovery_block_does_not_say_try_again():
    _, texts = _surfaces(dated_profile(treatmentDate="2026-12-19").current_trip, attested_plan())
    next_steps = texts[1:]
    assert next_steps and RETRY_NOTE in next_steps[0]
    assert "Check the missing details and try again." not in next_steps


def test_M6_other_failures_keep_their_existing_next_steps():
    state = update_workflow(dated_travel_state(), error="Travel planning failed: provider down")
    assert _failed_proposal(state).next_steps == ["Check the missing details and try again."]
    refused = update_workflow({}, status=WorkflowStatus.BLOCKED, error="outside scope")
    assert _failed_proposal(refused).next_steps == [
        "Rephrase the request or contact a licensed medical provider directly."]


# ---------------------------------------------------------------------------
# F1: clicking a card on a plan the recovery check stopped (approved 2026-11-12)
# ---------------------------------------------------------------------------

from ai_service.main import REVIEW_PENDING, InvalidDecision, RECOVERY_SELECTION_NOTE  # noqa: E402


def _snapshot_view(client, session):
    snap = state_of(client, session)
    v = snap.values
    return (snap.config["configurable"]["checkpoint_id"], snap.next, v.get("travel_verification"),
            getattr(v.get("final_selected_flight"), "id", None), getattr(v.get("final_selected_accommodation"), "id", None),
            status_of(v), v.get("final_proposal"))


def _click_after(api, profile, card_id):
    """Plan up to the travel step, then click a card; return (closing event, state before, state after)."""
    session = f"s6b1-f1-{uuid.uuid4().hex[:8]}"
    with TestClient(api) as client:
        _api(client, session, REQUEST, profile)
        _api(client, session, select_json("kl-1"), profile)          # medical choice -> travel step runs
        before = _snapshot_view(client, session)
        events = _api(client, session, select_json(card_id), profile)
        after = _snapshot_view(client, session)
    return events, before, after


def test_F1_1_recovery_incomplete_then_a_flight_card_click(api, agents):
    events, before, after = _click_after(api, API_PROFILE, "fl-1")    # no return or treatment date
    assert before[2].medical_recovery.outcome is RecoveryOutcome.INCOMPLETE
    assert [e.type for e in events] == ["error"]
    message = events[0].content
    assert message.startswith(RECOVERY_SELECTION_NOTE)
    assert "No treatment date is on file" in message and "No return date is on file" in message
    assert "Profile page" in message and "start a new plan" in message
    assert REVIEW_PENDING not in message
    _assert_no_retry_and_no_clinical_claims([message])
    assert after == before                                            # nothing written, nothing moved


def test_F1_2_recovery_block_then_a_hotel_card_click(api, agents):
    profile = {**DATED_API_PROFILE, "treatmentDate": "2026-12-19"}    # 1 day left, 7 needed
    events, before, after = _click_after(api, profile, "h-1")
    assert (before[2].decision, before[2].medical_recovery.rule) == (D.BLOCK, RecoveryRule.RECOVERY_WINDOW_SHORT)
    assert [e.type for e in events] == ["error"]
    message = events[0].content
    assert message.startswith(RECOVERY_SELECTION_NOTE)
    assert "leaves 1 day(s) after the treatment date" in message and "do not satisfy this scheduling check" in message
    assert "Profile page" in message and "start a new plan" in message
    _assert_no_retry_and_no_clinical_claims([message])
    assert after == before


def test_F1_3_an_ordinary_verifier_review_keeps_review_pending(api, agents):
    agents.verifier.decision = D.REVISE                               # recovery passes, the verifier wants changes
    events, before, after = _click_after(api, DATED_API_PROFILE, "fl-1")
    assert before[2].medical_recovery.outcome is RecoveryOutcome.PASS and before[2].decision is D.REVISE
    assert [e.type for e in events] == ["error"]
    assert events[0].content == REVIEW_PENDING                        # unchanged
    assert after == before


@pytest.mark.asyncio
async def test_F1_4_unavailable_recovery_days_point_to_a_new_medical_plan(app, agents):
    plan = MedicalPlanOption(id="kl-1", treatment_name="Knee replacement", clinic_name="KL Ortho Centre",
                             clinic_location="Kuala Lumpur", estimated_cost=medical_option().estimated_cost)
    agents.medical.response = MedicalPlanningOutput(medical_plan_options=[plan])   # no recovery days
    await run(app, start_dated())
    await run(app, None)
    before = await app.aget_state(CONFIG)
    assert before.values["travel_verification"].medical_recovery.rule is RecoveryRule.RECOVERY_EVIDENCE_UNAVAILABLE
    with pytest.raises(InvalidDecision) as info:
        await _select(SimpleNamespace(graph=app), CONFIG, "fl-1")
    message = str(info.value)
    assert message.startswith(RECOVERY_SELECTION_NOTE)
    assert "Reviewed recovery evidence for the selected treatment is unavailable" in message
    assert "treating doctor or hospital" in message
    assert "Profile page" not in message
    _assert_no_retry_and_no_clinical_claims([message])
    after = await app.aget_state(CONFIG)
    assert after.config["configurable"]["checkpoint_id"] == before.config["configurable"]["checkpoint_id"]


# ---------------------------------------------------------------------------
# F3: no selected medical plan (approved 2026-11-12)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("trip,needs_profile", [(lambda: dated_profile().current_trip, False),
                                                (lambda: profile().current_trip, True)],
                         ids=["dates_ok", "dates_missing_too"])
def test_F3_no_selected_plan_asks_to_choose_one_not_blame_a_selected_plan(trip, needs_profile):
    check = check_medical_recovery(trip(), None)
    assert (check.outcome, check.gap_rules[-1]) == (RecoveryOutcome.INCOMPLETE, RecoveryRule.MEDICAL_PLAN_MISSING)
    message = check.message
    assert "No medical plan is selected." in message
    assert "choose a medical plan" in message and "start a new plan" in message.lower()
    assert "selected medical plan has no" not in message and "unavailable for the selected" not in message
    assert ("Profile page" in message) is needs_profile
    _assert_no_retry_and_no_clinical_claims([message, medical_recovery_note(system_recovery_verdict(check))])


def test_F3_a_selected_plan_without_recovery_days_keeps_its_remedy():
    check = check_medical_recovery(dated_profile().current_trip, MedicalPlanOption(id="p"))
    assert "Reviewed recovery evidence for the selected treatment is unavailable" in check.message


# ---------------------------------------------------------------------------
# F2: InterruptPayload.recovery_stop marks only the recovery INCOMPLETE pause (approved 2026-11-12)
# ---------------------------------------------------------------------------

def _pause_after_medical_choice(api, profile):
    session = f"s6b1-f2-{uuid.uuid4().hex[:8]}"
    with TestClient(api) as client:
        first = _api(client, session, REQUEST, profile)[-1]
        closing = _api(client, session, select_json("kl-1"), profile)[-1]
    return first, closing


def test_F2_1_recovery_incomplete_pause_is_marked(api, agents):
    first, closing = _pause_after_medical_choice(api, API_PROFILE)          # no return or treatment date
    assert first.type == "interrupt" and first.data.recovery_stop is None   # the medical step is ordinary
    assert closing.type == "interrupt" and closing.data.planning_type == "travel_arrangements"
    assert closing.data.recovery_stop == "incomplete"
    assert RETRY_NOTE in closing.data.message and closing.data.output          # same cards and message as before


def test_F2_2_ordinary_revise_pause_is_not_marked(api, agents):
    agents.verifier.decision = D.REVISE
    _, closing = _pause_after_medical_choice(api, DATED_API_PROFILE)
    assert closing.type == "interrupt" and closing.data.recovery_stop is None
    assert closing.data.message.startswith("The flight and hotel need changes before going further:")


def test_F2_3_ordinary_human_review_keeps_its_result_path(api, agents):
    agents.verifier.decision = D.HUMAN_REVIEW
    _, closing = _pause_after_medical_choice(api, DATED_API_PROFILE)
    assert closing.type == "result" and closing.data.status == ProposalStatus.NEEDS_REVIEW


def test_F2_4_recovery_block_keeps_its_failed_result_path(api, agents):
    _, closing = _pause_after_medical_choice(api, {**DATED_API_PROFILE, "treatmentDate": "2026-12-19"})
    assert closing.type == "result" and closing.data.status == ProposalStatus.FAILED
    assert "recovery_stop" not in closing.model_dump_json()                  # results carry no such field


def test_F2_5_every_other_interrupt_defaults_to_no_recovery_stop(api, agents):
    from ai_service.main import _paused_payload
    state = {**dated_travel_state(), "medical_plan_options": [attested_plan()]}
    for node in ("travel_dept", "logistics_dept", "finalize"):
        payload = _paused_payload(node, state)
        assert payload.recovery_stop is None
        assert json.loads(payload.model_dump_json())["recovery_stop"] is None
