# PostgreSQL migration review package (2026-12-05)

**Status: both migrations remain DRAFT and unapplied, and nothing was run against any non-disposable database.** Only the owner can approve a migration, and approval must name the exact file and its sha256.

**Reviewer:** Claude (static review plus execution on a throwaway PostgreSQL 18 cluster).
**Gemini review: NOT RUN.** No cloud call was authorised for this execution. Section 6 is a self-contained prompt for a manual Gemini review; paste it with the two SQL files. It contains no secret and no data.

## 1. Inventory

| File | sha256 | Used by the application? | Needed for production? |
|---|---|---|---|
| `ai_service/migrations/session_registry/0001_create_session_registry.sql` | see section 5 | **yes**. `PostgresSessionRegistry` reads and writes `gowell_session`. At start-up it requires `gowell_session_schema` version 1 and refuses otherwise. | **yes**. A production start needs it (`GOCARE_ENV=prod` requires PostgreSQL). |
| `ai_service/migrations/session_registry/0001_rollback.sql` | see section 5 | operator only | rollback only |
| `ai_service/migrations/retry_ledger/0001_create_retry_ledger.sql` | see section 5 | **no**. No module under `ai_service/src` references `gocare_retry_*`; only its migration test does. | **no** |
| `ai_service/migrations/retry_ledger/0001_rollback.sql` | see section 5 | operator only | n/a |

Migration order: the two schemas are independent, with no cross-references. The LangGraph checkpoint tables are created by `langgraph-checkpoint-postgres` itself (`setup()`), not by these files, and neither file touches them.

## 2. Session registry v1: affected objects and effects

**Creates** `gowell_session_schema(version PK, applied_at)` and `gowell_session` with these columns:
- `owner_uid` text, 1–128 characters, not null;
- `session_id` text, unique;
- `thread_id` text, unique;
- `created_at`;
- `status` (`active`, `deleting` or `deleted`);
- `status_changed_at`.

**Keys and indexes:**
- Primary key `(owner_uid, session_id)`.
- Partial index `gowell_session_owner_active (owner_uid) WHERE status = 'active'`.
- It inserts version 1. Everything runs in one transaction.

**Stored data:** a Firebase uid, two random UUIDs, timestamps and a status. There is no profile, prompt, message, medical data or plan.

**What applying it does to a running system:**
- It creates new tables only, so no existing table is locked or altered and existing checkpoints are untouched.
- An application already running in memory mode is unaffected until it restarts with `POSTGRES_URI` set.
- Sessions held in memory before the switch are not migrated. They are lost on that restart, as they would be on any restart today.

## 3. Findings (static review)

| # | Severity | Finding | Recommendation |
|---|---|---|---|
| S-1 | Medium (deployment) | No `GRANT` statements. The application role's privileges are not defined by the migration. If the operator applies it as a superuser and the application connects as another role, the start-up schema check fails (refused, fail-closed). | Apply as the role that owns the application schema, or add explicit `GRANT SELECT, INSERT, UPDATE ON gowell_session TO <app_role>; GRANT SELECT ON gowell_session_schema TO <app_role>;` in a reviewed follow-up. Do not grant DELETE: the application only soft-deletes. |
| S-2 | Low | Not re-runnable: there is no `IF NOT EXISTS`. A second run fails at the first `CREATE TABLE`, and the transaction rolls back with no partial state (verified, section 5). | Keep as is. Failing loudly is safer than a silent no-op for a versioned schema. |
| S-3 | Low | `session_id` is both `UNIQUE` and part of the primary key, so there are two indexes. The extra write cost is negligible at demo scale. | Keep. The unique constraint enforces global uniqueness and the primary key serves the owner-scoped lookup `resolve()` uses. |
| S-4 | Medium (retention, existing OD-PR-05) | There is no link to the LangGraph checkpoint tables. Soft-deleting a session or rolling back the schema leaves its checkpoints stored. | An owner retention decision: a purge job keyed by `thread_id`. Not a defect of this file. |
| S-5 | Low | There is no index on `created_at` for an expiry or purge job. Expiry is computed by the application at read time. | Add one only when a purge job exists. |
| S-6 | Info | The `deleting` status is allowed but never written by the application, which goes straight to `deleted`. It is reserved for a two-phase erasure job. | None. |
| S-7 | Info | Rollback drops both tables. Every stored owner-to-session mapping is lost, so sessions become unreachable, and checkpoints are orphaned but not deleted. | Revert the application to memory mode (`POSTGRES_URI` empty) **before** rolling back, as the rollback file says. Export the table first if the mappings matter. |
| S-8 | Info | Compatibility: only standard features are used (timestamptz, CHECK, a partial index, a single transaction). Executed on PostgreSQL 18 (CI uses `postgres:18`). | None. |

**Data-loss assessment:**
- Applying: none.
- Rolling back: the session mappings (by design). Checkpoints stay.

**Risk classification:** LOW for applying to a new or disposable database. MEDIUM operationally, because of S-1 privileges and S-4 retention.

### Retry ledger v1

The retry ledger is **not used by the running application.** Applying it creates four empty tables nobody reads.

**Recommendation: do not apply.** Keep it as a draft until a runtime consumer exists, then review it together with that code. Two static notes for that later review:
- The rollback's multi-table `DROP` relies on foreign-key order inside one statement, which is valid.
- `result_payload jsonb` can hold plan content, so it would need a retention policy.

## 4. Static tests

| Test | Result |
|---|---|
| Existing PostgreSQL suite: registry, restart and resume, cross-user 404, soft delete, schema-version refusal; plus the retry-ledger migration test | **55 passed / 0 failed** (monitoring run, 2026-12-05, throwaway PostgreSQL 18) |
| Apply, rollback and re-apply cycle; double-apply refusal | **all as expected** (section 5) |

## 5. Execution on a throwaway cluster (2026-12-05, PostgreSQL 18.1)

**Log:** `migration_cycle_2026-12-05.log`. A temporary database was created on the throwaway cluster (port 55432, trust authentication) and dropped afterwards.

| Step | Result |
|---|---|
| Apply | OK; schema version 1 |
| Apply again | refused at line 9 (`gowell_session_schema already exists`); still exactly 1 version row, so no partial state |
| Insert a valid row | OK |
| Duplicate `session_id` for another owner | refused (unique) |
| Status `bogus` | refused (CHECK) |
| Empty `owner_uid` | refused (CHECK) |
| Owner lookup plan | uses an index (the `session_id` unique index); indexes present: pkey, `session_id` key, `thread_id` key, partial owner-active |
| Rollback | OK; 0 tables left |
| Re-apply after rollback | OK |
| Retry ledger apply, then rollback | OK, OK (shown for completeness; still not recommended) |

**File sha256 (the exact files reviewed):**

| File | sha256 |
|---|---|
| `session_registry/0001_create_session_registry.sql` | `5bd6749f9b4262b37dbb15260ccf66cb18adba01c5d103cbaa5c58d96595d024` |
| `session_registry/0001_rollback.sql` | `37facee779a4d98c984ba16f2caafc3ede57e803af40aa14e98df963eba58e9b` |
| `retry_ledger/0001_create_retry_ledger.sql` | `8ab4b57149647ad0e3b00b72bf3cf545e1c900484e10b1e7ba64614d76dead3e` |
| `retry_ledger/0001_rollback.sql` | `d3d2e2b3df4c68317a5630f234ee6aebfaf6f23217195652b94f7f989c16c339` |

## 6. Prompt for an independent Gemini review (manual; owner-run)

```
You are reviewing two PostgreSQL migration files for a FastAPI + LangGraph application (single worker, PostgreSQL 18).
Context: the application stores only (Firebase uid, random session UUID, random thread UUID, timestamps, status) in
gowell_session; it never deletes rows (soft delete via status = 'deleted'); at start-up it requires
SELECT max(version) FROM gowell_session_schema = 1. Queries used by the application:
  INSERT INTO gowell_session (owner_uid, session_id, thread_id, created_at) VALUES (...)
  SELECT owner_uid, session_id, thread_id, created_at, status FROM gowell_session WHERE owner_uid=$1 AND session_id=$2
  SELECT session_id, created_at FROM gowell_session WHERE owner_uid=$1 AND status='active' ORDER BY created_at
  UPDATE gowell_session SET status='deleted', status_changed_at=now() WHERE owner_uid=$1 AND session_id=$2 AND status<>'deleted'
LangGraph checkpoint tables (thread_id keyed) are created separately and are not referenced.
Review for: correctness, constraints and indexes for these queries, locking, transaction safety, idempotency,
rollback safety and data loss, privileges, PostgreSQL-version compatibility, security. Give line-level findings with
severity (critical/high/medium/low/info) and a final recommendation (apply / apply with changes / do not apply).
[paste 0001_create_session_registry.sql and 0001_rollback.sql here]
```

Record the model name and version, the date, and the findings beside this file. A successful API call is not an approval.

## 7. Owner decision (OD-SQL-01)

- **Recommended:** approve `session_registry/0001_create_session_registry.sql` for a disposable or staging database. Resolve S-1 (privileges) before any shared environment.
- **Do not apply** the retry ledger.
- File hashes: section 5. An approval should name the sha256 it approves.
- Current status: **NOT APPROVED, NOT APPLIED.**
