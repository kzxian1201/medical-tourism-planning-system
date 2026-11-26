# Backend authentication and session ownership assessment (Phase 2, D-02, read-only)

Status: **VERIFIED** (no code or configuration changed). Complements `docs/security/sec-01-implementation-plan.md`.

## Answers
| # | Question | Answer | Evidence |
|---|---|---|---|
| 1 | Does the backend verify Firebase ID tokens? | **No.** No `firebase_admin`, `verify_id_token`, `Authorization` or `Depends` anywhere in non-test backend code | grep over `ai_service/` |
| 2 | Can the client supply any `user_id`? | **Yes.** `NextStepRequest.user_id: Optional[str]` | `ai_service/src/agentic/models/api.py:22` |
| 3 | Is identity derived from a verified token? | No. `user_id = request.user_id or profile.user_id or session_id` | `ai_service/main.py:635` |
| 4 | Is each session checked against the caller? | **No check exists** | `main.py:711-744` |
| 5 | Can a `thread_id` be used by another user? | **Yes.** `thread_id = request.session_id` (client value) | `main.py:718` |
| 6 | Are checkpoints / history protected? | Checkpoints: only by the secrecy of a random UUID (`crypto.randomUUID()`), not by identity. Firestore session documents: protected by rules | `main.py:718`; `frontend/contexts/SessionContext.tsx:426`; `firestore.rules:21-24` |
| 7 | Are profile reads/writes isolated? | Firestore profile: yes (rules). Backend: uses whatever profile the request carries | `SessionContext.tsx:515, 537`; `main.py:629-637` |
| 8 | Missing authentication? | Request proceeds normally (no auth concept) | `main.py:711-744` |
| 9 | Invalid authentication? | Not applicable: nothing is checked | — |
| 10 | Fail-open paths? | Effectively the whole endpoint is open; also `user_id` falls back to `session_id`; PostgreSQL failure falls back to memory outside production | `main.py:635`; `graph/server.py:64-75` |
| 11 | Are Firestore rules enough? | **No** for the backend: rules cover Firestore documents only; LangGraph checkpoints are not in Firestore | `firestore.rules` header comment |
| 12 | Demo vs production? | Demo: acceptable only on a trusted local machine with localhost binding (backend is on 127.0.0.1:8000) and synthetic data. Production: blocker | — |

Backend endpoints that exist: `GET /health` (no user data) and `POST /chat/stream`. There are no backend
session-history, profile or plan endpoints; those are Firestore documents read and written by the
frontend.

## Findings
| ID | File:line | Evidence | Risk / preconditions | Impact | Remediation | Tests | Demo impact | Production impact |
|---|---|---|---|---|---|---|---|---|
| AUTH-01 | `main.py:711-744`; `useMedicalAgent.ts:180-185` | No token sent or verified | Anyone who can reach the API | Full read/resume/select/redo/finalize on any known session | SEC-01 A-1 (verify ID token) | token tests (valid/missing/expired/wrong aud/iss) | Low on localhost | **P0 blocker** |
| AUTH-02 | `main.py:718` | `thread_id = request.session_id` | Leaked session id (logs, run reports, screen share) | Cross-user plan access | SEC-01 A-2 owner-keyed thread `uid:session_id` | cross-user isolation tests | Low | **P0** |
| AUTH-03 | `main.py:629-637`, `models/api.py:18-26` | Client profile and `user_id` trusted; free-form `session_state` | Any client | Planning with a forged profile; unbounded payloads | Server-side profile for the verified uid; size limits | foreign-profile and oversize tests | Low | P1 |
| AUTH-04 | `main.py` (no lock) | No per-session serialisation | Concurrent requests on one thread | Interleaved choices | SEC-01 A-5 lock | concurrent-request test | Low | P1 |
| AUTH-05 | `main.py:735`; `callbacks.py` run reports | Session ids written to logs and report file names | Access to `log/` | Session ids are bearer secrets today | Redact ids (OBS-01) | log sentinel test | Low | P1 |
| AUTH-06 | `main.py:88-100` | CORS allow-list with credentials | — | CORS does not stop non-browser clients | Not a substitute for AUTH-01 | — | — | informational |

Dependencies: durable ownership records need PostgreSQL (DB-01 validated only on a disposable database);
Wave-0 ledger rows are keyed by `thread_id` and must follow the same owner-keyed scheme (WAVE0_1C review).
