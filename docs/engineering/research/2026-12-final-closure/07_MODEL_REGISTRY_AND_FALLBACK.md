# 07 — Model registry and fallback: final verification (2026-12-04)

**Evidence class:** code inspection and offline tests.
- No provider was called.
- Registry statuses rest on provider documentation and the 1 December live record. **None was promoted to VERIFIED.**

## Configuration (code defaults, `config.ModelConfig`)

| Role | Primary | Configured fallbacks | Call shape the role needs |
|---|---|---|---|
| Planner (medical / travel / logistics) | `gemini-3.8-flash` | `gemini-3.6-flash`, `gemini-3.5-flash-lite` | structured output + tool calling + both combined |
| Curator | `gemini-3.5-flash-lite` | `gemini-3.1-flash-lite`, `gemini-2.5-flash-lite` | structured output |
| Verifier | `gemini-3.5-flash-lite` | same | structured output |
| Evaluator (independent auditor) | `openai/gpt-oss-120b` (Groq) | none, by design | structured output |

## Capability status (`model_registry.REGISTRY`, checked 2026-12-03)

| Model | Structured output | Tool calling | Structured + tools | Streaming | Lifecycle |
|---|---|---|---|---|---|
| gemini-3.8-flash | UNVERIFIED | UNVERIFIED | UNVERIFIED | UNVERIFIED | UNVERIFIED |
| gemini-3.6-flash | UNVERIFIED | UNVERIFIED | UNVERIFIED | UNVERIFIED | UNVERIFIED |
| gemini-3.5-flash-lite | UNVERIFIED | **VERIFIED** (1 Dec live record) | UNVERIFIED | UNVERIFIED | UNVERIFIED |
| gemini-3.1-flash-lite, gemini-2.5-flash-lite | UNVERIFIED | UNVERIFIED | UNVERIFIED | UNVERIFIED | UNVERIFIED |
| openai/gpt-oss-120b | UNVERIFIED | UNVERIFIED | UNSUPPORTED | UNVERIFIED | UNVERIFIED |
| gemini-3.7-flash, gemini-3.5-flash, qwen/qwen3.6-27b | — | — | — | — | DEPRECATED (no role) |

**`LIVE_COMPATIBILITY = NOT_RUN_OWNER_AUTHORIZATION_REQUIRED`** for every role.

## Fallback rules (verified)

| # | Rule | Status | Evidence |
|---|---|---|---|
| 1–6 | Model ids, providers, required capabilities per role | As above | `test_no_configured_model_is_verified_for_its_role_so_no_fallback_can_activate` (new); registry tests |
| 7 | Structured + tool-calling compatibility | UNVERIFIED for every planner model, so the planner has no verified fallback | same |
| 8 | Streaming | Department tokens never reach SSE, so no partial output is user-visible | `test_department_agent_tokens_never_reach_sse` and others (existing) |
| 9 | Retry limits | 3 attempts (OD-4). Attempts 1–2 use the primary; a fallback is possible only on attempt 3. At most 1 fallback attempt. | `test_reliability_sprint_20261203.py` |
| 10 | Infrastructure-only fallback | Connect, timeout, disconnect, 408, 5xx, 429, quota | `test_05_*`, `test_two_infrastructure_failures_then_verified_fallback_on_attempt_three` (test-only registry) |
| 11 | No fallback after streamed output | `partial_output_visible` blocks it | `test_failed_attempt_leaves_no_partial_content_for_the_retry` |
| 12 | No fallback for semantic, business, safety or evidence failures | Never | `test_09_10_semantic_and_business_failures_never_fall_back` |
| 13 | **No fallback on invalid structured output** | **Changed this sprint.** The policy allowed "at most one verified fallback" for a STRUCTURAL failure; it was unreachable in practice, because such failures are TERMINAL under OD-4. It now never falls back (`structural_failure_never_falls_back`). | `test_08b_structural_failure_never_falls_back_even_with_a_verified_candidate` (changed); `test_invalid_structured_output_never_falls_back_on_the_real_registry` (new) |
| 14 | Travel planner: no fallback | One attempt, by decision | `test_travel_planner_has_no_call_time_fallback_by_decision` |
| — | Fallback cannot activate on an unverified model | `call_time_fallbacks` needs VERIFIED for every capability the role needs. Blocker: `no_verified_fallback_candidate`. | new and existing tests |

**Result:**
- Fallback, registry and Judge suites: 85 passed after the change.
- New verification file: 12 passed.
- Full backend run: green (doc 12).

**What remains:** an owner-authorised live compatibility run (L-A in the previous package's doc 13) before any model can be marked VERIFIED for the planner call shape.
