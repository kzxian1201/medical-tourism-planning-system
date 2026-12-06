# Persistence E2E (2026-12-06)

**Status: VERIFIED on disposable local PostgreSQL 18 only. Production persistence NOT_VERIFIED.**

**Infrastructure:**
- `C:/Program Files/PostgreSQL/18/bin`, `initdb` into the session scratchpad.
- 127.0.0.1:55432, trust authentication, database `gowell_test`.
- Deleted after the runs.
- No production database, no migration against a real database.

| Run | Command | Result | Class |
|---|---|---|---|
| Pass 1 (before today's code fixes) | `GOCARE_TEST_POSTGRES_URI=… pytest` on 5 PG modules plus monitoring | 76 passed, 0 skipped | HISTORICAL_REUSED (same day, commit b3f8989) |
| Pass 2 (after fixes) | full backend suite with `GOCARE_TEST_POSTGRES_URI` set, so the 24 PG-only tests run instead of skipping | see `regression_test_summary.md` | NEWLY_EXECUTED |

**Lifecycle covered by those modules:**
- create and read: durable session registry
- update and resume: checkpoint persistence and API
- redo session
- **process restart**: a new process reads the same session from PG
- ownership in the registry
- optional TTL
- retry-ledger migration apply/rollback on the throwaway DB
- daily monitor `persistence_postgres` group (55 tests)

**Transaction and failure handling:**
- covered where the modules test unavailable or not-ready stores (`/health` reports `session_store` as `memory`, `ready`, `unavailable` or `not_ready`)
- no new failure-injection tests were added

**Not verified:**
- multi-worker access: RunManager, CostGuard and rate-limit counters are per process, so a single worker is required
- concurrent writers from two processes
- backup and restore
- managed-database behaviour
- the real deployment migration: the SQL is DRAFT awaiting owner review

**Delete:**
- account deletion (Firestore sessions, profile, Storage photo, auth user) is verified in the Firebase emulator (6/6 in pass 1)
- server-side session deletion in PG: the registry TTL is tested; there is no user-facing delete endpoint for backend sessions

**Today's signed-out demo backend** ran with `session_store: memory`, as `/health` showed. The demo server does not use PostgreSQL.
