# Backend authentication and session ownership — risk assessment and design

> **Historical design record.** The status below is as of its own date. Backend authentication and session ownership were later implemented and are tested offline. For the current state see [`../assessment/06_SECURITY_PRIVACY_PERSISTENCE.md`](../assessment/06_SECURITY_PRIVACY_PERSISTENCE.md) §1.

Gap **GAP-AUTH** (`docs/gap-register.md`). Status: **DESIGN ONLY — NOT IMPLEMENTED** (2026-11-17).
Nothing in this document is built. Implementation needs separate owner authorisation and is planned for
after the 30 Nov Concept Demo.

## 1. Current state (verified in source, 2026-11-17)

| Fact | Where |
|---|---|
| `POST /chat/stream` has no authentication. The frontend sends only `Content-Type`; no `Authorization` header and no Firebase ID token. | `frontend/hooks/useMedicalAgent.ts` (fetch), `ai_service/main.py` (`chat_stream_endpoint`) |
| `session_id` is chosen by the client (`crypto.randomUUID()`) and used directly as the LangGraph `thread_id`. | `frontend/contexts/SessionContext.tsx`, `main.py` (`config = {"configurable": {"thread_id": request.session_id}}`) |
| `user_id` is optional and client-supplied; when absent the backend uses the profile's `user_id` or the `session_id`. It is never checked. | `models/api.py` `NextStepRequest`, `main.py` `_profile_from_request` |
| Checkpoints: in-memory by default; PostgreSQL (`AsyncPostgresSaver`) when `POSTGRES_URI` is set; production refuses to start without it. Checkpoints are keyed by `thread_id` only. | `graph/server.py` |
| Firestore rules (B2) restrict Firestore documents to `request.auth.uid == userId` under the pinned app id. | `firestore.rules` |

**Consequence:** anyone who learns a session id can resume, redo, select options in or finalize that
plan, and read its plan content through the stream, from any origin the CORS policy accepts or from a
non-browser client (CORS does not stop those). Firestore rules do not help, because the plan state the
backend uses lives in LangGraph checkpoints, not in Firestore. Session ids are random UUIDs, so guessing
one is impractical; the risk is a leaked id (logs, run reports, browser history, shared screens) and the
total absence of an identity boundary on the backend.

Existing partial protection: R3 rejects choices that do not fit the paused step, S1 rejects a redo for a
session the server has no record of, and demo mode serves synthetic data only.

## 2. Requirements

### A-1 Identity verification
- Every `/chat/stream` request carries `Authorization: Bearer <Firebase ID token>`; the frontend gets it
  from `auth.currentUser.getIdToken()` (refreshed by the SDK).
- The backend verifies it with the Firebase Admin SDK (`verify_id_token`, checking signature, `aud` =
  project id, `iss`, `exp`/`iat`, `auth_time`) and, for revocation, `check_revoked=True` where the extra
  lookup is acceptable.
- The verified `uid` is the only trusted identity. `NextStepRequest.user_id` is ignored for
  authorisation (kept only for compatibility) and must equal the token's uid if sent.
- Missing, malformed, expired or invalid tokens: `401` before any graph access, with a generic body
  (`"Sign in again to continue."`); the reason is logged server-side without the token.
- `/health` stays public (it exposes no secrets; B1).
- Demo and local development: an explicit, production-refused switch may use the Firebase Auth emulator;
  there is never an "auth off" mode in production.

### A-2 Session ownership
- An ownership record `session_id → owner uid` is created by the backend when a new run starts for a
  session id that has no record, and is stored alongside the checkpoints (PostgreSQL table
  `session_owner(session_id PK, owner_uid, created_at)`; an in-memory map for the in-memory saver).
- Better: the backend derives the LangGraph thread id from the owner, e.g. `thread_id = f"{uid}:{session_id}"`,
  so a session id alone can never address another user's checkpoint. The ownership table is still kept
  for listing and audit.
- Every operation that reads or writes a checkpoint (new run, resume, select, redo, the closing snapshot)
  checks ownership first.

### A-3 Cross-user isolation
- User B can neither read, resume, select in, redo nor finalize user A's session.
- Unknown and foreign sessions give the **same** response (`404 "This planning session was not found."`),
  so the API does not reveal whether a session id exists.
- Run reports and logs record the uid only as a salted hash, never the token.

### A-4 Resume protection
- Ownership is checked before `aget_state` / `aupdate_state` / `astream` on an existing thread.
- A redo or select for a session with no checkpoint keeps the S1 behaviour (rejected), now after the
  ownership check.

### A-5 Concurrent access
- Today two concurrent requests on one thread can interleave (`aupdate_state` then `astream`), e.g. a
  double-clicked selection or two tabs. LangGraph checkpoints are append-only per thread, but nothing
  serialises a read-decide-write sequence in `main.py`.
- Expected behaviour: one active run per session; a second request while one runs gets `409 "This plan
  is already being updated."` and changes nothing.
- Options: (a) a per-session lock — `asyncio.Lock` per thread for a single process; PostgreSQL
  `pg_try_advisory_xact_lock(hashtext(thread_id))` for several workers; (b) optimistic versioning — the
  client sends the checkpoint id it last saw, and the backend refuses if the latest checkpoint differs.
  Recommended: (a) for runs plus (b) for choices (`select`/`redo`), which also closes the stale-tab case.

### A-6 Security regression tests (to write with the implementation)

| Test | Expected |
|---|---|
| No `Authorization` header | 401; graph not touched; no checkpoint written |
| Malformed or wrongly signed token | 401 |
| Expired token | 401 with "sign in again" |
| Token for another Firebase project (`aud`) | 401 |
| Valid owner starts, resumes, selects, redoes, finalizes | Unchanged behaviour (all existing workflow tests pass with an auth fixture) |
| User B resumes, selects, redoes or reads user A's session | 404, identical to an unknown session; A's checkpoint unchanged |
| `user_id` in the body differs from the token uid | 403 or ignored; never used for access |
| Unauthorised resume of a paused plan | 404; A's pause still resumable by A |
| Two concurrent selections on one session | One succeeds, the other 409; final state equals a single selection |
| Token never appears in logs or run reports | Log capture contains no token |

Tests use a fake verifier injected through a FastAPI dependency (offline), plus one optional
integration test against the Firebase Auth emulator. No live Firebase project is needed for CI.

## 3. Dependencies

| Item | Needs |
|---|---|
| A-1 token verification | `firebase-admin` (new dependency) and the project's service account or Application Default Credentials on the server; owner authorisation for both |
| A-2 ownership store, A-4 | Works with the in-memory saver for a single process; **durable ownership needs PostgreSQL** (same database as the checkpointer) |
| A-5 multi-worker locking | **PostgreSQL** advisory locks or row versioning; single-process lock otherwise |
| Frontend | Send the ID token on every request; handle 401 (sign in again), 404 and 409 |
| Existing tests | A shared auth fixture so the existing API tests keep passing |

## 4. What this design does not claim
- Firestore rules alone do **not** solve backend session ownership.
- The design has not been reviewed by a security specialist.
- No production deployment is in scope before the demo.
