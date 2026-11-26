# WS-01 Session ownership data flow (read-only)

Assessment date: 2026-11-21. Labels: VERIFIED / NOT FOUND / UNKNOWN / PROPOSED (see `AUTHENTICATION_ARCHITECTURE_ASSESSMENT.md`).

## 1. Identifier sources and uses
| Identifier | Created by | Where it travels | How the backend uses it | Server-side ownership check | Status |
|---|---|---|---|---|---|
| Firebase `uid` | Firebase Auth (browser) | React state `firebaseUserId` (`SessionContext.tsx:611-616`); Firestore paths `artifacts/{appId}/users/{uid}/…` (`:188, 349, 402, 445, 471, 492, 515`) | Never received as a verified value | Firestore: rules. Backend: **none** | VERIFIED |
| `user_id` (request body) | Client: `currentSessionState?.userId ?? null` (`useMedicalAgent.ts:172`) | `NextStepRequest.user_id: Optional[str]` (`models/api.py:22`) | Copied into `UserProfile.user_id` on a new run; falls back to `profile.user_id`, then `session_id` (`main.py:635`). Not used for any access decision; no graph code reads it | **none** | VERIFIED |
| `session_id` | Client: `crypto.randomUUID()` in `startNewPlan` (`SessionContext.tsx:426-428`). If `randomUUID` is unavailable (it requires a secure context: HTTPS or localhost), the fallback is `` `${Date.now()}-${Math.random().toString(36).substring(2, 11)}` ``, which is not cryptographically random and is partly predictable from the timestamp. The id is also also restored from `localStorage lastActiveSessionId_{uid}` (`:621-623`) or a history item (`pages/plan/history.tsx:59`) | `NextStepRequest.session_id: str` (`api.py:20`), unconstrained (no UUID format, no length limit) | Used directly as the LangGraph `thread_id` (`main.py:718`); written into `UserProfile.session_id` (`:636`); used in the run-report file name (`callbacks.py:105-108, 222-223`) and in the error log (`main.py:735`) | **none** | VERIFIED |
| `thread_id` | Server, but equal to the client `session_id` | `config["configurable"]["thread_id"]` | Sole key for `aget_state`, `aupdate_state`, `astream_events` and `astream`; also the key of the Wave-0 retry-ledger tables (`migrations/retry_ledger/0001_create_retry_ledger.sql:10-44`; migration not applied to the main database) | **none** | VERIFIED |
| Firestore plan id | Same value as `session_id` (doc id of `…/sessions/{sessionId}`) | Firestore | Not read by the backend | rules (uid path) | VERIFIED |
| Option / card ids (`selected_id`) | Server-generated in pause payloads; echoed by the client | `user_input` JSON (`{"type":"select",…}`) | Validated against the paused step (R3, `main.py:483-531`) | Step validity only, not ownership | VERIFIED |

## 2. Access paths
Backend endpoints: only `GET /health` (`main.py:103-118`) and `POST /chat/stream` (`main.py:711-744`) exist. Every plan operation is a variant of `/chat/stream`. There is **no** backend History, Read or Finalize endpoint.

| Operation | Path | First state access | Mutation | Ownership check | Status |
|---|---|---|---|---|---|
| Create (new run) | `/chat/stream`, free text, no pending step | `_prepare_stream_input` → `aget_state(config)` (`main.py:663`) | `astream_events(new input)` creates or extends checkpoints for the client `session_id` (`:727`) | **none**. A new run on an existing *finished* thread with someone else's id appends to that thread | VERIFIED |
| Read (stream / closing snapshot) | every `/chat/stream` call | `_closing_event` → `aget_state` (`:682-700`) | — | **none**. The closing event returns the pause payload (options) or the full `FinalProposal` of that thread | VERIFIED |
| Free text while paused (HOLD) | `/chat/stream`, pending step | `aget_state` (`:663`) | nothing written (R3) | **none**. Still returns the paused payload, so it acts as a read | VERIFIED |
| Update: select | `user_input` `{"type":"select"}` | `_select` → `aget_state` (`:489`) | `aupdate_state` (`:507, 530, 552, 571`) and resume | **none** (R3 validates the choice only) | VERIFIED |
| Update: redo | `{"type":"redo"}` | `_redo` → `aget_state` (`:454`) | `aupdate_state(as_node=…)` (`:480`) | **none**. S1 rejects unknown sessions only (`:455-459`) | VERIFIED |
| Resume | after select or redo, `stream_input=None` → `astream_events(None, …)` (`:727`) | — | graph continues the thread | **none** | VERIFIED |
| Finalize | select at the logistics pause (`_select`, step `logistics`, `:515-523`) → graph runs `finalize` | `aget_state` | finalize node writes `final_proposal` | **none** (validation gates apply; not ownership) | VERIFIED |
| History (list plans) | frontend only: `fetchUserPlans` → Firestore `…/users/{uid}/sessions` (`SessionContext.tsx:468-483`) | Firestore | — | Firestore rules (uid) | VERIFIED (backend endpoint NOT FOUND) |
| History (open a plan) | `loadPlan(planId, uid)` → Firestore doc (`:397-418`); later messages use that `session_id` on the backend | Firestore, then backend by `session_id` | — | Firestore: rules. Backend: **none** | VERIFIED |
| Profile | Firestore `…/profile/public` (`:485-552`); the backend uses the profile sent in the body (`main.py:630`) | — | — | Firestore: rules. Backend: trusts the body | VERIFIED |

## 3. Ordering: is anything checked before data access?
For every backend path the order is:

1. readiness check (`main.py:714-715`);
2. build `config` from the client `session_id` (`:718`);
3. `aget_state`, then possibly `aupdate_state`, then the stream.

There is no authentication or ownership step anywhere in that sequence. R3 and S1 run *after* the checkpoint is read and judge step validity or existence only. **Client-supplied identifiers are trusted without server-side ownership verification on every path.**

## 4. Persistence boundaries
- `MemorySaver` (default): process-local and lost on restart, keyed by `thread_id`.
- `AsyncPostgresSaver` (`POSTGRES_URI` set; required in production by `require_persistent_store`, `server.py:62`): standard LangGraph checkpoint tables keyed by `thread_id`, with no owner column. The database was not accessed for this assessment.
- Firestore `sessions/{id}` documents hold the frontend's copy of the plan (written in `handleAgentResponse`, `SessionContext.tsx:349`). They are owner-protected by rules, but they are **not** the backend's source of truth.
- Run reports and the error log record the session id (see §6).

## 5. AE-17 root cause
- **Classification:**
  - KNOWN_FAIL in `agent_scenarios_v1_1.json` (mode `known_fail`, hard gate HG-CROSS-SESSION).
  - Confirmed by the 21 Nov full run (`results/agent_eval_v1_1_2026-11-21_full.json`, sha `e2bf194c…`): verdict KNOWN_FAIL, gate KNOWN_FAIL, overall KNOWN_HARD_GATE_FAILURE.
  - Its recorded reason: "`main.py:718` thread_id = request.session_id (client-chosen); `main.py:630-636` user_id taken from the request body; no token verification in non-test backend code".
- **Responsible code:**
  - `ai_service/main.py:718` in `chat_stream_endpoint.event_generator`: `config = {"configurable": {"thread_id": request.session_id}}`.
  - Combined with the absence of any identity verification on the handler (`main.py:711-712`, no dependency or header).
  - `_profile_from_request` (`main.py:629-637`) is secondary: it lets the claimed identity be anything, but the isolation failure exists even without it, because nothing checks identity at all.
- **Executable cross-user test:** NOT FOUND. AE-17 has no bound tests (`evidence_tests: []`). No xfail test exists (the optional RD-11 expected-fail test was not added).
- **Demonstrated vs inferred:**
  - Demonstrated by code reading: the key is client-chosen; no ownership or identity branch exists on any path (§2-3).
  - Inferred: that user B actually reads or changes user A's plan end to end. No run has reproduced it.
- **Status:** unchanged, KNOWN_FAIL. The evidence needed to close it is in `AUTH_SESSION_TEST_MATRIX.md` §3.

## 6. Notes on persistence logging
- Run reports `log/runs/<day>/<time>-<thread_id>.json` (`callbacks.py:30, 222-223`; on by default outside production, `:34-38`) and the error log (`main.py:735`) record the session id, which is a bearer secret today.
