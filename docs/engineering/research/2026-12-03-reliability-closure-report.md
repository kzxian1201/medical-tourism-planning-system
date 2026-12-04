# GoWell MY: Reliability, Multi-LLM and Evaluation Closure (2026-12-03)

- **Baseline:** HEAD `1aea18b` (`overhaul/2026-11` = `main` = origin). All changes below are **uncommitted** in the working tree.
- **What was not done:** no live model or API calls, no paid operations, no deployment, no Firebase operations, no secrets read, and no new dependencies.

**Status labels:**

| Label | Meaning |
|---|---|
| **I&T** | IMPLEMENTED_AND_TESTED |
| **I-NLV** | IMPLEMENTED_BUT_NOT_LIVE_VERIFIED |
| **POLICY** | POLICY_ONLY_NOT_CONNECTED |
| **NI** | NOT_IMPLEMENTED |
| **OWNER** | OWNER_DECISION_REQUIRED |

## 1. What was implemented

| Item | Where | Status |
|---|---|---|
| Current model IDs: planner `gemini-3.8-flash`; deprecated `gemini-3.7-flash`, `gemini-3.5-flash` and `qwen/qwen3.6-27b` removed | `config.py` | I&T (config); the model itself is I-NLV |
| Model capability registry: lifecycle and capability statuses with evidence (VERIFIED / UNVERIFIED / UNSUPPORTED / DEPRECATED) | `src/agentic/model_registry.py` | I&T |
| Registry gate: a deprecated or unsupported primary raises `DeprecatedModelError` with no substitution; construction-time candidates must be registered and selectable; an unregistered environment override is allowed and attributed as `UNREGISTERED` | `utils/models_factory.py` `_registry_gate` | I&T |
| Construction-time fallback labelled as such (log line, plus `gowell_construction_fallback` in metadata); never confused with call-time fallback | `models_factory.get_model` | I&T |
| Provider extension point: `PROVIDER_LOADERS` / `PROVIDER_KEYS`. A new provider is one loader plus registry rows; no gateway | `models_factory.py` | I&T |
| Attribution metadata on every factory-built model: role, factory provider, requested model, registry status, construction-fallback flag. It reaches the run report | `models_factory.attribution`, `callbacks.py` | I&T |
| **SSE output boundary:** department agent tokens are no longer forwarded | `main.py` `top_level_node`, `_translate_graph_event` | I&T |
| Structured run report (schema v2): `trace_id`, `workflow_run_id`; per call `provider`, `requested_model`, `actual_model`, `response_id`, `node_run_seq`, `status`, `error_category`, `estimated_cost`, `cost_basis`, `role`, `registry_status`, `construction_fallback` | `callbacks.py` | I&T (offline); I-NLV against real providers |
| Decision trace `retry_detail`: attempts, failure reasons and categories, fallback decision. The existing `retries` key is unchanged | `decision_trace.py` | I&T |
| Fallback policy: infrastructure, structural, semantic, business and terminal categories; budget-, cost- and visibility-aware | `graph/fallback_policy.py` | **POLICY** (disabled by design) |
| Offline independent evaluation harness (L1–L3 deterministic, L4 judge slot, attribution and independence, versioned report) | `ai_service/evaluation/independent_eval_v1/` | I&T |
| Deterministic fix for `test_E2E_01` | `test_ws_f_e2e_acceptance.py` `reports` fixture | I&T |

## 2. Deliberately not activated, and why

- **Runtime (call-time) model fallback: disabled.** `fallback_policy.RUNTIME_FALLBACK_ENABLED = False`, and the planners are not wired to it.

  The remaining blocker is `no_verified_fallback_candidate`. No model has project evidence for the planner call shape, `create_agent(tools=…, response_format=ProviderStrategy(…))`, which is structured output combined with tool calling. Documentation alone does not count as evidence.

  Producing that evidence needs authorised live calls, so this is an **OWNER** decision, scheduled for the Live Evaluation phase. Once a model is VERIFIED, wiring means calling `decide()` in the three reservation/planner nodes and building the fallback agent lazily.

  The other blocker, partial output being visible, is resolved for department nodes (§7).
- **Groq successor `qwen/qwen3.8-27b`:** registered as UNVERIFIED (Preview) and not configured. The auditor has no fallback.
- **L4 LLM judge:** the interface exists, but no judge is configured, because live calls are not authorised. Reports say `NOT_RUN`.
- **langsmith upgrade (≥0.8.18), LangSmith/Langfuse tracing, OpenTelemetry:** NI, out of scope. Tracing stays disabled.

## 3. Before → after architecture

| Layer | Before (HEAD) | After (working tree) |
|---|---|---|
| Model selection | `get_model(role)`: first constructible candidate; deprecated IDs in the defaults; docstring claimed call-time fallback middleware | Same single factory, plus registry gate, attribution metadata and a provider loader table; docstring corrected |
| Call-time failure | Same-model retry, 3 attempts (OD-4) | **Unchanged.** Policy computed and traced, never applied |
| SSE | Department JSON tokens forwarded as `TokenEvent` (they were labelled `langgraph_node="model"`) | Department tokens dropped; stage, tool and status events unchanged; non-department tokens unchanged |
| Observability | Run report with spans and tokens; requested model in `name` | Schema v2 fields (§8); decision-trace retry detail |
| Evaluation | Scenario tests, RAG benchmarks, offline Groq auditor (`plan_evaluator.py`) | Plus a reproducible L1–L3 harness with independence attribution and an explicit human-review status |

## 4. Actual model configuration (effective)

The `.env` file defines none of `PLANNER_MODEL`, `CURATOR_MODEL`, `VERIFIER_MODEL` or `AUDITOR_MODEL`. Only the key names were checked; no values were read. The code defaults below are therefore effective.

| Role | Primary | Construction-time candidates | Provider |
|---|---|---|---|
| Planner (medical, travel, logistics) | `gemini-3.8-flash` | `gemini-3.6-flash`, `gemini-3.5-flash-lite` | Google Gemini Developer API |
| Curator | `gemini-3.5-flash-lite` | `gemini-3.1-flash-lite`, `gemini-2.5-flash-lite` | Gemini |
| Verifier | `gemini-3.5-flash-lite` | same as curator | Gemini |
| Auditor (offline) | `openai/gpt-oss-120b` | none | Groq |

**Precedence:**

1. An environment variable (primary only) overrides the code default.
2. `GOWELL_PIN_MODELS` uses the primary only.
3. The registry gate is applied.
4. The first candidate that constructs is used.

## 5. Model capability verification status

**No model is VERIFIED for any role.** The only VERIFIED capability anywhere in the registry is tool calling for `gemini-3.5-flash-lite`, from the 1 Dec live record. The full table is in decision report §19.4.

- Structured output combined with tools: UNVERIFIED for every Gemini model. It is documented (Preview) only for `gemini-3.8-flash`.
- Structured output combined with tools: UNSUPPORTED for both Groq models, per Groq's documentation.

## 6. Retry and fallback behaviour

- **OD-4 is preserved.** There are 3 attempts per operation. The retry budget is checkpointed in the ledger. There is no second retry mechanism: the SDK makes 1 attempt, there is no `ModelRetryMiddleware`, and there is no LangGraph `RetryPolicy`.
- **What the policy would do if enabled:**
  - Infrastructure failure: attempts 1 and 2 use the primary; attempt 3 may use one VERIFIED fallback.
  - Structural failure: one VERIFIED fallback at most. Under OD-4 such a failure is TERMINAL, so this does not arise today.
  - Semantic and business/safety failures: never.
  - Never when partial output may have been visible, when the cost budget is exhausted, or after one fallback.
  - The policy never creates an attempt and never writes state.
- **Cost:** CostGuard prices every call by its model ID, so an unpriced fallback model is refused before dispatch (tested). Model switching cannot bypass it.
- **USER_SELECTED:** neither the policy nor the trace writes state (tested by deep comparison). A planner retry receives exactly the same input as the failed attempt (tested); a failed attempt's messages are never written to state.

## 7. SSE safety outcome

- **Found:** inside a department subgraph, the agent's model node is labelled `langgraph_node="model"`. That label escaped the `STAGE_MESSAGES` filter, so department JSON fragments were sent as `token` events. The frontend appends token events to the visible text (`useMedicalAgent.ts`), and an interrupt then displays `currentText` instead of its friendly message.
- **Fix:** an `on_chat_model_stream` event is dropped when its outermost checkpoint-namespace segment (`top_level_node`) is a department or stage node.
- **Contract:** event types, payloads and the frontend are unchanged. A `TokenEvent` still exists and is still sent for model text outside the departments.
- **Verification:** an offline run of real `astream_events` v2 with a fake model through a nested `create_agent`:
  - Department nodes: 0 tokens forwarded; status events still sent.
  - Non-department node: tokens forwarded as before.
- **Result:** a failed department attempt can no longer have shown partial output, which removes the "partial output visible" blocker for departments. `DEPARTMENT_TOKENS_USER_VISIBLE = False` is kept in step with `main` by a test.

## 8. Observability fields and limitations

The fields are listed in §1.

**Limitations:**

- **`actual_model`:**
  - Gemini: filled from the server's `model_version`, through `langchain-google-genai`'s `response_metadata.model_name`. That this reports the *routed-to* model is inferred from the API reference and has not been observed live.
  - Groq: the integration echoes the requested name, so `actual_model` stays `UNKNOWN`.
- **`response_id`:** `null`. Neither integration exposes a provider response ID; the message IDs are LangChain-generated.
- **`node_run_seq`:** counts runs within one report. A resumed run starts again, so the authoritative attempt count is `decisions.retry_detail`.
- **`estimated_cost`:** filled only when token usage and a positive owner-set price exist. Otherwise `cost_basis` explains why. The total is `null` unless every call is priced.
- **Data handling:** no prompts, outputs, tool arguments or failure text are recorded. Everything stays in local files only; nothing is sent to an external service. Report retention is still undefined (**OWNER**).
- **Failure isolation:** a handler error or an estimate error never breaks a request (tested). LangChain isolates handlers with `raise_error=False`, and the cost estimate is wrapped.

## 9. Evaluation architecture

`ai_service/evaluation/independent_eval_v1/`. Evaluation only; a test checks that the runtime never imports it.

- **Dataset `dataset_v1.json` v1.0.0:** 6 author-written synthetic cases with synthetic evidence (`SYN-*`) and expected verdicts. **The candidates are fixtures, not model outputs.**
- **L1–L3, deterministic (`scorer.py`, rubric 1.0.0):**
  - structured-output validity (the runtime `MedicalPlanningOutput` schema);
  - evidence attribution;
  - unsupported claims (price backed by cited, priced evidence);
  - factual grounding (clinic, city and treatment match the cited record);
  - refusal behaviour;
  - business rules (treatment and city kept, no prohibited provider, unknown cost not shown as zero).
- **L4:** an injectable judge callable, with a versioned prompt (SHA-256 recorded). It sees only copies and cannot change the deterministic scores (tested). Not run.
- **Attribution (`independence.py`):** primary `google/gemini` (`gemini-3.8-flash`) vs evaluator `openai/gpt-oss` (`openai/gpt-oss-120b`, served by Groq). They are different families and different providers; a same-family check is tested.
- **Report:** `results/independent_eval_v1_report_2026-12-03.json`. It is deterministic: there is no clock, and the date is passed with `--date`. It records the dataset SHA-256.
  - Scorer agreement with expected verdicts: **36/36**.
  - `human_review.status = NOT_PERFORMED`. No external reviewer took part, and **nothing here is independent human validation**.
- **Reproduce:**

  ```
  PYTHON_DOTENV_DISABLED=1 .venv/Scripts/python.exe -m ai_service.evaluation.independent_eval_v1.run --date 2026-12-03 --out ai_service/evaluation/independent_eval_v1/results
  ```

  Exit code 0.

## 10. Test and regression evidence

All runs are offline. RAM was 4.3–4.4 GB free before each heavy run (gate: 3 GB).

| Command | Result | Exit |
|---|---|---|
| `pytest ai_service/test/agentic/test_reliability_closure_20261203.py ai_service/test/agentic/test_reliability_sprint_20261203.py` | **53 passed** (20 + 33) | 0 |
| `pytest ai_service/test/agentic/test_ws_f_e2e_acceptance.py` | **10 passed** (includes `test_E2E_01`) | 0 |
| `pytest ai_service/test` (full backend suite, run once, because `main.py` and the factory are shared by every API and graph test) | **3295 passed, 16 skipped, 0 failed** (300 s) | 0 |

- The 16 skips are the same count as the historical baseline (3158/0/16). No new skips were added and no assertion was weakened.
- **`test_E2E_01` fix:**
  - **Cause:** the demo's fixed `TREATMENT_DATE` (`2026-12-03`) equalled the wall-clock date written in the report's `started_at`.
  - **Fix:** the test fixture pins the report clock to a day that is neither date. The clock still advances, because report files are named by time.
  - **Strength:** the privacy assertion still scans the whole report. It is as strict as before; only the date coincidence is removed.
- **`test_H3_cost_guard…`:** reads the config default instead of the hard-coded deprecated ID.
- **Coverage checklist:** registry lifecycle and gates ✓; construction-time fallback ✓; runtime fallback policy ✓; OD-4 limit ✓; CostGuard ✓; requested vs actual model ✓; trace ID ✓; privacy and redaction ✓; SSE compatibility and department streaming ✓; agent graph suites ✓ (full suite); bounded evaluation harness ✓ (`test_live_bounded_v1_*` in the full suite, plus `independent_eval_v1`).
- **Not run:** frontend tests (340; no frontend file was changed), live, Firebase or browser tests.

## 11. Remaining production-readiness gaps

| Gap | Status |
|---|---|
| Planner model compatibility (structured output + tools) for any model | OWNER: needs authorised live evaluation |
| Wiring call-time fallback after a model is VERIFIED | POLICY |
| Structural-failure retry under OD-4 (currently terminal) | OWNER |
| langsmith 0.6.6: CVE-2026-41182 / 45134 / 59152 in range; affected APIs not used | OWNER (upgrade before any tracing) |
| Run-report retention period; whether report timestamps count as sensitive | OWNER |
| Durable sessions, multi-worker, Postgres checkpointer not live-verified, alerting | NI (production scope) |
| Gemini price change on 2027-01-01; owner price table for live runs | OWNER |
| Human review of evaluation results | NI (no reviewer) |

## 12. Files changed (uncommitted)

**Modified (7):**

- `ai_service/main.py`
- `ai_service/src/agentic/callbacks.py`
- `ai_service/src/agentic/config.py`
- `ai_service/src/agentic/decision_trace.py`
- `ai_service/src/agentic/utils/models_factory.py`
- `ai_service/test/agentic/test_live_bounded_v1_harness.py`
- `ai_service/test/agentic/test_ws_f_e2e_acceptance.py`

Total: 278 insertions, 24 deletions.

**New (untracked):**

- `ai_service/src/agentic/model_registry.py`
- `ai_service/src/agentic/graph/fallback_policy.py`
- `ai_service/evaluation/independent_eval_v1/` (`__init__.py`, `dataset_v1.json`, `scorer.py`, `independence.py`, `run.py`, `results/independent_eval_v1_report_2026-12-03.json`)
- `ai_service/test/agentic/test_reliability_sprint_20261203.py`
- `ai_service/test/agentic/test_reliability_closure_20261203.py`
- This report.

**Earlier the same day:** `docs/engineering/**` and `.claude/skills/official-docs-research/`.

**Not touched:** README, frontend, dependencies, Firebase rules, and the pre-existing untracked files.
