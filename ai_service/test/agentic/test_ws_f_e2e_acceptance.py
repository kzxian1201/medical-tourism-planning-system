# ai_service/test/agentic/test_ws_f_e2e_acceptance.py
"""WS-F: end-to-end acceptance through the real API (offline demo mode).

The same harness as E-5A (test_e5a_workflow.py): the real FastAPI app, graph,
pauses, selection/resume logic, recovery and budget gates. Only the four model
calls are scripted (GOCARE_DEMO_MODE=1); network is blocked; checkpoints are in
memory. Run reports are switched ON into a temporary folder so every scenario
also checks the decision trace (decision_trace.py) a reviewer would read.

Set GOWELL_E2E_EVIDENCE_DIR to keep the run reports (one folder per scenario).

NOT a browser test, NOT live-model evidence, NOT Firebase or production.
"""
import itertools
import json
import os
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ai_service.src.agentic import callbacks
from ai_service.src.agentic.demo import scenario
from ai_service.src.agentic.demo.scripted_agents import invocations
from ai_service.src.agentic.models import recovery_evidence
from ai_service.src.agentic.models.recovery_evidence import DEFAULT_PATH, RecoveryEvidenceRegistry

from test_e5a_workflow import (  # noqa: F401  (fixtures)
    api, assert_isolated, card_ids, choose, demo_env, guards, new_session, no_network, real_model_paths,
    run_journey, send, state_of,
)


class _ReportClock(datetime):
    DAY = datetime(2030, 1, 2, tzinfo=timezone.utc)
    _tick = itertools.count(1)

    @classmethod
    def now(cls, tz=None):
        return cls.DAY + timedelta(seconds=next(cls._tick))


@pytest.fixture
def reports(monkeypatch, tmp_path, request):
    """Run reports on, written under tmp_path; optionally copied out as evidence."""
    monkeypatch.setenv("GOCARE_RUN_REPORTS", "1")
    out = tmp_path / "runs"
    monkeypatch.setattr(callbacks, "REPORT_DIR", out)
    real_init = callbacks.RunReportHandler.__init__

    def init(self, thread_id, out_dir=out):
        real_init(self, thread_id, out_dir)
    monkeypatch.setattr(callbacks.RunReportHandler, "__init__", init)
    # The report's own start time is system metadata. On the day the wall clock equals the demo's fixed
    # treatment date (2026-12-03) it made the "no health details in reports" check fail by coincidence, so
    # the report clock is pinned to a day that is neither; it still advances (report files are named by time).
    monkeypatch.setattr(callbacks, "datetime", _ReportClock)
    assert _ReportClock.DAY.date().isoformat() != scenario.TREATMENT_DATE
    yield out
    keep = os.environ.get("GOWELL_E2E_EVIDENCE_DIR")
    if keep and out.exists():
        target = Path(keep) / request.node.name.replace("[", "_").replace("]", "")
        shutil.copytree(out, target, dirs_exist_ok=True)


def load_reports(folder: Path):
    files = sorted(folder.rglob("*.json"))
    return [json.loads(f.read_text(encoding="utf-8")) for f in files]


def last_decisions(folder: Path):
    found = [r for r in load_reports(folder) if r.get("decisions")]
    assert found, "no run report with a decision trace was written"
    return found[-1]["decisions"], found[-1]


@pytest.fixture
def demo_registry():
    """Demo mode's synthetic recovery evidence, as a live demo server would load it."""
    recovery_evidence.set_registry(scenario.demo_recovery_registry())
    yield
    from recovery_evidence_support import evidence_registry_for_tests
    recovery_evidence.set_registry(evidence_registry_for_tests())


@pytest.fixture
def production_registry():
    """The shipped, reviewed registry file (no approved entry): strict Q6 as in live mode."""
    recovery_evidence.set_registry(RecoveryEvidenceRegistry.from_file(DEFAULT_PATH))
    yield
    from recovery_evidence_support import evidence_registry_for_tests
    recovery_evidence.set_registry(evidence_registry_for_tests())


# ---------------------------------------------------------------------------
# 1. Main journey: request -> intent -> medical (KB grounding) -> HITL picks ->
#    recovery + travel verification -> logistics -> final plan -> trace
# ---------------------------------------------------------------------------

def test_E2E_01_full_journey_with_trace(api, guards, reports, demo_registry):
    session = new_session()
    with TestClient(api) as client:
        steps = run_journey(client, session)
    assert steps["medical_cards"]["data"]["planning_type"] == "medical_plans"
    assert steps["travel_cards"]["data"]["planning_type"] == "travel_arrangements"
    assert steps["logistics_cards"]["data"]["planning_type"] == "travel_logistics"
    result = steps["result"]
    assert result["type"] == "result" and result["data"]["status"] == "plan_finalized"

    proposal = result["data"]
    recovery = proposal["medical_recovery"]
    assert recovery["outcome"] == "pass"
    assert recovery["evidence_synthetic"] is True                 # demo evidence is labelled
    assert "not a medical source" in recovery["message"]
    assert recovery["evidence_id"] == "DEMO-SYNTHETIC-demo-med-1"
    # D-14: the return flight is never priced, so the budget is never "complete".
    fs = proposal["financial_summary"]
    assert fs["budget_status"] == "incomplete" and fs["within_budget"] is not True
    assert "return flight" in [c.lower() for c in fs["missing_components"]]

    trace, report = last_decisions(reports)
    assert report["outcome"] == "result:plan_finalized"
    assert trace["recovery"]["outcome"] == "pass" and trace["recovery"]["evidence_synthetic"] is True
    assert trace["travel_verification"]["accepted"] == "pass"
    assert trace["proposal"]["status"] == "plan_finalized"
    assert trace["proposal"]["within_budget"] is not True
    assert trace["medical"]["options"] == 2 and trace["medical"]["selected_plan_position"] == 1
    assert "selected_plan_id" not in trace["medical"]            # model-written ids stay out of reports
    # Each pause is its own run, each with a report (4 runs: start + 3 choices).
    outcomes = [r["outcome"] for r in load_reports(reports)]
    assert outcomes == ["interrupt:medical_plans", "interrupt:travel_arrangements",
                        "interrupt:travel_logistics", "result:plan_finalized"]
    # Nothing in a report carries the user's health details.
    blob = json.dumps(load_reports(reports)).lower()
    for private in ("knee", "wheelchair", scenario.TREATMENT_DATE, "jakarta"):
        assert private.lower() not in blob
    assert_isolated(guards)


# ---------------------------------------------------------------------------
# 2. Strict Q6 with the shipped registry: recovery INCOMPLETE, verifier not asked
# ---------------------------------------------------------------------------

def test_E2E_02_without_reviewed_evidence_recovery_is_incomplete(api, guards, reports, production_registry):
    session = new_session()
    with TestClient(api) as client:
        send(client, session, scenario.DEMO_REQUEST)
        stop = choose(client, session, "demo-med-1")[-1]
        snapshot = state_of(client, session)
    assert stop["type"] == "interrupt" and stop["data"].get("recovery_stop") == "incomplete"
    assert "Reviewed recovery evidence for the selected treatment is unavailable" in stop["data"]["message"]
    check = snapshot.values["travel_verification"].medical_recovery
    assert check.outcome.value == "incomplete" and check.rule.value == "recovery_evidence_unavailable"
    assert check.planner_estimate_days == 14 and check.required_days is None   # the estimate is not used
    assert invocations.get("verifier:travel", 0) == 0                          # no model asked to judge it
    trace, _ = last_decisions(reports)
    assert trace["recovery"]["rule"] == "recovery_evidence_unavailable"
    assert trace["proposal"] is None or trace["proposal"]["status"] != "plan_finalized"
    # Trying to approve a flight anyway is refused and changes nothing.
    with TestClient(api) as client:
        before = state_of(client, session)
        refused = choose(client, session, "demo-fl-1")[-1]
        after = state_of(client, session)
    assert refused["type"] == "error"
    assert before.next == after.next and after.values.get("final_selected_flight") == before.values.get("final_selected_flight")
    assert after.values.get("logistics_plan") is None
    assert_isolated(guards)


# ---------------------------------------------------------------------------
# 3. Failure scenarios
# ---------------------------------------------------------------------------

def test_E2E_03_unrecognised_input_asks_and_calls_no_model(api, guards, reports):
    profile = scenario.demo_profile(medicalPurpose=None)
    with TestClient(api) as client:
        closing = send(client, new_session(), "asdf qwerty zzz", profile)[-1]
    assert closing["type"] == "result" and closing["data"]["status"] != "plan_finalized"
    assert "could not tell what you would like to plan" in json.dumps(closing["data"])
    assert dict(invocations) == {}                                   # no model call on a guess
    trace, _ = last_decisions(reports)
    assert trace["workflow"]["last_error_code"] == "intent_unrecognised"
    assert_isolated(guards)


def test_E2E_04_a_message_naming_a_treatment_is_recognised_without_a_profile_purpose(api, guards, reports):
    profile = scenario.demo_profile(medicalPurpose=None)
    with TestClient(api) as client:
        closing = send(client, new_session(), scenario.DEMO_REQUEST, profile)[-1]
    assert closing["type"] == "interrupt" and closing["data"]["planning_type"] == "medical_plans"
    assert_isolated(guards)


def test_E2E_04b_a_profile_purpose_is_enough_even_for_a_vague_message(api, guards, reports):
    # Review fix: the purpose lives on profile.current_trip; "hello" plus a profile
    # that names the treatment is a planning request.
    with TestClient(api) as client:
        closing = send(client, new_session(), "hello", scenario.demo_profile())[-1]
    assert closing["type"] == "interrupt" and closing["data"]["planning_type"] == "medical_plans"
    assert_isolated(guards)


def test_E2E_05_a_plan_in_another_currency_never_reaches_travel(api, guards, reports):
    # Budget in MYR; demo-med-1 is priced in USD (never converted). demo-med-2 has no
    # price, so the run still pauses at the cards; choosing demo-med-1 is refused.
    profile = scenario.demo_profile(estimatedBudget={"amount": 50000, "currency": "MYR"})
    session = new_session()
    with TestClient(api) as client:
        cards = send(client, session, scenario.DEMO_REQUEST, profile)[-1]
        refused = choose(client, session, "demo-med-1", profile)[-1]
        snapshot = state_of(client, session)
    med1 = next(o for o in cards["data"]["output"] if o["id"] == "demo-med-1")
    assert "convert" in med1["brief_description"]                    # its own currency note
    assert refused["type"] == "error"
    assert invocations.get("travel", 0) == 0                         # never reached travel
    assert (snapshot.values.get("final_selected_medical_plan") or {}) != {} 
    assert getattr(snapshot.values["final_selected_medical_plan"], "id", None) != "demo-med-1"
    assert_isolated(guards)


def test_E2E_06_over_budget_needs_human_approval_then_resumes(api, guards, reports, demo_registry):
    # demo-med-1 costs 9000-11000 USD; 5000 USD is far more than 20 % over.
    profile = scenario.demo_profile(estimatedBudget={"amount": 5000, "currency": "USD"})
    session = new_session()
    # demo-med-2 has no price (cost unknown: shown as unknown, never 0), so the
    # run pauses at the medical cards; choosing the over-budget plan is gated.
    with TestClient(api) as client:
        cards = send(client, session, scenario.DEMO_REQUEST, profile)[-1]
        assert cards["data"]["planning_type"] == "medical_plans"
        stop = choose(client, session, "demo-med-1", profile)[-1]
        assert invocations.get("travel", 0) == 0
        trace, _ = last_decisions(reports)
        assert trace["workflow"]["status"] == "needs_review"
        assert trace["workflow"]["last_error_code"] == "budget_review"
        # An explicit choice of the over-budget card is the approval and resumes.
        resumed = choose(client, session, "demo-med-1", profile)[-1]
    assert stop["data"]["planning_type"] == "medical_plans"
    assert resumed["type"] == "interrupt" and resumed["data"]["planning_type"] == "travel_arrangements"
    assert invocations.get("travel", 0) == 1
    assert_isolated(guards)


def test_E2E_07_free_text_at_a_pause_never_resumes(api, guards, reports):
    session = new_session()
    with TestClient(api) as client:
        send(client, session, scenario.DEMO_REQUEST)
        before = state_of(client, session)
        send(client, session, "yes go ahead")
        after = state_of(client, session)
    assert before.next == after.next and before.config == after.config
    assert invocations.get("travel", 0) == 0
    assert_isolated(guards)


def test_E2E_08_a_choice_for_another_step_is_rejected(api, guards, reports):
    session = new_session()
    with TestClient(api) as client:
        send(client, session, scenario.DEMO_REQUEST)
        before = state_of(client, session)
        closing = choose(client, session, "demo-fl-1")[-1]           # a flight at the medical pause
        after = state_of(client, session)
    assert closing["type"] == "error"
    assert after.next == before.next
    assert after.values.get("final_selected_medical_plan") == before.values.get("final_selected_medical_plan")
    assert invocations.get("travel", 0) == 0
    assert_isolated(guards)


def test_E2E_09_an_agent_failure_never_ends_as_a_success(api, guards, reports, monkeypatch):
    from ai_service.src.agentic.demo import scripted_agents

    async def broken(self, *args, **kwargs):
        raise RuntimeError("scripted planner failure")
    monkeypatch.setattr(scripted_agents.ScriptedAgent, "ainvoke", broken)
    with TestClient(api) as client:
        closing = send(client, new_session(), scenario.DEMO_REQUEST)[-1]
    assert closing["type"] in {"error", "result"}
    if closing["type"] == "result":
        assert closing["data"]["status"] != "plan_finalized"
    assert "scripted planner failure" not in json.dumps(closing)     # internals never leak to the user
    _, report = last_decisions(reports)
    assert report["outcome"] != "result:plan_finalized"
    assert_isolated(guards)
