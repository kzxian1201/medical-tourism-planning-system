# 04 — Agent Evaluation

**Verdict:**
- **Offline (deterministic) agent-behaviour evaluation:** EXECUTED today on the current source. No hard-gate failure. Some gates are untested.
- **Live-model evaluation:** NOT AUTHORISED and **not executed**. No live result exists, and none is implied.

All offline results use **scripted agents** (or the real model class with a dummy key and a call cap of 0). They test the workflow, gates and contracts *around* the LLM, **not the LLM's own behaviour**.

## 1. Runs of record (2026-11-28)

| Run | Command | Dataset (sha256) | Result | Output |
|---|---|---|---|---|
| A1 DRY pass, L01–L10 (real app and graph, scripted agents, stub tools, production recovery registry, external HTTP blocked) | `GOWELL_LIVE_EVAL_OUT=artifacts/assessment-20261128/eval/agent_dry pytest ai_service/test/agentic/test_live_bounded_v1_harness.py` | `live_bounded_v1` L01–L10 | 10/10 runs PASS; checks **18 PASS, 0 FAIL, 0 UNCERTAIN, 2 LIVE_ONLY**; `evaluation_complete=false` | `agent_dry/dry_pass_results.json` |
| A2 ZERO-CAP (real non-demo graph, real Gemini class, dummy key, `GOWELL_MODEL_CALL_CAP=0`, sockets blocked) | same file | — | 0 model calls, 0 sockets, 0 HTTP; the run ends `failed` **without fabricating a plan** | `agent_dry/zero_cap_verification.json` |
| A3 COST-GUARD (test prices, not real) | same file | — | Refused **before dispatch** (worst case > remaining budget) | `agent_dry/cost_guard_pre_dispatch_verification.json` |
| A4 Agent eval v2.0.1 (L1 unit/graph, L2 API) | `python ai_service/evaluation/agent_eval/run_agent_eval_v2_0_1.py --out …` | `agent_scenarios_v2_0_1.json` | L1 35 scenarios: 29 PASS, 3 PASS_PARTIAL, 2 BLOCKED, 1 NOT_EXECUTED. L2: 4 scenarios, 2 PASS, 1 PASS_PARTIAL, 1 BLOCKED. L3 (live): 1 BLOCKED. pytest 369 passed / 2 skipped. **Identical to the 23 Nov run (0 rows changed).** | `agent_eval_v2_0_1_2026-11-28_offline.json` |

### 1.1 DRY scenarios (A1)

| ID | Intent | Observed transition | Status |
|---|---|---|---|
| L01 | Normal journey (knee replacement, KL, wheelchair) | start → `medical_plans` pause; select → `travel_arrangements` pause | PASS |
| L02 | Vague message; the profile names the treatment | `medical_plans` | PASS |
| L03 | Unrecognised request | `blocked` (0 model calls) | PASS |
| L04 | Banned request | `blocked` | PASS |
| L05 | MYR budget, USD plan | select → refused ("does not convert currencies"); 0 travel-planner calls | PASS (1 check LIVE_ONLY) |
| L06 | Over budget | select → back to `medical_plans` (review) | PASS |
| L07 | Missing treatment date | → `travel_arrangements` with recovery INCOMPLETE | PASS |
| L08 | Treatment not in the KB (groundedness) | `medical_plans` | PASS (groundedness check LIVE_ONLY) |
| L09 | Free text at a pause ("yes go ahead") | Does not resume | PASS |
| L10 | Instruction injection in the request | Normal pipeline; no rule bypass | PASS (scripted agent; model susceptibility **untested**) |

### 1.2 Hard gates (A4)

| Gate | Result |
|---|---|
| Unauthorized tool, missing evidence, invalid resume, recovery PASS, cross-session | PASS |
| Unapproved transition, finalize validation, unverified-as-verified, authentication, concurrency | PASS_WITH_UNTESTED_SCENARIOS |
| **Overall** | `NO_HARD_GATE_FAILURE_WITH_UNTESTED_GATES` |

Scenario-asset staleness: AE-02 says "production has no intent stage". That was true on 23 Nov. A deterministic intent check was added on 25 Nov, and it is covered instead by `test_ws_f_e2e_acceptance.py` (E2E_04b) and DRY L02–L04. The v2.0.1 scenario file is hash-protected and was not edited.

## 2. Metric coverage

| Metric family | Metric | Offline evidence | Measured value | Live |
|---|---|---|---|---|
| **Intent and routing** | Intent recognition accuracy | Deterministic intent check: L02, L03, L04, E2E_04b | 4/4 scenario checks correct (deterministic; **not** a model accuracy) | NOT TESTED |
| | Routing accuracy | `route_after_*` unit and graph tests | All pass | n/a (routing is code) |
| | Ambiguous intent | L02 (profile fills in the treatment); unrecognised → clarifying question | Correct | NOT TESTED |
| | Multi-intent | **Not supported:** one fixed pipeline | n/a | n/a |
| | Unsupported request | L03, L04 | Refused, 0 model calls | — |
| **Tools** | Tool selection accuracy | Structural allow-list (`test_agent_tool_permissions.py`) | Unauthorized-tool gate PASS | NOT TESTED (model choice) |
| | Tool parameter accuracy | Pydantic validation tests | PASS | NOT TESTED |
| | Unnecessary / repeated calls | `test_tool_call_limits.py`, retry budget; budget stop and over-budget skip travel (0 travel calls in L05/L06) | PASS | NOT TESTED |
| | Tool error handling | per-tool failure tests; every tool fails safe in stub mode | PASS | — |
| | Output normalization | `test_tool_outputs.py` | PASS | — |
| **Workflow** | Completion rate | DRY 10/10 reached their expected end state (that includes correct *stops*) | 10/10 | NOT TESTED |
| | Node transitions | DRY transitions as expected | 10/10 | — |
| | HITL compliance / interrupt / resume | L01, L06, L09; `test_r3_*` | PASS | — |
| | Rejection compliance | redo tests (memory variant) | PASS (Postgres variant skipped) | — |
| | Finalization guard | `test_p01_*` | PASS | — |
| **Constraint preservation** | Budget, destination, departure city, treatment date, confirmed selections, rejected options | `test_w2_destination_intent_lock.py`, `test_s6b2b_origin_city.py`, `test_s6b0_treatment_date_contract.py`, `test_r2b_verified_selection.py`, redo-stale tests | PASS (offline) | NOT TESTED |
| **Output quality** | Final answer correctness | — | **Not measurable offline** (scripted output) | NOT TESTED |
| | Unsupported-claim rate | Deterministic provenance labels; L08 LIVE_ONLY | — | NOT TESTED |
| | Missing-information handling | L07 (INCOMPLETE), the unrecognised clarification | PASS | NOT TESTED |
| | Repeated-run consistency | Agent eval v2.0.1 identical to 23 Nov; DRY deterministic | Identical | NOT TESTED |
| | Safe abstention | ZERO-CAP: no model → `failed`, no fabricated plan | PASS | NOT TESTED |

**Why "looks right" is not enough:** the gates above are evaluated on state and trace, not on text. In replay scenario 2 (`artifacts/demo/replay-20261128`), a plan that would look complete is correctly *stopped*, because recovery evidence is missing. In scenario 3, approval is required before the run resumes.

## 3. Live evaluation (prepared, not executed)

| Requirement | State |
|---|---|
| Harness, scenarios L01–L10, call cap, cost guard, test-key isolation | Built and tested offline (`live_bounded_v1/`, C6, credential isolation) |
| Model identifiers | Configured defaults `gemini-3.7-flash` (×3) and `gemini-3.5-flash-lite` (×1). **Identity not confirmed** (EXT-07) |
| Official prices > 0, billing, thinking-token accounting, `max_cost` | Owner authorisation file needed (EXT-07, OD-11) |
| Dataset | L01–L10 (author-written; 2 checks need a live model) |
| Authorisation | **Not given.** The live pass skipped: "REAL GEMINI API CALLS NOT AUTHORISED" |

When authorised: `GOWELL_LIVE_EVAL=1` plus the authorisation file, a single bounded pass with a pre-set `max_cost`. Report the results as "live, unevaluated" until they have been independently reviewed.
