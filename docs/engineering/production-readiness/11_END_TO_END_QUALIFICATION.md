# 11 — End-to-end qualification (2026-12-04)

**Strongest completed end-to-end test:** the DB-02 three-process journey. It runs through the real FastAPI app, real auth dependency chain (token verification replaced by the test identity), real durable session registry and real PostgreSQL checkpointer, with **scripted agents in demo mode** (class INTEGRATION, no model).

**Live end-to-end:** **NOT achieved.** The live model never produced a plan:
- the primary model was blocked by the provider;
- the secondary model abstained with an empty live KB.

## Journey steps

| # | Step | Strongest evidence | Class | Result |
|---|---|---|---|---|
| 1 | Start a session | `POST /sessions` → 201 (DB-02) | INTEGRATION | PASS |
| 2 | Submit requirements | `/chat/stream` with the demo request (DB-02) | INTEGRATION | PASS |
| 3 | Intent and constraints captured | Intent tests; live L03/L04 guarded intents (0 model calls) | UNIT + LIVE | PASS |
| 4 | Only authorised evidence retrieved | Lifecycle tests; live runs `kb_matched_treatment = 0`; empty-KB abstention test | UNIT + INTEGRATION + LIVE | PASS |
| 5 | External tools return normalised results | Contract tests; live web and currency probes | UNIT + LIVE | PASS (contract not on the planner path: PARTIAL) |
| 6 | Planner produces structured output | Live B: structured response produced, **no options** | LIVE | **PARTIAL** |
| 7 | Safety checks run | Output boundary tests (doc 03) | UNIT + INTEGRATION | PASS |
| 8 | Human approval | Interrupt at the medical choice, selection resumes (DB-02) | INTEGRATION | PASS |
| 9 | User modifies or confirms | Selection of an offered card; invalid selection rejected (existing) | INTEGRATION | PASS |
| 10 | Workflow resumes | DB-02, after a process restart | INTEGRATION | PASS |
| 11 | Final plan generated | Demo journey to the final result (`test_whole_system_offline`) | INTEGRATION (scripted) | PASS (scripted only) |
| 12 | Plan persisted | Postgres checkpoints (DB-02) | INTEGRATION | PASS |
| 13 | Session recovered after restart | DB-02 process 3 | INTEGRATION | PASS |
| 14 | Trace and cost correlated | LangSmith trace id = run report `workflow_run_id` (synthetic, demo); CostGuard ledger (live) | LIVE (separately) | PARTIAL |
| 15 | User accesses only their own session | DB-02 process 2 (another user → 404); auth tests | INTEGRATION | PASS |

## Negative scenarios

| Scenario | Evidence | Result |
|---|---|---|
| Empty live KB | `test_empty_kb_abstention_20261204` (abstention code); live B | PASS |
| Missing evidence | KB "No exact entity match" note → planner told not to invent | PASS |
| Unverified provider | Unknown provider not matched or verified (doc 03) | PASS |
| Prohibited provider | Withheld at every path (doc 03) | PASS |
| Unknown cost / price | CostGuard refuses an unpriced model; budget tool keeps unknown costs unknown | PASS |
| Stale currency rate | `stale` flag over 48 h; unknown → `stale: None` (lifecycle tests) | PASS |
| Irrelevant search results | `LOW_RELEVANCE` on the live nonsense query (doc 05) | PASS |
| Flight provider unavailable | Tool returns FAILED / BLOCKED, never a price (existing) | PASS (provider itself BLOCKED) |
| Model quota exhaustion | Live A/B: 429 → explicit failure, no plan invented | PASS (LIVE) |
| Model timeout | Live A: 504 → explicit failure | PASS (LIVE) |
| Invalid structured output | `no_options_structured_output_missing` code | PASS |
| Tool timeout | `async_http` timeout tests; error category TIMEOUT | PASS |
| Unauthorised access | DB-02 + auth tests | PASS |
| Session expiry | DB-02 TTL test (mechanism; policy value pending) | PASS (mechanism) |
| Duplicate approval | `test_r3_hitl_input.py::test_SN2_second_identical_submit_is_rejected`, `SN1` (select on a finished plan); concurrent run → 409 (existing) | PASS |
| Interrupted workflow | NF-25 redo (existing) | PASS |
| Persistence failure | Startup refused without the schema; `/health` reports `unavailable` | PASS |
| Cost budget exhaustion | CostGuard refusal → planning stops (existing) | PASS |
| Sensitive marker in streaming output | LangSmith markers 0 (synthetic); provider names in token fragments caught | PASS |

## Exact point of failure for a live journey

**Where it stops:** step 6, the medical planner, with a live model.

**Responsible dependencies:**
1. Gemini test-project capacity and quota.
2. Zero LIVE_APPROVED records, so a well-behaved planner abstains.

**Remaining steps after that:** live travel (flight BLOCKED; hotel via the travel planner), logistics, final plan, live cost per workflow.

**Evidence needed to close it:**
1. A quota-restored re-run of A/B (commands in doc 12).
2. Either at least one promoted record, or the owner's acceptance of abstention (OD-PR-04).
3. Flight provider credentials (OA-05).
