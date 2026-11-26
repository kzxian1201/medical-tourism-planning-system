# Authentication threat model and root causes

Date: 2026-11-22. Branch `overhaul/2026-11`, HEAD `045948d58f3f1e7f8ed00691c3f33bd38402a20e` plus uncommitted work. Static reading only; nothing was run.

**Labels:** VERIFIED (read in current source or observed locally), DOCUMENTED (authoritative documentation), INFERRED, UNKNOWN, PROPOSED, OWNER_DECISION_REQUIRED.

**Companion documents:** `AUTH_TARGET_ARCHITECTURE.md` (decisions AD-n), `SESSION_OWNERSHIP_AND_CHECKPOINTER_DESIGN.md`, `ACCOUNT_DELETION_AND_DATA_LIFECYCLE.md`, `AUTH_SECURITY_ACCEPTANCE_MATRIX.md` (tests AT-nn), `AUTH_FILE_LEVEL_IMPLEMENTATION_PLAN.md` (WP-nn), `AUTH_OWNER_DECISION_REGISTER.md` (AUTH-OD-nn), `AUTH_EXECUTIVE_SUMMARY.md`.

Paths: `main.py` is `ai_service/main.py`; `agentic/` is `ai_service/src/agentic/`; `SessionContext.tsx` is `frontend/contexts/SessionContext.tsx`; `useMedicalAgent.ts` is `frontend/hooks/useMedicalAgent.ts`.

## 1. Scope and severity
- **Exposed:** any deployment or network other than one trusted local machine. **Demo:** localhost, synthetic data, one operator.
- Severity is stated for an exposed deployment, with the demo effect where it differs.
- **No exploitation has been demonstrated.** No cross-user test has been run. "VERIFIED" refers to code behaviour; end-to-end effects are INFERRED. No session-id leak has been observed (WS-01 correction C-5).

## 2. Root causes

| ID | Root cause | Label | Findings |
|---|---|---|---|
| RC-1 | No authenticated principal exists in the backend. Identity is whatever the body says | VERIFIED | AF-01, AF-03, AF-28 |
| RC-2 | One client-chosen value is resource name, access key and storage key at once (`session_id` = `thread_id`) | VERIFIED | AF-02, AF-04 to AF-07, AF-09, AF-12, AF-27 |
| RC-3 | No server-side record of sessions, so "unknown", "foreign" and "deleted" cannot be told apart from "new" | VERIFIED | AF-10, AF-16 to AF-18 |
| RC-4 | All state access happens inside the stream generator, after the HTTP response is committed | VERIFIED | AF-08, AF-11 |
| RC-5 | The data lifecycle is owned by the browser only | VERIFIED | AF-14 to AF-17 |
| RC-6 | Safety defaults depend on correct environment labels | VERIFIED | AF-19, AF-22, AF-23 |

## 3. Findings

### AF-01 No backend token verification — Critical (exposed), Low (demo)
- **Source:** `main.py:711-715` (handler takes only the body); `useMedicalAgent.ts:180-185` (only `Content-Type` is sent). Search of non-test backend code for `firebase_admin`, `verify_id_token`, `Authorization`, `Depends(`: none. Search of the frontend for `getIdToken`, `Authorization`: none. VERIFIED.
- **Current behaviour:** every well-formed request is processed. **Precondition:** network reach to the API.
- **Impact:** anyone can plan as anyone. **Rationale:** no identity control exists at all.
- **Mitigation:** AD-1, AD-2, AD-3 (WP-01 to WP-04). **Tests:** AT-01 to AT-08.

### AF-02 Client session id is the checkpoint key — Critical (exposed)
- **Source:** `main.py:718`; `SessionContext.tsx:426-428`; `agentic/models/api.py:20`. VERIFIED.
- **Precondition:** knowledge of a session id. **Impact:** full control of that plan's state.
- **Mitigation:** AD-5, AD-6 (WP-07 to WP-10). **Tests:** AT-12 to AT-20.

### AF-03 Client identity trusted, with fallbacks — High (exposed)
- **Source:** `main.py:635` (`request.user_id or raw.get("user_id") or request.session_id`); `agentic/models/profile.py:210-211` (`"unknown_user"`, `"default_session"`). VERIFIED.
- **Impact:** the profile in the plan carries a claimed identity. No access decision uses it today (VERIFIED by search), so the effect is misattribution until ownership is added.
- **Mitigation:** AD-3, AD-4. **Tests:** AT-09 to AT-11.

### AF-04 Cross-user read — Critical (exposed)
- **Source:** `main.py:663-673` (HOLD) and `:682-700` (`_closing_event` returns the pause payload or the `FinalProposal`). VERIFIED code; cross-user effect INFERRED.
- **Impact:** disclosure of medical and travel options or the final plan. **Tests:** AT-12, AT-13.

### AF-05 Cross-user redo, select and resume — Critical (exposed)
- **Source:** `main.py:450-480` (`_redo`), `:483-530` (`_select`), `:727` (resume). R3 checks whether a choice fits, not who sends it. VERIFIED code; effect INFERRED.
- **Tests:** AT-14, AT-15, AT-16.

### AF-06 Cross-user finalization — Critical (exposed)
- **Source:** `main.py:515-523`; interrupt before `finalize` (`agentic/graph/graph.py:440`). Validation and reapproval gates apply but are not identity checks. VERIFIED code; effect INFERRED.
- **Tests:** AT-17.

### AF-07 New run on a finished foreign thread replaces its profile — High (exposed)
- **Source:** `main.py:675-679`; `agentic/graph/state.py:366-368` ("Full replacement" when the patch is a `UserProfile`). VERIFIED. This refines WS-01 correction C-4, which described a merge: the request builds a `UserProfile`, so the reducer **replaces** the stored profile. Complete resulting state: INFERRED.
- **Tests:** AT-18.

### AF-08 Authorization cannot produce an HTTP status today — High (design)
- **Source:** `main.py:717-744`: `StreamingResponse` is returned before `_prepare_stream_input` runs; `starlette/responses.py:245-252` sends status 200 before the first chunk. VERIFIED.
- **Impact:** a check placed inside the generator could reject only with an event in a 200 stream.
- **Mitigation:** AD-7. **Tests:** AT-24, AT-25.

### AF-09 Unbounded request fields — Medium
- **Source:** `agentic/models/api.py:18-26` (no length limits; free-form `session_state`, `chat_history`). FastAPI reads the whole body (`fastapi/routing.py:334`) before resolving dependencies (`:380`), so authentication in a dependency does not avoid body buffering. VERIFIED.
- **Mitigation:** AD-4 (request size limit ahead of routing; field limits). **Tests:** AT-34.

### AF-10 Reading an unknown thread allocates memory — Low to Medium
- **Source:** `langgraph/checkpoint/memory/__init__.py:93` (`defaultdict`), `:253, :282` (`self.storage[thread_id][checkpoint_ns]` on read). VERIFIED in the installed 4.1.1. Growth from many random ids: INFERRED.
- **Mitigation:** unknown sessions never reach the saver (AD-5). **Tests:** AT-20.

### AF-11 No concurrency control — High
- **Source:** `main.py:650-731`: read, validate, write and stream without a lock. Sequential duplicates are rejected (R3 SN2). AE-16 is PASS_PARTIAL; CONC-01 is open. VERIFIED code; interleaving INFERRED.
- **Mitigation:** AD-8 (separate from authorization). **Tests:** AT-28 to AT-31.

### AF-12 Session ids and user text in logs and reports — Medium
- **Source:** `main.py:735`; `agentic/callbacks.py:80, 108, 222-223` (id in report content and file name), `:139` (`repr(error)`); `agentic/graph/graph.py:83` (first 50 characters of blocked input); `agentic/tools/medical_knowledge_base_tool.py:148` (query); browser console: `SessionContext.tsx:231, 255` (email), `:457` (session id). VERIFIED code. Log contents were not read: UNKNOWN. Today a session id acts as a bearer secret.
- **Mitigation:** AD-10. **Tests:** AT-32, AT-33.

### AF-13 User id and session id are sent to the model provider — Medium (live mode)
- **Source:** `agentic/graph/subgraphs/medical_subgraph.py:207-218` and `travel_subgraph.py:84` serialise the whole `UserProfile`, which includes `user_id` and `session_id` (`agentic/models/profile.py:195-196`). VERIFIED. The travel verifier already receives an allow-listed profile without them (`travel_subgraph.py:140-149`), which is the pattern to reuse. Demo mode calls no model.
- **Relation to earlier work:** WS-01 stated that no graph code reads `.user_id`; that is true of attribute access, but serialisation still exposes both fields.
- **Impact:** identifiers (and today the access key) leave the system; after authentication the value would be a verified UID.
- **Mitigation:** AD-10, AUTH-OD-19 (WP-20). **Tests:** AT-35.

### AF-14 Account deletion leaves backend state (GAP-DEL-1) — High (exposed)
- **Source:** `SessionContext.tsx:578-602` contacts Firebase only; no `adelete_thread` caller in application code. VERIFIED.
- **Mitigation:** AD-9. **Tests:** AT-36 to AT-42.

### AF-15 The account-deletion button calls `deleteAccount()` without credentials — High (privacy function)
- **Source:** `frontend/pages/profile/index.tsx:410` calls `deleteAccount()` with no arguments; `SessionContext.tsx:578` expects `(email, password)` and re-authenticates first (`:584-585`). VERIFIED mismatch; no other caller found.
- **Effect:** re-authentication with undefined credentials is expected to fail before anything is deleted, so deletion through this page would not work. INFERRED; not run.
- **Relation to earlier work:** WS-01C listed this path (W4) as reachable. The call is reachable, but successful deletion is not established.
- **Mitigation:** WP-14, AUTH-OD-22. **Tests:** AT-43.

### AF-16 Deleting one plan leaves its checkpoint — Medium
- **Source:** `SessionContext.tsx:185-202` deletes only the Firestore document. VERIFIED.
- **Mitigation:** AD-9 (`DELETE /sessions/{id}`). **Tests:** AT-36.

### AF-17 A running stream can recreate a deleted thread — Medium
- **Source:** savers write unconditionally: `memory/__init__.py:453-456`; PostgreSQL inserts and upserts (`postgres/base.py:126-152`). `adelete_thread` takes no account of active runs (`postgres/aio.py:329-350`). VERIFIED code; resurrection INFERRED.
- **Mitigation:** deletion under the session lock and tombstone. **Tests:** AT-31, AT-38.

### AF-18 Restart gives different answers on different paths — Medium
- **Source:** after `MemorySaver` loss: redo gives `SESSION_NOT_FOUND` (`main.py:455-459`), select gives "Nothing is waiting" (`:501-502`), free text starts a **new run** on the same id (`:675-679`). Outside production a PostgreSQL failure silently falls back to memory (`agentic/graph/server.py:68-75`). VERIFIED code. U3 has not been executed, so runtime behaviour is UNKNOWN.
- **Mitigation:** registry paired with the saver; one 404. **Tests:** AT-26, AT-27.

### AF-19 Unrecognised environment names are treated as development — High (exposed)
- **Source:** `agentic/env.py:49-50`: anything other than `prod` or `production` is `dev`, including typing errors. Production-only protections depend on it (`checkpointing.py:59`, `demo/scripted_agents.py:59`, `server.py:69`). VERIFIED.
- **Impact:** a mislabelled deployment could run demo mode, memory checkpoints and run reports.
- **Mitigation:** authentication never depends on this label (AD-1, AUTH-OD-08); strict values (AUTH-OD-20). **Tests:** AT-22, AT-23.

### AF-20 `google-auth`'s Firebase helper is not sufficient by itself — High if misused
- **Source (installed 2.62.0):** `google/oauth2/id_token.py:214-236` returns `verify_token(...)` with **no issuer check** (contrast `:204-209` for OAuth2 tokens); `audience=None` disables the audience check (`google/auth/jwt.py:308`); a token without `kid` is tried against all certificates (`:292-294`); certificates are fetched on every call (`id_token.py:135`). `sub` and `auth_time` are not checked. VERIFIED.
- **Documentation:** Firebase requires `alg` RS256, known `kid`, `exp`, `iat`, `aud` = project id, `iss` = `https://securetoken.google.com/<projectId>`, non-empty `sub`, `auth_time` in the past. DOCUMENTED [D1]. The `google-auth` page describes the audience as "typically your Firebase application ID" [D3]; Firebase's own page says project id [D1]. The project id applies.
- **Relation to earlier work:** earlier plans treat the two libraries as equivalent for verification. They are not.
- **Mitigation:** AD-2 wrapper checks. **Tests:** AT-02 to AT-05.

### AF-21 Firestore session documents cannot be a trusted ownership record — High if misused
- **Source:** `firestore.rules:21-25` lets a user write any document under their own path, with any id and fields. User B may create `.../users/B/sessions/<A's id>`. VERIFIED.
- **Mitigation:** AD-5 uses a server-only registry.

### AF-22 Interactive API documentation is public — Low
- **Source:** `main.py:86` sets no `docs_url`, `redoc_url` or `openapi_url`. VERIFIED. **Mitigation:** AUTH-OD-16.

### AF-23 Wide CORS methods and headers with credentials — Low
- **Source:** `main.py:88-100`. Origins are an allow-list; methods and headers are `*`. CORS does not restrict non-browser clients. VERIFIED. **Mitigation:** AUTH-OD-16; an explicit list once the header and methods are known.

### AF-24 The frontend sends `user_id` from a loaded document, not from Auth — Medium (compatibility)
- **Source:** `useMedicalAgent.ts:172` uses `currentSessionState.userId`; `SessionContext.tsx:407` replaces the state with Firestore data. VERIFIED.
- **Impact:** with OD-R9, a stale or edited document would produce 403 for a valid owner. **Mitigation:** stop sending `user_id` (WP-04). **Tests:** AT-10.

### AF-25 A chat stream is not aborted on sign-out — Low to Medium
- **Source:** `useMedicalAgent.ts:27, 165, 184` create an `AbortController`; no `.abort()` call for it was found. VERIFIED. Display of late data after sign-out: INFERRED.
- **Mitigation:** WP-04. **Tests:** AT-44.

### AF-26 No behaviour exists for an authentication outage — design requirement
- No verifier exists, so no outage behaviour exists. NOT FOUND. **Mitigation:** AD-2 fails closed. **Tests:** AT-21.

### AF-27 Predictable session-id fallback — Low after the change
- **Source:** `SessionContext.tsx:426-428`. VERIFIED; runtime use UNKNOWN. **Mitigation:** server-generated ids (AD-5). **Tests:** AT-19.

### AF-28 No attribution — Medium
- No verified identity is recorded anywhere. VERIFIED. **Mitigation:** AD-10 audit events. **Tests:** AT-33.

## 4. Threat coverage

| # | Required threat | Findings | Today | Control (PROPOSED) |
|---|---|---|---|---|
| 1 | Missing token | AF-01 | Accepted. VERIFIED | 401 |
| 2 | Invalid, forged, expired, revoked token | AF-01, AF-20 | Not checked. VERIFIED | 401; revocation AUTH-OD-03 |
| 3 | UID spoofing | AF-03, AF-24 | Accepted. VERIFIED | 403 or verified UID |
| 4 | Session id guessing or substitution | AF-02, AF-09, AF-27 | Unconstrained. VERIFIED | Server ids; 404 |
| 5 | Cross-user session access | AF-04 | No check. VERIFIED code | Composite ownership lookup |
| 6 | Cross-user checkpoint access | AF-02, AF-04 | No check. VERIFIED code | Internal thread id |
| 7 | Thread collision | AF-02 | Same id = same thread. VERIFIED | Unique random thread id per record |
| 8 | Unauthorized HITL resume | AF-05 | No check | Ownership before any read |
| 9 | Unauthorized redo, select, free text | AF-05, AF-04 | No check | Same |
| 10 | Unauthorized finalization | AF-06 | No check | Same; gates unchanged |
| 11 | Duplicate or concurrent requests | AF-11 | Sequential only | Lock, separate from authorization |
| 12 | Streaming gap | AF-08 | Work after headers. VERIFIED | Pre-stream checks |
| 13 | Leakage through logs | AF-12, AF-13 | Ids and text logged. VERIFIED code | Redaction, minimisation |
| 14 | Residual checkpoints | AF-14 to AF-17 | Residual. VERIFIED code | Lifecycle saga |
| 15 | Restart inconsistency | AF-18 | Divergent. VERIFIED code | Paired registry |
| 16 | Authentication outage | AF-26 | Not applicable | 503, never pass-through |
| 17 | Demo or dev mode in production | AF-19 | Label-dependent. VERIFIED | No auth-off switch |
| 18 | Registry and checkpoint consistency | AF-17, AF-18 | No registry | Ordering rules and sweep |

## 5. Residual risks after the target architecture
- A stolen valid ID token works until expiry (about an hour, DOCUMENTED [D2]) unless revocation checking is adopted (AUTH-OD-03).
- A compromised browser or signed-in device acts as the user.
- The client-supplied profile content stays unverified unless the server reads it (AUTH-OD-09).
- Rate limiting is out of scope of the P0 work.
- This model has not had an independent security review (OD-R5 deferred; AUTH-OD-18).

## 6. Documentation sources
- [D1] https://firebase.google.com/docs/auth/admin/verify-id-tokens
- [D2] https://firebase.google.com/docs/auth/admin/manage-sessions
- [D3] https://google-auth.readthedocs.io/en/latest/reference/google.oauth2.id_token.html

Documentation quotes in these eight documents come from extracts returned by a read-only fetch agent, not from a full manual reading.
