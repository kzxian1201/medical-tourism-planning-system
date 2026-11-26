# ai_service/test/agentic/test_od4_retry_budget.py
"""OD-4 (owner decision 2026-11-14): at most 3 attempts per logical operation, across all layers.

Scripted agents and fake provider errors only; no model or network call.
- Classification: only recognised provider/network conditions are transient.
- Logistics and medical through the real graph: transient failures retry up to
  3 attempts in total, a 4th never starts, deterministic failures never retry,
  waits are bounded, the total time budget stops retries, the count survives a
  crash and resume, and separate threads have separate budgets.
- SDK layer: every model is built with a single HTTP attempt, and google-genai
  then really makes one call (the SDK default would make several).
- Travel shares the planner model and still makes one attempt.
"""
import asyncio
from types import SimpleNamespace

import httpx
import pytest
import tenacity
from google.genai import errors as genai_errors
from google.genai._api_client import retry_args
from google.genai.types import HttpRetryOptions
from langchain_google_genai.chat_models import ChatGoogleGenerativeAIError
from pydantic import ValidationError

from ai_service.src.agentic.config import AppConfig
from ai_service.src.agentic.graph import retry_budget
from ai_service.src.agentic.graph.retry_budget import AttemptTimeout, MAX_ATTEMPTS, classify_failure
from ai_service.src.agentic.models.common import ProposalStatus
from ai_service.src.agentic.models.logistics import TravelLogisticsOutput
from ai_service.src.agentic.models.medical import MedicalPlanningOutput
from ai_service.src.agentic.models.retry import FailureKind
from ai_service.src.agentic.utils import models_factory
from test_graph_flow import CONFIG, agents, app, medical_option, run, start, usable_logistics  # noqa: F401
from test_r7a_logistics_routing import _logistics_start, _through_travel_approval


def server_error(code=503):
    return genai_errors.ServerError(code, {"error": {"code": code, "message": "unavailable", "status": "UNAVAILABLE"}})


def client_error(code, message="bad request"):
    return genai_errors.ClientError(code, {"error": {"code": code, "message": message}})


class Crash(BaseException):
    """A hard stop of the process in the middle of an attempt (not an Exception)."""


class ScriptedAgent:
    """Each call takes the next outcome: an exception (raised) or a structured response."""
    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.calls = 0

    async def ainvoke(self, _input, *args, **kwargs):
        self.calls += 1
        outcome = self.outcomes.pop(0) if self.outcomes else self.last
        self.last = outcome
        if isinstance(outcome, BaseException):
            raise outcome
        return {"structured_response": outcome, "messages": []}


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    waits = []

    async def fake_sleep(seconds):
        waits.append(seconds)

    monkeypatch.setattr(retry_budget, "_sleep", fake_sleep)
    return waits


def script_logistics(agents, *outcomes):
    agents.logistics = ScriptedAgent(*outcomes)
    return agents.logistics


@pytest.fixture
def logistics_app(monkeypatch, agents):
    """The app, with the logistics agent replaced by whatever agents.logistics is when it is created."""
    from ai_service.src.agentic.graph import graph as graph_module
    from ai_service.src.agentic.graph.checkpointing import memory_checkpointer
    from ai_service.src.agentic.graph.subgraphs import logistics_subgraph

    def build():
        monkeypatch.setattr(logistics_subgraph, "create_logistics_agent", lambda config: agents.logistics)
        return graph_module.create_main_graph(AppConfig.from_env(), checkpointer=memory_checkpointer(),
                                              enable_interrupts=True)
    return build


# ---------------------------------------------------------------------------
# Classification
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("exc", [
    server_error(503), server_error(500), server_error(504), client_error(408),
    client_error(429, "Quota exceeded for metric GenerateRequestsPerMinutePerProjectPerModel"),
    AttemptTimeout("deadline"), httpx.ConnectError("refused"), httpx.ReadTimeout("slow"),
], ids=["503", "500", "504", "408", "429 per minute", "own timeout", "connect", "read timeout"])
def test_R1_transient_conditions(exc):
    assert classify_failure(exc) is FailureKind.TRANSIENT


def _wrapped_client_error():
    try:
        try:
            raise client_error(429, "rate limit")
        except genai_errors.ClientError as inner:
            raise ChatGoogleGenerativeAIError("Error calling model") from inner
    except ChatGoogleGenerativeAIError as outer:
        return outer


def test_R1b_a_wrapped_provider_error_is_classified_by_its_cause():
    assert classify_failure(_wrapped_client_error()) is FailureKind.TRANSIENT


@pytest.mark.parametrize("exc", [
    client_error(429, "Quota exceeded for metric GenerateRequestsPerDayPerProjectPerModel-FreeTier"),
    client_error(400), client_error(401, "API key not valid"), client_error(404),
    ValueError("destination mismatch"), ValueError("policy violation: visa required"),
    KeyError("evidence"), RuntimeError("unknown"), TypeError("bad input"),
], ids=["429 per day", "400", "401", "404", "destination mismatch", "policy violation",
        "missing evidence", "unknown", "invalid input"])
def test_R2_everything_else_is_terminal(exc):
    assert classify_failure(exc) is FailureKind.TERMINAL


def test_R2b_a_validation_error_is_terminal():
    with pytest.raises(ValidationError) as info:
        TravelLogisticsOutput.model_validate({"dietary_recommendations": "x"})
    assert classify_failure(info.value) is FailureKind.TERMINAL


# ---------------------------------------------------------------------------
# Logistics through the graph
# ---------------------------------------------------------------------------

async def _logistics_outcome(logistics_app, agents, *outcomes):
    agent = script_logistics(agents, *outcomes)
    app = logistics_app()
    await _through_travel_approval(app, _logistics_start())
    snapshot = await app.aget_state(CONFIG)
    return agent, snapshot, snapshot.values["retry_ledger"]["logistics"]


@pytest.mark.asyncio
async def test_R3_first_attempt_succeeds(logistics_app, agents, no_waiting):
    agent, snapshot, record = await _logistics_outcome(logistics_app, agents, usable_logistics())
    assert agent.calls == 1 and record.attempts == 1 and record.outcome == "success"
    assert snapshot.next == ("finalize",) and no_waiting == []


@pytest.mark.asyncio
async def test_R4_one_transient_failure_then_success(logistics_app, agents, no_waiting):
    agent, snapshot, record = await _logistics_outcome(logistics_app, agents, server_error(), usable_logistics())
    assert agent.calls == 2 and record.attempts == 2 and record.outcome == "success"
    assert [f.kind for f in record.failures] == [FailureKind.TRANSIENT]
    assert snapshot.next == ("finalize",)
    assert no_waiting == [1.0]


@pytest.mark.asyncio
async def test_R5_two_transient_failures_then_success(logistics_app, agents, no_waiting):
    agent, snapshot, record = await _logistics_outcome(logistics_app, agents, server_error(), client_error(408),
                                                       usable_logistics())
    assert agent.calls == 3 and record.attempts == 3 and snapshot.next == ("finalize",)
    assert no_waiting == [1.0, 2.0]


@pytest.mark.asyncio
async def test_R6_three_failed_attempts_fail_closed_and_a_fourth_never_starts(logistics_app, agents, no_waiting):
    agent, snapshot, record = await _logistics_outcome(logistics_app, agents, server_error(), server_error(),
                                                       server_error(), usable_logistics())
    assert agent.calls == MAX_ATTEMPTS == 3                         # the 4th (a success) is never reached
    assert record.attempts == 3 and record.outcome == "failed" and not record.retry_pending
    assert snapshot.next == ()
    proposal = snapshot.values["final_proposal"]
    assert proposal.status is ProposalStatus.FAILED
    assert "(after 3 attempts)" in proposal.disclaimer


@pytest.mark.asyncio
@pytest.mark.parametrize("terminal", [ValueError("destination mismatch"), client_error(400),
                                      client_error(429, "PerDay quota"), RuntimeError("unknown")],
                         ids=["business rule", "invalid request", "daily quota", "unknown"])
async def test_R7_a_deterministic_failure_is_not_retried(logistics_app, agents, no_waiting, terminal):
    agent, snapshot, record = await _logistics_outcome(logistics_app, agents, terminal, usable_logistics())
    assert agent.calls == 1 and record.outcome == "failed" and no_waiting == []
    assert snapshot.values["final_proposal"].status is ProposalStatus.FAILED


@pytest.mark.asyncio
async def test_R8_missing_evidence_is_not_retried(logistics_app, agents, no_waiting):
    agent, snapshot, record = await _logistics_outcome(logistics_app, agents, TravelLogisticsOutput(),
                                                       usable_logistics())
    assert agent.calls == 1 and record.outcome == "failed"
    assert [f.kind for f in record.failures] == [FailureKind.TERMINAL]


@pytest.mark.asyncio
async def test_R9_own_timeout_is_transient_and_bounded(logistics_app, agents, monkeypatch, no_waiting):
    monkeypatch.setattr(retry_budget, "ATTEMPT_TIMEOUT_SECONDS", 0.01)

    class Hangs:
        calls = 0

        async def ainvoke(self, *_args, **_kwargs):
            self.calls += 1
            await asyncio.Event().wait()                             # never finishes on its own

    agents.logistics = Hangs()
    app = logistics_app()
    await _through_travel_approval(app, _logistics_start())
    snapshot = await app.aget_state(CONFIG)
    record = snapshot.values["retry_ledger"]["logistics"]
    assert agents.logistics.calls == 3 and record.outcome == "failed"
    assert all(f.kind is FailureKind.TRANSIENT and "did not finish" in f.error for f in record.failures)
    assert snapshot.values["final_proposal"].status is ProposalStatus.FAILED


@pytest.mark.asyncio
async def test_R10_the_total_time_budget_stops_retries(logistics_app, agents, monkeypatch):
    # A total budget smaller than the first wait: no retry can start within it.
    monkeypatch.setattr(retry_budget, "TOTAL_BUDGET_SECONDS", retry_budget.BACKOFF_SECONDS[0] / 2)
    agent, snapshot, record = await _logistics_outcome(logistics_app, agents, server_error(), usable_logistics())
    assert agent.calls == 1 and record.outcome == "failed"
    assert snapshot.values["final_proposal"].status is ProposalStatus.FAILED


@pytest.mark.asyncio
async def test_R11_a_crash_and_resume_do_not_reset_the_count(logistics_app, agents):
    # Attempt 1 fails transiently; the process dies during attempt 2.
    agent = script_logistics(agents, server_error(), Crash(), server_error(), server_error(), usable_logistics())
    app = logistics_app()
    await run(app, _logistics_start())
    await run(app, None)
    with pytest.raises(Crash):
        await run(app, None)

    # Resume: the reserved attempt 2 is run again under the same count, then
    # attempt 3; nothing beyond it. With a reset count, the 5th outcome (a
    # success) would be reached.
    await run(app, None)
    snapshot = await app.aget_state(CONFIG)
    record = snapshot.values["retry_ledger"]["logistics"]
    assert agent.calls == 4                                          # 1, 2 (crashed), 2 (re-run), 3
    assert record.attempts == 3 and record.outcome == "failed"
    assert snapshot.values["final_proposal"].status is ProposalStatus.FAILED


@pytest.mark.asyncio
async def test_R12_separate_threads_have_separate_budgets(logistics_app, agents):
    script_logistics(agents, server_error(), server_error(), server_error(), usable_logistics())
    app = logistics_app()
    await _through_travel_approval(app, _logistics_start())             # thread t1 uses all 3

    other = {"configurable": {"thread_id": "t1-other", "max_retries": 1}}
    async for _ in app.astream(_logistics_start(), other):
        pass
    for _ in range(2):
        async for _ in app.astream(None, other):
            pass
    values = (await app.aget_state(other)).values
    assert values["retry_ledger"]["logistics"].attempts == 1           # fresh budget, first try succeeds
    assert values["retry_ledger"]["logistics"].outcome == "success"


@pytest.mark.asyncio
async def test_R13_a_new_message_starts_a_new_budget(logistics_app, agents):
    script_logistics(agents, server_error(), server_error(), server_error(), usable_logistics())
    app = logistics_app()
    await _through_travel_approval(app, _logistics_start())
    assert (await app.aget_state(CONFIG)).values["retry_ledger"]["logistics"].outcome == "failed"

    await _through_travel_approval(app, _logistics_start())             # the user starts again
    record = (await app.aget_state(CONFIG)).values["retry_ledger"]["logistics"]
    assert record.attempts == 1 and record.outcome == "success"


def test_R14_a_corrupt_ledger_never_grants_a_fourth_attempt():
    from ai_service.src.agentic.models.retry import RetryRecord
    state = {"retry_ledger": {"logistics": RetryRecord(operation="logistics", attempts=3, retry_pending=True)}}
    update = asyncio.run(retry_budget.reserve_attempt(state, "logistics"))
    record = update["retry_ledger"]["logistics"]
    assert record.attempts == 3 and record.outcome == "failed"
    assert retry_budget.attempt_allowed({**state, **update}, "logistics")[0] is False


# ---------------------------------------------------------------------------
# Medical through the graph (shares the planner model)
# ---------------------------------------------------------------------------

async def _medical_run(app, agents, max_retries, *outcomes):
    agents.medical.__dict__.update(ScriptedAgent(*outcomes).__dict__)
    agents.medical.ainvoke = ScriptedAgent.ainvoke.__get__(agents.medical)
    config = {"configurable": {"thread_id": f"med-{max_retries}-{len(outcomes)}", "max_retries": max_retries}}
    async for _ in app.astream(start(), config):
        pass
    return (await app.aget_state(config)).values


def _medical_ok():
    return MedicalPlanningOutput(medical_plan_options=[medical_option()])


@pytest.mark.asyncio
async def test_R15_medical_transient_failure_then_success(app, agents, no_waiting):
    values = await _medical_run(app, agents, 3, server_error(), _medical_ok())
    assert agents.medical.calls == 2 and values["retry_ledger"]["medical"].outcome == "success"
    assert values["final_selected_medical_plan"] is not None


@pytest.mark.asyncio
async def test_R16_medical_cannot_exceed_three_attempts_even_if_configured_higher(app, agents):
    # graph/server.py passes max_retries=5; the budget is capped at 3.
    values = await _medical_run(app, agents, 5, *([server_error()] * 5), _medical_ok())
    assert agents.medical.calls == 3
    assert values["retry_ledger"]["medical"].attempts == 3 and values["retry_ledger"]["medical"].outcome == "failed"


@pytest.mark.asyncio
async def test_R17_medical_empty_options_are_not_retried(app, agents):
    values = await _medical_run(app, agents, 3, MedicalPlanningOutput(medical_plan_options=[]), _medical_ok())
    assert agents.medical.calls == 1
    assert values["retry_ledger"]["medical"].outcome == "failed"
    assert values["workflow"].errors[-1].message == "The planner did not return any treatment options."


@pytest.mark.asyncio
async def test_R18_medical_configured_single_attempt_is_respected(app, agents):
    await _medical_run(app, agents, 1, server_error(), _medical_ok())
    assert agents.medical.calls == 1


# ---------------------------------------------------------------------------
# Travel shares the planner model and makes one attempt
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_R19_travel_makes_a_single_attempt(app, agents):
    from test_graph_flow import start_dated
    agents.travel.error = server_error()
    await run(app, start_dated())
    await run(app, None)                                                # approve medical -> travel
    values = (await app.aget_state(CONFIG)).values
    assert agents.travel.calls == 1
    assert "Travel planning failed" in values["workflow"].errors[-1].message


# ---------------------------------------------------------------------------
# SDK layer: one HTTP attempt per model call
# ---------------------------------------------------------------------------

def _config():
    config = AppConfig.from_env()
    config.api.google_api_key = "dummy"
    config.api.groq_api_key = "dummy"
    return config


def _detach_gemini_client(model):
    """Close and detach a test-built Gemini model's client so its __del__ cannot
    unset pytest-asyncio's event loop (see test_gemini_transport_bound.detach_client)."""
    client, model.client = model.client, None
    if client is not None:
        client.close()


@pytest.mark.parametrize("role", ["planner", "curator", "verifier"])
def test_R20_every_gemini_model_is_built_with_a_single_sdk_attempt(role):
    model = models_factory.get_model(role, _config())
    try:
        assert model.max_retries == models_factory.GEMINI_SDK_ATTEMPTS == 1
        assert model.timeout == _config().models.request_timeout_seconds
    finally:
        _detach_gemini_client(model)


def test_R21_the_groq_auditor_is_built_with_no_sdk_retry():
    model = models_factory.get_model("auditor", _config())
    assert model.max_retries == models_factory.GROQ_SDK_RETRIES == 0


def _sdk_calls(attempts):
    calls = SimpleNamespace(n=0)

    async def call():
        calls.n += 1
        raise server_error(503)

    async def go():
        retrying = tenacity.AsyncRetrying(**{**retry_args(HttpRetryOptions(attempts=attempts)),
                                             "wait": tenacity.wait_none()})
        with pytest.raises(genai_errors.ServerError):
            await retrying(call)
    asyncio.run(go())
    return calls.n


def test_R22_google_genai_with_one_attempt_really_makes_one_call():
    assert _sdk_calls(models_factory.GEMINI_SDK_ATTEMPTS) == 1
    # Control: the langchain-google-genai default (max_retries=6) would make 6
    # HTTP calls inside one model call, multiplying the graph budget.
    assert _sdk_calls(6) == 6
