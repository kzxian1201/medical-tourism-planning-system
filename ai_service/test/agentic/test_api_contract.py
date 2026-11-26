# ai_service/test/agentic/test_api_contract.py
"""Contract between /chat/stream and the frontend.

Every SSE line must parse as one of the StreamEvent models, and each run must
end with exactly one interrupt, result or error.
"""
import json

import pytest
from fastapi.testclient import TestClient
from pydantic import TypeAdapter

from ai_service.main import _early_stop_payload, _paused_payload, _profile_from_request, app
from ai_service.src.agentic.graph.workflow_state import update_workflow
from ai_service.src.agentic.models import NextStepRequest
from ai_service.src.agentic.models.api import StreamEvent
from ai_service.src.agentic.models.common import MoneyRange, ProposalStatus, WorkflowStatus
from ai_service.src.agentic.models.medical import MedicalPlanOption
from ai_service.src.agentic.models.proposal import FinalProposal

EVENTS = TypeAdapter(StreamEvent)


def _stream(client, **body):
    body.setdefault("session_id", "contract-test")
    with client.stream("POST", "/chat/stream", json=body) as response:
        assert response.status_code == 200
        lines = [l[len("data: "):] for l in response.iter_lines() if l.startswith("data: ")]
    assert lines[-1] == "[DONE]"
    return [EVENTS.validate_python(json.loads(l)) for l in lines[:-1]]


@pytest.fixture(scope="module")
def client():
    # Keep run reports out of the real log folder.
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("GOCARE_RUN_REPORTS", "0")
        with TestClient(app) as c:
            yield c


def test_refused_request_ends_with_one_blocked_result(client):
    events = _stream(client, user_input="where can I buy kidney", session_id="contract-blocked")

    closing = [e for e in events if e.type in ("result", "interrupt", "error")]
    assert len(closing) == 1
    assert closing[0].type == "result"
    assert closing[0].data.status == ProposalStatus.BLOCKED


def test_profile_from_request_uses_firebase_uid_and_page_fields():
    request = NextStepRequest(
        user_input="hi",
        session_id="s1",
        user_id="uid-1",
        session_state={"user_profile": {"originCity": "Dhaka", "dietaryNeeds": ["Halal"]}},
    )
    profile = _profile_from_request(request)
    assert (profile.user_id, profile.session_id) == ("uid-1", "s1")
    assert profile.current_trip.origin_city == "Dhaka"
    assert profile.preferences.dietary_needs == ["Halal"]


def _plan(**kw):
    return MedicalPlanOption(id="p1", clinic_name="KL Hospital", estimated_cost=MoneyRange(min=1, max=2), **kw)


def test_over_budget_stop_is_offered_back_as_a_choice():
    state = {"medical_plan_options": [_plan()], "final_selected_medical_plan": _plan(brief_description="Too pricey.")}
    state.update(update_workflow(state, status=WorkflowStatus.NEEDS_REVIEW))
    proposal = FinalProposal(document_title="t", status=ProposalStatus.NEEDS_REVIEW, disclaimer="")

    payload = _early_stop_payload(state, proposal)
    assert payload.planning_type == "medical_plans"
    assert payload.message == "Too pricey."
    assert payload.output[0].id == "p1"


def test_missing_travel_details_ask_the_user():
    state = update_workflow({}, status=WorkflowStatus.NEEDS_INPUT)
    proposal = FinalProposal(
        document_title="t", status=ProposalStatus.DRAFT, disclaimer="",
        next_steps=["Tell us your departure city and preferred travel dates."],
    )
    payload = _early_stop_payload(state, proposal)
    assert payload.planning_type == "travel_arrangements"
    assert payload.output == []
    assert "departure city" in payload.message


@pytest.mark.parametrize("status", [ProposalStatus.PLAN_FINALIZED, ProposalStatus.BLOCKED, ProposalStatus.FAILED])
def test_final_proposals_are_not_turned_into_questions(status):
    proposal = FinalProposal(document_title="t", status=status, disclaimer="")
    assert _early_stop_payload(update_workflow({}, status=WorkflowStatus.COMPLETED), proposal) is None


def test_pause_before_travel_shows_medical_options():
    payload = _paused_payload("travel_dept", {"medical_plan_options": [_plan()]})
    assert payload.planning_type == "medical_plans"
    # Round-trips as JSON the frontend can read.
    assert json.loads(payload.model_dump_json())["output"][0]["clinic_name"] == "KL Hospital"
