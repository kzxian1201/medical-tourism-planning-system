# 05 — Model registry and runtime fallback (2026-12-04)

**Evidence class:** STATIC_INSPECTION, UNIT_TEST and INTEGRATION_TEST. **No LIVE_MODEL_EVALUATION in this sprint.**

**Sources:**
- `model_registry.py`
- `graph/fallback_policy.py`, `graph/runtime_fallback.py`, `graph/retry_budget.py`
- Planner agents
- Tests: `test_runtime_fallback_20261203.py` (19), `test_reliability_sprint_20261203.py`, `test_reliability_closure_20261203.py`, `test_final_completion_20261204.py`
- The 2026-12-03 package, `2026-12-master-reliability-evaluation/02, 03`

## 1. Registry: every record, in the brief's vocabulary

Each status is derived from the registry's own record (`export_registry()`). Mapping to the brief's vocabulary:
- `NOT_VERIFIED` and `PARTIALLY_VERIFIED` → **UNVERIFIED**, with the partial evidence noted.
- A shut-down model → **UNAVAILABLE**.
- A capability the provider does not offer, for a role that does not need it → **NOT_APPLICABLE**.

| Provider | Model | Configured role(s) | Status | Structured output | Tool calling | Structured + tools (planner shape) | Streaming | Provider stage | Evidence |
|---|---|---|---|---|---|---|---|---|---|
| Google | `gemini-3.8-flash` | **planner primary** | UNVERIFIED | U | U | U | U | STABLE | Provider docs only; never called by this project |
| Google | `gemini-3.6-flash` | planner secondary | UNVERIFIED | U | U | U | U | not recorded | Provider docs only |
| Google | `gemini-3.5-flash-lite` | planner (legacy), curator, verifier | UNVERIFIED (partial) | U | **V** (18 live calls, 1 Dec) | U (no valid structured plan observed live) | U | not recorded | `MODEL_COMPATIBILITY_MATRIX.md` |
| Google | `gemini-3.1-flash-lite` | curator, verifier | UNVERIFIED | U | U | U | U | not recorded | Docs |
| Google | `gemini-2.5-flash-lite` | curator, verifier | UNVERIFIED | U | U | U | U | not recorded | Docs |
| Google | `gemini-3.5-flash` | none (not selectable) | DEPRECATED | — | — | — | — | auto-routed to 3.6-flash | Changelog 2026-10-08 |
| Google | `gemini-3.7-flash` | none (not selectable) | DEPRECATED | — | — | — | — | auto-routed to 3.8-flash | Changelog |
| Groq | `openai/gpt-oss-120b` | auditor (independent judge) | UNVERIFIED | U | U | NOT_APPLICABLE (unsupported by Groq; the auditor needs no tools) | U | PRODUCTION | Groq docs |
| Groq | `qwen/qwen3.6-27b` | none | UNAVAILABLE | — | — | — | — | SHUT_DOWN 2026-09-14 | Groq deprecations |
| Groq | `qwen/qwen3.8-27b` | none | UNVERIFIED | U | U | unsupported | U | PREVIEW | Groq docs |

A configured model ID is never treated as VERIFIED. **No model is VERIFIED for any role**, and `test_no_planner_model_is_verified_so_fallback_cannot_activate` guards this.

## 2. Exact planner call shape

This is what "compatible" would have to mean.

| Element | Medical planner | Logistics planner | Travel planner |
|---|---|---|---|
| Construction | `langchain.agents.create_agent` | same | same |
| Structured output | `ProviderStrategy(MedicalPlanningOutput)`: provider-native JSON schema | `ProviderStrategy(TravelLogisticsOutput)` | `ProviderStrategy(...)` |
| Tools | KB tool + department tools, in the same call as the structured output | yes | yes |
| Streaming | `astream_events` in `main.py`. Department tokens are **dropped** before SSE (`DEPARTMENT_TOKENS_USER_VISIBLE = False`) | same | same |
| Callbacks | `RunReportHandler` (run report), `CostGuard` (pre-dispatch cost bound) | same | same |
| Retry | OD-4 ledger: 3 attempts, checkpointed | same | **1 attempt** |
| Response parsing | LangChain's provider integration (`langchain_google_genai`) | same | same |

**What would verify a model:** a live run of exactly this shape (structured output with tools, multi-turn tool use, valid schema output) that the existing harness records (`test_live_bounded_v1_harness.py::test_H3_live_pass`). Chat-only success would not count.

## 3. Fallback policy (validated by tests)

| Failure | Category | Eligible for fallback | Test |
|---|---|---|---|
| Connection failure, disconnect | INFRASTRUCTURE | Yes | `test_R1_transient_conditions`, fallback graph test |
| Timeout (read; own timeout) | INFRASTRUCTURE | Yes | `test_R9_own_timeout_is_transient_and_bounded` |
| Rate limit, ambiguous 429, daily quota | INFRASTRUCTURE | Yes | `test_R1_*` |
| HTTP 408 / 5xx | INFRASTRUCTURE | Yes | `test_R1_*` |
| Invalid structured output | STRUCTURAL → TERMINAL under OD-4 | **No** (no approved recovery policy) | `test_R2b_a_validation_error_is_terminal`, `test_08c_*` |
| Treatment / city mismatch, no options | SEMANTIC | No | `test_reliability_sprint_*` |
| Invalid budget, prohibited provider, budget exhausted | BUSINESS | No | same |
| TLS, invalid request (400), tool limit | TERMINAL | No | `test_terminal_failure_never_switches_model` |
| Safety failure, user rejection, intent ambiguity | Not model failures: they are handled by guards and gates before or after the planner and never enter the retry ledger | No | `test_E2E_03_*`, `test_E2E_07_*`, AG-02, AG-08 |

**Guarantees (tested):**
- The primary's retry budget is preserved: at most 3 attempts in total.
- At most 1 switch, and only on attempt 3, after infrastructure failures.
- It never fires after visible output: department tokens are never user-visible, and a visibility gate blocks the switch (`test_partial_output_visibility_blocks_the_switch`).
- A failed attempt leaves no partial content for the retry (`test_failed_attempt_leaves_no_partial_content_for_the_retry`).
- A fallback attempt is distinguishable:
  - `RetryRecord.fallback` records the attempt, from/to provider and model, reason, category and elapsed time;
  - `retry_detail.fallback_applied` appears in the decision trace;
  - the run report carries `runtime_fallback` and `fallback_reason`.
- Failure detail is codes only. The exception type, never its message, goes to the run report.
- Kill switch: `GOWELL_RUNTIME_FALLBACK=0`. Fallback is also off under `GOWELL_PIN_MODELS` and in demo mode.

## 4. Travel planner: no fallback, by decision

**Travel makes one planner attempt.** On failure it returns a *recoverable* error (`recoverable=True`), and the user can retry the step.

Fallback is defined as a switch *inside* the OD-4 attempt budget, on the attempt after infrastructure failures. With one attempt, there is nothing to switch to. Adding fallback would first mean giving travel a retry budget, which changes its cost and latency profile. That is an owner decision, not a symmetry fix.

`test_travel_planner_has_no_call_time_fallback_by_decision` records the decision.

## 5. Final fallback status: four separate claims

| Claim | Status |
|---|---|
| Fallback integration implemented | **Yes**: medical and logistics planners (`planner_agents(...)`, `mark_fallback(...)`) |
| Fallback policy tested | **Yes**: offline, with scripted failures through the real graph (19 + reliability suites) |
| Fallback provider compatibility verified | **No**: no candidate is VERIFIED, so the runtime keeps the primary for all attempts |
| Real fallback execution observed | **No**: never observed with a live provider |
