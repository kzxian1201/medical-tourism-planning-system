# WS-01 Remediation options for authentication and session ownership

Assessment date: 2026-11-21. **All options are PROPOSED. None is selected or implemented. Authentication remains UNDECIDED pending owner review.** Builds on `docs/security/backend-auth-session-ownership-design.md` (A-1..A-6) and `docs/security/sec-01-implementation-plan.md`.

## Common elements (needed by every option)
- **Frontend:** send `Authorization: Bearer <Firebase ID token>` from `auth.currentUser.getIdToken()` in `useMedicalAgent.sendMessage` (`hooks/useMedicalAgent.ts:170-185`); handle 401 (refresh once, then sign in again) and 404.
- **Backend verifier:** check signature, `aud` = project id, `iss`, `exp`, `iat` and `sub`.
  - Library choice is an owner decision (SEC-01 plan §6): `google-auth` `verify_firebase_token` (installed transitively, 2.62.0; it would need pinning) or `firebase-admin` (a new dependency).
  - Either one fetches Google public certificates at runtime.
- **Not-found parity:** unknown and foreign sessions give the same response.
- **Size limits** on the request model (`models/api.py:18-26`).
- **Log hygiene:** hash session ids in `main.py:735` and in run-report names (`callbacks.py:222`).

## Option A: token verification in the request handler, with owner-keyed threads
**Mechanism:**
- A FastAPI dependency returns the verified `uid`.
- `thread_id` is derived as `f"{uid}:{session_id}"` at `main.py:718`.
- Because the key contains the uid, another user's session id addresses an empty thread by construction. S1, with its "not found" behaviour, then applies.

| Aspect | Detail |
|---|---|
| Required changes | New `auth.py` dependency; `chat_stream_endpoint` signature; thread-key construction; ignore or compare body `user_id`; frontend header |
| Affected modules | `ai_service/main.py`, new `ai_service/src/agentic/auth.py`, `config.py` (project id, auth mode), `models/api.py`, `frontend/hooks/useMedicalAgent.ts`, generated contract |
| Security boundary | Identity at the HTTP edge; isolation enforced by the checkpoint key itself (structural) |
| Session / thread ownership | Implicit in the key; there is no separate table to drift out of sync |
| Persistence | No schema change for checkpoints. Existing threads keyed by a bare `session_id` become unreachable (SEC-01 §7, migration option a). The Wave-0 retry ledger (`thread_id` key) inherits the new key automatically |
| Testing | Fake verifier via dependency override (offline); isolation tests on `MemorySaver`; one opt-in PostgreSQL test |
| Migration risk | Old sessions orphaned (acceptable for the prototype; an owner decision); the key length and `:` separator need checking against the run-report name sanitiser |
| Operational complexity | Low. No new store; no ownership listing or audit ("which sessions does uid X own?") without scanning thread ids |

## Option B: token verification plus a separate resource-ownership layer
**Mechanism:**
- Verified `uid` as in A.
- An ownership store `session_owner(session_id PK, owner_uid, created_at)`: in memory for `MemorySaver`, a PostgreSQL table in production.
- The record is created on the first run.
- Each request checks `owner_uid == uid` before `aget_state`; `thread_id` stays equal to `session_id` (or is combined with A).

| Aspect | Detail |
|---|---|
| Required changes | As A, plus the ownership store, a check function at the top of `event_generator` before `_prepare_stream_input`, and creation on first run |
| Affected modules | As A, plus a new ownership module and a migration (like Wave-0 1C; owner SQL review) |
| Security boundary | Identity at the edge; isolation enforced by an explicit lookup. **Every** path (new run, HOLD, select, redo, resume, finalize, closing read) must call it, so a missed path is a hole |
| Session / thread ownership | Explicit, listable and auditable; supports future sharing or transfer |
| Persistence | New table, with consistency between the ownership row and the checkpoints. A race on first creation (two requests creating the same id) needs an atomic insert. Not durable with `MemorySaver` |
| Testing | As A, plus a per-path isolation matrix, a first-creation race, and durable ownership across restart (PostgreSQL opt-in) |
| Migration risk | Existing threads have no owner row: deny (safe) or back-fill from Firestore (needs a server credential) |
| Operational complexity | Medium: schema, migration, rollback, and a second source of truth |

**A + B combined** (the 17 Nov design's "better" variant): owner-keyed threads for structural isolation, plus a table for listing and audit. Highest assurance, and also the most change.

## Option C: alternatives supported by the existing architecture
| Variant | What | Assessment |
|---|---|---|
| C1: profile-uid binding without tokens | Reject a request whose body `user_id` differs from `user_profile.user_id` stored in the checkpoint | **Not a security control**: both values are client-supplied (T1). Detects accidents only |
| C2: interim token check plus `profile.user_id == uid` | Verify the token and compare it with the profile uid in the checkpoint (`UserProfile.user_id` already exists, `main.py:635`) | Uses existing state as an ownership record without a new table. Weak for threads created before the change and for sessions whose `user_id` fell back to the session id. Possible stop-gap only |
| C3: network-only containment | Keep the backend on 127.0.0.1, keep the CORS default, add no auth | The current demo posture. Acceptable for the local single-owner demo only; not a remediation |
| C4: Firebase App Check | Attest the client app | Complements authentication (it is not identity); a new dependency and configuration |

## Cross-cutting dependencies and risks
- **Per-session lock** (RD-14, design only): independent of auth, but owner-keyed lock keys need the verified uid.
- **PostgreSQL:** durable ownership (B) and multi-worker locking need it. SEC-02 recorded that the installed service is not required for development, and that the firewall is NOT FULLY VERIFIED.
- **Demo:** auth must not break B3 Playwright (it already signs in). A production-refused `GOCARE_AUTH_MODE=off` for legacy unit tests is PROPOSED in SEC-01 §7-8.
- **Scope rule:** no option may be implemented without separate owner authorisation; implementation touches production code (`main.py`).
