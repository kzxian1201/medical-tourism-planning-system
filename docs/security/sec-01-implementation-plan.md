# SEC-01 backend authentication and session ownership: implementation plan

> **Historical design record.** The status below is as of its own date. Backend authentication and session ownership were later implemented and are tested offline. For the current state see [`../assessment/06_SECURITY_PRIVACY_PERSISTENCE.md`](../assessment/06_SECURITY_PRIVACY_PERSISTENCE.md) §1.

Status: **PLAN — NOT IMPLEMENTED** (owner decision 2026-11-18: PLAN only). Builds on
`backend-auth-session-ownership-design.md` (requirements A-1 to A-6). No code, configuration, rules or
frontend file was changed for this plan.

## 1. Verified current state (2026-11-18, source)

| Fact | Where |
|---|---|
| No `Authorization` header; the request body carries `session_id`, optional `user_id`, `session_state.user_profile` | `frontend/hooks/useMedicalAgent.ts` `sendMessage` (fetch at the `/chat/stream` call) |
| No token verification; `thread_id = request.session_id` | `ai_service/main.py` `chat_stream_endpoint` (`config = {"configurable": {"thread_id": request.session_id}}`) |
| `user_id` falls back to the profile's `user_id`, then to the session id; never checked | `main.py` `_profile_from_request` |
| The profile used for a new run is whatever the client sends | `main.py` `_prepare_stream_input` → `_profile_from_request` |
| Request model is free-form: `session_state: Dict[str, Any]`, `chat_history: List[Any]`, no size limits | `ai_service/src/agentic/models/api.py` `NextStepRequest` |
| Checkpoints keyed by `thread_id` only; PostgreSQL validated on a disposable database on 2026-11-18 (DB-01: 9 existing opt-in tests + process-restart test) | `graph/server.py`; `test_db01_postgres_process_restart.py` |
| Firestore rules: owner-only under the pinned app id (frontend data only) | `firestore.rules` |
| Verification library: `firebase-admin` is **not installed**; `google-auth` 2.62.0 is installed as a transitive dependency (not pinned in `requirements.txt`) and provides `google.oauth2.id_token.verify_firebase_token` | `.venv` metadata |

## 2. Threat model and ownership boundaries

| Asset | Threat | Boundary after SEC-01 |
|---|---|---|
| Plan state (checkpoints) | Read, resume, redo, select or finalize someone else's plan with a leaked session id | Server-side owner check on every request; thread key derived from the verified uid |
| Profile used for planning | A client plans with another person's profile or forges `user_id` | Profile read server-side for the verified uid; client profile ignored or rejected |
| Plan content in the stream | Exfiltration through `/chat/stream` | Only the owner's requests reach the graph |
| Existence of a session | Probing whether an id exists | Not-found parity: foreign and missing sessions give the same response |
| Service | Oversized payloads | Request field and size limits |
| Internals | Error text leaking detail | Generic errors; detail only in (redacted) logs |

Out of scope here: CSRF (no cookies; bearer token), rate limiting (separate), log redaction (OBS-01).

## 3. A-1 to A-6 mapped to files and tests

| Req. | Change (future) | Files likely to change | Tests (new) |
|---|---|---|---|
| A-1 token verification | FastAPI dependency `verified_uid(request)`: reads `Authorization: Bearer <Firebase ID token>`, verifies signature, `aud` = project id, `iss`, `exp`, `iat`, `sub`; returns uid. Missing/invalid/expired → 401 with a generic message | new `ai_service/src/agentic/auth.py`; `main.py` (`chat_stream_endpoint` signature); `config.py` (project id, auth mode) | `test_sec01_token_verification.py`: valid, missing header, malformed, expired, wrong audience, wrong issuer, future `iat`, unsigned/`alg=none`, key rotation (verifier stubbed with locally generated keys; no network) |
| A-2 session ownership | Thread key `f"{uid}:{session_id}"` (owner-keyed); ownership record (uid, session_id, created_at) written on the first run | `main.py` (config construction, `_redo`, `_select`, `_prepare_stream_input`); new ownership store (in-memory for dev, PostgreSQL table for production) | `test_sec01_session_ownership.py`: owner can resume; other uid cannot; ownership survives restart (PostgreSQL opt-in) |
| A-3 cross-user isolation | Every path (new run, free text HOLD, `select`, `redo`, bare resume, finalize) goes through the owner-keyed thread; no code path uses the raw `session_id` | `main.py` | Parametrised over the five paths: user B with user A's session id gets not-found and A's state is unchanged |
| A-4 resume protection + not-found parity | Foreign and missing sessions: identical status, body and timing class (`SESSION_NOT_FOUND`); no write before the check | `main.py` (`_redo` already rejects unknown sessions, S1) | Response equality test; "no checkpoint written" assertion |
| A-5 concurrent access | Per-thread lock: `asyncio.Lock` per key (single worker); PostgreSQL advisory lock per thread key for multi-worker | `main.py`; later the Wave-0 ledger's BUSY outcome covers retried operations | Two concurrent requests on one thread: second gets BUSY or waits, never interleaves (also closes CONC-01 backend side) |
| A-6 regression suite | The tests above plus: client `user_id` ignored; foreign profile rejected; size limits; demo mode behaviour | `ai_service/test/agentic/test_sec01_*.py` | All green; existing R3/S1/P0-1/B1 suites unchanged |

Additional items from the owner brief:
- **Server-side profile (6, 7):** the backend loads `artifacts/{appId}/users/{uid}/profile/public` with a
  server credential, or, if server-side Firestore access is not authorised, accepts the client profile
  only after checking `profile.user_id == uid` and rejecting a mismatch (weaker; document as interim).
  Server-side read needs a service account and a Firestore client library: owner decision (§6).
- **Size limits (8):** `user_input` ≤ 4,000 characters; request body ≤ 64 KB (middleware); drop
  `chat_history` (unused by the backend) or cap it at 0; `session_id` must be a UUID; reject unknown
  top-level fields.
- **Token expiry (9):** reject expired tokens with 401 `{"detail": "Sign-in expired"}`; the frontend
  calls `getIdToken()` before each request (the SDK refreshes automatically) and retries once on 401
  with `getIdToken(true)`.
- **Errors (10):** 401 / 404 / 413 / 422 with fixed messages; no exception text in responses (also fixes
  AG-05's pattern for this path).

## 4. Frontend API contract changes (12)

- `useMedicalAgent.sendMessage`: `Authorization: Bearer ${await auth.currentUser.getIdToken()}`; stop
  sending `user_id`; keep `session_id`; profile no longer sent once server-side profile reading exists.
- 401 handling: one forced refresh, then a "please sign in again" message; 404 → "plan not found".
- `NextStepRequest` in the generated contract loses `user_id` (regenerate with
  `scripts/gen_frontend_types.py`; contract test).
- B3 Playwright: payload assertions add the header check (without logging the token).

## 5. Dependencies (13) and what can start independently

| Work | Depends on | Can start before DB-01/Wave-0? |
|---|---|---|
| A-1 verifier, A-6 token tests, size limits, error hygiene | Verification library decision (§6) | **Yes** |
| A-2/A-3/A-4 with an in-memory ownership store (single process) | A-1 | **Yes** (dev/demo only) |
| Durable ownership records | PostgreSQL (DB-01 validated on a disposable DB 2026-11-18); a migration like Wave-0 1C (owner SQL review) | After the ownership DDL is approved |
| A-5 multi-worker locking | PostgreSQL advisory locks; Wave-0 1D BUSY semantics for retried operations | After Wave-0 1D (or a standalone advisory-lock helper) |
| Frontend header and 401 handling | A-1 deployed together | Develop together with A-1 |
| Server-side profile read | Service account + Firestore server library (owner decision) | Independent of PostgreSQL |

## 6. Decisions needed before implementation

1. Verification library: (a) `google-auth` `verify_firebase_token` (already installed; must be pinned in
   `requirements.txt` at the installed 2.62.0, no new download), or (b) `firebase-admin` (new dependency).
   Both fetch Google's public certificates at runtime (cacheable).
2. Server credential for server-side profile reads (service account or ADC), or the interim
   `profile.user_id == uid` check.
3. Thread-key migration for existing sessions (§7).
4. Demo-mode rule (§8).

## 7. Migration and rollback (14)

- Existing checkpoints are keyed by bare `session_id`. New keys are `uid:session_id`. Options: (a) no
  migration: old sessions become unreachable (acceptable for the prototype: in-memory sessions are lost
  on restart anyway); (b) a one-off script that re-keys rows using Firestore session ownership. Proposal:
  (a), documented.
- Feature flag `GOCARE_AUTH_MODE` = `required` (production, mandatory) / `off` (local tests only; refused
  when `APP_ENV=production`, like demo mode). Rollback: deploy the previous build; ownership table can stay.

## 8. Local development and demo mode (15)

- Demo mode keeps synthetic data but still requires a signed-in Firebase user in the browser (B3 already
  signs in), so the same code path is exercised.
- Tests use locally generated RSA keys and a stub key fetcher: no network, no real tokens.
- `GOCARE_AUTH_MODE=off` only for unit tests that predate SEC-01; refused in production.

## 9. Implementation sequence (proposal)

1. A-1 verifier + token tests + size limits + error hygiene (backend only, flag `off` by default in dev).
2. Frontend header + 401 handling; contract regeneration; B3 header assertion.
3. A-2/A-3/A-4 owner-keyed threads with in-memory ownership; isolation tests.
4. Per-thread lock (A-5 single worker).
5. PostgreSQL ownership table (migration, owner SQL review), durable ownership tests on a disposable DB.
6. Server-side profile read (after the credential decision).
7. Flip production to `required`; full regression; owner acceptance.

## 10. Security risks that remain after SEC-01

Leaked ID tokens (1-hour lifetime) still grant access until expiry; no rate limiting; logs still need
redaction (OBS-01); Firestore session documents still do not hold plans (FE-01).
