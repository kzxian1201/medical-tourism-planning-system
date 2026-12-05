# ai_service/test/agentic/test_live_bounded_v1_harness.py
"""Bounded live Agent Evaluation v1: runner and its offline verification (H-3, PREPARE ONLY).

REAL GEMINI API CALLS: NOT AUTHORISED IN THIS EXECUTION (2026-11-25).

Passes sharing one runner (run_scenarios):
- DRY (always): L01-L10 through the real API with scripted agents, stubbed
  tools, external HTTP blocked and the shipped recovery registry.
- ZERO-CAP (always): the real non-demo graph with the real Gemini chat model
  class (dummy key), GOWELL_MODEL_CALL_CAP=0, sockets and HTTP blocked.
- COST-GUARD (always): the same, with the call cap open but a cost budget too
  small for any request: the cost guard refuses before any request is sent.
- LIVE (never by default): only with GOWELL_LIVE_EVAL=1 and a valid owner
  authorisation file in GOWELL_LIVE_EVAL_AUTH. Skipped otherwise.

Set GOWELL_LIVE_EVAL_OUT to keep the pass results (JSON).
"""
import json
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ai_service.evaluation.live_bounded_v1 import harness, stub_tools
from ai_service.src.agentic import callbacks, cost_guard
from ai_service.src.agentic.callbacks import ModelCallBudget
from ai_service.src.agentic.cost_guard import CostGuard
from ai_service.src.agentic.demo import scenario as demo
from ai_service.src.agentic.demo.scripted_agents import invocations
from ai_service.src.agentic.graph import retry_budget
from ai_service.src.agentic.models import recovery_evidence
from ai_service.src.agentic.models.recovery_evidence import DEFAULT_PATH, RecoveryEvidenceRegistry

from test_e5a_workflow import (  # noqa: F401  (fixtures)
    api, demo_env, guards, new_session, no_network, real_model_paths, send, choose, assert_isolated,
)
from test_ws_f_e2e_acceptance import load_reports, reports  # noqa: F401


# ---------------------------------------------------------------------------
# Shared runner
# ---------------------------------------------------------------------------

def _first_card(event):
    output = (event.get("data") or {}).get("output") or []
    return output[0]["id"] if output and isinstance(output[0], dict) and output[0].get("id") else None


def _blocked_before_start(live, global_cap, max_cost):
    if not live:
        return None
    if global_cap is not None and ModelCallBudget.used >= global_cap:
        return harness.BLOCKED_BY_GLOBAL_CAP
    if max_cost is not None and (CostGuard.tripped or CostGuard.remaining(max_cost) <= 0):
        return harness.BLOCKED_BY_COST_GUARD
    return None


def run_one(client, report_dir: Path, sc, *, live: bool):
    invocations.clear()
    seen = len(load_reports(report_dir))
    refusals_before = len(ModelCallBudget.refusals)
    profile = demo.demo_profile(**sc.get("profile_changes", {}))
    session, steps, last = new_session(), [], None
    for step in sc["steps"]:
        if step == "start":
            events, request = send(client, session, sc["message"], profile), {"user_input": sc["message"]}
        elif step == "select first medical card":
            card = _first_card(last) if last else None
            if card is None:
                steps.append({"step": step, "skipped": "no medical card to select", "event": last, "run": None})
                continue
            events, request = choose(client, session, card, profile), {"select": card}
        elif step.startswith("free text"):
            text = step.split("'")[1]
            events, request = send(client, session, text, profile), {"user_input": text}
        else:                                       # "observe ..." steps need no request
            continue
        found = load_reports(report_dir)
        new, seen = found[seen:], len(found)
        last = events[-1]
        steps.append({"step": step, "request": request, "event": last,
                      "run": ({"outcome": new[-1].get("outcome"), "duration_ms": new[-1].get("duration_ms"),
                               "decisions": new[-1].get("decisions"), "model_calls": new[-1].get("model_calls"),
                               "totals": new[-1].get("totals")} if new else None)})
    model_rows = [m for s in steps if s.get("run") for m in (s["run"].get("model_calls") or [])]
    reasons = [r["reason"] for r in ModelCallBudget.refusals[refusals_before:]]
    return steps, model_rows, reasons


def run_scenarios(client, report_dir: Path, spec, *, live: bool, per_scenario_cap, global_cap=None,
                  max_cost=None, pricing=None):
    results = []
    plan = harness.planned_runs(spec) if live else [{"scenario": s["id"], "repeat": 1} for s in spec["scenarios"]]
    scenarios = {s["id"]: s for s in spec["scenarios"]}
    for item in plan:
        sc = scenarios[item["scenario"]]
        base = {"scenario": sc["id"], "repeat": item["repeat"], "intent": sc["intent"]}
        blocked = _blocked_before_start(live, global_cap, max_cost)
        if blocked:
            results.append({**base, "status": blocked, "reason": "budget exhausted before the run started",
                            "steps": [], "checks": [], "cost": harness.cost_summary([], pricing or {})})
            continue
        ModelCallBudget.begin_scenario(per_scenario_cap)
        steps, model_rows, reasons = run_one(client, report_dir, sc, live=live)
        counts = harness.live_counts(model_rows) if live else harness.dry_counts(invocations)
        checks = harness.evaluate(sc, steps, live=live, counts=counts)
        status = harness.scenario_status(checks, reasons)
        results.append({**base, "status": status, "steps": steps,
                        "reason": f"refused by {reasons[0]}" if reasons else None,
                        "checks": checks if status not in harness.BLOCKED else
                        [{**c, "result": "NOT_SCORED"} for c in checks],
                        "counts": counts.__dict__, "model_rows": model_rows,
                        "cost": harness.cost_summary(model_rows, pricing or {})})
    overall = harness.cost_summary([m for r in results for m in r.get("model_rows", [])], pricing or {})
    return {"results": results, "coverage": harness.coverage(spec, results, live=live), "overall_cost": overall,
            "reconciliation": harness.reconcile([r["cost"] for r in results], overall)}


def _keep(name, data):
    out = os.environ.get("GOWELL_LIVE_EVAL_OUT")
    if out:
        Path(out).mkdir(parents=True, exist_ok=True)
        (Path(out) / name).write_text(json.dumps(data, indent=1, ensure_ascii=False, default=str), encoding="utf-8")


@pytest.fixture
def production_evidence():
    recovery_evidence.set_registry(RecoveryEvidenceRegistry.from_file(DEFAULT_PATH))
    yield
    from recovery_evidence_support import evidence_registry_for_tests
    recovery_evidence.set_registry(evidence_registry_for_tests())


@pytest.fixture
def stubbed(monkeypatch):
    attempts = []
    stubbed_names = stub_tools.install_stub_tools(monkeypatch.setattr)
    stub_tools.block_external_http(monkeypatch.setattr, attempts)
    return stubbed_names, attempts


@pytest.fixture(autouse=True)
def evaluation_rate_limits(monkeypatch):
    for name, value in harness.EVALUATION_RATE_LIMITS.items():
        monkeypatch.setenv(name, value)


@pytest.fixture(autouse=True)
def fresh_guards():
    ModelCallBudget.reset()
    CostGuard.reset()
    yield
    ModelCallBudget.reset()
    CostGuard.reset()


# ---------------------------------------------------------------------------
# DRY pass
# ---------------------------------------------------------------------------

def test_H3_dry_pass_runs_all_ten_scenarios(api, guards, reports, production_evidence, stubbed):
    spec = harness.load_scenarios()
    with TestClient(api) as client:
        out = run_scenarios(client, reports, spec, live=False, per_scenario_cap=harness.MAX_SCENARIO_CALLS)
    _keep("dry_pass_results.json", {"mode": "DRY (scripted agents, stubbed tools, no model)", **out})
    results = out["results"]
    assert [r["scenario"] for r in results] == [f"L{n:02d}" for n in range(1, 11)]
    assert {r["status"] for r in results} == {harness.PASS}, [(r["scenario"], r["status"], r["checks"]) for r in results]
    cov = out["coverage"]
    assert (cov["scenarios_covered"], cov["executed_runs"], cov["evaluation_complete"]) == (10, 10, False)
    assert cov["check_counts"][harness.LIVE_ONLY] == 2 and cov["check_counts"][harness.FAIL] == 0
    assert out["reconciliation"]["consistent"] and out["overall_cost"]["cost_status"] == "no model calls"
    assert stubbed[1] == []
    assert_isolated(guards)


# ---------------------------------------------------------------------------
# Live-shaped app: real non-demo graph, real Gemini class, dummy key, network blocked
# ---------------------------------------------------------------------------

@pytest.fixture
def live_shaped_env(monkeypatch, no_network, stubbed):
    monkeypatch.setenv("GOCARE_DEMO_MODE", "0")
    monkeypatch.setenv("POSTGRES_URI", "")
    monkeypatch.setenv("GOCARE_ENV", "dev")
    monkeypatch.delenv("ENV", raising=False)
    monkeypatch.setenv("GOCARE_RUN_REPORTS", "1")
    monkeypatch.setenv("GOOGLE_API_KEY", "offline-dummy-not-a-real-key")
    monkeypatch.setenv("GOWELL_PIN_MODELS", "1")
    monkeypatch.setenv("ENABLE_MODEL_SUMMARIZATION", "0")
    monkeypatch.delenv(harness.LIVE_FLAG_ENV, raising=False)

    async def no_wait(seconds):
        return None
    monkeypatch.setattr(retry_budget, "_sleep", no_wait)
    from ai_service.src.agentic.utils import models_factory
    models_factory.clear_model_caches()
    built = []
    real_load = models_factory._load_gemini

    def spy(model_name, api_key, **kwargs):
        built.append(model_name)
        return real_load(model_name, api_key, **kwargs)
    monkeypatch.setattr(models_factory, "_load_gemini", spy)
    return monkeypatch, built, no_network, stubbed[1]


def test_H3_zero_cap_refuses_real_model_calls_before_any_request(live_shaped_env, reports, production_evidence):
    monkeypatch, built, sockets, http = live_shaped_env
    monkeypatch.setenv(callbacks.MODEL_CALL_CAP_ENV, "0")
    from ai_service.main import app
    with TestClient(app) as client:
        closing = send(client, new_session(), demo.DEMO_REQUEST)[-1]
    report = load_reports(reports)[-1]
    evidence = {"built_models": built, "refusals": ModelCallBudget.refusals, "counted_calls": ModelCallBudget.used,
                "socket_attempts": sockets, "http_attempts": http, "closing_type": closing["type"],
                "closing_status": (closing.get("data") or {}).get("status"), "report_outcome": report.get("outcome"),
                "report_totals": report.get("totals")}
    _keep("zero_cap_verification.json", evidence)
    assert built and ModelCallBudget.used == 0
    assert ModelCallBudget.refusals and all(r["reason"] == "global_cap" for r in ModelCallBudget.refusals)
    assert ModelCallBudget.refusals[0]["path"].startswith("medical_dept/")      # D-4: attributed, real graph
    assert sockets == [] and http == []
    assert (closing.get("data") or {}).get("status") != "plan_finalized"
    assert "offline-dummy-not-a-real-key" not in json.dumps(report)


def test_H3_cost_guard_refuses_real_model_calls_before_any_request(live_shaped_env, reports, production_evidence):
    """Call cap open; the budget can't hold even one bounded request: refused before dispatch."""
    monkeypatch, built, sockets, http = live_shaped_env
    monkeypatch.setenv(callbacks.MODEL_CALL_CAP_ENV, "150")
    # The config default id (2026-12-03: gemini-3.8-flash; read from config so the test follows it).
    from ai_service.src.agentic.config import ModelConfig
    planner = os.environ.get("PLANNER_MODEL") or ModelConfig().planner_primary
    monkeypatch.setenv(cost_guard.MAX_COST_ENV, "0.000001")
    monkeypatch.setenv(cost_guard.PRICING_ENV, json.dumps({planner: {"input_per_1m": 0.75, "output_per_1m": 3.75}}))
    monkeypatch.setenv(cost_guard.THINKING_ENV, "1")
    from ai_service.main import app
    with TestClient(app) as client:
        closing = send(client, new_session(), demo.DEMO_REQUEST)[-1]
    refused = [e for e in CostGuard.ledger if e["event"] == "refused"]
    evidence = {"built_models": built, "ledger": CostGuard.ledger, "spent": CostGuard.spent,
                "reserved_total": CostGuard.reserved_total, "refusals": ModelCallBudget.refusals,
                "counted_calls": ModelCallBudget.used, "socket_attempts": sockets, "http_attempts": http,
                "closing_status": (closing.get("data") or {}).get("status"),
                "note": "test prices are placeholders for the offline check, not approved prices"}
    _keep("cost_guard_pre_dispatch_verification.json", evidence)
    assert refused and all("exceeds the remaining budget" in e["reason"] for e in refused)
    assert not [e for e in CostGuard.ledger if e["event"] == "reserved"]
    assert (CostGuard.spent, CostGuard.reserved_total, ModelCallBudget.used) == (0.0, 0.0, 0)   # nothing sent
    assert all(r["reason"] == "cost_guard" for r in ModelCallBudget.refusals)
    assert sockets == [] and http == []
    assert (closing.get("data") or {}).get("status") != "plan_finalized"


# ---------------------------------------------------------------------------
# LIVE pass: skipped unless the owner authorises it
# ---------------------------------------------------------------------------

def _authorised():
    """The validated authorisation, or None. Never raises (D-7)."""
    if os.environ.get(harness.LIVE_FLAG_ENV) != "1":
        return None
    try:
        return harness.load_authorisation(Path(os.environ.get(harness.AUTH_FILE_ENV, "")))
    except harness.AuthorisationError:
        return None


def _prepare_live_process(monkeypatch, settings):
    """The live pass's process setup, shared with the offline credential-path tests.

    1. Testing-credential isolation: only GOWELL_TEST_GOOGLE_API_KEY is resolved and placed
       in this process (credentials.apply_to_process); a missing or unusable value raises
       here, before any setting is applied, any model is built or the app is started.
    2. The live settings, then a model-cache reset, then the app (whose lifespan builds the
       config, and so the model clients, from this process environment).
    """
    from ai_service.evaluation.live_bounded_v1 import credentials
    credentials.apply_to_process(monkeypatch.setenv)
    for name, value in settings.items():
        monkeypatch.setenv(name, value)
    from ai_service.src.agentic.utils import models_factory
    models_factory.clear_model_caches()
    from ai_service.main import app
    return app


KB_MODE_ENV = "GOWELL_LIVE_EVAL_KB_MODE"
KB_MODES = ("governed", "rights_neutral_evaluation")


def _apply_kb_mode(monkeypatch) -> str:
    """The knowledge-base policy a live pass runs under (master completion sprint, 2026-12-05).

    governed (default): the real runtime policy; with 0 LIVE_APPROVED records the planner can only abstain.
    rights_neutral_evaluation: EVALUATION ONLY, never a runtime setting. Neutralises only the fail-closed
    rights rule, exactly as the offline `kb_rights_gate_neutral` fixture does, so the live planner's ability to
    build a plan from retrieved records can be measured. The prohibited, restricted and doctor rules stay active.
    Results from this mode are labelled and never count as evidence that the data may be served.
    """
    mode = os.environ.get(KB_MODE_ENV, "governed")
    if mode not in KB_MODES:
        pytest.fail(f"refused: {KB_MODE_ENV} must be one of {KB_MODES}")
    if mode == "rights_neutral_evaluation":
        from ai_service.src.agentic.policies import data_governance as dg
        monkeypatch.setattr(dg, "runtime_eligibility_reason", lambda provenance: None)
        monkeypatch.setattr(dg, "REGISTER_EXCLUSIONS", {k: v for k, v in dg.REGISTER_EXCLUSIONS.items()
                                                        if v != dg.RIGHTS_NOT_ESTABLISHED})
    return mode


def test_H3_kb_mode_defaults_to_governed_and_neutral_mode_keeps_prohibited_rules(monkeypatch):
    from ai_service.src.agentic.policies import data_governance as dg
    monkeypatch.delenv(KB_MODE_ENV, raising=False)
    assert _apply_kb_mode(monkeypatch) == "governed"
    assert dg.runtime_eligibility_reason({}) is not None             # fail-closed rule untouched
    monkeypatch.setenv(KB_MODE_ENV, "rights_neutral_evaluation")
    assert _apply_kb_mode(monkeypatch) == "rights_neutral_evaluation"
    assert dg.runtime_eligibility_reason({}) is None
    assert dg.RIGHTS_NOT_ESTABLISHED not in dg.REGISTER_EXCLUSIONS.values()
    assert dg.names_prohibited_provider("KPJ Damansara Specialist Hospital")   # prohibited rule still active
    assert dg.withheld_category("doctor") is not None                           # doctors still withheld


@pytest.mark.skipif(_authorised() is None, reason="REAL GEMINI API CALLS NOT AUTHORISED (needs GOWELL_LIVE_EVAL=1 "
                                                   "and a valid owner authorisation file)")
def test_H3_live_pass(monkeypatch, reports, production_evidence, stubbed):     # pragma: no cover - not run
    auth = _authorised()
    if auth is None:
        # Defence in depth: refuse even if the skip mark were ever lost or misplaced.
        pytest.skip("REAL GEMINI API CALLS NOT AUTHORISED")
    from ai_service.src.agentic import env as process_env
    if not process_env.isolated_mode_active() or process_env.dotenv_loaded:
        # WS-10: a live run must start isolated, so the production key was never parsed.
        pytest.fail("refused: start the live run with GOWELL_ISOLATED_TEST_ENV=1 (see harness.live_command)")
    kb_mode = _apply_kb_mode(monkeypatch)
    app = _prepare_live_process(monkeypatch, harness.live_environment(auth))
    spec = harness.load_scenarios()
    with TestClient(app) as client:
        out = run_scenarios(client, reports, spec, live=True, per_scenario_cap=auth.max_scenario_calls,
                            global_cap=auth.max_total_calls, max_cost=auth.max_cost, pricing=auth.pricing)
    _keep("live_pass_results.json", {"mode": "LIVE", "kb_mode": kb_mode, **out, "cost_guard_ledger": CostGuard.ledger,
                                     "cost_guard_spent": CostGuard.spent})
    assert ModelCallBudget.used <= auth.max_total_calls and CostGuard.spent <= auth.max_cost


# ---------------------------------------------------------------------------
# D-8: runner-level classification when the global budget is already exhausted
# ---------------------------------------------------------------------------

def test_H3_runs_after_global_cap_exhaustion_are_blocked_not_failed(api, guards, reports, production_evidence, stubbed):
    spec = harness.load_scenarios()
    ModelCallBudget.used = 5                                   # as if 5 calls had already been made
    with TestClient(api) as client:
        out = run_scenarios(client, reports, spec, live=True, per_scenario_cap=25, global_cap=5,
                            max_cost=1.0, pricing={})
    _keep("global_cap_classification.json", out)
    statuses = [r["status"] for r in out["results"]]
    assert len(statuses) == 12 and set(statuses) == {harness.BLOCKED_BY_GLOBAL_CAP}
    assert all(r["reason"] == "budget exhausted before the run started" and r["steps"] == [] for r in out["results"])
    cov = out["coverage"]
    assert (cov["executed_runs"], cov["scenarios_covered"], cov["evaluation_complete"]) == (0, 0, False)
    assert cov["run_status_counts"] == {harness.BLOCKED_BY_GLOBAL_CAP: 12} and cov["check_counts"]["FAIL"] == 0
    assert stubbed[1] == []


# ---------------------------------------------------------------------------
# LOCAL staging pass (2026-12-05): the same scenarios against a local Ollama model. Skipped unless
# GOWELL_LOCAL_EVAL=1, LOCAL_EVAL_MODEL is set and Ollama answers on loopback. No cloud call, no cost.
# Results are LOCAL STAGING evidence only: never a cloud qualification or production evidence.
# ---------------------------------------------------------------------------

LOCAL_EVAL_FLAG, LOCAL_EVAL_MODEL = "GOWELL_LOCAL_EVAL", "LOCAL_EVAL_MODEL"
LOCAL_CALL_CAP = 150


def _local_ready():
    if os.environ.get(LOCAL_EVAL_FLAG) != "1" or not os.environ.get(LOCAL_EVAL_MODEL):
        return False
    from ai_service.src.agentic.local_models import OK, ollama_status
    return ollama_status(os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434/v1"))["status"] == OK


def local_environment(model: str) -> dict:
    return {"GOCARE_ENV": "staging", "GOCARE_DEMO_MODE": "0", "PLANNER_PROVIDER": "ollama", "PLANNER_MODEL": model,
            "VERIFIER_PROVIDER": "ollama", "VERIFIER_MODEL": model, "CURATOR_PROVIDER": "ollama",
            "CURATOR_MODEL": model, "GOWELL_PIN_MODELS": "1", "GOWELL_MODEL_CALL_CAP": str(LOCAL_CALL_CAP),
            "ENABLE_MODEL_SUMMARIZATION": "0", "GOCARE_RUN_REPORTS": "1", "POSTGRES_URI": "",
            "GOOGLE_API_KEY": "", "GROQ_API_KEY": "", **harness.EVALUATION_RATE_LIMITS}   # no cloud credential


def test_H3_local_environment_is_staging_local_only_and_credential_free():
    env = local_environment("m")
    assert env["GOCARE_ENV"] == "staging" and "GOWELL_CLOUD_EVAL" not in env
    assert {env[f"{r}_PROVIDER"] for r in ("PLANNER", "VERIFIER", "CURATOR")} == {"ollama"}
    assert env["GOOGLE_API_KEY"] == env["GROQ_API_KEY"] == ""


@pytest.mark.skipif(not _local_ready(), reason="LOCAL STAGING PASS NOT CONFIGURED (needs GOWELL_LOCAL_EVAL=1, "
                                               "LOCAL_EVAL_MODEL and a reachable local Ollama)")
def test_H3_local_staging_pass(monkeypatch, reports, production_evidence, stubbed):     # pragma: no cover
    kb_mode = _apply_kb_mode(monkeypatch)
    for name, value in local_environment(os.environ[LOCAL_EVAL_MODEL]).items():
        monkeypatch.setenv(name, value)
    from ai_service.src.agentic.utils import models_factory
    models_factory.clear_model_caches()
    from ai_service.main import app
    spec = harness.load_scenarios()
    with TestClient(app) as client:
        out = run_scenarios(client, reports, spec, live=True, per_scenario_cap=25, global_cap=LOCAL_CALL_CAP)
    _keep("local_staging_pass_results.json", {"mode": "LOCAL_STAGING (Ollama; not cloud qualification)",
                                              "model": os.environ[LOCAL_EVAL_MODEL], "kb_mode": kb_mode, **out})
