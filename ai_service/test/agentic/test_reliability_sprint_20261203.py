# ai_service/test/agentic/test_reliability_sprint_20261203.py
"""Reliability sprint 2026-12-03: model IDs, capability registry, fallback policy, structured run reports.

Deterministic: fake models and synthetic metadata only; no network, no model API, no secrets.
"""
from __future__ import annotations

import asyncio
import copy
import json
import uuid
from types import SimpleNamespace

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, LLMResult

from ai_service.src.agentic import model_registry as mr
from ai_service.src.agentic.callbacks import UNKNOWN_MODEL, RunReportHandler, actual_model_of, response_id_of
from ai_service.src.agentic.config import ModelConfig
from ai_service.src.agentic.cost_guard import CostGuard, CostGuardRefused
from ai_service.src.agentic.decision_trace import decision_trace
from ai_service.src.agentic.graph import fallback_policy as fp
from ai_service.src.agentic.graph import retry_budget as rb
from ai_service.src.agentic.graph.retry_classification import FailureReason
from ai_service.src.agentic.models.retry import AttemptFailure, FailureKind, RetryRecord
from ai_service.src.agentic.utils import models_factory

PLANNER = [("google", "gemini-3.8-flash"), ("google", "gemini-3.6-flash"), ("google", "gemini-3.5-flash-lite")]


def _record(*reasons, pending=True, messages=None):
    failures = [AttemptFailure(attempt=i + 1, kind=FailureKind.TRANSIENT if r else FailureKind.TERMINAL,
                               reason=r, error=(messages or {}).get(i, "x"))
                for i, r in enumerate(reasons)]
    return RetryRecord(operation="medical", attempts=len(reasons), first_started_at=0.0,
                       retry_pending=pending, outcome=None if pending else "failed", failures=failures)


def _verified_registry(model_id="gemini-3.6-flash"):
    """A test-only registry where one fallback is VERIFIED for the planner (none is in the real one)."""
    reg = dict(mr.REGISTRY)
    old = reg[("google", model_id)]
    reg[("google", model_id)] = mr.ModelRecord(
        old.provider, old.model_id, old.roles, old.lifecycle, mr.V, mr.V, mr.V, old.streaming,
        old.context_limits, old.checked_on, "test fixture")
    return reg


def _app(models):
    return SimpleNamespace(models=models)


# 1. Default model selection -----------------------------------------------------------------------------------

def test_01_defaults_name_no_deprecated_model():
    m = ModelConfig()
    assert m.planner_primary == "gemini-3.8-flash"
    assert m.planner_fallbacks == ["gemini-3.6-flash", "gemini-3.5-flash-lite"]
    assert m.auditor_primary == "openai/gpt-oss-120b" and m.auditor_fallbacks == []
    configured = [("google", x) for x in (m.planner_primary, *m.planner_fallbacks, m.curator_primary,
                                          *m.curator_fallbacks, m.verifier_primary, *m.verifier_fallbacks)]
    configured += [("groq", x) for x in (m.auditor_primary, *m.auditor_fallbacks)]
    for key in configured:
        record = mr.REGISTRY.get(key)
        assert record is not None, key                    # every configured model is registered
        assert record.selectable, key                     # none is DEPRECATED / UNSUPPORTED


def test_01b_factory_builds_the_primary_first(monkeypatch):
    built = []
    monkeypatch.setattr(models_factory, "_build_model",
                        lambda provider, name, config, role=None: built.append((provider, name)) or name)
    monkeypatch.delenv(models_factory.PIN_MODELS_ENV, raising=False)
    assert models_factory.get_model("planner", _app(ModelConfig())) == "gemini-3.8-flash"
    assert built == [("google", "gemini-3.8-flash")]


# 2. Environment override precedence ---------------------------------------------------------------------------

def test_02_environment_override_wins_and_stays_overridable(monkeypatch):
    monkeypatch.setenv("PLANNER_MODEL", "gemini-3.6-flash")
    monkeypatch.setenv("AUDITOR_MODEL", "openai/gpt-oss-120b")
    m = ModelConfig.from_env()
    assert m.planner_primary == "gemini-3.6-flash"
    built = []
    monkeypatch.setattr(models_factory, "_build_model",
                        lambda provider, name, config, role=None: built.append(name) or name)
    assert models_factory.get_model("planner", _app(m)) == "gemini-3.6-flash"


def test_02b_unregistered_override_is_allowed_but_logged(monkeypatch, caplog):
    m = ModelConfig()
    m.planner_primary = "gemini-9-hypothetical"
    monkeypatch.setattr(models_factory, "_build_model", lambda provider, name, config, role=None: name)
    with caplog.at_level("WARNING"):
        assert models_factory.get_model("planner", _app(m)) == "gemini-9-hypothetical"
    assert "not in the model registry" in caplog.text


# 3. Deprecated model rejection --------------------------------------------------------------------------------

@pytest.mark.parametrize("role, attr, model", [("planner", "planner_primary", "gemini-3.7-flash"),
                                               ("planner", "planner_primary", "gemini-3.5-flash"),
                                               ("auditor", "auditor_primary", "qwen/qwen3.6-27b")])
def test_03_deprecated_primary_is_refused_without_substitution(monkeypatch, role, attr, model):
    m = ModelConfig()
    setattr(m, attr, model)
    built = []
    monkeypatch.setattr(models_factory, "_build_model",
                        lambda provider, name, config, role=None: built.append(name) or name)
    with pytest.raises(models_factory.DeprecatedModelError, match="DEPRECATED"):
        models_factory.get_model(role, _app(m))
    assert built == []                                    # no fallback silently stood in


def test_03b_deprecated_construction_candidate_is_skipped(monkeypatch):
    m = ModelConfig()
    m.planner_fallbacks = ["gemini-3.5-flash", "gemini-3.6-flash"]
    built = []

    def fail(provider, name, config, role=None):
        built.append(name)
        raise RuntimeError("cannot build")
    monkeypatch.setattr(models_factory, "_build_model", fail)
    with pytest.raises(models_factory.ModelFactoryError):
        models_factory.get_model("planner", _app(m))
    assert built == ["gemini-3.8-flash", "gemini-3.6-flash"]


def test_03c_deprecated_auditor_degrades_to_no_auditor(monkeypatch):
    monkeypatch.setenv("AUDITOR_MODEL", "qwen/qwen3.6-27b")
    monkeypatch.setenv("GROQ_API_KEY", "dummy-not-a-key")
    models_factory.clear_model_caches()
    try:
        assert models_factory.get_auditor_model() is None     # optional auditor: fail safe, nothing built
    finally:
        models_factory.clear_model_caches()


# 4. Capability registry status handling ------------------------------------------------------------------------

def test_04_registry_statuses():
    flash = mr.lookup("google", "gemini-3.8-flash")
    lite = mr.lookup("google", "gemini-3.5-flash-lite")
    assert flash.compatibility("planner") is mr.U         # documented, never called: UNVERIFIED
    assert lite.tool_calling is mr.V                      # project live evidence (1 Dec)
    assert lite.structured_with_tools is mr.U and lite.compatibility("planner") is mr.U
    assert mr.lookup("google", "gemini-3.7-flash").compatibility("planner") is mr.D
    assert mr.lookup("groq", "qwen/qwen3.8-27b").roles == ()   # successor recorded, not configured
    assert mr.lookup("groq", "openai/gpt-oss-120b").structured_with_tools is mr.X
    # Nothing in the shipped registry may stand in at call time.
    for role in mr.ROLE_REQUIREMENTS:
        assert mr.call_time_fallbacks(role, list(mr.REGISTRY)) == []


def test_04b_every_verified_capability_names_project_evidence():
    for record in mr.REGISTRY.values():
        for name in ("structured_output", "tool_calling", "structured_with_tools", "streaming"):
            if record.capability(name) is mr.V:
                assert "evaluation/" in record.evidence, (record.model_id, name)   # not docs alone


# 5. Infrastructure retry and bounded fallback ------------------------------------------------------------------

def test_05_infrastructure_retries_primary_then_considers_fallback():
    reg = _verified_registry()
    second = fp.decide(_record("http_5xx"), role="planner", candidates=PLANNER,
                       partial_output_visible=False, registry=reg)
    assert (second.use_fallback, second.reason, second.model_id) == (False, "retry_primary", "gemini-3.8-flash")
    third = fp.decide(_record("http_5xx", "rate_limit"), role="planner", candidates=PLANNER,
                      partial_output_visible=False, registry=reg)
    assert third.use_fallback and third.model_id == "gemini-3.6-flash"
    assert third.reason == "infrastructure_failure_fallback"


def test_05b_no_verified_fallback_fails_safe_on_the_real_registry():
    d = fp.decide(_record("http_5xx", "connect"), role="planner", candidates=PLANNER, partial_output_visible=False)
    assert not d.use_fallback and d.reason == "no_verified_fallback_candidate"
    assert d.model_id == "gemini-3.8-flash"


def test_05c_only_one_fallback_attempt():
    d = fp.decide(_record("http_5xx", "http_5xx"), role="planner", candidates=PLANNER,
                  partial_output_visible=False, fallback_attempts_used=1, registry=_verified_registry())
    assert not d.use_fallback and d.reason == "fallback_already_used"


# 6. Global retry budget preservation ---------------------------------------------------------------------------

def test_06_policy_never_creates_an_attempt(monkeypatch):
    assert fp.MAX_ATTEMPTS == rb.MAX_ATTEMPTS == 3
    monkeypatch.setattr(rb, "_now", lambda: 0.0)

    async def no_sleep(_):
        return None
    monkeypatch.setattr(rb, "_sleep", no_sleep)
    state, decisions = {}, []
    from ai_service.src.agentic.graph.retry_classification import AttemptTimeout
    for _ in range(5):
        state = {**state, **asyncio.run(rb.reserve_attempt(state, "medical"))}
        allowed, record = rb.attempt_allowed(state, "medical")
        if not allowed:
            break
        update, will_retry = rb.settle_attempt(state, "medical", error=AttemptTimeout("x"))
        state = {**state, **update}
        decisions.append(fp.decide(rb.record_of(state, "medical"), role="planner", candidates=PLANNER,
                                   partial_output_visible=False, registry=_verified_registry()))
        if not will_retry:
            break
    record = rb.record_of(state, "medical")
    assert record.attempts == 3 and record.outcome == "failed"          # still exactly 3 (OD-4)
    assert [d.reason for d in decisions] == ["retry_primary", "infrastructure_failure_fallback",
                                             "no_further_attempt"]


# 7. CostGuard preservation -------------------------------------------------------------------------------------

def test_07_cost_guard_still_refuses_an_unpriced_fallback_model():
    CostGuard.reset()
    try:
        guard = CostGuard(1.0, {"gemini-3.8-flash": {"input_per_1m": 0.75, "output_per_1m": 3.75}}, True)
        with pytest.raises(CostGuardRefused, match="no owner-confirmed price"):
            guard.on_chat_model_start({}, [[]], run_id=uuid.uuid4(), metadata={"ls_model_name": "gemini-3.6-flash"},
                                      invocation_params={"max_output_tokens": 100})
    finally:
        CostGuard.reset()


def test_07b_exhausted_cost_budget_blocks_fallback():
    d = fp.decide(_record("http_5xx", "http_5xx"), role="planner", candidates=PLANNER,
                  partial_output_visible=False, cost_budget_remaining=0.0, registry=_verified_registry())
    assert not d.use_fallback and d.reason == "cost_budget_exhausted"


# 8. Schema validation after fallback ---------------------------------------------------------------------------

def test_08_fallback_requires_schema_verification_and_revalidates():
    unverified = dict(mr.REGISTRY)    # gemini-3.6-flash: structured_with_tools UNVERIFIED
    d = fp.decide(_record("http_5xx", "http_5xx"), role="planner", candidates=PLANNER,
                  partial_output_visible=False, registry=unverified)
    assert not d.use_fallback
    ok = fp.decide(_record("http_5xx", "http_5xx"), role="planner", candidates=PLANNER,
                   partial_output_visible=False, registry=_verified_registry())
    assert ok.use_fallback and ok.revalidate                 # output goes through the same validation


def test_08b_structural_failure_never_falls_back_even_with_a_verified_candidate():
    # 2026-12-04 (final closure sprint, Phase E item 13): invalid structured output never falls back. Was
    # "allows at most one verified fallback"; the policy changed by owner instruction, so this expectation did.
    structural = _record("invalid_output", "invalid_output")
    d = fp.decide(structural, role="planner", candidates=PLANNER, partial_output_visible=False,
                  registry=_verified_registry())
    assert not d.use_fallback and d.category is fp.FailureCategory.STRUCTURAL
    assert d.reason == "structural_failure_never_falls_back" and d.model_id == PLANNER[0][1]
    infra = fp.decide(_record("read_timeout", "read_timeout"), role="planner", candidates=PLANNER,
                      partial_output_visible=False, registry=_verified_registry())
    assert infra.category is fp.FailureCategory.INFRASTRUCTURE      # the infrastructure path is unchanged


def test_08c_structural_failure_is_terminal_under_od4_today():
    from ai_service.src.agentic.graph.retry_classification import classify
    from pydantic import BaseModel, ValidationError

    class S(BaseModel):
        a: int
    try:
        S.model_validate({})
    except ValidationError as e:
        found = classify(e)
    assert found.reason is FailureReason.INVALID_OUTPUT and not found.retryable   # no next attempt exists


# 9-10. Semantic / business failures never fall back ----------------------------------------------------------

@pytest.mark.parametrize("message, category", [("treatment mismatch", "semantic"),
                                               ("clinic city mismatch", "semantic"),
                                               ("prohibited provider", "business"),
                                               ("invalid budget", "business")])
def test_09_10_semantic_and_business_failures_never_fall_back(message, category):
    record = _record(None, None, messages={0: message, 1: message})
    d = fp.decide(record, role="planner", candidates=PLANNER, partial_output_visible=False,
                  registry=_verified_registry())
    assert not d.use_fallback and d.category.value == category
    assert d.reason == f"{category}_failure_never_falls_back"


def test_09b_semantic_messages_match_the_planner_constants():
    from ai_service.src.agentic.graph.subgraphs import medical_subgraph
    assert medical_subgraph.NO_OPTIONS in fp.SEMANTIC_MESSAGES


# 11. USER_SELECTED state unchanged -----------------------------------------------------------------------------

def test_11_policy_and_trace_never_touch_user_selected_state():
    state = {"travel_accessibility": {"selection_status": "USER_SELECTED", "value": "wheelchair"},
             "retry_ledger": {"medical": _record("http_5xx", "http_5xx").model_dump()}}
    before = copy.deepcopy(state)
    fp.decide(RetryRecord.model_validate(state["retry_ledger"]["medical"]), role="planner", candidates=PLANNER,
              partial_output_visible=False, registry=_verified_registry())
    decision_trace(state)
    assert state == before
    assert not hasattr(fp.FallbackDecision, "state_update")


# 12. SSE partial output blocks model switching -----------------------------------------------------------------

def test_12_department_tokens_are_not_forwarded_and_visibility_still_blocks_switching():
    from ai_service.main import _translate_graph_event
    # What a create_agent model call inside a department subgraph emits (measured: langgraph_node="model").
    event = {"event": "on_chat_model_stream", "name": "ChatGoogleGenerativeAI",
             "metadata": {"langgraph_node": "model", "langgraph_checkpoint_ns": "medical_dept:1|planner:2|model:3"},
             "data": {"chunk": SimpleNamespace(content='{"medical_plan_options": [')}}
    assert _translate_graph_event(event) is None                          # closure fix: internal JSON stays internal
    assert fp.DEPARTMENT_TOKENS_USER_VISIBLE is False
    # The gate itself is unchanged: wherever output may have been shown, no switch.
    d = fp.decide(_record("http_5xx", "http_5xx"), role="planner", candidates=PLANNER,
                  partial_output_visible=True, registry=_verified_registry())
    assert not d.use_fallback and d.reason == "blocked_partial_output_visible"
    assert fp.current_blockers({"planner": PLANNER}) == ("no_verified_fallback_candidate",)
    # Master sprint: the policy is now wired into the planner attempts; with no VERIFIED candidate it stays on the primary.
    assert fp.RUNTIME_FALLBACK_WIRED is True


# 13-14. Requested vs actual model; missing metadata -----------------------------------------------------------

def _report(tmp_path, message, meta, pricing=None, monkeypatch=None):
    if pricing is not None:
        monkeypatch.setenv("GOWELL_PRICING_JSON", json.dumps(pricing))
    handler = RunReportHandler("t", out_dir=tmp_path)
    run_id = uuid.uuid4()
    handler.on_chat_model_start({}, [[]], run_id=run_id, metadata=meta)
    handler.on_llm_end(LLMResult(generations=[[ChatGeneration(message=message)]]), run_id=run_id)
    handler._finish("completed")
    return json.loads(handler.path.read_text())


def test_13_actual_model_comes_only_from_the_provider(tmp_path, monkeypatch):
    msg = AIMessage(content="", id="lc_run--abc",
                    response_metadata={"model_provider": "google_genai", "model_name": "gemini-3.8-flash-002"},
                    usage_metadata={"input_tokens": 1000, "output_tokens": 100, "total_tokens": 1100})
    report = _report(tmp_path, msg, {"ls_model_name": "gemini-3.7-flash", "ls_provider": "google_genai"},
                     pricing={"gemini-3.8-flash-002": {"input_per_1m": 0.75, "output_per_1m": 3.75}},
                     monkeypatch=monkeypatch)
    call = report["model_calls"][0]
    assert call["requested_model"] == "gemini-3.7-flash" and call["actual_model"] == "gemini-3.8-flash-002"
    assert call["response_id"] is None                     # LangChain-generated id is not a provider id
    assert call["cost_basis"] == "actual_model"
    assert call["estimated_cost"] == pytest.approx((1000 * 0.75 + 100 * 3.75) / 1e6)
    assert report["trace_id"] and report["schema_version"] == 2


def test_13b_groq_echo_is_not_an_actual_model():
    # langchain-groq copies the *requested* name into response_metadata.model_name.
    msg = AIMessage(content="", response_metadata={"model_name": "openai/gpt-oss-120b"})
    assert actual_model_of(msg) == UNKNOWN_MODEL
    assert response_id_of(AIMessage(content="", id="run-123")) is None
    assert response_id_of(AIMessage(content="", id="resp_42")) == "resp_42"


def test_14_missing_metadata_is_unknown_and_unpriced(tmp_path, monkeypatch):
    monkeypatch.delenv("GOWELL_PRICING_JSON", raising=False)
    report = _report(tmp_path, AIMessage(content=""), {"ls_model_name": "gemini-3.8-flash"})
    call = report["model_calls"][0]
    assert call["actual_model"] == UNKNOWN_MODEL and call["provider"] is None
    assert call["estimated_cost"] is None and call["cost_basis"] == "no_usage_reported"
    assert report["totals"]["estimated_cost"] is None      # never a partial or invented total


def test_14b_unknown_actual_model_prices_on_requested_and_says_so(tmp_path, monkeypatch):
    msg = AIMessage(content="", usage_metadata={"input_tokens": 10, "output_tokens": 10, "total_tokens": 20})
    report = _report(tmp_path, msg, {"ls_model_name": "openai/gpt-oss-120b", "ls_provider": "groq"},
                     pricing={"openai/gpt-oss-120b": {"input_per_1m": 0.33, "output_per_1m": 0.71}},
                     monkeypatch=monkeypatch)
    assert report["model_calls"][0]["cost_basis"] == "requested_model_actual_unknown"


def test_14c_error_category_and_node_run_sequence(tmp_path):
    from ai_service.src.agentic.graph.retry_classification import AttemptTimeout
    handler = RunReportHandler("t", out_dir=tmp_path)
    root = uuid.uuid4()
    handler.on_chain_start({}, {}, run_id=root, parent_run_id=None)
    for attempt in (1, 2):
        node = uuid.uuid4()
        ns = f"medical_dept:a|planner:{attempt}"
        handler.on_chain_start({}, {}, run_id=node, parent_run_id=root, name="planner",
                               metadata={"langgraph_node": "planner", "langgraph_checkpoint_ns": ns})
        call = uuid.uuid4()
        handler.on_chat_model_start({}, [[]], run_id=call, metadata={"ls_model_name": "gemini-3.8-flash",
                                                                      "langgraph_checkpoint_ns": f"{ns}|model:x"})
        handler.on_llm_error(AttemptTimeout("t"), run_id=call)
    handler._finish("failed")
    report = json.loads(handler.path.read_text())
    assert [c["node_run_seq"] for c in report["model_calls"]] == [1, 2]
    assert {c["error_category"] for c in report["model_calls"]} == {"own_timeout"}
    assert report["workflow_run_id"] == str(root)


# 15. No secrets / sensitive content in traces ------------------------------------------------------------------

def test_15_trace_excludes_secrets_and_user_content(tmp_path, monkeypatch):
    secret = "AIzaSyFAKE-not-a-real-key-000"
    monkeypatch.setenv("GOOGLE_API_KEY", secret)
    sensitive = "my HIV status is positive, passport A1234567"
    msg = AIMessage(content=sensitive, response_metadata={"model_provider": "google_genai",
                                                          "model_name": "gemini-3.8-flash"})
    model = GenericFakeChatModel(messages=iter([msg]))
    handler = RunReportHandler("t", out_dir=tmp_path)
    asyncio.run(model.ainvoke(sensitive, config={"callbacks": [handler]}))
    handler._finish("completed")
    text = handler.path.read_text()
    assert secret not in text and "HIV" not in text and "A1234567" not in text
    state = {"retry_ledger": {"medical": _record("http_5xx", messages={0: f"ServerError: {sensitive}"}).model_dump()}}
    trace_text = json.dumps(decision_trace(state))
    assert "HIV" not in trace_text and "A1234567" not in trace_text          # failure text is not copied
    detail = decision_trace(state)["retry_detail"]["medical"]
    assert detail["failure_reasons"] == ["http_5xx"] and detail["fallback"]["use_fallback"] is False
