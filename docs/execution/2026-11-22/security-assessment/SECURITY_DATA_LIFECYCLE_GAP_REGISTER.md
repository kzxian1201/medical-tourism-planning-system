# Security / data lifecycle gap register (WS-01A, OD-R2)

Created 2026-11-21. Owner decision **OD-R2: APPROVED** (track review item M-1 as a gap).

**Scope:** documentation only.
- No deletion logic was implemented.
- No checkpoint was read, modified or deleted.
- Neither PostgreSQL nor Firebase was contacted.

**ID note:** `docs/gap-register.md` already uses **GAP-M1** for an unrelated knowledge-base item, so this gap is **GAP-DEL-1** (WS-01 review item M-1). `docs/gap-register.md` was not modified.

Labels: VERIFIED / NOT FOUND / UNKNOWN / INFERRED / PROPOSED.

## GAP-DEL-1: Account deletion does not invoke backend checkpoint cleanup
| Field | Value |
|---|---|
| Source | `WS01_ASSESSMENT_INTEGRITY_REVIEW.md` §7 M-1 |
| Severity (proposed) | Demo: low (synthetic data, single owner). Production: high (medical planning data outlives the account) |
| Status | **OPEN: documented, not implemented** |
| Related | GAP-AUTH and GAP-OBS (`docs/gap-register.md`), WS-01 Options A/B (`AUTH_SESSION_REMEDIATION_OPTIONS.md`), Wave-0 retention F9 (`docs/execution/2026-11-20/WAVE0_1C_STATIC_REVIEW.md:30`) |

### Sub-concerns
| # | Concern | Current evidence | Known behaviour | Unknown behaviour | Risk | Proposed acceptance criteria | Dependencies |
|---|---|---|---|---|---|---|---|
| DEL-1a | Firebase account deletion | `frontend/contexts/SessionContext.tsx:578-602` (`deleteAccount`) | Re-authenticates (`:584`), then deletes Firestore data, then `authInstance.currentUser.delete()` (`:592-594`), then clears local storage (`:595`). VERIFIED | Whether deleting the Auth user can fail after the data was deleted (e.g. `requires-recent-login` despite re-authentication). Not tested. UNKNOWN | Partial deletion: data gone, account left, or the reverse on retry | Defined order and outcome for each failure point; the user is told what was and was not deleted | Frontend change; owner decision |
| DEL-1b | Firestore session deletion | `SessionContext.tsx:587-590` | Lists `artifacts/{appId}/users/{uid}/sessions` and deletes each document (`Promise.all`), then deletes `profile/public`. Not atomic: one failed delete rejects the whole call after others may have succeeded. VERIFIED | Whether any session document holds subcollections (only top-level documents are deleted); whether Storage `profile_photos/{uid}` (written by `uploadProfilePhoto`, `:557`) is deleted. **NOT FOUND** in `deleteAccount`. Storage is disabled in the demo (`docs/progress/b2-firebase-ownership-rules.md`) | Residual Firestore or Storage data | All user-scoped Firestore documents and Storage objects removed or listed as retained; emulator test (PROPOSED) | Firestore rules allow owner deletes (`firestore.rules:21-25`, VERIFIED) |
| DEL-1c | MemorySaver checkpoint retention | `ai_service/src/agentic/graph/checkpointing.py:49-50`; `graph/server.py:73-75` | In-memory checkpoints for the user's session ids stay until the backend process restarts. No backend call is made on account deletion: `deleteAccount` contacts only Firebase. VERIFIED. No application code calls `delete_thread` / `adelete_thread` (grep over `ai_service`, non-test). NOT FOUND | Lifetime of a given process | Data stays reachable by session id until restart (no auth: GAP-AUTH) | After deletion the user's threads are removed (`adelete_thread`, available in installed `langgraph-checkpoint` 4.1.1: `memory/__init__.py:511, 608`, VERIFIED) or unreachable; test on `MemorySaver` (PROPOSED) | A backend deletion endpoint needs authentication (GAP-AUTH); otherwise anyone could delete any session |
| DEL-1d | PostgreSQL checkpoint retention | `graph/server.py:46-57, 64-67` | When `POSTGRES_URI` is set, checkpoints persist in PostgreSQL with no owner column and no expiry. No deletion call exists. VERIFIED (code). `AsyncPostgresSaver.adelete_thread` exists in installed `langgraph-checkpoint-postgres` 3.0.4 (`aio.py:329`), unused. VERIFIED | Whether any checkpoint rows exist in any database: **not inspected; no database access** | Indefinite retention of medical-planning state after account deletion | Deleting an account removes all checkpoint rows of the user's threads (verified on a disposable database only), or the retention period is documented and enforced | GAP-AUTH (mapping user → threads needs ownership: Option A key prefix or Option B table); disposable PostgreSQL for tests |
| DEL-1e | Backend authorisation after account deletion | `ai_service/main.py:711-744` (no auth) | The backend has no identity concept, so a deleted user's session id still reaches its checkpoints. VERIFIED (code). Exploitation **not demonstrated** (INFERRED) | — | A former user's plan stays readable and changeable by anyone with the id | After deletion, requests for those sessions get the uniform not-found response (`AUTH_SESSION_TEST_MATRIX.md` §4, AC-12) | SEC-01; token revocation (WS-01 correction C-11, M-3) |
| DEL-1f | Data retention and deletion policy | `docs/progress/w2-wave0-retry-architecture-contract.md:705` ("Retention and cleanup: UNRESOLVED; requires owner decision"); `WAVE0_1C_STATIC_REVIEW.md:30` (F9); `docs/gap-register.md:15` (GAP-OBS: no log retention) | No retention policy for checkpoints, run reports (`log/runs/`, `callbacks.py:30`), logs or the (unapplied) retry-ledger tables. NOT FOUND | Legal or regulatory requirements (e.g. Malaysian PDPA applicability). UNKNOWN, not assessed | Undefined retention of health-related data | Owner-approved policy: per data store, a retention period, a deletion trigger (account deletion, inactivity) and exceptions | Owner and legal decision; not an engineering choice |
| DEL-1g | Cleanup failure and retry | — | No cleanup exists, so no failure handling exists. NOT FOUND | — | A future cleanup that fails silently leaves data while the user believes it is deleted | Cleanup is idempotent and retried until confirmed; failures recorded without personal data; the user-facing result reflects the true state; a test injects a failure at each step (PROPOSED) | Design after DEL-1c/1d; could reuse the Wave-0 retry ledger once approved (OD-K) |

### What this gap does not claim
- That any real user's data exists in any checkpoint store: not inspected.
- That a deletion endpoint should be built now: implementation is not authorised, and it depends on GAP-AUTH.
- A preferred remediation option: authentication direction remains **UNDECIDED**.

---

## Cross-reference (appended 2026-11-21, WS-01B)
- **OD-R7 APPROVED:** GAP-DEL-1 is listed in the master register `docs/gap-register.md` (production readiness gaps) with a concise entry linking here.
- This file stays the detailed analysis.
- Status unchanged: **OPEN, documented, not implemented**.
- No deletion implementation authorised.
