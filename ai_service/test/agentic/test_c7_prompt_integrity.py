# ai_service/test/agentic/test_c7_prompt_integrity.py
"""C7: agent system prompts have no unfilled placeholders, and what they refer to is sent.

The medical, travel and logistics system prompts are built once, when each agent
is created (create_agent(system_prompt=...)), and are never formatted. Before C7
they held 19 `{name}` placeholders the model saw literally. They now point at the
sections of the per-request message instead, and these tests check that every
section a system prompt names is really in that message, and that missing values
are shown as missing, never filled in.
No model is constructed or called.
"""
import json
import re

import pytest
from langchain_core.messages import HumanMessage

from ai_service.src.agentic.agents.medical_planning_agent import load_prompt_content
from ai_service.src.agentic.config import AppConfig
from ai_service.src.agentic.graph.subgraphs import logistics_subgraph, medical_subgraph, travel_subgraph
from ai_service.src.agentic.models.medical import MedicalPlanOption
from ai_service.src.agentic.models.profile import UserProfile

# A single-brace {name}; JSON examples written as {{ ... }} are not placeholders.
PLACEHOLDER = re.compile(r"(?<!\{)\{[A-Za-z_][A-Za-z0-9_]*\}(?!\})")
AGENT_PROMPTS = ("medical_planning", "travel_arrangement", "travel_logistics", "verification")


def system_prompt(name):
    return load_prompt_content(AppConfig.from_env(), name)


def profile(**legacy):
    return UserProfile.from_legacy({"user_id": "u", "session_id": "s", "nationality": "Indonesian",
                                    "originCity": "Jakarta", "departureDate": "2026-12-01", **legacy})


def plan(**fields):
    return MedicalPlanOption(**{"treatment_name": "Knee replacement", "clinic_name": "KL Ortho Centre",
                                "clinic_location": "Kuala Lumpur, Malaysia", **fields})


def logistics_request(state, accessibility="Wheelchair", dietary="Halal"):
    return logistics_subgraph._build_logistics_prompt(state, accessibility, dietary)["messages"][0].content


def logistics_state(**overrides):
    return {"final_selected_medical_plan": plan(), "user_profile": profile(),
            "final_selected_flight": {"airline": "MH"},
            "final_selected_accommodation": {"name": "Hotel A", "city": "Penang"}, **overrides}


@pytest.mark.parametrize("name", AGENT_PROMPTS)
def test_C7_1_no_unfilled_placeholder_in_a_runtime_system_prompt(name):
    assert PLACEHOLDER.findall(system_prompt(name)) == []


@pytest.mark.parametrize("name,sections,request_text", [
    ("travel_logistics", ("TRAVEL CONTEXT", "CRITICAL WEATHER FORECAST", "SINGLE SOURCE OF TRUTH: SPECIAL NEEDS"),
     lambda: logistics_request(logistics_state())),
    ("medical_planning", ("USER REQUEST", "USER PROFILE CONTEXT"),
     lambda: medical_subgraph._prepare_medical_inputs(
         {"user_profile": profile(), "user_input": "knee replacement"})["messages"][0].content),
    ("travel_arrangement", ("USER PROFILE", "MEDICAL PLAN TO SUPPORT"),
     lambda: travel_subgraph._build_travel_prompt(
         {"user_profile": profile(), "final_selected_medical_plan": plan(),
          "messages": [HumanMessage(content="knee")]})["messages"][0].content),
])
def test_C7_2_every_request_section_a_system_prompt_names_is_in_the_request(name, sections, request_text):
    prompt, text = system_prompt(name), request_text()
    for section in sections:
        assert f"[{section}]" in prompt, section          # the system prompt points at it...
        assert f"[{section}]" in text, section            # ...and the request really has it


def test_C7_3_logistics_request_carries_location_purpose_and_both_needs():
    text = logistics_request(logistics_state())
    assert "Hospital location: Kuala Lumpur, Malaysia" in text
    assert "Medical purpose: Knee replacement" in text
    assert "Accessibility: Wheelchair" in text and "Dietary: Halal" in text


def test_C7_4_logistics_falls_back_to_the_users_purpose_and_never_invents_a_location():
    state = logistics_state(final_selected_medical_plan=plan(treatment_name="Unknown", clinic_location="Unknown"),
                            user_profile=profile(medicalPurpose="Dental implant"))
    text = logistics_request(state, "not provided", "not provided")
    assert "Medical purpose: Dental implant" in text
    assert "Hospital location: not provided" in text            # not the hotel's Penang
    assert "Accessibility: not provided" in text and "Dietary: not provided" in text


def test_C7_4b_missing_plan_and_purpose_are_not_provided():
    text = logistics_request(logistics_state(final_selected_medical_plan=None, user_profile=profile()))
    assert "Hospital location: not provided" in text and "Medical purpose: not provided" in text


@pytest.mark.parametrize("value,expected", [
    (["Halal", "Vegetarian"], "Halal, Vegetarian"), ([], "not provided"), (None, "not provided"),
    ("Unknown", "not provided"), ("  ", "not provided"), ("Penang", "Penang"),
])
def test_C7_5_known_shows_missing_values_as_missing(value, expected):
    assert logistics_subgraph._known(value) == expected


@pytest.mark.asyncio
async def test_C7_6_the_logistics_node_sends_the_dietary_needs(monkeypatch):
    sent = {}

    class Agent:
        async def ainvoke(self, agent_input):
            sent["text"] = agent_input["messages"][0].content
            return {"structured_response": None, "messages": []}

    monkeypatch.setattr(logistics_subgraph, "create_logistics_agent", lambda config: Agent())
    graph = logistics_subgraph.create_logistics_subgraph(AppConfig.from_env())
    state = logistics_state(user_profile=profile(dietaryNeeds=["Halal"]))
    reserved = await graph.nodes["planner"].bound.ainvoke(state)        # counts the attempt (OD-4)
    await graph.nodes["attempt"].bound.ainvoke({**state, **reserved})   # makes the one agent call
    assert "Dietary: Halal" in sent["text"]
    assert "Accessibility: not provided" in sent["text"]


def test_C7_7_medical_request_carries_the_profile_fields_the_prompt_names():
    text = medical_subgraph._prepare_medical_inputs({"user_profile": profile(), "user_input": "knee"})[
        "messages"][0].content
    sent = json.loads(text.split("[USER PROFILE CONTEXT]", 1)[1])
    assert "nationality" in sent
    for field in ("destination_country", "medical_purpose", "estimated_budget"):
        assert field in sent["current_trip"]
    assert sent["current_trip"]["destination_country"] is None           # missing stays null, not invented


def test_C7_8_medical_prompt_keeps_the_users_destination_and_does_not_choose_one():
    prompt = system_prompt("medical_planning")
    assert "never replace it with another country" in prompt
    assert "do not choose a destination for the user" in prompt
    assert "A value that is missing or null in the profile is not known. Do not fill it in." in prompt
