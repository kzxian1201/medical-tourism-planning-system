# ai_service/test/agentic/test_e20_currency_evidence_boundary.py
"""E-2.0: where can "currency stated" be told apart from "currency left to the default"?

Tests only. They record how the installed stack behaves today; no production code
is patched and no provenance is stamped here. Everything is offline: the model is a
scripted fake chat model, nothing reaches a provider.

Money.currency defaults to "USD" (models/common.py). After parsing, a stated "USD"
and an omitted one hold the same value, so only pydantic's model_fields_set can
tell them apart. Findings pinned below:

  E20-1  ProviderStrategy parsing (json.loads -> TypeAdapter.validate_python) keeps
         the difference for every priced field the budget uses.
  E20-2  The difference is still there where a department node reads
         structured_response, including when the agent runs inside a parent graph
         that has a checkpointer.
  E20-3  After a checkpoint round-trip it is gone, and wrongly: an omitted
         currency then looks stated.
  E20-4  model_dump() -> model_validate() does the same.
  E20-5  Before E-2.3 the shared graph-flow fixtures never stated a currency
         (so every graph test priced with defaults); E-2.3 made them state USD.

Consequence (D-4c): evidence can only be recorded at the department node, right
after structured_response is read and before anything is checkpointed, and must
be kept apart from the model (a system-owned record). Reading model_fields_set
anywhere later would turn defaults into "evidence".
"""
import json
from typing import Optional

import pytest
from langchain.agents import create_agent
from langchain.agents.structured_output import ProviderStrategy, ProviderStrategyBinding
from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage, HumanMessage
from langgraph.graph import END, START, StateGraph
from typing_extensions import TypedDict

from ai_service.src.agentic.graph.checkpointing import make_serializer, memory_checkpointer
from ai_service.src.agentic.models.common import Money
from ai_service.src.agentic.models.logistics import TravelLogisticsOutput
from ai_service.src.agentic.models.medical import MedicalPlanningOutput
from ai_service.src.agentic.models.travel import TravelArrangementOutput
from test_graph_flow import medical_option, travel_output


def stated(money) -> bool:
    return "currency" in money.model_fields_set


def parse(schema, payload: dict):
    """The installed ProviderStrategy parse path, exactly as create_agent uses it."""
    binding = ProviderStrategyBinding.from_schema_spec(ProviderStrategy(schema=schema).schema_spec)
    return binding.parse(AIMessage(content=json.dumps(payload)))


def flight(cost: dict, fid="fl-1") -> dict:
    return {"id": fid, "duration": "3h", "total_cost": cost}


def hotel(**prices) -> dict:
    return {"id": "h-1", "name": "Suites", "location": "Bukit Bintang", "country": "Malaysia",
            "city": "Kuala Lumpur", **prices}


def travel_payload(cost: dict) -> dict:
    return {"flight_suggestions": [flight(cost)], "accommodation_suggestions": [hotel(cost_per_night=cost)]}


class ScriptedModel(FakeMessagesListChatModel):
    """A fake chat model that create_agent can bind (no tools are used)."""

    def bind_tools(self, tools, **kwargs):
        return self.bind(**kwargs)


def scripted_agent(schema, payload: dict):
    model = ScriptedModel(responses=[AIMessage(content=json.dumps(payload))])
    return create_agent(model=model, tools=[], response_format=ProviderStrategy(schema=schema))


# ---------------------------------------------------------------------------
# E20-1: the parse boundary
# ---------------------------------------------------------------------------

CASES = [
    # (json for the money object, stated?, resulting currency)
    ({"amount": 250, "currency": "USD"}, True, "USD"),
    ({"amount": 250}, False, "USD"),                       # schema default
    ({"amount": 250, "currency": "myr"}, True, "MYR"),     # explicit, normalised
]


@pytest.mark.parametrize("cost, expect_stated, currency", CASES)
def test_E20_1_flight_and_hotel_prices_keep_stated_vs_default(cost, expect_stated, currency):
    out = parse(TravelArrangementOutput, travel_payload(cost))
    flight_cost = out.flight_suggestions[0].total_cost
    nightly = out.accommodation_suggestions[0].cost_per_night

    assert (stated(flight_cost), flight_cost.currency) == (expect_stated, currency)
    assert (stated(nightly), nightly.currency) == (expect_stated, currency)


@pytest.mark.parametrize("cost, expect_stated, currency", CASES)
def test_E20_1_hotel_total_estimate_keeps_stated_vs_default(cost, expect_stated, currency):
    out = parse(TravelArrangementOutput, {"flight_suggestions": [],
                                          "accommodation_suggestions": [hotel(total_cost_estimate=cost)]})
    total = out.accommodation_suggestions[0].total_cost_estimate
    assert (stated(total), total.currency) == (expect_stated, currency)


@pytest.mark.parametrize("extra, expect_stated, currency", [
    ({"currency": "USD"}, True, "USD"), ({}, False, "USD"), ({"currency": "EUR"}, True, "EUR")])
def test_E20_1_medical_cost_range_keeps_stated_vs_default(extra, expect_stated, currency):
    out = parse(MedicalPlanningOutput, {"medical_plan_options": [
        {"id": "kl-1", "treatment_name": "Knee replacement", "estimated_cost": {"min": 9000, "max": 12000, **extra}}]})
    cost = out.medical_plan_options[0].estimated_cost
    assert (stated(cost), cost.currency) == (expect_stated, currency)


@pytest.mark.parametrize("extra, expect_stated", [({"currency": "MYR"}, True), ({}, False)])
def test_E20_1_logistics_transfer_cost_keeps_stated_vs_default(extra, expect_stated):
    out = parse(TravelLogisticsOutput, {"airport_pick_up_details": {
        "id": "t-1", "service_name": "Accessible van", "type": "van", "provider": "KL Transfers",
        "country": "Malaysia", "city": "Kuala Lumpur",
        "estimated_cost_per_transfer": {"amount": 40, **extra}}})
    transfer = out.airport_pick_up_details.estimated_cost_per_transfer
    assert stated(transfer) is expect_stated


def test_E20_1_free_form_dicts_are_kept_as_written():
    # Insurance and other services are free-form dicts (List[Dict[str, Any]]): no
    # default is ever filled in, so a "currency" key there was written by the model.
    out = parse(TravelLogisticsOutput, {"additional_local_services_suggestions": [
        {"type": "insurance", "premium": {"amount": 80}}, {"type": "insurance", "premium": {"amount": 80, "currency": "USD"}}]})
    first, second = out.additional_local_services_suggestions
    assert "currency" not in first["premium"] and second["premium"]["currency"] == "USD"

    restored = make_serializer().loads_typed(make_serializer().dumps_typed(out))
    assert "currency" not in restored.additional_local_services_suggestions[0]["premium"]


def test_E20_1_a_null_currency_is_not_defaulted_it_fails_to_parse():
    # Money.currency always has a default, so "missing" can only mean omitted.
    # An explicit null is not replaced by the default: the whole output is rejected.
    with pytest.raises(ValueError):
        parse(TravelArrangementOutput, travel_payload({"amount": 250, "currency": None}))


def test_E20_1_the_value_alone_cannot_tell_them_apart():
    explicit = parse(TravelArrangementOutput, travel_payload({"amount": 250, "currency": "USD"}))
    default = parse(TravelArrangementOutput, travel_payload({"amount": 250}))
    a, b = explicit.flight_suggestions[0].total_cost, default.flight_suggestions[0].total_cost
    assert a == b and a.model_dump() == b.model_dump()      # identical data...
    assert stated(a) and not stated(b)                      # ...only the fields-set record differs


# ---------------------------------------------------------------------------
# E20-2: where the department node reads structured_response
# ---------------------------------------------------------------------------

MIXED = {"flight_suggestions": [flight({"amount": 250}, "fl-1"), flight({"amount": 300, "currency": "USD"}, "fl-2")],
         "accommodation_suggestions": []}


@pytest.mark.asyncio
async def test_E20_2_create_agent_hands_the_node_the_parsed_object_with_its_record():
    response = await scripted_agent(TravelArrangementOutput, MIXED).ainvoke(
        {"messages": [HumanMessage(content="plan")]})
    out = response["structured_response"]

    assert isinstance(out, TravelArrangementOutput)
    assert [stated(f.total_cost) for f in out.flight_suggestions] == [False, True]


class _S(TypedDict, total=False):
    out: Optional[TravelArrangementOutput]
    at_node: Optional[list]
    after_resume: Optional[list]


def _graph_around(agent):
    """A parent graph like ours: a node runs the agent, then an approval pause."""
    async def department(state):
        response = await agent.ainvoke({"messages": [HumanMessage(content="plan")]})
        out = response["structured_response"]
        return {"out": out, "at_node": [stated(f.total_cost) for f in out.flight_suggestions]}

    async def after_pause(state):
        return {"after_resume": [stated(f.total_cost) for f in state["out"].flight_suggestions]}

    g = StateGraph(_S)
    g.add_node("department", department)
    g.add_node("after_pause", after_pause)
    g.add_edge(START, "department")
    g.add_edge("department", "after_pause")
    g.add_edge("after_pause", END)
    return g.compile(checkpointer=memory_checkpointer(), interrupt_before=["after_pause"])


@pytest.mark.asyncio
async def test_E20_2_inside_a_checkpointed_parent_graph_the_node_still_sees_the_record():
    app = _graph_around(scripted_agent(TravelArrangementOutput, MIXED))
    config = {"configurable": {"thread_id": "e20"}}

    await app.ainvoke({}, config)
    snapshot = await app.aget_state(config)

    assert snapshot.values["at_node"] == [False, True]


# ---------------------------------------------------------------------------
# E20-3: after a checkpoint round-trip the record is wrong
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_E20_3_after_the_approval_pause_an_omitted_currency_looks_stated():
    app = _graph_around(scripted_agent(TravelArrangementOutput, MIXED))
    config = {"configurable": {"thread_id": "e20"}}

    await app.ainvoke({}, config)
    paused = await app.aget_state(config)
    await app.ainvoke(None, config)
    resumed = await app.aget_state(config)

    # Loaded from the checkpoint, both flights now claim a stated currency.
    assert [stated(f.total_cost) for f in paused.values["out"].flight_suggestions] == [True, True]
    assert resumed.values["after_resume"] == [True, True]


def test_E20_3_the_project_serializer_alone_does_it():
    out = parse(TravelArrangementOutput, travel_payload({"amount": 250}))
    serde = make_serializer()
    restored = serde.loads_typed(serde.dumps_typed(out))

    assert not stated(out.flight_suggestions[0].total_cost)
    assert stated(restored.flight_suggestions[0].total_cost)       # false evidence
    assert restored.flight_suggestions[0].total_cost.currency == "USD"


# ---------------------------------------------------------------------------
# E20-4: ordinary re-validation does the same
# ---------------------------------------------------------------------------

def test_E20_4_dump_then_validate_turns_the_default_into_a_stated_currency():
    money = parse(TravelArrangementOutput, travel_payload({"amount": 250})).flight_suggestions[0].total_cost
    assert not stated(money)

    assert stated(Money.model_validate(money.model_dump()))
    assert stated(Money.model_validate(money.model_dump(mode="json")))
    assert stated(Money(**money.model_dump()))


def test_E20_4_validating_the_original_object_again_keeps_its_record():
    # Passing the instance itself (not its dump) is a no-op for pydantic.
    money = parse(TravelArrangementOutput, travel_payload({"amount": 250})).flight_suggestions[0].total_cost
    assert not stated(Money.model_validate(money))


# ---------------------------------------------------------------------------
# E20-5: the shared fixtures
# ---------------------------------------------------------------------------

def test_E20_5_shared_graph_flow_fixtures_state_their_currency_since_E23():
    # Finding before E-2.3: all three omitted it (only defaults). E-2.3 added
    # currency="USD" to exactly these constructors; nothing else changed.
    out = travel_output()
    assert stated(out.flight_suggestions[0].total_cost)
    assert stated(out.accommodation_suggestions[0].cost_per_night)
    assert stated(medical_option().estimated_cost)
