# 06 — Durable persistence and runtime recovery (2026-12-04)

**Status:** PASS against a real PostgreSQL 18 (local, throwaway; class **INTEGRATION**, not STAGING). Multi-worker: **NOT qualified**.

## Gap found

| Item | State before this sprint |
|---|---|
| Session registry | Owner → session → thread lived **only in process memory** (`MemorySessionRegistry`) |
| Postgres checkpointer | The server **refused** it (AUTH-OD-06 / P1-N1), so no durable deployment could start |
| Postgres-dependent tests (15) | Always skipped. Run against a real database this sprint, 4 failed (see "Stale tests" below). |

## Implemented: smallest change, existing stack (psycopg 3 / psycopg_pool, already a dependency)

| Piece | Location |
|---|---|
| `PostgresSessionRegistry` | `ai_service/src/agentic/session_registry.py` |
| Operator migration and rollback | `ai_service/migrations/session_registry/0001_create_session_registry.sql`, `0001_rollback.sql` |
| Pairing rule | `GraphServer.create_session_registry` |
| `/health` component | `session_store`: one word, see doc 10 |

**Registry contract,** identical to the memory registry:
- lookup only by (verified uid, session id);
- unknown, foreign, deleted or expired sessions all get one `SessionNotFound`;
- no lookup by id alone;
- `TypeError` for anything that is not a `VerifiedIdentity`.

**Added:**
- `mark_deleted`: owner-scoped, idempotent soft delete;
- an optional TTL via `GOCARE_SESSION_TTL_HOURS` (default off, so today's behaviour is unchanged; the value is owner decision **OD-PR-05**);
- `ping()`.

**Schema:** the migration is **DRAFT AWAITING OWNER SQL REVIEW**, the same convention as the retry ledger.
- An operator applies it; the application never runs it.
- At startup the application only checks schema version 1 and **refuses to start** without it, with a clear message.
- Stored columns are exactly: `owner_uid`, `session_id`, `thread_id`, `created_at`, `status` and `status_changed_at`. This is tested. No profile, prompt, message or medical content is stored here.

**Pairing (fail closed):**

| Checkpointer | Registry |
|---|---|
| Memory | memory registry |
| PostgreSQL | PostgreSQL registry |
| anything else | refused, as before (the existing refusal tests still pass) |

Owners and plans are therefore always kept or lost together.

## Tests: `test_db02_durable_session_registry.py` (24 tests)

**Offline (UNIT):**
- pairing and refusal;
- TTL parsing (valid, zero, negative, NaN, inf, text);
- migration column whitelist;
- `/health` store states, without detail leaks.

**PostgreSQL (INTEGRATION):** isolated schema per test, operator migration applied, schema dropped afterwards.

| Behaviour | Result |
|---|---|
| Startup refused without the migration | PASS |
| Create, resolve, list; survives a **new registry instance** (restart) | PASS |
| User isolation: other uid, unknown, empty, the thread id used as session id, SQL-injection-shaped id, non-string | PASS |
| Deleted and expired sessions are not found; delete by another owner refused; delete idempotent | PASS |
| Transaction rollback: constraint violation leaves no partial row | PASS |
| 24 concurrent creates: all distinct and resolvable | PASS |
| Rollback file removes the registry, so startup is refused | PASS |
| `ping` | PASS |
| **Three-process restart journey** through the real FastAPI app, demo mode (scripted agents), real durable registry and real Postgres checkpointer. Steps: process 1 creates the session and pauses at the medical choice; process 2, **another user**, gets 404; process 3, the owner after restart, resumes and reaches the travel pause; a never-issued id gets 404. | PASS |

## Recovery behaviour (existing, re-verified by the suite)

| Behaviour | Mechanism |
|---|---|
| Resume at a human pause | LangGraph checkpoint (now durable) |
| Duplicate request while a run is active | 409 `SessionBusy`; one run per session (`RunManager`) |
| Writes from an ended run | Refused (`fence_checkpointer`) |
| Stale or invalid decisions | Rejected (`InvalidDecision`); a select must match an offered card id |
| Interrupted run | Redo on the next message (NF-25) |

## Limits: NOT production-qualified

1. **Multi-worker:** `RunManager` (one active run per session) and the CostGuard ledger are **per process**. Two workers could run the same session concurrently. Single worker only until a cross-process lock exists (**GAP-PERS-1**).
2. **Blocking calls:** registry calls are short synchronous statements on a pool of 5 inside async handlers. That is acceptable at demo scale; load is not tested.
3. **Checkpoint retention:** soft delete hides the session, but checkpoint rows are not purged. A retention/erasure job needs the owner's retention decision (**OD-PR-05**).
4. **Stale tests (RESOLVED in the release sprint, see the end of this document):** `test_db01_postgres_process_restart.py` (2), `test_r2b_persistence_and_api.py::test_postgres_http_select_after_restart_reverifies` and `test_r3_s1_redo_session.py::test_S1_PG3…` **failed** against a real database.
   - They were written before the authentication programme. They use a client-chosen session id as the thread id and have no verified identity or migration.
   - DB-02 covers their intent under the current contract.
   - They were **not rewritten** (no assertion was changed just to pass). Owner action **OA-07**: retire or port them. Until then, CI cannot get a Postgres service without these 4 failing.
5. **No staging:** all PostgreSQL evidence is a local throwaway cluster (`initdb` in the session scratchpad, 127.0.0.1:55432, trust auth). There is no TLS, no managed backups, no production-like settings.

## Command for future runs

```bash
# throwaway database only
GOCARE_TEST_POSTGRES_URI="postgresql://USER@HOST:PORT/DB" POSTGRES_URI= \
  .venv/Scripts/python.exe -m pytest -q -p no:cacheprovider -rs \
  ai_service/test/agentic/test_db02_durable_session_registry.py \
  ai_service/test/agentic/test_db01_postgres_process_restart.py ai_service/test/agentic/test_r2b_persistence_and_api.py \
  ai_service/test/agentic/test_r3_s1_redo_session.py ai_service/test/agentic/test_wave0_1c_retry_ledger_migration.py
```


## Final closure update (2026-12-04, release sprint)

- **The 4 PostgreSQL failures are resolved, without retiring any test.**
  - DB-01 ×2, `test_r2b_persistence_and_api::test_postgres_http_select_after_restart_reverifies` and `test_r3_s1_redo_session::test_S1_PG3…` were ported to the authenticated API contract through the shared helper `ai_service/test/agentic/postgres_support.py`.
  - Each test now gets a fresh schema with the real operator migration, a server-issued session (`POST /sessions`), and checkpoint reads by the server-side thread id.
  - Every original assertion is kept. Two new checks were added: a never-issued session id gets one 404, and the registry survives the restart.
  - The suite's database-isolation guard was not loosened. The helper sets the opt-in to a schema of the same opted-in database, and refuses anything else.
- **Output safety:** 8 more tests:
  - a bare restricted link;
  - an unrelated link kept;
  - a restricted link without the bare name;
  - structured accommodation options at the travel pause;
  - free-form logistics suggestions;
  - names split over many chunks.

  The `guard_output` early return was reviewed. It applies only to a string that is entirely a restricted link; an embedded link reaches the link substitution. It is not a control-flow defect.
- **Final regression** (logs in `ai_service/evaluation/production_readiness_2026_12/regression/final_closure/`):

  | Run | Result |
  |---|---|
  | Offline | 3,615 passed / 0 failed / 25 skipped |
  | With PostgreSQL 18 (local throwaway) | **3,639 passed / 0 failed / 1 skipped** (live-gated) |
  | Frontend | 344/344; tsc 0; lint OK; build OK; contract OK |
- **CI:** a `backend-postgres` job (a `postgres:18` service) now runs the 5 PostgreSQL modules on every push. A document cannot record the CI result of the commit that contains it; the result is in GitHub Actions and in the release handover.
- **README** updated in place: positioning, retrieval and governance, persistence, latest results and readiness.
