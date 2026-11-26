# Globally bounded retry (OD-4)

Branch `overhaul/2026-11`, base `045948d`. Not committed. Working label "R7a Retry Extension": the
formal task ID is not confirmed. It covers the retry half of R7 ("handle logistics failure") and the
retry rule for the medical step.

**Status: IMPLEMENTED — OWNER REVIEW REQUIRED** (2026-11-14). Not accepted. Tested offline only; no
live Gemini or Groq call.

## Requirement (owner decision OD-4, 2026-11-14)
- At most 3 logical attempts per operation (1 initial and up to 2 retries), across the SDK, model,
  agent and graph layers.
- Only transient failures are retried.
- Exhaustion fails closed.
- The count survives checkpoint, interrupt and resume.

## Retry-layer map: before and after (verified in source and in the installed packages)
| Layer | Before | After |
|---|---|---|
| google-genai SDK (1.59.0) | `ChatGoogleGenerativeAI` built without `max_retries`, so the langchain-google-genai 4.2.0 default of 6 applied: `HttpRetryOptions(attempts=6)`, tenacity retrying 408/429/5xx. `attempts=0` would mean the SDK default of 5 | `max_retries=GEMINI_SDK_ATTEMPTS=1`, giving `stop_after_attempt(1)`: exactly one HTTP call (test R22, with a control of 6) |
| Groq SDK (auditor only) | default `max_retries=2` (3 calls) | `max_retries=GROQ_SDK_RETRIES=0` |
| Request timeout | `request_timeout_seconds` (90 s) defined but never passed | passed as `timeout` to every model |
| `config.models.max_retries_per_model` | defined, never used | still unused; **not** an SDK setting (documented, left unchanged) |
| LangChain agent | `create_agent`: no retry or fallback middleware; a ProviderStrategy parse error raises; ≤ `planner_run_limit` = 10 model calls per run | unchanged |
| Medical node | in-node loop: `max_retries` from configurable (default 3; `graph/server.py` passes 5), retried exceptions **and** empty output, sleep 1 s, 2 s… The count was in memory only. Worst case 5 × 6 = 30 SDK calls per model call | one agent call per attempt; graph-level budget; configurable `max_retries` can only lower the limit (capped at 3); empty output not retried |
| Travel node | one agent call, errors recorded, no retry | unchanged: still one attempt (test R19); its SDK is now bounded |
| Logistics node | one agent call, no retry | graph-level budget (below) |
| Verifier | one call under `verifier_timeout_seconds` (P01 S4) | unchanged; its SDK is now bounded |
| LangGraph | no `RetryPolicy` | none added |

## Design
- **Ownership.** The graph owns the budget (`graph/retry_budget.py`); every lower layer makes one
  try.
- **Ledger.** `AgentState.retry_ledger: Dict[str, RetryRecord]` (`models/retry.py`; allow-listed for
  the checkpoint serializer automatically). It holds one record per operation (`"medical"`,
  `"logistics"`): `attempts`, `first_started_at`, `retry_pending`, `outcome`, and `failures[]`, each
  with attempt, kind and error.
- **Subgraph topology.** Each attempt is two nodes:
  - medical: `reserve → planner →` (retry pending ? `reserve` : END);
  - logistics: `check_travel_verified → planner (skip or reserve) → attempt →` (retry pending ?
    `planner` : END).
  - The reservation is its own node, so the count is checkpointed **before** the provider call.
  - Retries stay inside the subgraph, so they never re-trigger the HITL pause before
    `logistics_dept`.
  - `check_travel_verified → "planner"` (P01) is unchanged.
- **Classification** (`classify_failure`, following `__cause__`/`__context__`, because LangChain
  wraps Gemini `ClientError` in `ChatGoogleGenerativeAIError`):
  - TRANSIENT:
    - our own per-attempt deadline;
    - google-genai `APIError` 408/500/502/503/504;
    - a 429 that is not a daily quota;
    - Groq timeout, connection or 5xx errors, or a non-daily 429;
    - httpx timeout or connect errors.
  - TERMINAL: everything else, including validation errors, empty or unusable results (OD-3),
    business-rule, destination, policy and evidence failures, a daily quota (`PerDay`), 400/401/404,
    and **any unrecognised error**.
- **Timing.** These are constants in `retry_budget.py`, provisional and **pending owner review**:
  - backoff 1 s before attempt 2 and 2 s before attempt 3;
  - per-attempt timeout `ATTEMPT_TIMEOUT_SECONDS` = 180 s;
  - total budget `TOTAL_BUDGET_SECONDS` = 420 s, measured from the first reservation. A retry is not
    started if elapsed time plus the next wait reaches the budget.
- **Reset.** `input_guard` clears the ledger for a new message. Entering the step again after it
  settled (success or failed) starts a new record. A pending retry or a checkpointed reservation is
  never reset.
- **Isolation.** The ledger is per thread (graph state), so separate sessions never share a budget
  (test R12).
- **Fail closed.** The attempt node refuses to call unless a reservation is open and
  `1 ≤ attempts ≤ 3`. A ledger claiming a 4th attempt is closed as failed (test R14). Exhaustion
  writes `… failed: <error> (after 3 attempts)` with status ERROR, so `close_early` gives FAILED and
  finalize or approval is never reached.

## Bounds
- **Logical attempts:** ≤ 3 per operation per run (tests R6, R16).
- **Physical calls:**
  - Each attempt is one agent run, which makes ≤ `planner_run_limit` (10) agent model calls, plus at
    most one SummarizationMiddleware call before each of them. That is ≤ 20 model HTTP calls, each
    exactly one SDK attempt.
  - So ≤ 60 model HTTP calls per operation, and ≤ 20 for travel (1 attempt).
  - Tool HTTP calls (web search, flight search, insurance quote) have no retry of their own; they
    happen inside an attempt and are repeated by a retry.
- **Known limit: crash during an attempt.** A hard process crash during an attempt leaves its
  reservation checkpointed but not its outcome. LangGraph re-runs that pending node on the next
  resume, so that attempt executes again under the same count (test R11: 4 executions, count 3, no
  4th reservation). Each extra execution needs a crash and an explicit resume. Removing it would need
  an external idempotency record per attempt (not proposed now).

## Tests (`test_od4_retry_budget.py`, 44; scripted agents and fake provider errors only)
| Group | Tests |
|---|---|
| Classification | R1 (8 transient conditions), R1b (wrapped `ClientError`), R2 (9 terminal: daily quota, 400/401/404, destination mismatch, policy violation, missing evidence, unknown, invalid input), R2b (ValidationError) |
| Logistics through the graph | R3 first attempt succeeds; R4 1 transient then success (wait 1 s); R5 2 transient then success (waits 1 s, 2 s); R6 3 failures → FAILED "(after 3 attempts)", and the scripted 4th success is never reached; R7 deterministic failures ×4 not retried; R8 an empty result (missing evidence) not retried; R9 own timeout is transient, 3 attempts, then FAILED; R10 the total budget stops the retry; R11 crash and resume do not reset the count; R12 separate threads have separate budgets; R13 a new message starts a new budget; R14 a corrupt ledger never grants a 4th attempt |
| Medical | R15 transient then success; R16 configurable 5 is capped at 3; R17 empty options not retried; R18 configurable 1 respected |
| Travel | R19 a single attempt |
| SDK | R20 planner, curator and verifier built with `max_retries=1` and the timeout; R21 Groq `max_retries=0`; R22 google-genai `retry_args(attempts=1)` makes 1 call (control: 6 makes 6) |

Mutation checks (scratch only; files restored and byte-compared) run over the OD-3, OD-4 and R7a files
(73 tests):
| Mutant | Failed |
|---|---|
| SDK attempts set to 6 | 4 |
| Every reservation starts a new count (resume reset) | 8 |
| Unknown errors treated as transient | 9 |
| 3-attempt cap removed | 1 |
| OD-3 check disabled | 17 |

Existing tests changed:
- `test_run_report.py`: the node list now includes `medical_dept/reserve`.
- `test_c7_prompt_integrity.py::test_C7_6_…`: calls the reservation node, then the attempt node.
- The logistics fixtures changed under OD-3 (see the R7a record).

## Changed files (this work)
| File | Status | Hunks |
|---|---|---|
| `ai_service/src/agentic/graph/retry_budget.py` | new | all |
| `ai_service/src/agentic/models/retry.py` | new | all |
| `ai_service/src/agentic/utils/models_factory.py` | M (new; was clean) | constants, and `max_retries`/`timeout` in both loaders |
| `ai_service/src/agentic/graph/subgraphs/medical_subgraph.py` | M (had S6-B1 hunks) | 4 hunks (+56/−34): retry loop replaced, `reserve` node, routing, imports |
| `ai_service/src/agentic/graph/subgraphs/logistics_subgraph.py` | M (had P01 and C7 hunks) | 4 hunks (+73/−14), shared with OD-3 |
| `ai_service/src/agentic/graph/state.py` | M (had S6 and destination-lock hunks) | 2 hunks (+5): import, `retry_ledger` |
| `ai_service/src/agentic/graph/graph.py` | M (had P01, S6 and R7a hunks) | 1 hunk (+3/−1): `input_guard` clears the ledger |
| `ai_service/test/agentic/test_od4_retry_budget.py` | new | all |
| `ai_service/test/agentic/test_run_report.py` | M (new; was clean) | 1 hunk |

## Limits and open points for owner review
- The timing constants are provisional.
- `graph/server.py` still passes `max_retries: 5`; it is harmless now (capped), but misleading.
- Live provider error shapes (the exact daily-quota text and Groq bodies) are **not verified**; the
  classification uses the installed SDK classes and the documented Gemini quota id.
- Crash re-execution limit, as above.
- **Behaviour change:**
  - the medical step no longer retries an empty result;
  - the verifier, curator and travel model calls no longer get SDK-internal retries.
