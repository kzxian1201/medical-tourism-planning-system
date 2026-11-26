# Wave-0 Phase 0 status (2026-11-18): DB-01 and substage 1C

Owner decision 2026-11-18: Wave-0 **NOW** (bounded; dependencies and accepted contracts not bypassed).
Contract: `w2-wave0-retry-architecture-contract.md` (§16 migration, §18 phases). Branch
`overhaul/2026-11`, base `045948d`, uncommitted. **Wave-0 is not complete.**

## 1. DB-01: PostgreSQL checkpointing on a disposable database

Environment: a throwaway PostgreSQL 18.1 cluster created with the installed binaries
(`initdb`, trust authentication, `listen_addresses=127.0.0.1`, port 55432) in the session scratch folder;
database `gocare_disposable_test`; no existing cluster, service or application data touched; no
production access. Opt-in through the existing B1 variable `GOCARE_TEST_POSTGRES_URI`; ordinary runs
never connect (B1 guard tests 12/12).

| Requirement | Evidence |
|---|---|
| Connection and schema setup | `AsyncPostgresSaver.setup()` created `checkpoints`, `checkpoint_blobs`, `checkpoint_writes`, `checkpoint_migrations` |
| Serializer round trip of real state | `test_r2b_persistence_and_api.py` (3 PostgreSQL tests: old and current verdicts round-trip) and the new process test (restored `MedicalPlanOption` type and synthetic flag) |
| Checkpoint write/read; restart; resume | `test_r2b_…::test_postgres_http_select_after_restart_reverifies` and `test_r3_s1_redo_session.py` (6 PostgreSQL tests: app lifespan restart in one process); **new** `test_db01_postgres_process_restart.py` (2): three separate Python processes, SSE endpoint, demo mode; process 2 resumes the pause written by process 1 |
| Assertion that PostgreSQL, not the memory fallback, was used | every test asserts `isinstance(server._checkpointer, AsyncPostgresSaver)`; 14 checkpoint rows for the db01 thread were read back with `psql` |
| Test isolation | B1 guard unchanged; without the opt-in all 15 PostgreSQL tests skip |
| Cleanup | the 1C tests create and drop their own databases; the disposable cluster is stopped at the end of Phase 0 |

Not validated: multi-worker concurrency, pool exhaustion, network failure to the database, production
configuration, `durability="sync"` (Wave-0 1E).

## 2. Substages

| Substage | Actual state | Evidence | Gate |
|---|---|---|---|
| 1A strict classifier; transport bound | Present | `test_retry_classification.py` 88, `test_gemini_transport_bound.py` 11 | — |
| 1B tool-call limits; async httpx tools | Present (`ToolCallLimitMiddleware(exit_behavior="error")` in all three agents) | `test_tool_call_limits.py` 17, `test_async_http_tools.py` 44 (the contract's `test_async_tool_cancellation.py` does not exist; cancellation is covered in `test_async_http_tools.py`) | — |
| **1C** migration + schema version | **Written** (`ai_service/migrations/retry_ledger/0001_create_retry_ledger.sql`, `0001_rollback.sql`, verbatim §16 SQL, marked DRAFT AWAITING OWNER SQL REVIEW) and **tested on a disposable database only** | `test_wave0_1c_retry_ledger_migration.py`: 2 offline (verbatim copy; the application never references the DDL) + 4 PostgreSQL (creates version 1 with defaults 9/3; CHECK and unique constraints reject cap 10, chain cap 4, a second OPEN chain, unknown state and operation, a duplicate fencing token, attempt 4, success without a result and a result without success; applying twice fails and keeps version 1; rollback removes only the ledger) | **Owner SQL review** (contract §18) |
| 1D ledger service (protocol, in-memory, PostgreSQL; concurrency) | Not started | — | Needs 1C SQL approval; disposable database now available |
| 1E integration, `plan_id`, redo nonce, replace OD-4 | Not started | — | OD-4 under owner review; replacement diff must be reviewed; R3 compatibility |
| 1F OD-3 field contract, PARTIAL → NEEDS_REVIEW (Decision C) | Not started | — | Decision C conflicts with accepted `main._early_stop_payload` / `_pending_step` (R3 amendment needed) |
| 1G full regression and acceptance | — | — | after 1D-1F |

OD-4 is unchanged and remains the interim retry behaviour. No constant or test was changed.

## 3. Migration and rollback notes
- Apply (operator, disposable database only until production is authorised):
  `psql "<uri>" -f ai_service/migrations/retry_ledger/0001_create_retry_ledger.sql`
- Rollback: revert application code first (nothing references the ledger today), then
  `psql "<uri>" -f ai_service/migrations/retry_ledger/0001_rollback.sql`. Checkpoint tables are untouched.
- The application never runs this DDL (test).

## 4. R3 and OD-4 compatibility in this phase
No graph, routing or `main.py` change was made for Wave-0. R3 suites: 113 passed offline (6 PostgreSQL
tests skipped there) and all run in the PostgreSQL full run; OD-4 + 1A/1B group: 204 passed.

## 5. Not claimed
No exactly-once execution, no fencing-token runtime behaviour (1D), no plan ceiling enforcement at
runtime (1D/1E), no concurrency guarantee, no production persistence.
