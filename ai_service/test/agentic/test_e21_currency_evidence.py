# ai_service/test/agentic/test_e21_currency_evidence.py
"""E-2.1: the system-owned currency evidence record (owner decision D-4c, option (iii)).

E-2.0 showed that "currency stated" can only be read off the parsed object at the
department node. These tests pin down that each department records it there, that
the record (not model_fields_set) is what counts later, and that a missing or
mismatched record is never evidence.
"""
import json

import pytest
from langchain.agents.structured_output import ProviderStrategy, ProviderStrategyBinding
from langchain_core.messages import AIMessage

from ai_service.src.agentic.graph.state import AgentState, merge_currency_evidence
from ai_service.src.agentic.models.common import Money, MoneyRange
from ai_service.src.agentic.models.currency_evidence import (
    currency_established,
    logistics_currency_record,
    medical_currency_record,
    option_key,
    travel_currency_record,
)
from ai_service.src.agentic.models.logistics import TravelLogisticsOutput
from ai_service.src.agentic.models.medical import MedicalPlanningOutput
from ai_service.src.agentic.models.travel import TravelArrangementOutput
from test_graph_flow import CONFIG, agents, app, medical_option, run, start_dated, travel_output  # noqa: F401


def parse(schema, payload):
    binding = ProviderStrategyBinding.from_schema_spec(ProviderStrategy(schema=schema).schema_spec)
    return binding.parse(AIMessage(content=json.dumps(payload)))


def flight(fid, cost):
    return {"id": fid, "duration": "3h", "total_cost": cost}


def hotel(hid, **prices):
    return {"id": hid, "name": "Suites", "location": "Bukit Bintang", "country": "Malaysia",
            "city": "Kuala Lumpur", **prices}


# ---------------------------------------------------------------------------
# What each department records
# ---------------------------------------------------------------------------

def test_travel_record_lists_only_stated_currencies():
    out = parse(TravelArrangementOutput, {
        "flight_suggestions": [flight("fl-1", {"amount": 250}), flight("fl-2", {"amount": 300, "currency": "usd"})],
        "accommodation_suggestions": [hotel("h-1", cost_per_night={"amount": 250, "currency": "MYR"},
                                            total_cost_estimate={"amount": 900})]})

    assert travel_currency_record(out) == {
        "flight:fl-1": {}, "flight:fl-2": {"total_cost": "USD"},
        "hotel:h-1": {"cost_per_night": "MYR"},
    }


def test_medical_record_lists_only_stated_currencies():
    out = parse(MedicalPlanningOutput, {"medical_plan_options": [
        {"id": "kl-1", "estimated_cost": {"min": 1, "max": 2, "currency": "USD"}},
        {"id": "kl-2", "estimated_cost": {"min": 1, "max": 2}},
        {"estimated_cost": {"min": 1, "max": 2, "currency": "USD"}},      # no id: not recorded
    ]})
    assert medical_currency_record(out.medical_plan_options) == {"medical:kl-1": {"estimated_cost": "USD"},
                                                                 "medical:kl-2": {}}


def test_a_duplicate_option_id_is_never_evidence():
    out = parse(TravelArrangementOutput, {"flight_suggestions": [
        flight("fl-1", {"amount": 250, "currency": "USD"}), flight("fl-1", {"amount": 260})]})
    assert "flight:fl-1" not in travel_currency_record(out)


@pytest.mark.parametrize("extra, expected", [({"currency": "MYR"}, {"estimated_cost_per_transfer": "MYR"}), ({}, {})])
def test_logistics_record(extra, expected):
    out = parse(TravelLogisticsOutput, {"airport_pick_up_details": {
        "id": "t-1", "service_name": "Van", "type": "van", "provider": "P", "country": "Malaysia",
        "city": "Kuala Lumpur", "estimated_cost_per_transfer": {"amount": 40, **extra}}})
    assert logistics_currency_record(out) == {"plan": expected}


def test_logistics_record_without_a_pickup_or_for_a_dict_result():
    assert logistics_currency_record(TravelLogisticsOutput()) == {"plan": {}}
    assert logistics_currency_record({"airport_pick_up_details": {}}) == {"plan": {}}


# ---------------------------------------------------------------------------
# Reading the record
# ---------------------------------------------------------------------------

EVIDENCE = {"travel": {"flight:fl-1": {"total_cost": "USD"}, "flight:fl-2": {}}}


@pytest.mark.parametrize("key, currency, expected", [
    ("flight:fl-1", "USD", True),
    ("flight:fl-1", "usd", True),
    ("flight:fl-1", "MYR", False),     # the record belongs to a different value
    ("flight:fl-2", "USD", False),     # recorded as not stated
    ("flight:fl-9", "USD", False),     # no record
    (None, "USD", False),
])
def test_currency_established(key, currency, expected):
    assert currency_established(EVIDENCE, "travel", key, "total_cost", currency) is expected


@pytest.mark.parametrize("evidence", [None, {}, {"travel": None}, "garbage"])
def test_no_record_is_never_evidence(evidence):
    assert currency_established(evidence, "travel", "flight:fl-1", "total_cost", "USD") is False


def test_option_key():
    assert option_key("flight", {"id": "fl-1"}) == "flight:fl-1"
    assert option_key("medical", {"id": None}) is None
    assert option_key("hotel", None) is None


def test_each_department_replaces_only_its_own_part():
    merged = merge_currency_evidence({"medical": {"medical:a": {}}, "travel": {"flight:x": {}}},
                                     {"travel": {"flight:y": {"total_cost": "USD"}}})
    assert merged == {"medical": {"medical:a": {}}, "travel": {"flight:y": {"total_cost": "USD"}}}
    assert merge_currency_evidence(None, None) == {}
    assert "currency_evidence" in AgentState.__annotations__


# ---------------------------------------------------------------------------
# In the graph
# ---------------------------------------------------------------------------

def _travel_with_unstated_hotel():
    out = travel_output()                       # flight states USD (E-2.3 fixture)
    out.accommodation_suggestions[0].cost_per_night = Money(amount=60)   # left to the default
    # IC-2 (2026-12-02): with the wheelchair need below, a hotel without any accessibility evidence now stops at
    # verification (unknown is never support). The hotel states the feature so logistics still runs here.
    out.accommodation_suggestions[0].accessibility_features = ["Wheelchair accessible"]
    return out


@pytest.mark.asyncio
async def test_the_graph_records_evidence_at_each_department(app, agents):
    agents.travel.response = _travel_with_unstated_hotel()
    # Accessibility needs make the logistics department run (demo persona).
    await run(app, start_dated(accessibilityNeeds=["Wheelchair access"]))   # medical
    await run(app, None)               # travel, pauses before logistics
    await run(app, None)               # logistics, pauses before finalize
    state = (await app.aget_state(CONFIG)).values
    evidence = state["currency_evidence"]

    assert state["logistics_plan"] is not None
    assert evidence["medical"] == {"medical:kl-1": {"estimated_cost": "USD"}}
    assert evidence["travel"] == {"flight:fl-1": {"total_cost": "USD"}, "hotel:h-1": {}}
    assert evidence["logistics"] == {"plan": {}}                            # no pickup priced


@pytest.mark.asyncio
async def test_skipped_logistics_writes_no_record(app, agents):
    await run(app, start_dated())
    for _ in range(2):
        await run(app, None)
    state = (await app.aget_state(CONFIG)).values
    assert state["logistics_plan"] is None and "logistics" not in state["currency_evidence"]


@pytest.mark.asyncio
async def test_after_a_pause_the_record_still_says_not_stated(app, agents):
    # Loaded from the checkpoint, the hotel's Money claims a stated currency
    # (E-2.0). The record written at parse time does not change.
    agents.travel.response = _travel_with_unstated_hotel()
    await run(app, start_dated())
    await run(app, None)
    state = (await app.aget_state(CONFIG)).values
    hotel_price = state["final_selected_accommodation"].cost_per_night

    assert "currency" in hotel_price.model_fields_set                     # false evidence
    assert currency_established(state["currency_evidence"], "travel", "hotel:h-1",
                                "cost_per_night", hotel_price.currency) is False


@pytest.mark.asyncio
async def test_an_unstated_medical_currency_is_recorded_as_such(app, agents):
    option = medical_option()
    option.estimated_cost = MoneyRange(min=3000, max=3000)          # left to the default
    agents.medical.response.medical_plan_options = [option]
    await run(app, start_dated())
    evidence = (await app.aget_state(CONFIG)).values["currency_evidence"]
    assert evidence["medical"] == {"medical:kl-1": {}}
