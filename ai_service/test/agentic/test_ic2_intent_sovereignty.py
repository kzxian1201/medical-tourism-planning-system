"""IC-2 intent sovereignty: clinic city and accessibility (2026-12-02).

Invariants:
  * a clinic outside the user's chosen medical city never reaches the user; a clinic without usable location
    evidence is kept only as visibly UNRESOLVED, never as matching;
  * unknown accessibility evidence is never treated as support; an explicit lack of a need is never accepted;
  * agent defaults stay AGENT_SUGGESTED; only the user's own choice is USER_SELECTED.

Levels: the rule (policies/intent_sovereignty.py); the REAL main graph with scripted department agents and, for
catalogue evidence, a KB rebuilt deterministically from the tracked seed files (kb_rebuild.py) so the tests do not depend
on the git-ignored runtime KB file; the REAL API demo journey (scripted agents, no model call).
"""
from __future__ import annotations

import asyncio
import sqlite3
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from ai_service import kb_rebuild
from ai_service.src.agentic.config import AppConfig
from ai_service.src.agentic.graph import graph as graph_module
from ai_service.src.agentic.graph.checkpointing import memory_checkpointer
from ai_service.src.agentic.graph.subgraphs import travel_subgraph as ts
from ai_service.src.agentic.graph.workflow_state import status_of, workflow_of
from ai_service.src.agentic.models.common import Money, MoneyRange
from ai_service.src.agentic.models.medical import MedicalPlanningOutput, MedicalPlanOption
from ai_service.src.agentic.models.travel import AccommodationOption
from ai_service.src.agentic.models.verification import VerificationDecision
from ai_service.src.agentic.policies import intent_sovereignty as isov
from ai_service.src.agentic.policies import treatment_identity as ti
from test_e5a_workflow import (CHANGE_TRAVEL, api, demo_env, guards, new_session, no_network,  # noqa: F401
                               real_model_paths, run_journey, state_of)
from test_graph_flow import CONFIG, agents, app, profile, run, start_dated, travel_output  # noqa: F401

# Retrieval mechanics; the record-level rights rule (2026-12-04) is proven in the governance tests.
pytestmark = pytest.mark.usefixtures("kb_rights_gate_neutral")



def option(name="KL Ortho Centre", location="Kuala Lumpur", plan_id="p1", treatment="Knee replacement"):
    return MedicalPlanOption(id=plan_id, treatment_name=treatment, clinic_name=name, clinic_location=location,
                             estimated_cost=MoneyRange(min=3000, max=3000, currency="USD"), required_recovery_days=7)


def hotel(hid="h-1", features=(), city="Kuala Lumpur", name=None):
    return AccommodationOption(id=hid, name=name or f"Hotel {hid}", location="City centre", country="Malaysia",
                               city=city, cost_per_night=Money(amount=60, currency="USD"),
                               accessibility_features=list(features))


# ------------------------------------------------------------------ rule level
@pytest.mark.parametrize("requested,where,outcome", [
    ("Kuala Lumpur", "Johor Bahru, Johor", isov.MISMATCH),
    ("Penang", "Kuala Lumpur, Malaysia", isov.MISMATCH),
    ("Penang", "George Town, Penang", isov.MATCH),                # a state covers its cities
    ("Johor Bahru", "Iskandar Puteri, Johor", isov.MISMATCH),     # a city does not cover its neighbour
    ("Johor Bahru", "Johor", isov.UNRESOLVED),                    # same state, city not stated
    ("Kuala Lumpur", "Bandar Sunway, Selangor", isov.MISMATCH),
    ("Kuala Lumpur", "Unknown", isov.UNRESOLVED),
    ("Ipoh", "Ipoh, Perak", isov.MATCH),
    ("Cyberjayaa", "Kuala Lumpur", isov.UNRESOLVED),              # not in the table: never guessed
])
def test_location_rule(requested, where, outcome):
    rec = isov.location_check(requested, option_location=where, kb_place=None, kb_verified=False, kb_entity_id=None)
    assert rec["outcome"] == outcome
    assert rec["requested_status"] == isov.USER_SELECTED and rec["option_status"] == isov.AGENT_SUGGESTED


def test_kb_record_beats_the_planner_text_and_a_disagreement_is_a_conflict():
    kb = isov.resolve_place("Iskandar Puteri, Johor")
    rec = isov.location_check("Kuala Lumpur", option_location="Kuala Lumpur", kb_place=kb, kb_verified=False,
                              kb_entity_id="hosp_my_joh_01")
    assert rec["outcome"] == isov.CONFLICT
    rec = isov.location_check("Kuala Lumpur", option_location="Unknown", kb_place=isov.resolve_place("Kuala Lumpur"),
                              kb_verified=False, kb_entity_id="hosp_my_kl_01")
    assert rec["outcome"] == isov.MATCH and rec["evidence"] == isov.CATALOGUE_RECORDED   # never SYSTEM_VERIFIED


@pytest.mark.parametrize("features,grade", [
    (["Wheelchair accessible"], isov.UNVERIFIED),                 # planner text only, not evidence of support
    ([], isov.UNKNOWN),
    (["Accessible rooms"], isov.UNKNOWN),                         # not wheelchair-specific
    (["Step-free entrance"], isov.UNKNOWN),
    (["No wheelchair access"], isov.UNSUPPORTED),
    (["Wheelchair accessible", "Not wheelchair accessible"], isov.UNSUPPORTED),   # contradictory -> rejected
])
def test_accessibility_grades_without_kb(features, grade):
    assert isov.accessibility_check(["Wheelchair access"], hotel(features=features), [])["outcome"] == grade


def test_kb_recorded_feature_is_provider_claimed_never_confirmed():
    rows = [("acc_1", "Pullman KLCC", {"data": {"accessibility_features": ["Wheelchair accessible"]},
                                       "provenance": {"source": "seed"}})]
    check = isov.accessibility_check(["Wheelchair access"], hotel(name="Pullman KLCC", features=[]), rows)
    assert check["outcome"] == isov.PROVIDER_CLAIMED and check["kb_entity_id"] == "acc_1"


# ------------------------------------------------------------------ runtime: clinic city (real graph)
@pytest.fixture
def seed_kb_app(agents, tmp_path):
    """The main graph reading a KB rebuilt from the tracked seed files (ai_service/src/data), the same records as the
    runtime KB's catalogue entries. CI runs without the git-ignored runtime KB file (2026-12-02, CI run #40), where the
    catalogue would otherwise be empty and these tests would measure nothing about catalogue evidence."""
    source, kb_dir = tmp_path / "source.db", tmp_path / "kb"
    with closing(sqlite3.connect(source)) as db:
        db.execute(kb_rebuild.CREATE_TABLE_SQL)
        db.commit()
    kb_dir.mkdir()
    kb_rebuild.rebuild(source, kb_dir / "medical_knowledge.db")
    config = AppConfig.from_env()
    config.storage.db_dir = kb_dir
    return graph_module.create_main_graph(config, checkpointer=memory_checkpointer(), enable_interrupts=True)


async def _medical(app, agents, options, **profile_kw):
    agents.medical.response = MedicalPlanningOutput(medical_plan_options=options)
    await run(app, start_dated("I need a knee replacement", **profile_kw))
    return await app.aget_state(CONFIG)


@pytest.mark.asyncio
async def test_kl_request_johor_clinic_is_rejected_and_the_step_stops(app, agents):
    snap = await _medical(app, agents, [option(name="JB Ortho", location="Johor Bahru, Johor")],
                          medicalDestinationCity="Kuala Lumpur")
    assert not snap.values.get("medical_plan_options") and snap.next == ()
    err = workflow_of(snap.values).errors[-1]
    assert err.details.get("code") == isov.CITY_MISMATCH_CODE and "Nothing was substituted" in err.message
    assert status_of(snap.values).value == "needs_input"


@pytest.mark.asyncio
async def test_penang_request_keeps_only_the_penang_clinic(app, agents):
    snap = await _medical(app, agents, [option(location="Kuala Lumpur", plan_id="kl"),
                                        option(name="Penang Ortho", location="George Town, Penang", plan_id="pg")],
                          medicalDestinationCity="Penang")
    assert [o.id for o in snap.values["medical_plan_options"]] == ["pg"]
    assert snap.values["final_selected_medical_plan"].id == "pg" and snap.next == ("travel_dept",)


@pytest.mark.asyncio
async def test_missing_clinic_city_is_kept_but_visibly_unresolved(app, agents):
    snap = await _medical(app, agents, [option(name="Ortho Centre", location="Unknown")],
                          medicalDestinationCity="Kuala Lumpur")
    plan = snap.values["medical_plan_options"][0]
    assert plan.location_check["outcome"] == isov.UNRESOLVED and plan.location_check["evidence"] == isov.UNKNOWN
    assert plan.brief_description.startswith("Clinic city not confirmed")
    assert snap.next == ("travel_dept",)


@pytest.mark.asyncio
async def test_catalogue_clinic_in_melaka_claimed_as_kl_is_a_conflict(seed_kb_app, agents):
    # 2026-12-04: was the Gleneagles Medini Johor record, now EXCLUDED_PENDING_RIGHTS_CLEARANCE; the same rule is shown
    # with another catalogue hospital outside Kuala Lumpur (Mahkota Medical Centre, Melaka).
    snap = await _medical(seed_kb_app, agents, [option(name="Mahkota Medical Centre", location="Kuala Lumpur")],
                          medicalDestinationCity="Kuala Lumpur")
    assert not snap.values.get("medical_plan_options")
    assert workflow_of(snap.values).errors[-1].details.get("code") == isov.CITY_MISMATCH_CODE


@pytest.mark.asyncio
async def test_catalogue_clinic_in_kl_matches_as_catalogue_recorded(seed_kb_app, agents):
    snap = await _medical(seed_kb_app, agents, [option(name="Prince Court Medical Centre", location="Kuala Lumpur")],
                          medicalDestinationCity="Kuala Lumpur")
    check = snap.values["medical_plan_options"][0].location_check
    assert check["outcome"] == isov.MATCH and check["evidence"] == isov.CATALOGUE_RECORDED
    assert check["option_status"] == isov.AGENT_SUGGESTED           # an agent suggestion stays a suggestion


@pytest.mark.asyncio
async def test_no_city_requested_changes_nothing(app, agents):
    snap = await _medical(app, agents, [option(location="Johor Bahru")])
    assert snap.values["medical_plan_options"][0].location_check is None and snap.next == ("travel_dept",)


@pytest.mark.asyncio
async def test_treatment_conflict_still_rejected_with_ic2_active(app, agents):
    snap = await _medical(app, agents, [option(treatment="Hip Replacement Surgery")],
                          medicalDestinationCity="Kuala Lumpur", medicalPurpose="Knee replacement")
    assert workflow_of(snap.values).errors[-1].details.get("code") == ti.MISMATCH_CODE


# ------------------------------------------------------------------ runtime: accessibility + hotel city
async def _travel(app, agents, hotels, **profile_kw):
    out = travel_output()
    out.accommodation_suggestions = hotels
    agents.travel.response = out
    await run(app, start_dated(**profile_kw))
    await run(app, None)            # approve the medical plan -> travel plans and verifies
    return await app.aget_state(CONFIG)


@pytest.mark.asyncio
async def test_wheelchair_need_without_evidence_is_incomplete_and_verifier_not_asked(app, agents):
    snap = await _travel(app, agents, [hotel(features=[])], accessibilityNeeds=["Wheelchair access"])
    verdict = snap.values["travel_verification"]
    assert verdict.decision == VerificationDecision.INCOMPLETE and agents.verifier.calls == 0
    assert verdict.intent_checks["accessibility"]["outcome"] == isov.UNKNOWN
    assert verdict.intent_checks["accessibility"]["selection_status"] == isov.AGENT_SUGGESTED
    assert agents.logistics.calls == 0 and snap.next == ()


@pytest.mark.asyncio
async def test_explicitly_unsupported_accessibility_is_rejected(app, agents):
    snap = await _travel(app, agents, [hotel(features=["No wheelchair access"])],
                         accessibilityNeeds=["Wheelchair access"])
    verdict = snap.values["travel_verification"]
    assert verdict.decision == VerificationDecision.REVISE and agents.verifier.calls == 0
    assert verdict.violations[0].rule == "accessibility_unsupported"


@pytest.mark.asyncio
async def test_best_evidenced_hotel_is_the_default_and_others_carry_visible_notes(app, agents):
    snap = await _travel(app, agents, [hotel("h-1", features=[]), hotel("h-2", features=["Wheelchair accessible"])],
                         accessibilityNeeds=["Wheelchair access"])
    assert snap.values["final_selected_accommodation"].id == "h-2"
    hotels = snap.values["travel_options"].accommodation_suggestions
    assert hotels[0].notes.startswith("No evidence that this hotel offers: Wheelchair access")
    assert "not confirmed" in hotels[1].notes                       # a planner claim is never shown as verified
    assert snap.values["travel_verification"].decision == VerificationDecision.PASS   # unverified claim goes on


@pytest.mark.asyncio
async def test_hotel_in_another_city_is_rejected(app, agents):
    snap = await _travel(app, agents, [hotel(city="Penang")], medicalDestinationCity="Kuala Lumpur")
    verdict = snap.values["travel_verification"]
    assert verdict.decision == VerificationDecision.REVISE and verdict.violations[0].rule == "hotel_city_mismatch"


@pytest.mark.asyncio
async def test_without_needs_or_city_the_verifier_path_is_unchanged(app, agents):
    snap = await _travel(app, agents, [hotel(features=[])])
    assert snap.values["travel_verification"].decision == VerificationDecision.PASS and agents.verifier.calls == 1
    assert snap.values["travel_verification"].intent_checks is None


def test_user_choice_of_unknown_hotel_stands_but_unsupported_never_does():
    state = {"user_profile": profile(accessibilityNeeds=["Wheelchair access"]),
             "user_selected_accommodation_id": "h-1"}
    verdict, checks = ts._intent_check_verdict(state, hotel("h-1", features=[]))
    assert verdict is None and checks["accessibility"]["selection_status"] == isov.USER_SELECTED
    assert checks["accessibility"]["outcome"] == isov.UNKNOWN          # recorded as unknown, never claimed
    verdict, _ = ts._intent_check_verdict(state, hotel("h-1", features=["No wheelchair access"]))
    assert verdict.decision == VerificationDecision.REVISE
    verdict, _ = ts._intent_check_verdict({**state, "user_selected_accommodation_id": "other"}, hotel("h-1"))
    assert verdict.decision == VerificationDecision.INCOMPLETE         # an agent default is not a user choice


# ------------------------------------------------------------------ runtime: user changes the hotel (real API)
def test_api_user_changes_hotel_to_unknown_evidence_is_applied_as_user_selected(api, guards):
    session = new_session()
    with TestClient(api) as client:
        run_journey(client, session, travel=CHANGE_TRAVEL)
        snap = state_of(client, session)
    assert snap.values["user_selected_accommodation_id"] == "demo-htl-2"
    assert snap.values["final_selected_accommodation"].id == "demo-htl-2"
    access = snap.values["travel_verification"].intent_checks["accessibility"]
    assert access["selection_status"] == isov.USER_SELECTED and access["outcome"] == isov.UNKNOWN
    assert "not treated as accessible" in snap.values["final_selected_accommodation"].notes


def test_api_default_demo_journey_records_kl_match_and_unverified_accessibility(api, guards):
    session = new_session()
    with TestClient(api) as client:
        run_journey(client, session)
        snap = state_of(client, session)
    plan = snap.values["final_selected_medical_plan"]
    assert plan.location_check["outcome"] == isov.MATCH and plan.location_check["evidence"] == isov.AGENT_CLAIMED
    access = snap.values["travel_verification"].intent_checks["accessibility"]
    assert access["outcome"] == isov.UNVERIFIED and access["selection_status"] == isov.AGENT_SUGGESTED
