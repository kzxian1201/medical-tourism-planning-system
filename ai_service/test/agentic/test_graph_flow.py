# ai_service/test/agentic/test_graph_flow.py
"""End-to-end graph behaviour with scripted department agents.

No model or network calls: each department agent is replaced by a fake that
returns a fixed structured response. What is under test is the routing,
state handling, interrupts and resume logic around them.
"""
import warnings
from types import SimpleNamespace

import pytest
from langchain_core.messages import HumanMessage

from ai_service.main import _select
from ai_service.src.agentic.config import AppConfig
from ai_service.src.agentic.graph import graph as graph_module
from ai_service.src.agentic.graph.checkpointing import memory_checkpointer
from ai_service.src.agentic.graph.state import AgentState
from ai_service.src.agentic.graph.subgraphs import logistics_subgraph, medical_subgraph, travel_subgraph
from ai_service.src.agentic.graph.workflow_state import status_of
from ai_service.src.agentic.models import UserProfile
from ai_service.src.agentic.models.common import Money, MoneyRange, ProposalStatus, WorkflowStatus
from ai_service.src.agentic.models.logistics import TravelLogisticsOutput
from ai_service.src.agentic.models.medical import MedicalPlanOption, MedicalPlanningOutput
from ai_service.src.agentic.models.verification import (
    VerificationDecision,
    VerificationOutput,
    VerificationVerdict,
)
from ai_service.src.agentic.models.travel import (
    AccommodationOption,
    FlightOptionSummary,
    FlightSegmentSummary,
    TravelArrangementOutput,
)

STATE_KEYS = set(AgentState.__annotations__)



class FakeAgent:
    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error
        self.calls = 0

    async def ainvoke(self, _input, *args, **kwargs):
        self.calls += 1
        if self.error:
            raise self.error
        return {"structured_response": self.response, "messages": []}


class FakeVerifier:
    """Returns the same type the real VerificationAgent returns.

    An earlier version returned a SimpleNamespace with `.is_valid` and
    `.feedback`. The real VerificationOutput has no `.feedback` (it lives on
    `.verdict.feedback`), so tests built on that fake passed while production
    behaved differently.
    """

    def __init__(self, decision=VerificationDecision.PASS):
        self.decision = decision
        self.calls = 0

    async def verify_plan(self, **_):
        self.calls += 1
        return VerificationOutput(verdict=VerificationVerdict(
            decision=self.decision, feedback="hotel is 40 km from the hospital"))


def medical_option(cost=3000.0, plan_id="kl-1"):
    return MedicalPlanOption(
        id=plan_id,
        treatment_name="Knee replacement",
        clinic_name="KL Ortho Centre",
        clinic_location="Kuala Lumpur",
        estimated_cost=MoneyRange(min=cost, max=cost, currency="USD"),
        required_recovery_days=7,
    )


def travel_output():
    return TravelArrangementOutput(
        flight_suggestions=[FlightOptionSummary(
            id="fl-1",
            total_cost=Money(amount=250, currency="USD"),
            duration="3h",
            airline_names="AirAsia",
            segments=[FlightSegmentSummary(
                departure_iata="CGK", arrival_iata="KUL", departure_time="2026-12-01T08:00",
                arrival_time="2026-12-01T11:00", duration="3h", carrier_code="AK", number="381",
            )],
        )],
        accommodation_suggestions=[AccommodationOption(
            id="h-1", name="Bukit Bintang Suites", location="Bukit Bintang", country="Malaysia",
            city="Kuala Lumpur", cost_per_night=Money(amount=60, currency="USD"),
        )],
    )


def usable_logistics():
    # A logistics plan with content. An empty TravelLogisticsOutput() is not a
    # successful logistics step (owner decision OD-3, 2026-11-14).
    return TravelLogisticsOutput(dietary_recommendations=[{"name": "Halal food court near the clinic"}])


@pytest.fixture
def agents(monkeypatch):
    fakes = SimpleNamespace(
        medical=FakeAgent(MedicalPlanningOutput(medical_plan_options=[medical_option()])),
        travel=FakeAgent(travel_output()),
        logistics=FakeAgent(usable_logistics()),
        verifier=FakeVerifier(),
    )
    monkeypatch.setattr(medical_subgraph, "create_medical_agent", lambda config: fakes.medical)
    monkeypatch.setattr(travel_subgraph, "create_travel_agent", lambda config: fakes.travel)
    monkeypatch.setattr(travel_subgraph, "VerificationAgent", lambda config: fakes.verifier)
    monkeypatch.setattr(logistics_subgraph, "create_logistics_agent", lambda config: fakes.logistics)
    return fakes


@pytest.fixture
def app(agents):
    return graph_module.create_main_graph(AppConfig.from_env(), checkpointer=memory_checkpointer(), enable_interrupts=True)


def profile(budget=5000, origin="Jakarta", departure="2026-12-01", **extra):
    return UserProfile.from_legacy({
        "user_id": "u1",
        "session_id": "s1",
        "nationality": "Indonesian",
        "originCity": origin,
        "departureDate": departure,
        "estimatedBudget": budget,
        **extra,
    })


# S6-B1: synthetic trip dates for flows that must get past the medical recovery
# check. With departure 2026-12-01 they leave 17 days after treatment, covering
# medical_option()'s 7. profile() itself stays undated (missing-date and legacy
# tests rely on that).
DATED_TRIP = {"returnDate": "2026-12-20", "treatmentDate": "2026-12-03"}


def dated_profile(**kw):
    return profile(**{**DATED_TRIP, **kw})


CONFIG = {"configurable": {"thread_id": "t1", "max_retries": 1}}


async def run(app, graph_input):
    """Run until the graph stops; return the update keys each node wrote."""
    written = []
    async for chunk in app.astream(graph_input, CONFIG, stream_mode="updates"):
        for node, update in chunk.items():
            if node != "__interrupt__" and update:
                written.append((node, set(update)))
    return written


def start(text="I need a knee replacement in Malaysia", **profile_kw):
    return {"messages": [HumanMessage(content=text)], "user_input": text, "user_profile": profile(**profile_kw)}


def start_dated(text="I need a knee replacement in Malaysia", **profile_kw):
    """start() with trip dates that pass the medical recovery check (S6-B1)."""
    return start(text, **{**DATED_TRIP, **profile_kw})


@pytest.mark.asyncio
async def test_happy_path_pauses_at_each_approval_then_finalizes(app, agents):
    written = await run(app, start_dated())
    assert (await app.aget_state(CONFIG)).next == ("travel_dept",)

    written += await run(app, None)
    assert (await app.aget_state(CONFIG)).next == ("logistics_dept",)

    written += await run(app, None)
    assert (await app.aget_state(CONFIG)).next == ("finalize",)

    written += await run(app, None)
    snapshot = await app.aget_state(CONFIG)
    assert snapshot.next == ()

    proposal = snapshot.values["final_proposal"]
    assert proposal.status == ProposalStatus.PLAN_FINALIZED
    assert proposal.medical_plan.selected_plan.id == "kl-1"
    assert proposal.flights.selected_flight.id == "fl-1"
    assert proposal.accommodation.selected_accommodation.id == "h-1"
    assert proposal.total_estimated_budget.amount > 3000
    assert status_of(snapshot.values) == WorkflowStatus.COMPLETED

    # LangGraph drops keys that aren't in the state schema without a word,
    # which is how status/error updates used to vanish.
    for node, keys in written:
        assert keys <= STATE_KEYS, f"{node} wrote undeclared keys {keys - STATE_KEYS}"


@pytest.mark.asyncio
async def test_refused_request_never_reaches_planning(app, agents):
    await run(app, start("I want to sell kidney for money"))
    snapshot = await app.aget_state(CONFIG)

    assert agents.medical.calls == 0
    assert snapshot.next == ()
    assert snapshot.values["final_proposal"].status == ProposalStatus.BLOCKED


@pytest.mark.asyncio
async def test_far_over_budget_stops_before_travel(app, agents):
    await run(app, start(budget=2000))  # plan costs 3000, 50% over
    snapshot = await app.aget_state(CONFIG)

    assert agents.travel.calls == 0
    assert snapshot.next == ()
    assert status_of(snapshot.values) == WorkflowStatus.NEEDS_REVIEW
    assert snapshot.values["final_proposal"].status == ProposalStatus.NEEDS_REVIEW


@pytest.mark.asyncio
async def test_slightly_over_budget_warns_and_continues(app, agents):
    await run(app, start(budget=2700))  # about 11% over
    snapshot = await app.aget_state(CONFIG)

    assert snapshot.next == ("travel_dept",)
    assert "above your budget" in snapshot.values["final_selected_medical_plan"].brief_description


@pytest.mark.asyncio
async def test_choosing_the_over_budget_plan_anyway_resumes_travel(app, agents):
    await run(app, start(budget=2000))
    await _select(SimpleNamespace(graph=app), CONFIG, "kl-1")

    assert (await app.aget_state(CONFIG)).next == ("travel_dept",)
    await run(app, None)
    assert agents.travel.calls == 1


@pytest.mark.asyncio
async def test_missing_origin_asks_instead_of_searching(app, agents):
    await run(app, start(origin=None))
    await run(app, None)  # approve the medical plan
    snapshot = await app.aget_state(CONFIG)

    assert agents.travel.calls == 0
    assert status_of(snapshot.values) == WorkflowStatus.NEEDS_INPUT
    assert snapshot.values["final_proposal"].status == ProposalStatus.DRAFT


@pytest.mark.asyncio
async def test_medical_failure_ends_with_failed_proposal(app, agents):
    agents.medical.error = RuntimeError("provider timeout")
    await run(app, start())
    snapshot = await app.aget_state(CONFIG)

    assert snapshot.next == ()
    assert snapshot.values["final_proposal"].status == ProposalStatus.FAILED
    # WS-F: the provider error is logged, never shown to the user.
    message = snapshot.values["workflow"].errors[-1].message
    assert "provider timeout" not in message and message.startswith("Medical planning failed")


@pytest.mark.asyncio
async def test_rejected_travel_plan_is_not_finalized(app, agents):
    agents.verifier.decision = VerificationDecision.BLOCK
    await run(app, start_dated())
    nodes = [node for node, _ in await run(app, None)]
    snapshot = await app.aget_state(CONFIG)

    # Went straight to the early-exit node; never offered logistics.
    # (Checking logistics.calls would prove nothing: with this profile the
    # logistics department skips itself anyway.)
    assert "close_early" in nodes
    assert snapshot.next == ()
    assert snapshot.values["final_proposal"].status == ProposalStatus.FAILED


@pytest.mark.asyncio
async def test_checkpoints_load_without_unregistered_type_warnings(app, agents, caplog):
    # LangGraph logs this (it is not a Python warning), so check the log records.
    with caplog.at_level("WARNING"), warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        await run(app, start())
        await app.aget_state(CONFIG)
    seen = [r.getMessage() for r in caplog.records] + [str(w.message) for w in caught]
    assert not [m for m in seen if "unregistered" in m.lower()]


@pytest.mark.asyncio
async def test_unregistered_type_check_would_catch_a_plain_memorysaver(agents, caplog):
    # Control for the test above: same run without our serializer must complain.
    from langgraph.checkpoint.memory import MemorySaver
    plain = graph_module.create_main_graph(AppConfig.from_env(), checkpointer=MemorySaver(), enable_interrupts=True)
    with caplog.at_level("WARNING"):
        await run(plain, start())
        await plain.aget_state(CONFIG)
    assert any("unregistered" in r.getMessage().lower() for r in caplog.records)


def _weather(condition, temps):
    from ai_service.src.agentic.models.travel import WeatherData
    return WeatherData(city="Kuala Lumpur", date_range="1-7 Dec", temperature_range=temps,
                       precipitation_probability="20%", condition=condition, weather_advice="")


@pytest.mark.parametrize("weather, expected", [
    (_weather("Thunderstorms", "24-31°C"), "Rain is forecast"),
    (_weather("Sunny", "26-34°C"), "High temperatures"),
    (_weather("Cloudy", "23-30°C"), None),
    (None, None),
])
def test_weather_disclaimer(weather, expected):
    text = graph_module._build_dynamic_disclaimer(False, weather)
    if expected:
        assert expected in text
    else:
        assert "forecast" not in text


def test_disclaimer_flags_estimated_flights():
    assert "estimates" in graph_module._build_dynamic_disclaimer(True, None)


@pytest.mark.parametrize("companions, expected", [(None, 1), (2, 3)])
def test_travel_prompt_states_party_size(companions, expected):
    data = {"user_id": "u", "originCity": "Dhaka", "departureDate": "2026-12-01"}
    if companions is not None:
        data["accompanyingGuests"] = companions
    state = {"user_profile": UserProfile.from_legacy(data), "messages": [], "user_input": ""}

    prompt = travel_subgraph._build_travel_prompt(state)["messages"][0].content

    assert f"adults={expected}" in prompt
    assert "current_trip.origin_city" in prompt
