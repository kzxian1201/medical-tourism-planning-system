# ai_service/test/agentic/test_final_minor_closure.py
"""Final minor closure (2026-12-02).

1. IC-2 city-mismatch stop: the user-facing proposal and the event sent on /chat/stream carry the stop's own reason,
   not the generic "missing travel details" prompt. Real graph, scripted agents; the IC-2 rule and retry are unchanged.
2. No static file under frontend/public names a prohibited provider (it would be served to anyone by Next.js).
No model or network call.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from ai_service.main import _early_stop_payload, sse
from ai_service.src.agentic.graph.workflow_state import status_of, workflow_of
from ai_service.src.agentic.models.api import InterruptEvent
from ai_service.src.agentic.models.common import MoneyRange, ProposalStatus
from ai_service.src.agentic.models.medical import MedicalPlanningOutput, MedicalPlanOption
from ai_service.src.agentic.models.proposal import FinalProposal
from ai_service.src.agentic.policies import data_governance as dg
from ai_service.src.agentic.policies import intent_sovereignty as isov
from test_graph_flow import CONFIG, agents, app, run, start_dated  # noqa: F401

PUBLIC = Path(__file__).resolve().parents[3] / "frontend" / "public"
GENERIC = "Tell us your departure city and preferred travel dates."


def _option(name, location):
    return MedicalPlanOption(id="p1", treatment_name="Knee replacement", clinic_name=name, clinic_location=location,
                             estimated_cost=MoneyRange(min=3000, max=3000, currency="USD"), required_recovery_days=7)


@pytest.mark.asyncio
async def test_city_mismatch_reason_reaches_the_user(app, agents):
    agents.medical.response = MedicalPlanningOutput(medical_plan_options=[_option("JB Ortho", "Johor Bahru, Johor")])
    await run(app, start_dated("I need a knee replacement", medicalDestinationCity="Kuala Lumpur"))
    snap = await app.aget_state(CONFIG)
    err = workflow_of(snap.values).errors[-1]
    # unchanged IC-2 behaviour
    assert err.details.get("code") == isov.CITY_MISMATCH_CODE and status_of(snap.values).value == "needs_input"
    assert snap.values["retry_ledger"]["medical"].attempts == 1
    # what the user is sent
    proposal = FinalProposal.model_validate(snap.values["final_proposal"])
    assert proposal.status == ProposalStatus.DRAFT and proposal.next_steps == [err.message]
    payload = _early_stop_payload(snap.values, proposal)
    assert payload is not None and payload.message == err.message and payload.output == []
    line = sse(InterruptEvent(data=payload))
    assert "Kuala Lumpur" in line and "Nothing was substituted" in line and GENERIC not in line


def test_missing_travel_details_prompt_unchanged_for_other_needs_input_stops():
    from ai_service.src.agentic.graph.graph import _early_next_steps
    from ai_service.src.agentic.graph.workflow_state import update_workflow
    from ai_service.src.agentic.models.common import WorkflowStatus
    state = update_workflow({}, status=WorkflowStatus.NEEDS_INPUT, error="no departure city", recoverable=True)
    assert _early_next_steps(state) == [GENERIC]


def test_no_public_static_file_names_a_prohibited_provider():
    assert not (PUBLIC / "accommodations.json").exists()        # removed 2026-12-02: no consumer, KPJ reference
    for path in PUBLIC.rglob("*"):
        if path.is_file() and path.suffix.lower() in {".json", ".txt", ".html", ".csv", ".xml", ".js"}:
            assert not dg.names_prohibited_provider(path.read_text(encoding="utf-8", errors="ignore")), path
