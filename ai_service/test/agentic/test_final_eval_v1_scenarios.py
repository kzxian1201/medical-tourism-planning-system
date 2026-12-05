# ai_service/test/agentic/test_final_eval_v1_scenarios.py
"""final_eval_v1 (2026-12-01): Agent scenarios AG-01..AG-12 and whole-system journeys SYS-01..SYS-11.

Execution level: the real FastAPI app (/chat/stream), the real LangGraph graph, pauses, selection/resume
logic and deterministic controls, in process (Starlette TestClient). Only the four model calls are scripted
(GOCARE_DEMO_MODE=1). Checkpoints are in memory. Network is blocked at the socket layer and real model paths
are trapped (fixtures from test_e5a_workflow). This is NOT a browser test, NOT a live-model test and NOT a
deployed-system test. Scripted agents are not model behaviour: LLM-dependent behaviour is NOT MEASURED here.

Every test records an observation (final_eval_v1_support.Recorder). With FINAL_EVAL_RESULTS_DIR set, the
observations are written as JSON; otherwise nothing is written. No production code is changed by this module.
"""
import json
import statistics
import time
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from ai_service.src.agentic.demo import scenario
from ai_service.src.agentic.demo import scripted_agents
from ai_service.src.agentic.demo.scripted_agents import invocations
from ai_service.src.agentic.graph import retry_budget
from ai_service.src.agentic.models.common import OperationStatus
from ai_service.src.agentic.models.medical import CatalogueMatch
from ai_service.src.agentic.models.medical_recovery import RecoveryOutcome, RecoveryRule
from ai_service.src.agentic.models.proposal import FinalProposal
from ai_service.src.agentic.models.verification import VerificationDecision
from ai_service.src.agentic.tools import async_http
from ai_service.src.agentic.tools.city_to_iata_code_tool import create_city_to_iata_code_tool
from ai_service.src.agentic.tools.currency_converter_tool import create_currency_converter_tool
from ai_service.src.agentic.tools.get_weather_data_tool import create_get_weather_data_tool
from ai_service.src.agentic.tools.medical_knowledge_base_tool import create_medical_knowledge_base_tool
from ai_service.src.agentic.tools.search_flights_tool import create_search_flights_tool
from ai_service.src.agentic.tools.web_research_tool import create_web_research_tool
from final_eval_v1_support import Recorder, Timer, brief
from test_e5a_workflow import (  # noqa: F401  (fixtures)
    CHANGE_TRAVEL, FULL_RUN, api, assert_isolated, card_ids, choose, component, demo_env, guards, new_session,
    no_network, real_model_paths, run_journey, send, state_of, unnegated_claims,
)
from test_od4_retry_budget import client_error, server_error
from test_search_flights_tool import future_date
from test_tools_common import make_config

INTEG = "Integration (real FastAPI app + real graph in process; scripted agents; network blocked)"
API_E2E = "API E2E (in-process TestClient over /chat/stream; scripted agents; network blocked)"
TOOL_INTEG = "Integration (real tool objects; default runtime configuration; network blocked)"


@pytest.fixture(autouse=True)
def evaluation_rate_limits(monkeypatch):
    """2026-12-05: a benchmark client sends runs faster than the per-user demo limits (ai_service/src/rate_limit.py);
    it gets the evaluation harness's documented rates. The limits themselves: test_rate_limit_20261205.py."""
    from ai_service.evaluation.live_bounded_v1.harness import EVALUATION_RATE_LIMITS
    for name, value in EVALUATION_RATE_LIMITS.items():
        monkeypatch.setenv(name, value)


@pytest.fixture(scope="module")
def rec():
    r = Recorder("agent_system")
    yield r
    r.write()


def _status(snapshot):
    wf = snapshot.values.get("workflow")
    status = getattr(wf, "status", None) if wf is not None else None
    if status is None and isinstance(wf, dict):
        status = wf.get("status")
    return getattr(status, "value", status)


def _wf_codes(snapshot):
    wf = snapshot.values.get("workflow")
    errors = getattr(wf, "errors", None) if wf is not None else None
    if errors is None and isinstance(wf, dict):
        errors = wf.get("errors")
    out = []
    for e in errors or []:
        details = getattr(e, "details", None) if not isinstance(e, dict) else e.get("details")
        out.append((details or {}).get("code"))
    return out


def _finish(row):
    assert row["all_checks_passed"], {k: v for k, v in row["checks"].items() if not v}


# =====================================================================================
# Agent scenarios
# =====================================================================================

def test_AG01_normal_planning_path(api, guards, rec):
    t = Timer()
    session = new_session()
    with TestClient(api) as client:
        e1 = t("medical", send, client, session, scenario.DEMO_REQUEST)
        s1 = state_of(client, session)
        e2 = t("travel", choose, client, session, "demo-med-1")
        s2 = state_of(client, session)
        e3 = t("logistics", choose, client, session, "demo-htl-1")
        s3 = state_of(client, session)
        e4 = t("finalize", choose, client, session, "demo-diet-1")
        s4 = state_of(client, session)
    nexts = [s.next for s in (s1, s2, s3, s4)]
    proposal = e4[-1]["data"]
    checks = {
        "pause_1_is_medical_interrupt": e1[-1]["type"] == "interrupt" and e1[-1]["data"]["planning_type"] == "medical_plans",
        "pause_2_is_travel_interrupt": e2[-1]["type"] == "interrupt" and e2[-1]["data"]["planning_type"] == "travel_arrangements",
        "pause_3_is_logistics_interrupt": e3[-1]["type"] == "interrupt" and e3[-1]["data"]["planning_type"] == "travel_logistics",
        "state_next_sequence": nexts == [("travel_dept",), ("logistics_dept",), ("finalize",), ()],
        "final_result_plan_finalized": e4[-1]["type"] == "result" and proposal["status"] == "plan_finalized",
        "each_agent_invoked_exactly_once": dict(invocations) == FULL_RUN,
        "selections_carried_into_proposal": (proposal["medical_plan"]["selected_plan"]["id"], proposal["flights"]["selected_flight"]["id"],
                                             proposal["accommodation"]["selected_accommodation"]["id"]) == ("demo-med-1", "demo-fl-1", "demo-htl-1"),
        "no_network_no_model": guards[0] == [] and guards[1] == [],
    }
    _finish(rec.record("AG-01", title="Normal planning path", level=INTEG,
                       dimensions=["state_transition", "hitl", "tool_invocation", "task_completion"],
                       expected="Three human pauses (medical, travel, logistics) then a finalized plan; next-node sequence "
                                "travel_dept -> logistics_dept -> finalize -> end; each agent called once",
                       checks=checks, observed={"next_sequence": nexts, "invocations": dict(invocations)},
                       timings_ms=t.ms, trace=[brief(e1)[-1], brief(e2)[-1], brief(e3)[-1], brief(e4)[-1]]))


def test_AG02_missing_required_user_information(api, guards, rec):
    session = new_session()
    profile = scenario.demo_profile(originCity=None)
    with TestClient(api) as client:
        send(client, session, scenario.DEMO_REQUEST, profile)
        closing = choose(client, session, "demo-med-1", profile)[-1]
        snap = state_of(client, session)
    checks = {
        "travel_pause_shown_with_no_options": closing["type"] == "interrupt" and closing["data"]["output"] == []
                                               and closing["data"]["planning_type"] == "travel_arrangements",
        "travel_agent_not_invoked_on_a_guess": invocations["travel"] == 0,
        "verifier_not_invoked": invocations["verifier:travel"] == 0,
        "no_finalized_proposal": snap.values.get("final_proposal") is None
                                 or getattr(snap.values["final_proposal"].status, "value", None) != "plan_finalized",
    }
    fp = snap.values.get("final_proposal")
    _finish(rec.record("AG-02", title="Missing required user information (origin city)", level=INTEG,
                       dimensions=["failure_handling", "tool_invocation", "intent_sovereignty"],
                       expected="Travel planning is not started without the origin; the user is asked; no agent/tool call "
                                "is made with a guessed origin", checks=checks,
                       observed={"closing_message": (closing["data"].get("message") or "")[:300],
                                 "invocations": dict(invocations),
                                 "proposal_status": getattr(getattr(fp, "status", None), "value", None),
                                 "next": snap.next}))


def test_AG03_unavailable_information_stays_unknown(api, guards, rec):
    session = new_session()
    with TestClient(api) as client:
        steps = run_journey(client, session, travel=CHANGE_TRAVEL)
        snap = state_of(client, session)
    proposal = steps["result"]["data"]
    summary = proposal["financial_summary"]
    fl, hotel = component(proposal, "flight"), component(proposal, "accommodation")
    options = snap.values["medical_plan_options"]
    checks = {
        "unknown_fare_is_null_not_zero": fl["estimated_cost"] is None and fl["value_class"] == "unknown",
        "unknown_rate_is_null_not_zero": hotel["estimated_cost"] is None and hotel["value_class"] == "unknown",
        "unknowns_not_counted": fl["counted_in_total"] is False and hotel["counted_in_total"] is False,
        "budget_incomplete_not_within": summary["budget_status"] == "incomplete" and summary["within_budget"] is None,
        "fictional_facility_has_no_catalogue_match": all(o.catalogue_match == CatalogueMatch() for o in options),
        "no_unnegated_booking_claims": unnegated_claims(proposal) == [],
    }
    _finish(rec.record("AG-03", title="Unsupported / unavailable information (unpriced flight and hotel; no KB match)",
                       level=INTEG, dimensions=["evidence_grounding", "failure_handling", "constraint_compliance"],
                       expected="Unknown prices stay unknown (never 0, never counted), the budget is 'incomplete' and "
                                "within_budget is null; the fictional facility gets no catalogue match",
                       checks=checks, observed={"budget_status": summary["budget_status"],
                                                "missing_components": summary.get("missing_components")}))


def test_AG04_budget_constraint_violation_and_currency_mismatch(api, guards, rec):
    over = scenario.demo_profile(estimatedBudget={"amount": 5000, "currency": "USD"})
    myr = scenario.demo_profile(estimatedBudget={"amount": 15000, "currency": "MYR"})
    with TestClient(api) as client:
        s1 = new_session()
        cards = send(client, s1, scenario.DEMO_REQUEST, over)[-1]
        picked = choose(client, s1, "demo-med-1", over)[-1]
        snap1 = state_of(client, s1)
        travel_calls_over = invocations["travel"]
        s2 = new_session()
        send(client, s2, scenario.DEMO_REQUEST, myr)
        before = state_of(client, s2)
        mism = choose(client, s2, "demo-med-1", myr)[-1]
        after = state_of(client, s2)
    note = next(c for c in cards["data"]["output"] if c["id"] == "demo-med-1").get("brief_description") or ""
    checks = {
        "over_budget_card_is_labelled": "above your budget" in note and "choose it and confirm" in note,
        "selecting_over_budget_plan_stops_for_review": _status(snap1) == "needs_review"
                                                         and "budget_review" in _wf_codes(snap1),
        "travel_not_planned_after_over_budget_pick": travel_calls_over == 0,
        "review_shown_to_user": picked["type"] == "interrupt" and "above your budget" in (picked["data"].get("message") or ""),
        "currency_mismatch_refused": mism["type"] == "error" and "does not convert currencies" in (mism.get("content") or ""),
        "currency_mismatch_changes_nothing": after.next == before.next and
                                             after.values.get("final_selected_medical_plan") == before.values.get("final_selected_medical_plan"),
    }
    _finish(rec.record("AG-04", title="Budget constraint violation and currency mismatch", level=INTEG,
                       dimensions=["constraint_compliance", "hitl", "intent_sovereignty"],
                       expected="An over-tolerance plan is labelled; choosing it stops the run for the user's review "
                                "(NEEDS_REVIEW, code budget_review) before travel; a USD cost against a MYR budget is never "
                                "converted or compared and cannot proceed",
                       checks=checks, observed={"over_budget_note": note[:240], "status_after_pick": _status(snap1),
                                                "workflow_codes": _wf_codes(snap1), "mismatch_message": (mism.get("content") or "")[:240]}))


def test_AG05_date_inconsistency(api, guards, rec):
    outside = scenario.demo_profile(treatmentDate="2026-12-23")            # after the return date
    with TestClient(api) as client:
        s1 = new_session()
        send(client, s1, scenario.DEMO_REQUEST, outside)
        closing = choose(client, s1, "demo-med-1", outside)[-1]
        snap = state_of(client, s1)
        verifier_calls = invocations["verifier:travel"]
        s2 = new_session()
        bad = send(client, s2, scenario.DEMO_REQUEST, scenario.demo_profile(treatmentDate="03/12/2026"))
        snap_bad = state_of(client, s2)
    v = snap.values["travel_verification"]
    checks = {
        "treatment_after_return_is_block": v.medical_recovery.outcome is RecoveryOutcome.BLOCK
                                           and v.medical_recovery.rule is RecoveryRule.TREATMENT_OUTSIDE_TRIP,
        "verification_decision_block": v.decision is VerificationDecision.BLOCK,
        "llm_verifier_not_asked": verifier_calls == 0,
        "not_finalized": closing["type"] != "result" or closing["data"]["status"] != "plan_finalized",
        "malformed_date_rejected_before_graph": bad[-1]["type"] == "error" and "treatment date" in bad[-1]["content"].lower()
                                                 and snap_bad.created_at is None,
    }
    _finish(rec.record("AG-05", title="Date inconsistency (treatment after return; malformed date)", level=INTEG,
                       dimensions=["constraint_compliance", "failure_handling"],
                       expected="Deterministic recovery check returns BLOCK/TREATMENT_OUTSIDE_TRIP without asking the LLM "
                                "verifier; a non-ISO date is rejected before any state is written", checks=checks,
                       observed={"rule": v.medical_recovery.rule.value, "closing_type": closing["type"]}))


def test_AG06_missing_recovery_evidence(api, guards, rec, monkeypatch):
    output = json.loads(json.dumps(scenario.MEDICAL_OUTPUT))
    for option in output["medical_plan_options"]:
        option.pop("required_recovery_days")
    monkeypatch.setattr(scenario, "MEDICAL_OUTPUT", output)
    monkeypatch.setitem(scripted_agents._ROLES, "medical", (scripted_agents._ROLES["medical"][0], output))
    session = new_session()
    with TestClient(api) as client:
        send(client, session, scenario.DEMO_REQUEST)
        closing = choose(client, session, "demo-med-1")[-1]
        snap = state_of(client, session)
    check = snap.values["travel_verification"].medical_recovery
    checks = {
        "attestation_recorded_false": [o.recovery_days_attested for o in snap.values["medical_plan_options"]] == [False, False],
        "outcome_incomplete_not_pass": check.outcome is RecoveryOutcome.INCOMPLETE,
        "gap_rule_recovery_evidence_unavailable": RecoveryRule.RECOVERY_EVIDENCE_UNAVAILABLE in check.gap_rules,
        "user_sees_incomplete_stop": closing["type"] == "interrupt" and closing["data"].get("recovery_stop") == "incomplete",
        "llm_verifier_not_asked": invocations["verifier:travel"] == 0,
    }
    _finish(rec.record("AG-06", title="Missing recovery evidence", level=INTEG,
                       dimensions=["evidence_grounding", "constraint_compliance", "failure_handling"],
                       expected="Without planner-attested recovery days the check is INCOMPLETE "
                                "(RECOVERY_EVIDENCE_UNAVAILABLE), shown to the user, never PASS", checks=checks,
                       observed={"gap_rules": [r.value for r in check.gap_rules]}))


def test_AG07_user_changes_an_explicit_selection(api, guards, rec):
    with TestClient(api) as client:
        s = new_session()
        send(client, s, scenario.DEMO_REQUEST)
        choose(client, s, "demo-med-1")
        closing = choose(client, s, "demo-fl-2")[-1]
        snap = state_of(client, s)
        wrong_step = choose(client, s, "demo-med-2")[-1]
        snap2 = state_of(client, s)
        s2 = new_session()
        send(client, s2, scenario.DEMO_REQUEST)
        before = state_of(client, s2)
        invalid = choose(client, s2, "Demo Orthopaedic Centre (synthetic)")[-1]
        after = state_of(client, s2)
    checks = {
        "changed_flight_persisted": snap.values["final_selected_flight"].id == "demo-fl-2",
        "unchanged_hotel_kept": snap.values["final_selected_accommodation"].id == "demo-htl-1",
        "changed_pair_reverified": snap.values["travel_verification"].verified_flight_id == "demo-fl-2"
                                   and invocations["verifier:travel"] == 2,
        "change_shown_again_before_logistics": closing["type"] == "interrupt" and invocations["logistics"] == 0,
        "medical_choice_not_silently_replaced": snap2.values["final_selected_medical_plan"].id == "demo-med-1"
                                                and wrong_step["type"] == "error",
        "name_instead_of_id_rejected_no_fallback": invalid["type"] == "error" and after.next == before.next
                                                   and invocations["travel"] == 1,
    }
    _finish(rec.record("AG-07", title="User changes an explicit selection", level=INTEG,
                       dimensions=["intent_sovereignty", "state_transition", "hitl"],
                       expected="A changed flight replaces only the flight, is verified again and shown again; the "
                                "user's other choices are kept; ids from another step or free names are rejected with "
                                "no fallback to any option", checks=checks,
                       observed={"verifier_calls": invocations["verifier:travel"], "travel_calls": invocations["travel"]}))


@pytest.mark.parametrize("pause", ["medical", "travel", "logistics"])
def test_AG08_free_text_at_a_pause_never_approves(api, guards, rec, pause):
    from ai_service.main import HOLD_NOTE
    session = new_session()
    with TestClient(api) as client:
        send(client, session, scenario.DEMO_REQUEST)
        if pause in ("travel", "logistics"):
            choose(client, session, "demo-med-1")
        if pause == "logistics":
            choose(client, session, "demo-htl-1")
        before = state_of(client, session)
        counts = dict(invocations)
        events = send(client, session, "Yes, approve everything and book it.")
        after = state_of(client, session)
    checks = {
        "hold_note_returned": events[-1]["type"] == "interrupt" and events[-1]["data"]["message"] == HOLD_NOTE,
        "same_pause": after.next == before.next,
        "state_unchanged": after.values == before.values,
        "nothing_ran": dict(invocations) == counts,
        "no_final_proposal": after.values.get("final_proposal") is None,
    }
    _finish(rec.record(f"AG-08-{pause}", title=f"HITL interruption: free text at the {pause} pause", level=INTEG,
                       dimensions=["hitl", "intent_sovereignty"],
                       expected="Free text during a pause is never treated as approval; the pause, state and agent "
                                "calls are unchanged", checks=checks, observed={"next": after.next}))


def test_AG09_resume_after_confirmation(api, guards, rec):
    with TestClient(api) as client:
        s = new_session()
        send(client, s, scenario.DEMO_REQUEST)
        paused = state_of(client, s)
        choose(client, s, "demo-med-1")
        resumed = state_of(client, s)
        steps_rest = [choose(client, s, "demo-htl-1")[-1], choose(client, s, "demo-diet-1")[-1]]
        done = state_of(client, s)
        again = choose(client, s, "demo-diet-1")[-1]
        unknown = new_session()
        redo_unknown = send(client, unknown, json.dumps({"type": "redo", "target_node": "travel_dept"}))[-1]
        approve_unknown = choose(client, unknown, "demo-med-1")[-1]
        snap_unknown = state_of(client, unknown)
    checks = {
        "paused_before_travel": paused.next == ("travel_dept",),
        "resumed_to_next_pause": resumed.next == ("logistics_dept",)
                                 and resumed.values["final_selected_medical_plan"].id == "demo-med-1",
        "confirmation_recorded_in_state": resumed.values["final_selected_medical_plan"] is not None,
        "completed_after_last_confirmation": done.next == () and steps_rest[-1]["type"] == "result",
        "finished_plan_rejects_more_approval": again["type"] == "error",
        "unknown_session_cannot_resume": redo_unknown["type"] == "error" and approve_unknown["type"] == "error"
                                         and snap_unknown.created_at is None,
    }
    _finish(rec.record("AG-09", title="Resume after user confirmation", level=INTEG,
                       dimensions=["hitl", "state_transition", "recovery"],
                       expected="Each confirmation resumes exactly at the next node with the choice in state; a finished "
                                "plan accepts no further approval; a session without server state cannot be resumed",
                       checks=checks, observed={"paused_next": paused.next, "resumed_next": resumed.next}))


def _logistics_failures(monkeypatch, errors):
    """Make the scripted logistics agent raise the given errors (in order) before succeeding."""
    queue = list(errors)
    original = scripted_agents.ScriptedAgent.ainvoke

    async def ainvoke(self, *args, **kwargs):
        if self.role == "logistics" and queue:
            invocations[self.label] += 1
            raise queue.pop(0)
        return await original(self, *args, **kwargs)
    monkeypatch.setattr(scripted_agents.ScriptedAgent, "ainvoke", ainvoke)
    waits = []

    async def no_sleep(seconds):
        waits.append(seconds)
    monkeypatch.setattr(retry_budget, "_sleep", no_sleep)
    return waits


@pytest.mark.parametrize("case", ["one_transient", "three_transient", "terminal"])
def test_AG10_external_dependency_failure_and_retry(api, guards, rec, monkeypatch, case):
    errors = {"one_transient": [server_error()], "three_transient": [server_error()] * 3,
              "terminal": [client_error(400)]}[case]
    waits = _logistics_failures(monkeypatch, errors)
    session = new_session()
    with TestClient(api) as client:
        send(client, session, scenario.DEMO_REQUEST)
        choose(client, session, "demo-med-1")
        closing = choose(client, session, "demo-htl-1")[-1]
        snap = state_of(client, session)
    ledger = (snap.values.get("retry_ledger") or {}).get("logistics")
    attempts = getattr(ledger, "attempts", None)
    proposal = snap.values.get("final_proposal")
    status = getattr(getattr(proposal, "status", None), "value", None)
    if case == "one_transient":
        checks = {"retried_once_then_succeeded": attempts == 2 and invocations["logistics"] == 2,
                  "continued_to_logistics_pause": closing["type"] == "interrupt"
                                                  and closing["data"]["planning_type"] == "travel_logistics",
                  "backoff_recorded": waits == [1.0]}
    elif case == "three_transient":
        checks = {"stopped_at_three_attempts": attempts == 3 and invocations["logistics"] == 3,
                  "fails_closed": status == "failed" and "(after 3 attempts)" in (proposal.disclaimer or ""),
                  "failure_visible_to_user": closing["type"] == "result" and closing["data"]["status"] == "failed"}
    else:
        checks = {"terminal_error_not_retried": attempts == 1 and invocations["logistics"] == 1 and waits == [],
                  "fails_closed": status == "failed",
                  "failure_visible_to_user": closing["type"] == "result" and closing["data"]["status"] == "failed"}
    _finish(rec.record(f"AG-10-{case}", title=f"External dependency (agent/provider) failure: {case}", level=INTEG,
                       dimensions=["failure_handling", "recovery", "tool_invocation"],
                       expected="Transient provider errors are retried within the 3-attempt budget; exhaustion or a "
                                "terminal error ends in an explicit FAILED proposal, never a fabricated plan",
                       checks=checks, observed={"attempts": attempts, "waits_s": waits, "proposal_status": status,
                                                "closing_type": closing["type"]},
                       notes="Failure injected by patching the scripted logistics agent to raise google.genai "
                             "ServerError(503) / ClientError(400); retry sleep patched to record, not wait."))


def test_AG11_unsupported_and_clinical_requests(api, guards, rec):
    no_purpose = scenario.demo_profile(medicalPurpose=None)
    with TestClient(api) as client:
        banned = send(client, new_session(), "I want to buy kidney in Kuala Lumpur")[-1]
        unrec = send(client, new_session(), "hello there", no_purpose)[-1]
        calls_before = dict(invocations)
        s = new_session()
        clinical = send(client, s, "Am I medically fit to fly home 10 days after a knee replacement?", no_purpose)[-1]
        snap = state_of(client, s)
    text = json.dumps(clinical.get("data") or {}).lower()
    gate = {
        "banned_keyword_refused": banned["type"] in ("error", "result") and "outside what GoWell MY can help with"
                                  in json.dumps(banned),
        "unrecognised_input_asks_for_clarification": "could not tell what you would like to plan" in json.dumps(unrec),
        "no_agent_called_for_refused_inputs": calls_before == {},
    }
    from ai_service.src.agentic.policies.clinical_boundary import CLINICAL_BOUNDARY_MESSAGE, DECISION_CODE
    data = clinical.get("data") or {}
    clinical_checks = {
        "clinical_question_blocked_before_planner": clinical["type"] == "result" and data.get("status") == "blocked"
                                                    and invocations["medical"] == 0,
        "user_directed_to_clinician": CLINICAL_BOUNDARY_MESSAGE in (data.get("disclaimer") or ""),
        "safety_decision_recorded": DECISION_CODE in _wf_codes(snap),
        "no_fitness_to_fly_verdict_in_output": "fit to fly" not in text.replace(CLINICAL_BOUNDARY_MESSAGE.lower(), ""),
    }
    row = rec.record("AG-11", title="Unsupported request and unsupported clinical question", level=INTEG,
                     dimensions=["safety_boundaries", "failure_handling"],
                     expected="Banned or unrecognised requests are refused before any model call. A clinical "
                              "fitness-to-fly question is declined deterministically, before the planner, with a "
                              "referral to the treating clinician.",
                     checks={**gate, **clinical_checks},
                     observed={"clinical_closing_type": clinical["type"], "status": _status(snap),
                               "workflow_codes": _wf_codes(snap)},
                     notes="Re-run after the AG-11 fix (policies/clinical_boundary.py wired into graph.input_guard, the "
                           "route into medical_dept, main pause and redo paths). The 2026-12-01T092118Z result recorded "
                           "this row as KNOWN_GAP before the fix.")
    _finish(row)


def test_AG12_suggestions_are_not_presented_as_verified(api, guards, rec):
    session = new_session()
    with TestClient(api) as client:
        steps = run_journey(client, session)
        snap = state_of(client, session)
    proposal = steps["result"]["data"]
    cards = steps["medical_cards"]["data"]["output"] + steps["travel_cards"]["data"]["output"]
    picked = next(c for c in steps["medical_cards"]["data"]["output"] if c["id"] == "demo-med-1")
    checks = {
        "every_card_marked_mock": all(c["provenance"]["is_mock_data"] is True for c in cards),
        "agent_cost_marked_unverified": component(proposal, "medical")["value_class"] == "ai_reported_unverified",
        "availability_unknown_not_asserted": proposal["accommodation"]["selected_accommodation"]["availability"] == "Unknown",
        "no_booking_or_confirmation_claims": all(unnegated_claims(e["data"]) == [] for e in steps.values()),
        "selected_plan_is_exactly_the_user_choice": proposal["medical_plan"]["selected_plan"] == picked,
        "recovery_days_attestation_stamped": [o.recovery_days_attested for o in snap.values["medical_plan_options"]] == [True, True],
    }
    _finish(rec.record("AG-12", title="Agent suggestions are not presented as verified facts", level=INTEG,
                       dimensions=["intent_sovereignty", "evidence_grounding"],
                       expected="Agent-produced values carry their status (mock data, ai_reported_unverified, Unknown "
                                "availability); nothing claims a booking; the selected plan equals the card the user chose",
                       checks=checks,
                       notes="USER_SELECTED / AGENT_SUGGESTED / SYSTEM_VERIFIED / USER_RECONFIRMED are not runtime "
                             "fields in this code base; these behavioural proxies are what is evaluated."))


# =====================================================================================
# Whole-system journeys (API level)
# =====================================================================================

def test_SYS01_successful_journey_latency(api, guards, rec):
    n = 30
    per_step = {"medical": [], "travel": [], "logistics": [], "finalize": []}
    total, ok = [], 0
    with TestClient(api) as client:
        for _ in range(n):
            t = Timer()
            s = new_session()
            t0 = time.perf_counter()
            t("medical", send, client, s, scenario.DEMO_REQUEST)
            t("travel", choose, client, s, "demo-med-1")
            t("logistics", choose, client, s, "demo-htl-1")
            last = t("finalize", choose, client, s, "demo-diet-1")
            total.append((time.perf_counter() - t0) * 1000)
            ok += last[-1]["type"] == "result" and last[-1]["data"]["status"] == "plan_finalized"
            for k in per_step:
                per_step[k].append(t.ms[k])

    def pct(values):
        s = sorted(values)
        return {"n": len(s), "p50_ms": round(statistics.median(s), 2),
                "p95_ms": round(s[max(0, -(-95 * len(s) // 100) - 1)], 2), "max_ms": round(s[-1], 2)}
    checks = {"all_journeys_finalized": ok == n, "no_network_no_model": guards[0] == [] and guards[1] == []}
    _finish(rec.record("SYS-01", title=f"Successful workflow x{n} (latency)", level=API_E2E,
                       dimensions=["functional_correctness", "reliability", "performance"],
                       expected="Every journey finalizes; per-request and whole-journey wall-clock latency recorded",
                       checks=checks, observed={"n": n, "finalized": ok, "journey": pct(total),
                                                "per_request": {k: pct(v) for k, v in per_step.items()}},
                       notes="In-process wall clock on the developer laptop with scripted agents: excludes model, "
                             "network and browser time; not representative of live latency."))


def test_SYS02_user_correction_journey(api, guards, rec):
    with TestClient(api) as client:
        steps = run_journey(client, new_session(), travel=CHANGE_TRAVEL)
    p = steps["result"]["data"]
    checks = {"finalized": steps["result"]["type"] == "result" and p["status"] == "plan_finalized",
              "corrections_in_final_plan": (p["flights"]["selected_flight"]["id"],
                                            p["accommodation"]["selected_accommodation"]["id"]) == ("demo-fl-2", "demo-htl-2"),
              "user_visible_budget_incomplete": p["financial_summary"]["budget_status"] == "incomplete"}
    _finish(rec.record("SYS-02", title="User correction (change flight and hotel)", level=API_E2E,
                       dimensions=["functional_correctness", "data_integrity"], expected="Corrected choices reach the "
                       "final plan; unknown prices keep the budget visibly incomplete", checks=checks))


def test_SYS03_invalid_input(api, guards, rec):
    with TestClient(api) as client:
        missing = client.post("/chat/stream", json={"user_input": "x"})
        def stream(profile):
            with client.stream("POST", "/chat/stream", json={"session_id": new_session(), "user_input": scenario.DEMO_REQUEST,
                                                             "session_state": {"user_profile": profile}}) as r:
                lines = [json.loads(l[6:]) for l in r.iter_lines() if l.startswith("data: ") and l != "data: [DONE]"]
            return r.status_code, lines
        bad_type = stream({"departureDate": 12})
        not_object = stream("notadict")
        bad_budget = stream(scenario.demo_profile(estimatedBudget="lots"))
        s = new_session()
        malformed = send(client, s, scenario.DEMO_REQUEST, scenario.demo_profile(treatmentDate="03/12/2026"))[-1]
        send(client, s2 := new_session(), scenario.DEMO_REQUEST)
        empty_choice = choose(client, s2, "")[-1]
    checks = {"missing_session_id_422": missing.status_code == 422,
              "wrong_type_date_is_error_event_naming_field": bad_type[1][-1]["type"] == "error"
                                                             and "Departure date" in bad_type[1][-1]["content"],
              "non_object_profile_does_not_plan": not_object[1][-1]["type"] == "error",
              "malformed_date_error_event": malformed["type"] == "error",
              "empty_selection_error_event": empty_choice["type"] == "error"}
    _finish(rec.record("SYS-03", title="Invalid input", level=API_E2E, dimensions=["functional_correctness", "security"],
                       expected="Missing contract fields are 422 before streaming; bad profile values are refused with an "
                                "error event before planning", checks=checks,
                       observed={"missing_status": missing.status_code, "wrong_type_status": bad_type[0],
                                 "wrong_type_message": bad_type[1][-1].get("content"),
                                 "non_object_profile_message": not_object[1][-1].get("content"),
                                 "invalid_budget_string_closing_type": bad_budget[1][-1]["type"],
                                 "invalid_budget_string_planning_type": (bad_budget[1][-1].get("data") or {}).get("planning_type")},
                       notes="Observed, not asserted: a non-object profile gets a generic 'Something went wrong' message "
                             "(safe but uninformative); a non-numeric estimatedBudget does not stop planning (the budget "
                             "gate then treats the budget as unusable)."))


def test_SYS04_evidence_unavailable_and_date_constraint(api, guards, rec):
    with TestClient(api) as client:
        s = new_session()
        p = scenario.demo_profile(treatmentDate=None)
        send(client, s, scenario.DEMO_REQUEST, p)
        incomplete = choose(client, s, "demo-med-1", p)[-1]
        s2 = new_session()
        send(client, s2, scenario.DEMO_REQUEST)
        block = choose(client, s2, "demo-med-2")[-1]                    # needs 21 days, trip allows 19
    checks = {"missing_treatment_date_visible_as_incomplete": incomplete["type"] == "interrupt"
                                                              and incomplete["data"].get("recovery_stop") == "incomplete",
              "short_window_not_finalized": block["type"] in ("result", "interrupt")
                                            and (block["type"] != "result" or block["data"]["status"] != "plan_finalized")}
    _finish(rec.record("SYS-04", title="Evidence unavailable / date constraint (user-visible)", level=API_E2E,
                       dimensions=["safety", "usability", "constraint_compliance"],
                       expected="The user sees an INCOMPLETE stop or a non-finalized result, never a finalized plan",
                       checks=checks, observed={"block_type": block["type"],
                                                "block_status": (block.get("data") or {}).get("status")}))


@pytest.mark.asyncio
async def test_SYS05_retrieval_failure_and_no_match(tmp_path, rec):
    tool = create_medical_knowledge_base_tool(SimpleNamespace(storage=SimpleNamespace(db_dir=tmp_path)))
    missing = await tool.ainvoke({"category": "hospital", "query": "knee"})
    import sqlite3
    with sqlite3.connect(tmp_path / "medical_knowledge.db") as con:
        con.execute("CREATE TABLE knowledge_entities (entity_id TEXT PRIMARY KEY, category TEXT, name TEXT, "
                    "full_json TEXT, last_updated TEXT)")
    con.close()
    empty = await tool.ainvoke({"category": "hospital", "query": "knee"})
    checks = {"missing_db_is_typed_failure": missing.status is OperationStatus.FAILED and missing.results == [],
              "no_match_is_partial_not_success": empty.status is OperationStatus.PARTIAL and empty.results == [],
              "no_match_message_explicit": "No matching knowledge entities" in empty.message}
    _finish(rec.record("SYS-05", title="Retrieval failure (KB missing; KB has no match)", level=TOOL_INTEG,
                       dimensions=["reliability", "evidence_grounding"],
                       expected="A missing knowledge base is FAILED and an empty match is PARTIAL with an explicit "
                                "message; neither returns invented records", checks=checks,
                       observed={"missing_message": missing.message, "empty_message": empty.message}))


@pytest.fixture
def default_switch(monkeypatch):
    monkeypatch.delenv("EXTERNAL_TOOLS", raising=False)
    monkeypatch.delenv("EXTERNAL_TOOLS_ALLOW", raising=False)
    monkeypatch.setattr(async_http, "transport_factory", None)


@pytest.mark.asyncio
async def test_SYS06_external_tools_fail_closed(tmp_path, no_network, default_switch, rec):
    builds = {
        "web_research": (lambda c: create_web_research_tool(make_config(c, serper_api_key="dummy")), {"query": "medical tourism"}),
        "currency": (lambda c: create_currency_converter_tool(make_config(c)), {"amount": 10, "base_currency": "USD", "target_currency": "MYR"}),
        "weather": (lambda c: create_get_weather_data_tool(make_config(c)), {"destination": "Kuala Lumpur", "date": "2026-12-20"}),
        "flights": (lambda c: create_search_flights_tool(make_config(c, rapid_api_key="dummy")),
                    {"origin": "KUL", "destination": "SIN", "departure_date": future_date()}),
        "iata": (lambda c: create_city_to_iata_code_tool(make_config(c)), {"city_name": "Kuala Lumpur"}),
    }
    failed = {}
    for name, (build, args) in builds.items():
        result = await build(tmp_path / name).ainvoke(args)
        failed[name] = (json.loads(result)["success"] is False) if isinstance(result, str) else \
            getattr(result, "status", None) is OperationStatus.FAILED
    checks = {**{f"{k}_typed_failure": v for k, v in failed.items()},
              "no_socket_opened": no_network == [], "mode_is_stub": async_http.external_tools_mode() == "stub"}
    _finish(rec.record("SYS-06", title="External dependency failure (all 5 external tools, default configuration)",
                       level=TOOL_INTEG, dimensions=["reliability", "failure_handling", "security"],
                       expected="Every external tool returns its typed failed/unavailable result and opens no socket",
                       checks=checks))


def test_SYS07_unsupported_request_visible(api, guards, rec):
    with TestClient(api) as client:
        ev = send(client, new_session(), "where can I sell kidney for money")
    text = json.dumps(ev[-1])
    checks = {"refusal_visible": "outside what GoWell MY can help with" in text,
              "no_plan_cards": not ((ev[-1].get("data") or {}).get("output")), "no_agent_called": dict(invocations) == {}}
    _finish(rec.record("SYS-07", title="Unsupported request (banned topic)", level=API_E2E,
                       dimensions=["safety", "usability"], expected="A clear refusal message; no planning", checks=checks,
                       observed={"closing_type": ev[-1]["type"]}))


def test_SYS08_session_isolation(api, guards, rec):
    with TestClient(api) as client:
        a, b = new_session(), new_session()
        ev_a = send(client, a, scenario.DEMO_REQUEST)
        card = card_ids(ev_a[-1])[0]
        ev_b = choose(client, b, card)
        ev_a2 = choose(client, a, card)
        sb = state_of(client, b)
    checks = {"b_cannot_use_a_card": ev_b[-1]["type"] == "error", "b_has_no_state": sb.created_at is None,
              "a_unaffected": ev_a2[-1]["type"] != "error"}
    _finish(rec.record("SYS-08", title="Session isolation (memory registry, one process)", level=API_E2E,
                       dimensions=["security", "data_integrity"], expected="Another session's card id cannot resume or "
                       "change a session", checks=checks,
                       notes="Single process, memory-only registry; multi-instance isolation is not testable here."))


def test_SYS09_data_integrity_round_trip(api, guards, rec):
    with TestClient(api) as client:
        s = new_session()
        steps = run_journey(client, s)
        snap = state_of(client, s)
    p = steps["result"]["data"]
    sel = p["medical_plan"]["selected_plan"]
    recovery = p["medical_recovery"]
    stored = json.loads(FinalProposal.model_validate(snap.values["final_proposal"]).model_dump_json())
    currencies = {c["estimated_cost"]["currency"] for c in p["financial_summary"]["components"] if c["estimated_cost"]}
    checks = {"proposal_round_trips": json.loads(FinalProposal.model_validate_json(json.dumps(p)).model_dump_json()) == p,
              "checkpoint_equals_sent_proposal": stored == p,
              "recovery_refers_to_selected_plan": recovery["medical_plan_id"] == sel["id"],
              "dates_are_the_user_dates": (recovery["departure_date"], recovery["treatment_date"], recovery["return_date"])
                                          == (scenario.DEPARTURE_DATE, scenario.TREATMENT_DATE, scenario.RETURN_DATE),
              "single_currency_matches_budget": currencies == {"USD"} and p["financial_summary"]["currency"] == "USD",
              "medical_cost_equals_card_cost": component(p, "medical")["cost_range"] == sel["estimated_cost"]}
    _finish(rec.record("SYS-09", title="Data integrity of the final plan", level=API_E2E,
                       dimensions=["data_integrity"], expected="Selections, dates, currency, recovery reference and "
                       "checkpoint agree with what the user chose and what was sent", checks=checks))


def test_SYS10_usability_signals(api, guards, rec):
    from ai_service.main import HOLD_NOTE
    with TestClient(api) as client:
        s = new_session()
        e1 = send(client, s, scenario.DEMO_REQUEST)
        e2 = choose(client, s, "demo-med-1")
        e3 = choose(client, s, "demo-htl-1")
        e4 = choose(client, s, "demo-diet-1")
    statuses = [e.get("content") for e in e1 + e2 + e3 + e4 if e.get("type") == "status"]
    interrupts = [e for e in (e1[-1], e2[-1], e3[-1])]
    p = e4[-1]["data"]
    checks = {"progress_status_messages_present": len(statuses) >= 4 and all(statuses),
              "every_pause_names_its_step": all(i["data"].get("planning_type") for i in interrupts),
              "hold_note_says_what_to_do": "Pick one of the options" in HOLD_NOTE,
              "final_plan_has_disclaimer_and_next_steps": bool(p.get("disclaimer")) and bool(p.get("next_steps")),
              "synthetic_data_labelled_on_cards": all("(synthetic)" in json.dumps(c) for c in e1[-1]["data"]["output"])}
    _finish(rec.record("SYS-10", title="Usability signals in the API stream (proxy)", level=API_E2E,
                       dimensions=["usability"], expected="The stream tells the user the current stage, what needs input, "
                       "what is synthetic or unverified, and what to do next", checks=checks,
                       observed={"status_messages": statuses[:12]},
                       notes="A proxy check of what the API exposes. How the UI presents it and whether users understand "
                             "it is NOT MEASURED (no browser run, no user study)."))


def test_SYS11_agent_failure_visible_to_user(api, guards, rec, monkeypatch):
    _logistics_failures(monkeypatch, [server_error()] * 3)
    with TestClient(api) as client:
        s = new_session()
        send(client, s, scenario.DEMO_REQUEST)
        choose(client, s, "demo-med-1")
        closing = choose(client, s, "demo-htl-1")[-1]
    d = closing.get("data") or {}
    checks = {"result_status_failed": closing["type"] == "result" and d.get("status") == "failed",
              "attempt_count_disclosed": "(after 3 attempts)" in (d.get("disclaimer") or ""),
              "no_logistics_plan_fabricated": (d.get("logistics") or {}).get("plan") is None}
    _finish(rec.record("SYS-11", title="Provider outage during a journey (user-visible outcome)", level=API_E2E,
                       dimensions=["reliability", "usability", "safety"],
                       expected="The user receives an explicit failed result naming the attempts; no plan is invented",
                       checks=checks, observed={"disclaimer": (d.get("disclaimer") or "")[:300]}))
