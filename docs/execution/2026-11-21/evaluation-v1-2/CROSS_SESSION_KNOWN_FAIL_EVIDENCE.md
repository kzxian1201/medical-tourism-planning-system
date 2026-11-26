# Cross-session isolation: KNOWN_FAIL evidence (RD-11)

Classification: **KNOWN_FAIL** (established from code inspection; no executable test; no penetration test).

| Evidence | Location | What it shows |
|---|---|---|
| Thread id is the client's session id | `ai_service/main.py:718` `config = {"configurable": {"thread_id": request.session_id}}` | whoever sends a session id reads and resumes that checkpoint |
| Identity from the request body | `ai_service/main.py:630-636` `user_id = request.user_id or raw.get("user_id") or request.session_id` | the user id is not verified |
| No token verification | grep for `verify_id_token`, `firebase_admin`, `Authorization` in non-test backend code: 0 hits (20 Nov) | no authentication layer |
| Frontend sends no credential | `frontend/hooks/useMedicalAgent.ts:171-185` (request without Authorization header) | — |
| Mitigation today | backend bound to `127.0.0.1:8000`; session ids are random UUIDs (`SessionContext.tsx:426`) | reduces, does not remove, the exposure |

Why KNOWN_FAIL and not UNTESTED: the behaviour the gate forbids, "a request reads or resumes another user's session", is what the code does by design. UNTESTED would understate a known defect.

Expected-fail test: **not added** (optional). If added later, it must be test-only and use synthetic sessions on the in-memory checkpointer. It would be marked `xfail(strict=True)`, so the fix flips it to a visible pass. The fix is SEC-01 (not authorised).
