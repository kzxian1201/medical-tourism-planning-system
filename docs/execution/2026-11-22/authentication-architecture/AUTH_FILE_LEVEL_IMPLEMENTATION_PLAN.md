# File-level implementation plan

Date: 2026-11-22. **PLAN ONLY. No step is authorized or executed.** Decisions AD-n: `AUTH_TARGET_ARCHITECTURE.md`. Tests AT-nn and NC-n: `AUTH_SECURITY_ACCEPTANCE_MATRIX.md`. Owner decisions: `AUTH_OWNER_DECISION_REGISTER.md`.

New file names are proposals and do not exist. `agentic/` is `ai_service/src/agentic/`.

## 1. Rules for the order
1. **No partly protected release.** Token, mismatch, ownership, internal thread id and pre-stream checks are wired in **one cutover** (Wave 2). Frontend token sending is developed with it and never released as protection on its own.
2. **No fail-open switch** at any point.
3. New modules may land unwired; they change no behaviour.
4. Deletion endpoints come after the lock, because deleting without exclusion can recreate data (AF-17).
5. Until Wave 2 is accepted, the backend stays on a trusted local machine.

## 2. Waves

| Wave | Content | Exit |
|---|---|---|
| 0 | Owner decisions; test-only `xfail(strict)` cross-user tests | Decisions recorded; tests show the present failure |
| 1 | WP-01, WP-02, WP-07 (unwired) with unit tests | AT-02 to AT-05, AT-21 at unit level |
| 2 | **Cutover:** WP-03 to WP-06, WP-08 to WP-10, WP-18, WP-21, WP-22 | P0 matrix and NC-1 to NC-5, NC-8, NC-9; existing suites green |
| 3 | WP-16 lock | AT-28 to AT-30, AT-51, NC-6 |
| 4 | WP-12 to WP-14, WP-19, WP-20 | AT-31, AT-35 to AT-43, NC-7 |
| 5 | WP-11, WP-17, WP-15 (after PostgreSQL approval) | AT-27 and P variants on a disposable database |
| 6 | WP-23 to WP-25 | Evaluation comparison, independent review |

## 3. Work packages

### 3.1 P0 Authentication

**WP-01 Verifier and identity**
- **File:** new `agentic/auth.py`. **Now:** nothing.
- **Change:** `VerifiedIdentity`, `TokenVerifier`, Firebase implementation (AD-2 rules), key cache, error types, `current_identity` dependency.
- **Depends on:** AUTH-OD-01, 02 (AUTH-OD-03 only if revocation is adopted). **Tests:** AT-01 to AT-05, AT-08, AT-21, NC-1, NC-2.
- **Improvement:** AF-01, AF-20, AF-26. **Compatibility:** none while unwired. **Rollback:** remove the file.
- **New dependency:** pin `google-auth` (installed, unpinned) as direct; or `firebase-admin` if chosen. **Owner decision:** yes.

**WP-02 Configuration**
- **Files:** `agentic/config.py` (`from_env` from `:332`, `validate`), `requirements.txt`. No `.env.example` exists (VERIFIED); `.env` is not edited by this plan.
- **Change:** Firebase project id, clock skew, key timeout; startup fails without a project id. Strict `GOCARE_ENV` values if AUTH-OD-20 agrees (`agentic/env.py:42-54`).
- **Tests:** AT-22, AT-23. **Compatibility:** every launch needs the project id, including demo and tests (fixture). **Rollback:** revert. **New dependency:** pin only. **Owner decision:** AUTH-OD-02, 20.

**WP-03 Protected router**
- **File:** `ai_service/main.py:86-100, 103, 711`.
- **Change:** router with the identity dependency; `/health` public; 401/503 mapping; explicit CORS methods and headers; docs routes per AUTH-OD-16; size limit ahead of routing.
- **Depends on:** WP-01, WP-02. **Tests:** AT-01, AT-25, AT-34, AT-47, AT-49.
- **Improvement:** AF-01, AF-08, AF-09, AF-22, AF-23. **Compatibility:** all API clients need a token. **Rollback:** with the whole cutover only. **New dependency:** no.

**WP-04 Frontend token**
- **Files:** `frontend/hooks/useMedicalAgent.ts:151-208`; new `frontend/lib/backendClient.ts`; `SessionContext.tsx` (expose a token getter).
- **Change:** `Authorization` from `getIdToken()`, one forced refresh on 401, stop sending `user_id` (AF-24), messages for 401/404/409/503, abort on sign-out (AF-25).
- **Depends on:** WP-03 (same cutover). **Tests:** AT-44, AT-10. **Rollback:** with the cutover. **New dependency:** no (Firebase SDK 12.3.0 installed).

### 3.2 P0 Authorization

**WP-05 Identity propagation and contract**
- **Files:** `main.py:629-647, 650-679`; `agentic/models/api.py:18-26`; `agentic/models/profile.py:208-211` (caller only); `scripts/gen_frontend_types.py` output `frontend/types/generated/*`.
- **Change:** `_profile_from_request(request, identity)`; fallback removed; mismatch 403; field limits; UUID session id; `user_id` deprecated.
- **Depends on:** WP-01, AUTH-OD-10. **Tests:** AT-09 to AT-11, AT-34.
- **Compatibility:** changes signatures used directly by tests in 16 files (VERIFIED count) and documents the opposite of `test_profile_from_request_uses_firebase_uid_and_page_fields`; contract regeneration and `--check`. **Rollback:** cutover. **Owner decision:** AUTH-OD-10, 17.

**WP-06 Gate helper**
- **File:** `main.py` (`chat_stream_endpoint`).
- **Change:** one function doing mismatch then resolve, returning a resolved handle; the generator takes the handle only. The lock step is added to the same function in Wave 3 (WP-16).
- **Tests:** AT-24, NC-5. **Rollback:** cutover.

### 3.3 P0 Session ownership

**WP-07 Registry interface and memory implementation**
- **File:** new `agentic/session_registry.py`. **Change:** session document §3. **Tests:** unit, AT-45, NC-3. **Rollback:** remove. **Dependency:** none. **Owner decision:** AUTH-OD-04, 06.

**WP-08 Session endpoint and resolution**
- **File:** `main.py`. **Change:** `POST /sessions`; resolve in the gate; 404U. Step functions keep their R3/S1 code. **Depends on:** WP-03, 06, 07. **Tests:** AT-12 to AT-20.
- **Compatibility:** unregistered ids get 404; `test_S1_2` style API expectations for unknown sessions change (AUTH-OD-07, 17). **Rollback:** cutover.

**WP-09 Frontend session creation**
- **Files:** `SessionContext.tsx:420-466, 397-418`; `pages/plan/history.tsx`.
- **Change:** obtain the id from `POST /sessions`, then write Firestore with that id; on 404 offer a new plan; remove the id fallback (AF-27); remove console ids and email (AF-12).
- **Compatibility:** plan creation needs the backend; B3 allow-list and waits (`e2e/test_b3_demo_journey.py`); GAP-SESS-1 orphan records. **Tests:** AT-44, B3. **Owner decision:** AUTH-OD-05.

### 3.4 P0 Checkpointer isolation

**WP-10 Internal thread id and pairing**
- **Files:** `main.py:717-735`; `agentic/graph/server.py:59-86`; `agentic/callbacks.py:95-113, 222`.
- **Change:** config only from the handle; registry built from the saver actually selected; refuse durable saver with memory registry; hashed report reference.
- **Tests:** AT-26, AT-48, NC-4. **Compatibility:** tests that call `aget_state` with the session id as thread id (for example `test_e5a_workflow.py` `state_of`, `test_db01_*`) need the test registry. **Rollback:** cutover; memory data is lost on restart anyway.

**WP-11 PostgreSQL registry (Wave 5)**
- **Files:** new `ai_service/migrations/session_registry/*.sql`; `agentic/session_registry.py`.
- **Change:** tables in the session document §3. **Depends on:** PostgreSQL deployment, owner SQL review, a disposable database. **Tests:** AT-27, V-1, V-2. **Migration:** manual, like Wave-0 1C; never run by the application. **Rollback:** drop new tables only. **Dependency:** none new (psycopg present). **Owner decision:** AUTH-OD-06, 15.

### 3.5 P1 Account lifecycle

| WP | Files | Change | Depends on | Tests | Compatibility and rollback | Owner decision |
|---|---|---|---|---|---|---|
| WP-12 | `main.py`, registry | `DELETE /sessions/{id}` | WP-16 | AT-31, AT-36, AT-42 | New route; remove to roll back | AUTH-OD-12 |
| WP-13 | `main.py`, registry | `POST`/`GET /account/deletion`, tombstone | WP-12 | AT-37 to AT-41 | Deletion cannot be undone | AUTH-OD-12, 13 |
| WP-14 | `frontend/pages/profile/index.tsx:408-417`; `SessionContext.tsx:185-202, 578-602` | Ask for credentials; backend first, Auth last; true status; single-plan deletion calls the backend | WP-12, WP-13 | AT-43 | AF-15 can be fixed separately as a frontend defect, but fixing it alone makes deletion work **without** backend cleanup | AUTH-OD-22 |
| WP-15 | Job or script, deployment-specific | Retention, orphan sweep | WP-11 | V-2 | Destructive; separate authorization | AUTH-OD-13, 14 |

### 3.6 P1 Concurrency

| WP | Files | Change | Depends on | Tests | Rollback | Owner decision |
|---|---|---|---|---|---|---|
| WP-16 | New `agentic/session_lock.py`; `main.py` | In-process lock, 409, guaranteed release | WP-10 | AT-28 to AT-30, AT-51 | Remove; behaviour returns to unserialised | AUTH-OD-11 |
| WP-17 | `agentic/session_lock.py` | PostgreSQL advisory lock | WP-11 | P variants, V-5 | Return to single worker | AUTH-OD-11, 15 |

### 3.7 P1 Observability and audit

| WP | Files | Change | Tests | Compatibility | Owner decision |
|---|---|---|---|---|---|
| WP-18 | `main.py:735`; `agentic/callbacks.py:80, 108, 139, 222`; `agentic/graph/graph.py:83`; `medical_knowledge_base_tool.py:148` | Hash references; drop user text. The `main.py` and `callbacks.py` id parts belong to Wave 2; the rest may follow | AT-32, AT-33 | `test_run_report.py`; report names change (also helps GAP-RR-1) | AUTH-OD-13, 19 |
| WP-19 | New `agentic/audit.py` | Denial and lifecycle events | AT-33 | None | AUTH-OD-13 |
| WP-20 | `medical_subgraph.py:207-218`; `travel_subgraph.py:84` (the verifier is already limited, `:140-149`) | Exclude `user_id`, `session_id` from prompts | AT-35 | Prompt text changes: prompt and verifier tests; live behaviour not evaluated | AUTH-OD-19 |

No new dependency is needed for WP-12 to WP-20.

### 3.8 Regression and verification

| WP | Files | Change | Notes |
|---|---|---|---|
| WP-21 | `ai_service/test/agentic/conftest.py`, affected tests | Identity override and a **test** registry that auto-registers with thread id = session id, so existing suites keep their assertions. Security tests must use the real registry and verifier | Modifies existing tests: AUTH-OD-17. 11 files post to `/chat/stream`; 16 call helpers directly (VERIFIED counts). A test asserts that the production registry never maps ids this way |
| WP-22 | New `ai_service/test/agentic/test_auth_*.py`; frontend tests | Matrix §2-§9 | New files |
| WP-23 | New `agent_scenarios_v1_2.json`, builder, runner wrapper, results | Matrix §13 | v1 and v1.1 untouched |
| WP-24 | - | Independent review | AUTH-OD-18 |
| WP-25 | `README.md`, `docs/gap-register.md`, acceptance records | Status updates after acceptance only | Owner-authorised |

## 4. Cutover acceptance (Wave 2)
1. P0 tests: AT-01 to AT-05, AT-07 to AT-26 except conditional ones, AT-32 and AT-33 (Wave 2 scope), AT-34, AT-44, AT-45, AT-47 to AT-50. The 409 and lock parts of AT-24, AT-25 and AT-44 are completed in Wave 3.
2. Negative controls NC-1 to NC-5, NC-8, NC-9 fail as intended.
3. Existing backend and frontend suites: no new failures; skips listed.
4. B3 run by the owner with the synthetic account.
5. `rg` style check: `request.session_id` is used only by the gate.
6. Commit, baseline and diff recorded; owner acceptance.

## 5. Rollback
- **Before exposure:** revert the entire cutover. The result is today's unprotected system, so it is allowed only on the local demo machine.
- **After exposure:** do not revert to an unauthenticated build. Take the service down or deploy a corrected authenticated build.
- Memory-backed data is lost on any restart. PostgreSQL registry rows can stay; they grant nothing by themselves.
- Deletions are not reversible.

## 6. Verification needed first

| Item | Why |
|---|---|
| V-1 to V-7 | `SESSION_OWNERSHIP_AND_CHECKPOINTER_DESIGN.md` §8 |
| V-8 `firebase-admin` claim checks and caching in source | Only if V1 is chosen; not installed |
| V-9 Effect of `deleteAccount()` without arguments | AF-15; needs an authorised frontend test |
| V-10 Exact number of existing tests affected | Counts here are by file |
| V-11 How the project id reaches each launch (no `.env.example` exists; `.env` was not opened) | Launch documentation |
| V-12 `getIdToken` behaviour with Playwright allow-list | B3 blocks unlisted hosts |

## 7. Not in this plan
Hosting, TLS, rate limiting, App Check, server-side profile reading (AUTH-OD-09), Firestore history persistence (FE-01), AE-02 intent stage, Wave-0 ledger, U3 and AppContainer work.
