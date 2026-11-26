# Wave-0 1C retry-ledger migration: static review (Phase 4, D-08)

Status: **PROPOSED** amendments. SQL **not executed**, not approved. Files reviewed:
`ai_service/migrations/retry_ledger/0001_create_retry_ledger.sql` (sha256 `8ab4b57149647ad0…`) and
`0001_rollback.sql` (`d3d2e2b3df4c6831…`), verbatim from the contract
(`docs/progress/w2-wave0-retry-architecture-contract.md` §16); semantics from §5-§7.

## Confirmed correct
- One transaction (`BEGIN … COMMIT`); re-applying fails with `DuplicateTable` and changes nothing (tested
  2026-11-18 on a disposable PostgreSQL 18).
- No destructive statement on apply; foreign keys cascade only from `gocare_retry_plan` downwards; no link
  into checkpoint tables.
- `attempt_no BETWEEN 1 AND 3`; `ambiguous_429_used IN (0, 1)`; `UNIQUE (thread_id, plan_id,
  fencing_token)`; partial unique index `gocare_retry_chain_one_open` (one OPEN chain per plan and
  operation); `CHECK ((status = 'SUCCEEDED') = (result_payload IS NOT NULL))`.
- Primary key `(thread_id, plan_id, operation, chain_seq)` serves the "latest chain" lookup; the partial
  index on `RESERVED` attempts serves lease recovery.

## Findings
| # | Finding | Severity | Evidence | Proposed amendment |
|---|---|---|---|---|
| F1 | Caps can be raised by data: `attempts_total BETWEEN 0 AND max_total` and `attempts_started BETWEEN 0 AND max_attempts`, but `max_total` / `max_attempts` have only defaults (9, 3) | Medium | `gocare_retry_plan`, `gocare_retry_chain` | `CHECK (max_total BETWEEN 1 AND 9)` on plan; `CHECK (max_attempts BETWEEN 1 AND 3)` on chain |
| F2 | A SUCCEEDED attempt needs a payload but not its hash, schema or schema version, which replay integrity relies on (§7.3) | Medium | `gocare_retry_attempt` | `CHECK (status <> 'SUCCEEDED' OR (result_sha256 IS NOT NULL AND result_schema IS NOT NULL AND result_schema_version IS NOT NULL AND settled_at IS NOT NULL))` |
| F3 | A SUCCEEDED chain need not name its successful attempt. A REDO reopens a chain (any state with < 3 attempts → OPEN, §6.2), so `succeeded_attempt` can legitimately remain on an OPEN chain | Low | `gocare_retry_chain` | `CHECK (state <> 'SUCCEEDED' OR succeeded_attempt IS NOT NULL)` and `CHECK (succeeded_attempt IS NULL OR succeeded_attempt BETWEEN 1 AND attempts_started)`; the contract should say that settle sets `succeeded_attempt` |
| F4 | `failure_detail` unbounded although the contract says "truncated, no payloads" | Low | attempt table | `CHECK (failure_detail IS NULL OR length(failure_detail) <= 1000)` |
| F5 | Terminal attempts may lack `settled_at`; `lease_until` may precede `reserved_at` | Low | attempt table | `CHECK (status = 'RESERVED' OR settled_at IS NOT NULL)`; `CHECK (lease_until > reserved_at)` |
| F6 | `updated_at` has no trigger | Low | plan, chain | Application responsibility (document), or a trigger in a later migration |
| F7 | `now()` is the transaction start time | Info | lease maths | Acceptable for short acquire/settle transactions; use `clock_timestamp()` only if a transaction can be long |
| F8 | Rows keyed by `thread_id` = the client's `session_id` (no authentication) | Design | BACKEND_AUTH assessment AUTH-02 | Ledger key must follow SEC-01's owner-keyed thread (`uid:session_id`); otherwise rows orphan after SEC-01 |
| F9 | No retention policy (contract: unresolved) | Design | §15 | Owner decision before production |
| F10 | Rollback drops all ledger data irreversibly | Expected | `0001_rollback.sql` | Outside disposable databases: `pg_dump -t 'gocare_retry_*'` before rollback; revert application code first |

Amended SQL (not applied; for owner review), added inside the same transaction before `INSERT INTO
gocare_retry_schema`:
```sql
ALTER TABLE gocare_retry_plan    ADD CHECK (max_total BETWEEN 1 AND 9);
ALTER TABLE gocare_retry_chain   ADD CHECK (max_attempts BETWEEN 1 AND 3),
                                 ADD CHECK (state <> 'SUCCEEDED' OR succeeded_attempt IS NOT NULL),
                                 ADD CHECK (succeeded_attempt IS NULL OR succeeded_attempt BETWEEN 1 AND attempts_started);
ALTER TABLE gocare_retry_attempt ADD CHECK (status <> 'SUCCEEDED' OR (result_sha256 IS NOT NULL AND result_schema IS NOT NULL
                                            AND result_schema_version IS NOT NULL AND settled_at IS NOT NULL)),
                                 ADD CHECK (status = 'RESERVED' OR settled_at IS NOT NULL),
                                 ADD CHECK (lease_until > reserved_at),
                                 ADD CHECK (failure_detail IS NULL OR length(failure_detail) <= 1000);
```
(Equivalently, inline in the `CREATE TABLE` statements; the contract text would be updated to match.)

## Required tests before approval (disposable PostgreSQL only)
Extend `test_wave0_1c_retry_ledger_migration.py`: reject `max_total = 10`, `max_attempts = 4`, SUCCEEDED
attempt without hash/schema/version/settled time, SUCCEEDED chain without `succeeded_attempt`, a terminal
attempt without `settled_at`, `lease_until <= reserved_at`, an oversize `failure_detail`; accept a REDO-reopened
chain that keeps `succeeded_attempt`. Keep the existing double-apply and rollback tests.

## Dependencies
1D (ledger service) needs the 1C SQL approved; 1E needs the OD-4 decision; 1F needs the Decision C / R3
amendment; F8 ties the ledger key to SEC-01. Recommendation: **revise with F1-F2 (F3-F5 optional), then
review for approval.**
