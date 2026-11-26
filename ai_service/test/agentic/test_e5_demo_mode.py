# ai_service/test/agentic/test_e5_demo_mode.py
"""E-5.0: deterministic demo mode.

GOCARE_DEMO_MODE=1 replaces all four model calls (medical, travel and
logistics agents, and the verifier) with scripted agents that return the
shared synthetic scenario. These tests cover the switch itself: strict
parsing, all-four-or-nothing, fail-closed startup, production refusal, the
parse path, the scenario's labelling, and that demo mode off still selects
the real model paths (with safe test doubles; no provider is ever called).
The full workflow through the API is in test_e5a_workflow.py.
"""
import json
import re

import pytest
from fastapi.testclient import TestClient

from ai_service.src.agentic.agents import (medical_planning_agent, travel_arrangement_agent,
                                           travel_logistics_agent, verification_agent)
from ai_service.src.agentic.agents.medical_planning_agent import create_medical_agent
from ai_service.src.agentic.agents.travel_arrangement_agent import create_travel_agent
from ai_service.src.agentic.agents.travel_logistics_agent import create_logistics_agent
from ai_service.src.agentic.agents.verification_agent import VerificationAgent
from ai_service.src.agentic.config import AppConfig, demo_mode_from_env
from ai_service.src.agentic.demo import scenario, scripted_agents
from ai_service.src.agentic.demo.scripted_agents import (DemoModeError, ScriptedAgent, assert_demo_ready,
                                                         invocations, scripted_agent)
from ai_service.src.agentic.models import (MedicalPlanningOutput, TravelArrangementOutput, TravelLogisticsOutput,
                                           VerificationOutput)
from ai_service.src.agentic.models.medical import stamp_recovery_provenance
from ai_service.src.agentic.models.verification import VerificationDecision
from ai_service.src.agentic.tools.medical_catalogue import load_catalogue
from test_e4_medical_catalogue import build_kb
from test_e5a_workflow import demo_env, no_network, real_model_paths  # noqa: F401  (fixtures)

FACTORIES = {"medical": create_medical_agent, "travel": create_travel_agent, "logistics": create_logistics_agent}
AGENT_MODULES = (medical_planning_agent, travel_arrangement_agent, travel_logistics_agent, verification_agent)


def demo_config(on=True):
    config = AppConfig()
    config.demo_mode = on
    return config


# ---------------------------------------------------------------------------
# The switch
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("raw, expected", [
    (None, False), ("", False), ("0", False), ("false", False), ("off", False), (" No ", False),
    ("1", True), ("true", True), ("ON", True), (" yes ", True),
])
def test_the_switch_is_strict_on_or_off(monkeypatch, raw, expected):
    if raw is None:
        monkeypatch.delenv("GOCARE_DEMO_MODE", raising=False)
    else:
        monkeypatch.setenv("GOCARE_DEMO_MODE", raw)
    assert demo_mode_from_env() is expected
    assert AppConfig.from_env().demo_mode is expected


@pytest.mark.parametrize("raw", ["2", "demo", "enabled", "true-ish"])
def test_an_invalid_switch_value_stops_configuration(monkeypatch, raw):
    monkeypatch.setenv("GOCARE_DEMO_MODE", raw)
    with pytest.raises(ValueError, match="GOCARE_DEMO_MODE"):
        AppConfig.from_env()


def test_demo_mode_is_off_by_default():
    assert AppConfig().demo_mode is False


# ---------------------------------------------------------------------------
# All four replaced together, never a real model path
# ---------------------------------------------------------------------------

def test_demo_mode_replaces_all_four_model_calls_and_builds_no_model(demo_env, real_model_paths):
    agents = {role: factory(demo_config()) for role, factory in FACTORIES.items()}
    verifier = VerificationAgent(demo_config())

    assert all(isinstance(a, ScriptedAgent) for a in agents.values())
    assert set(verifier.agents) == VerificationAgent.VALID_SCOPES
    assert all(isinstance(a, ScriptedAgent) for a in verifier.agents.values())
    assert verifier.llm is None
    assert real_model_paths == []


@pytest.mark.asyncio
async def test_scripted_outputs_are_parsed_like_model_output(demo_env, real_model_paths):
    expected = {"medical": MedicalPlanningOutput, "travel": TravelArrangementOutput,
                "logistics": TravelLogisticsOutput}
    for role, factory in FACTORIES.items():
        response = await factory(demo_config()).ainvoke({"messages": []})
        assert type(response["structured_response"]) is expected[role]
        assert response["messages"][0].content == scenario.output_text(scripted_agents._ROLES[role][1])

    # The parsed output keeps model_fields_set, so the S6-B1 stamp sees what was supplied.
    medical = (await create_medical_agent(demo_config()).ainvoke({}))["structured_response"]
    stamped = [stamp_recovery_provenance(o) for o in medical.medical_plan_options]
    assert [o.recovery_days_attested for o in stamped] == [True, True]
    assert medical.medical_plan_options[1].estimated_cost is None             # unknown stays unknown
    assert dict(invocations) == {"medical": 2, "travel": 1, "logistics": 1}
    assert real_model_paths == []


@pytest.mark.asyncio
async def test_the_scripted_verifier_runs_through_the_real_verify_plan(demo_env, real_model_paths):
    verifier = VerificationAgent(demo_config())
    result = await verifier.verify_plan(user_profile={"origin_city": "Jakarta"}, plan_data={"flight": "demo-fl-1"})
    assert isinstance(result, VerificationOutput)
    assert result.verdict.decision is VerificationDecision.PASS
    assert "not an independent verification" in result.verdict.feedback
    # verify_plan's own input checks still apply in demo mode.
    with pytest.raises(ValueError):
        await verifier.verify_plan(user_profile={}, plan_data={}, scope="hotel")
    with pytest.raises(TypeError):
        await verifier.verify_plan(user_profile={}, plan_data={"when": float("nan")})
    assert dict(invocations) == {"verifier:travel": 1}
    assert real_model_paths == []


# ---------------------------------------------------------------------------
# Fail-closed: production, broken scenario, startup
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("variable, value", [("GOCARE_ENV", "prod"), ("GOCARE_ENV", "production"), ("ENV", "prod")])
def test_demo_mode_is_refused_in_production(monkeypatch, demo_env, real_model_paths, variable, value):
    monkeypatch.delenv("GOCARE_ENV", raising=False)
    monkeypatch.setenv(variable, value)
    for factory in FACTORIES.values():
        with pytest.raises(DemoModeError, match="production"):
            factory(demo_config())
    with pytest.raises(DemoModeError, match="production"):
        VerificationAgent(demo_config())
    with pytest.raises(DemoModeError, match="production"):
        assert_demo_ready()
    assert real_model_paths == []                                     # refused, never fell back


def test_the_service_does_not_start_in_production_with_demo_mode(monkeypatch, demo_env, real_model_paths, no_network):
    monkeypatch.setenv("GOCARE_ENV", "prod")
    from ai_service.main import app
    with pytest.raises(DemoModeError, match="production"):
        with TestClient(app):
            pass
    assert real_model_paths == [] and no_network == []


def test_a_broken_scripted_agent_stops_startup_without_falling_back(monkeypatch, demo_env, real_model_paths, no_network):
    schema, _ = scripted_agents._ROLES["logistics"]
    monkeypatch.setitem(scripted_agents._ROLES, "logistics", (schema, {"local_transport_suggestions": "not a list"}))
    from ai_service.main import app
    with pytest.raises(ValueError):
        with TestClient(app):
            pass
    assert real_model_paths == [] and no_network == []


def test_a_missing_scripted_agent_stops_startup(monkeypatch, demo_env, real_model_paths, no_network):
    monkeypatch.delitem(scripted_agents._ROLES, "verifier")
    from ai_service.main import app
    with pytest.raises(DemoModeError):
        with TestClient(app):
            pass
    assert real_model_paths == [] and no_network == []


def test_an_unknown_role_has_no_scripted_agent():
    with pytest.raises(DemoModeError):
        scripted_agent("insurance")
    with pytest.raises(DemoModeError):
        scripted_agent("verifier")                                    # only through scripted_verifier_agents()


def test_startup_logs_the_demo_banner(demo_env, real_model_paths, no_network, caplog):
    from ai_service.main import app
    with caplog.at_level("WARNING"), TestClient(app) as client:
        assert client.get("/health").json()["status"] == "ok"
    assert any("DEMO MODE" in r.getMessage() and scenario.SCENARIO_ID in r.getMessage() for r in caplog.records)
    assert real_model_paths == [] and no_network == []


# ---------------------------------------------------------------------------
# Demo mode off: the real model paths are still the ones selected
# ---------------------------------------------------------------------------

@pytest.fixture
def model_doubles(monkeypatch):
    """Record which model paths are built; return offline fakes (never a provider)."""
    from langchain_core.language_models.fake_chat_models import FakeListChatModel
    built = []

    class InertAgent:
        pass

    for module in AGENT_MODULES:
        short = module.__name__.rsplit(".", 1)[-1]
        monkeypatch.setattr(module, "get_model", lambda role, config=None, _s=short:
                            built.append((_s, "get_model", role)) or FakeListChatModel(responses=["{}"]))
        monkeypatch.setattr(module, "create_agent",
                            lambda *a, _s=short, **k: built.append((_s, "create_agent")) or InertAgent())
    return built


def test_demo_mode_off_selects_the_real_model_paths(monkeypatch, model_doubles):
    monkeypatch.delenv("GOCARE_DEMO_MODE", raising=False)
    invocations.clear()
    config = AppConfig.from_env()
    assert config.demo_mode is False
    for factory in FACTORIES.values():
        assert not isinstance(factory(config), ScriptedAgent)
    verifier = VerificationAgent(config)

    assert not any(isinstance(a, ScriptedAgent) for a in verifier.agents.values())
    assert ("medical_planning_agent", "get_model", "planner") in model_doubles
    assert ("travel_arrangement_agent", "get_model", "planner") in model_doubles
    assert ("travel_logistics_agent", "get_model", "planner") in model_doubles
    assert ("verification_agent", "get_model", "verifier") in model_doubles
    assert model_doubles.count(("verification_agent", "create_agent")) == len(VerificationAgent.VALID_SCOPES)
    assert dict(invocations) == {}


def test_demo_mode_off_starts_the_service_on_the_real_paths_without_a_banner(monkeypatch, model_doubles,
                                                                            no_network, caplog):
    monkeypatch.delenv("GOCARE_DEMO_MODE", raising=False)
    monkeypatch.setenv("POSTGRES_URI", "")
    monkeypatch.setenv("GOCARE_RUN_REPORTS", "0")
    monkeypatch.setenv("GOOGLE_API_KEY", "test-not-used")
    invocations.clear()
    from ai_service.main import app
    with caplog.at_level("WARNING"), TestClient(app):
        pass
    assert {entry[0] for entry in model_doubles} == {m.__name__.rsplit(".", 1)[-1] for m in AGENT_MODULES}
    assert not any("DEMO MODE" in r.getMessage() for r in caplog.records)
    assert dict(invocations) == {} and no_network == []


# ---------------------------------------------------------------------------
# The scenario: explicit dates, fictional names, labelled, no claims
# ---------------------------------------------------------------------------

def _options():
    yield from scenario.MEDICAL_OUTPUT["medical_plan_options"]
    yield from scenario.TRAVEL_OUTPUT["flight_suggestions"]
    yield from scenario.TRAVEL_OUTPUT["accommodation_suggestions"]
    yield from scenario.LOGISTICS_OUTPUT["local_transport_suggestions"]


def test_the_treatment_date_is_explicit_user_input_and_no_planner_output_has_dates_for_it():
    assert scenario.DEMO_PROFILE["treatmentDate"] == scenario.TREATMENT_DATE == "2026-12-03"
    assert scenario.DEMO_PROFILE["departureDate"] == "2026-12-01"
    assert scenario.DEMO_PROFILE["returnDate"] == "2026-12-22"
    for output in (scenario.MEDICAL_OUTPUT, scenario.TRAVEL_OUTPUT, scenario.LOGISTICS_OUTPUT,
                   scenario.VERIFIER_OUTPUT):
        text = json.dumps(output).lower()
        assert "treatment_date" not in text and "return_date" not in text


def test_every_scenario_option_is_labelled_synthetic_and_has_a_fictional_name():
    for option in _options():
        assert option["provenance"]["is_mock_data"] is True, option["id"]
        name = option.get("clinic_name") or option.get("airline_names") or option.get("name") or option["service_name"]
        assert "(synthetic)" in name, option["id"]
    for item in (scenario.LOGISTICS_OUTPUT["additional_local_services_suggestions"]
                 + scenario.LOGISTICS_OUTPUT["dietary_recommendations"]):
        assert item["is_mock_data"] is True and "(synthetic)" in item["name"]


def test_no_scenario_facility_or_treatment_matches_the_catalogue(tmp_path):
    catalogue = load_catalogue(build_kb(tmp_path))                     # fixture KB with real catalogue names
    for option in scenario.MEDICAL_OUTPUT["medical_plan_options"]:
        assert catalogue.match("hospital", option["clinic_name"]) is None
        assert catalogue.match("treatment", option["treatment_name"]) is None


def test_the_scenario_claims_no_booking_confirmation_or_availability():
    text = json.dumps([scenario.MEDICAL_OUTPUT, scenario.TRAVEL_OUTPUT, scenario.LOGISTICS_OUTPUT])
    for match in re.finditer(r"\b(booked|confirmed|reserved|guaranteed)\b", text, re.I):
        assert text[max(0, match.start() - 4):match.start()].lower() == "not ", match.group()
    for hotel in scenario.TRAVEL_OUTPUT["accommodation_suggestions"]:
        assert hotel["availability"] == "Unknown"
    assert scenario.LOGISTICS_OUTPUT.get("airport_pick_up_details") is None


def test_unknown_prices_are_null_never_zero():
    assert scenario.MEDICAL_OUTPUT["medical_plan_options"][1]["estimated_cost"] is None
    assert scenario.TRAVEL_OUTPUT["flight_suggestions"][1]["total_cost"] is None
    assert scenario.TRAVEL_OUTPUT["accommodation_suggestions"][1]["cost_per_night"] is None
    assert '"amount": 0' not in json.dumps([scenario.MEDICAL_OUTPUT, scenario.TRAVEL_OUTPUT,
                                           scenario.LOGISTICS_OUTPUT])


def test_the_scenario_is_priced_in_usd_only():
    currencies = set(re.findall(r'"currency": "([A-Z]{3})"', json.dumps([scenario.MEDICAL_OUTPUT,
                                                                           scenario.TRAVEL_OUTPUT])))
    assert currencies == {"USD"}
    assert scenario.DEMO_PROFILE["estimatedBudget"]["currency"] == "USD"
