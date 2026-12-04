# Master sprint baseline manifest (2026-12-03)

This is an execution artifact for the Master Reliability, Multi-Model and Comprehensive Evaluation sprint. It was recorded before any change in this sprint.

## Repository state (verified)

- **Branch:** `overhaul/2026-11`. HEAD is `1aea18b` and equals `main` and `origin`. Nothing was committed or pushed in this sprint.
- **Uncommitted tracked work from the earlier 2026-12-03 sprint and closure (preserved):**
  - `ai_service/main.py`
  - `ai_service/src/agentic/callbacks.py`, `config.py`, `decision_trace.py`, `utils/models_factory.py`
  - `ai_service/test/agentic/test_live_bounded_v1_harness.py`, `test_ws_f_e2e_acceptance.py`
- **Untracked work from the same sessions (preserved):**
  - `src/agentic/model_registry.py`
  - `src/agentic/graph/fallback_policy.py`
  - `evaluation/independent_eval_v1/`
  - `test_reliability_sprint_20261203.py`, `test_reliability_closure_20261203.py`
  - `docs/engineering/`
  - `.claude/skills/official-docs-research/`
- **Pre-existing untracked files (not touched):** `1`, `c`, `Claude outputs/`, `GoWell MY UIUX.pdf`, `current uiux.odp`, `artifacts/demo/.../*.webm`, `docs/reference/*`, `ai_service/evaluation/final_governance_closure_2026_12/regression_ci40_fix/`.
- **Last full backend run:** 3295 passed, 16 skipped, 0 failed.
- **Dependencies:** `langsmith==0.6.6` (pinned in `requirements.txt`); langchain-core 1.5.3 requires `langsmith<1.0.0,>=0.3.45`. There is no lockfile: `requirements.txt` holds direct pins.

## What already existed (reused, not rebuilt)

| Area | Existing component | Gap found |
|---|---|---|
| Model selection | Central factory `models_factory.get_model`, registry gate, attribution metadata | No summary verification status per model; no builder for a specific model |
| Retry | OD-4 budget `graph/retry_budget.py` (3 attempts, checkpointed ledger) | — |
| Fallback | Pure policy `graph/fallback_policy.decide` | **Not wired**: the planners never called it |
| SSE | Department-token filter in `main._translate_graph_event` | — |
| Run reports | `callbacks.RunReportHandler` schema v2 | No pricing periods, no price provenance, no time-to-first-token, no runtime-fallback flag |
| Tracing | Forced off at startup unless `GOCARE_TRACING` | Opting in enabled the *unredacted* default client; langsmith 0.6.6 is in range of 4 pip advisories |
| CostGuard | Pre-dispatch bound per model ID | Legacy price format only |
| RAG | `final_eval_v1/rag` four-method benchmark (k=3), frozen ground truth, dense vectors | No k=5, coverage or empty-retrieval metrics |
| Agent and system | `test_final_eval_v1_scenarios.py` / `_security.py` (AG-01..12, SYS-01..14) with a results recorder | No mapping to the sprint's categories and invariants |
| Independent evaluation | `independent_eval_v1`: 6 synthetic cases, deterministic scorer | No judge validation, no structured judge schema, no LLM-judge path |
| Performance | SYS-01 latency (30 journeys) | No node or tool latency, no cold vs warm split |

## Risks identified up front

- A live call is needed to VERIFY any planner model, which is not authorised. Runtime fallback can therefore be wired and tested, but it cannot activate.
- The langsmith upgrade could break `langsmith.configure` or `Client`. The API was checked after the upgrade.
- Changing `create_*_agent` signatures could break the test fixtures that patch them (`lambda config: …`). The fallback is built lazily, and a build failure falls back to the primary.

## Files expected to change

- `requirements.txt`
- `model_registry.py`
- `models_factory.py`
- `models/retry.py`
- `agents/medical_planning_agent.py`, `agents/travel_logistics_agent.py`
- `graph/subgraphs/medical_subgraph.py`, `logistics_subgraph.py`
- `graph/fallback_policy.py`
- `callbacks.py`
- `cost_guard.py`
- `main.py`
- New modules: `graph/runtime_fallback.py`, `pricing_registry.py`, `tracing_config.py`
- New evaluation packages: `evaluation/independent_eval_v2/`, `evaluation/master_eval_2026_12/`, `final_governance_closure_2026_12/rag_method_comparison*`
- New tests
- Evidence documents
