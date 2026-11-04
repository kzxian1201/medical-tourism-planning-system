"""Week 2 known gaps, written before the fixes (W2-0).

Each test states the behaviour we want and currently fails. They are marked
xfail(strict=True): CI stays green while the gap exists, and the moment a fix
makes one pass, strict mode fails the run so the marker has to be removed in
the same change as the fix.

Run them as real failures with:  pytest test_w2_known_gaps.py --runxfail
"""
import json
from types import SimpleNamespace

import pytest

from ai_service.main import _select
from ai_service.src.agentic.graph.workflow_state import status_of
from ai_service.src.agentic.models.common import ProposalStatus, WorkflowStatus
from ai_service.src.agentic.models.profile import UserProfile
from test_graph_flow import CONFIG, agents, app, run, start  # noqa: F401  (fixtures)


def gap(task, why):
    return pytest.mark.xfail(strict=True, reason=f"{task}: {why}")


def start_with_profile(**fields):
    data = {"user_id": "u1", "session_id": "s1", "nationality": "Indonesian",
            "originCity": "Jakarta", "departureDate": "2026-12-01", **fields}
    graph_input = start()
    graph_input["user_profile"] = UserProfile.from_legacy(data)
    return graph_input


# ---------------------------------------------------------------------------
# Budget (W2-3)
# ---------------------------------------------------------------------------

@gap("W2-3", "a missing budget is skipped silently; the plan never says it was not checked")
@pytest.mark.asyncio
async def test_missing_budget_is_reported_not_skipped(app, agents):
    # Budget is optional on the profile page, so we don't stop and ask.
    # But the final plan must say the budget was not checked.
    await run(app, start_with_profile())
    for _ in range(3):
        await run(app, None)
    proposal = (await app.aget_state(CONFIG)).values["final_proposal"]

    assert proposal.financial_summary.within_budget is None
    assert any("budget" in note.lower() and "not provided" in note.lower()
               for note in proposal.financial_summary.notes)


@pytest.mark.parametrize("bad_budget", [0, -500, "about a lot"])
@gap("W2-3", "invalid budgets are treated as 'no budget' and the plan carries on")
@pytest.mark.asyncio
async def test_invalid_budget_stops_and_asks_for_a_fix(app, agents, bad_budget):
    await run(app, start_with_profile(estimatedBudget=bad_budget))
    snapshot = await app.aget_state(CONFIG)
    state = snapshot.values

    # Must stop at the medical stage and ask for a valid budget, not pause
    # for the user to approve a plan that was never checked.
    assert snapshot.next == ()
    assert status_of(state) == WorkflowStatus.NEEDS_INPUT
    assert "budget" in state["workflow"].errors[-1].message.lower()


@gap("W2-3", "budget in MYR vs cost in USD returns None from check_budget and travel goes ahead")
@pytest.mark.asyncio
async def test_currency_mismatch_is_not_treated_as_within_budget(app, agents):
    # 5,000 MYR is roughly 1,100 USD; the plan costs 3,000 USD. Without an
    # exchange rate we must not act as if the check passed.
    await run(app, start_with_profile(estimatedBudget={"max": 5000, "currency": "MYR"}))
    state = (await app.aget_state(CONFIG)).values

    assert status_of(state) != WorkflowStatus.ACTIVE
    assert any("conver" in e.message.lower() or "currency" in e.message.lower()
               for e in state["workflow"].errors) or \
        "currency" in (state["final_selected_medical_plan"].brief_description or "").lower()


# ---------------------------------------------------------------------------
# Verifier (W2-2, C11)
# ---------------------------------------------------------------------------

async def _verifier_times_out(**_):
    raise TimeoutError("verifier model timed out")


@gap("W2-2", "when the verifier itself crashes, the travel plan goes through unverified")
@pytest.mark.asyncio
async def test_verifier_crash_does_not_count_as_a_pass(app, agents):
    agents.verifier.verify_plan = _verifier_times_out
    await run(app, start())
    await run(app, None)  # approve medical -> travel + verifier
    snapshot = await app.aget_state(CONFIG)
    state = snapshot.values

    # Today: no error recorded, status ACTIVE, and the unverified flight and
    # hotel are offered for approval as if they had passed.
    assert snapshot.next != ("logistics_dept",)
    assert state.get("final_proposal") is None or \
        state["final_proposal"].status != ProposalStatus.PLAN_FINALIZED
    assert status_of(state) != WorkflowStatus.ACTIVE


# ---------------------------------------------------------------------------
# Human approval (W2-7)
# ---------------------------------------------------------------------------

@gap("W2-7", "an unknown option id silently falls back to the first option")
@pytest.mark.asyncio
async def test_unknown_option_id_is_rejected(app, agents):
    await run(app, start())
    before = (await app.aget_state(CONFIG)).values["final_selected_medical_plan"]

    with pytest.raises(ValueError):
        await _select(SimpleNamespace(graph=app), CONFIG, "no-such-plan")

    after = (await app.aget_state(CONFIG)).values["final_selected_medical_plan"]
    assert after == before


@gap("W2-7", "a repeated medical choice is applied to the flight step and moves the plan on")
@pytest.mark.asyncio
async def test_resubmitting_an_old_choice_does_not_advance(app, agents):
    server = SimpleNamespace(graph=app)
    await run(app, start())
    await _select(server, CONFIG, "kl-1")
    await run(app, None)                      # now paused before logistics
    assert (await app.aget_state(CONFIG)).next == ("logistics_dept",)

    # Double click / retried request: same medical choice arrives again.
    with pytest.raises(ValueError):
        await _select(server, CONFIG, "kl-1")

    snapshot = await app.aget_state(CONFIG)
    assert snapshot.next == ("logistics_dept",)
    assert snapshot.values["final_selected_flight"].id == "fl-1"


@gap("W2-7", "the API answers an unknown id by moving on instead of returning an error")
def test_api_reports_unknown_option_as_error(monkeypatch, agents):
    from fastapi.testclient import TestClient
    from ai_service.main import app as api
    from ai_service.src.agentic.models.api import StreamEvent
    from pydantic import TypeAdapter

    monkeypatch.setenv("GOCARE_RUN_REPORTS", "0")
    events = TypeAdapter(StreamEvent)

    def stream(text):
        body = {"session_id": "w2-unknown-id", "user_input": text,
                "session_state": {"user_profile": {"originCity": "Jakarta", "departureDate": "2026-12-01"}}}
        with client.stream("POST", "/chat/stream", json=body) as r:
            lines = [l[6:] for l in r.iter_lines() if l.startswith("data: ") and l != "data: [DONE]"]
        return [events.validate_python(json.loads(l)) for l in lines]

    with TestClient(api) as client:
        stream("I need a knee replacement in Malaysia")
        closing = stream(json.dumps({"type": "select", "selected_id": "no-such-plan"}))[-1]

    assert closing.type == "error"
