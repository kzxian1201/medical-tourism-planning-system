"""City stop (IC-2) and the redo that follows it (2026-12-06).

Found by the local Ollama staging pass: when every proposed clinic is outside the requested city, the medical step
stops with no option kept. The pause is sent as an empty travel step, so a typed reply arrives as a travel redo.
Before this fix the redo was accepted and travel planning ran for a trip with no treatment. A travel or logistics
redo at the city stop is now refused before anything is written; a medical redo and a new request still work.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from ai_service import main
from ai_service.src.agentic.graph.workflow_state import workflow_of
from ai_service.src.agentic.models.common import MoneyRange
from ai_service.src.agentic.models.medical import MedicalPlanningOutput, MedicalPlanOption
from ai_service.src.agentic.policies import intent_sovereignty as isov
from test_graph_flow import CONFIG, agents, app, run, start_dated  # noqa: F401  (fixtures)


def _option(name, location):
    return MedicalPlanOption(id="p1", treatment_name="Knee replacement", clinic_name=name, clinic_location=location,
                             estimated_cost=MoneyRange(min=3000, max=3000, currency="USD"), required_recovery_days=7)


async def _city_stop(app, agents):
    agents.medical.response = MedicalPlanningOutput(medical_plan_options=[_option("JB Ortho", "Johor Bahru, Johor")])
    await run(app, start_dated("I need a knee replacement", medicalDestinationCity="Kuala Lumpur"))
    snap = await app.aget_state(CONFIG)
    assert workflow_of(snap.values).errors[-1].details.get("code") == isov.CITY_MISMATCH_CODE
    assert snap.values.get("final_selected_medical_plan") is None
    return snap


@pytest.mark.asyncio
@pytest.mark.parametrize("target", ["travel_dept", "logistics_dept"])
async def test_travel_or_logistics_redo_at_the_city_stop_is_refused_and_writes_nothing(app, agents, target):
    before = await _city_stop(app, agents)
    with pytest.raises(main.InvalidDecision) as refused:
        await main._redo(SimpleNamespace(graph=app), CONFIG, target, "Keep Kuala Lumpur")
    assert str(refused.value) == main.REDO_AT_CITY_STOP
    after = await app.aget_state(CONFIG)
    assert after.values == before.values and after.next == before.next      # nothing written
    assert agents.travel.calls == 0 and agents.logistics.calls == 0         # no travel planned without a treatment


@pytest.mark.asyncio
async def test_medical_redo_at_the_city_stop_is_still_allowed(app, agents):
    await _city_stop(app, agents)
    await main._redo(SimpleNamespace(graph=app), CONFIG, "medical_dept", "Clinics in Kuala Lumpur only")
    agents.medical.response = MedicalPlanningOutput(medical_plan_options=[_option("KL Ortho", "Kuala Lumpur")])
    await run(app, None)
    snap = await app.aget_state(CONFIG)
    assert snap.next == ("travel_dept",) and len(snap.values["medical_plan_options"]) == 1


def test_refusal_applies_only_to_the_city_stop_without_a_selected_plan(monkeypatch):
    city = SimpleNamespace(details={"code": isov.CITY_MISMATCH_CODE})
    other = SimpleNamespace(details={"code": "something_else"})
    stopped = {"workflow": SimpleNamespace(errors=[city])}
    with_plan = {**stopped, "final_selected_medical_plan": {"id": "p1"}}
    elsewhere = {"workflow": SimpleNamespace(errors=[other])}
    monkeypatch.setattr(main, "workflow_of", lambda state: state["workflow"])
    assert main._city_stop_redo_refusal(stopped, "travel_dept") == main.REDO_AT_CITY_STOP
    assert main._city_stop_redo_refusal(stopped, "logistics_dept") == main.REDO_AT_CITY_STOP
    assert main._city_stop_redo_refusal(stopped, "medical_dept") is None
    assert main._city_stop_redo_refusal(with_plan, "travel_dept") is None
    assert main._city_stop_redo_refusal(elsewhere, "travel_dept") is None
