# WS-01 Authentication architecture assessment (read-only)

Assessment date: 2026-11-21. The folder is named `2026-11-22` because the brief specified that location.
Status: **ASSESSMENT ONLY**. No source, configuration, test, database or service was changed. **Authentication remains UNDECIDED pending owner review.**

Labels: **VERIFIED** = read in current source at the cited lines; **NOT FOUND** = searched for and absent; **UNKNOWN** = not determinable statically; **PROPOSED** = not implemented.

Companion documents: `SESSION_OWNERSHIP_DATA_FLOW.md`, `SECURITY_THREAT_MODEL.md`, `AUTH_SESSION_REMEDIATION_OPTIONS.md` and `AUTH_SESSION_TEST_MATRIX.md`.

## 1. Preflight (2026-11-21)
| Item | Observation |
|---|---|
| Branch / HEAD | `overhaul/2026-11` / `045948d58f3f1e7f8ed00691c3f33bd38402a20e` |
| Git | 0 staged, 61 modified, 236 untracked (before this assessment) |
| Resources | 2.00 GB free RAM, E: 182 GB free, C: 169 GB free. Only static inspection; no tests run |
| Backups | `backup/gowellmy-preserve-20261121`: manifest re-verified, 517/517 OK. `backup/gowellmy-eval-addendum-20261121`: 4/4 OK |
| Processes | No listener on :8000 (backend) or :3000 (frontend); one small `node` process (2 MB, unidentified, not touched). PostgreSQL :5432 is listening (PID 11708; not connected to) |
| Configuration presence | `.env` and `frontend/.env.local` exist (**not opened**). No `frontend/.env` or `ai_service/.env` |

## 2. Context documents read
| Document | Status | Relevance |
|---|---|---|
| `docs/security/backend-auth-session-ownership-design.md` (17 Nov) | DESIGN ONLY | Requirements A-1..A-6 |
| `docs/security/sec-01-implementation-plan.md` (18 Nov) | PLAN, NOT IMPLEMENTED | Files, tests, decisions, migration |
| `docs/execution/2026-11-20/BACKEND_AUTH_SESSION_OWNERSHIP_ASSESSMENT.md` | Read-only assessment | Findings AUTH-01..06 |
| `docs/execution/2026-11-20/comprehensive-improvement/security/AUTHENTICATION_AND_SESSION_OWNERSHIP_GAP.md` | Gap register | AUTH-01..07 |
| `docs/execution/2026-11-21/evaluation-v1-2/CROSS_SESSION_KNOWN_FAIL_EVIDENCE.md` | RD-11 | AE-17 KNOWN_FAIL basis |
| `docs/progress/b2-firebase-ownership-rules.md` | ACCEPTED (Firestore rules only) | Frontend data ownership |
| `ai_service/evaluation/agent_eval/results/agent_eval_v1_1_2026-11-21_full.json` (sha `e2bf194c…`) | Raw full-run result | AE-17 = KNOWN_FAIL; HG-CROSS-SESSION = KNOWN_FAIL |
| `docs/execution/2026-11-20/comprehensive-improvement/MASTER_ENGINEERING_ROADMAP_V2.md` | Roadmap | SEC-01 is owner-gated |

**Gaps in context:**
- No written report exists for the 21 Nov full v1.1 run; only the raw JSON and pytest log do.
- No dedicated "latest handoff" document was found under `docs/`.

Every statement in this assessment was re-verified against current source; none is taken over from those documents unchecked.

## 3. Authentication data flow (stage by stage)
| # | Stage | File : lines | Function / class | Actual behaviour | Status |
|---|---|---|---|---|---|
| 1 | Firebase initialisation | `frontend/contexts/SessionContext.tsx:8-19, 21-42` | module scope | Builds the config from `NEXT_PUBLIC_FIREBASE_*` and initialises the app only when apiKey, projectId and appId are present; creates Auth, Firestore and Storage. `appId` falls back to `'default-app-id-from-env'` | VERIFIED |
| 2 | Sign-in / register | `SessionContext.tsx:232, 240-244` | `register`, `signIn` | Email and password via `createUserWithEmailAndPassword` / `signInWithEmailAndPassword`; stores `user.uid` in React state | VERIFIED |
| 3 | Frontend auth state | `SessionContext.tsx:611-640` | `onAuthStateChanged` listener | Sets `firebaseUserId` to `user.uid` (or null), loads the profile and the last active plan from Firestore, and clears local session state on sign-out | VERIFIED |
| 4 | Route protection | `pages/profile/index.tsx:76`; `pages/plan/index.tsx` | page effects | `/profile` redirects to `/login` when signed out. `/plan` has **no redirect guard**; a signed-out user cannot start a plan only because `startNewPlan` requires `firebaseUserId` (`SessionContext.tsx:421`) and `sendMessage` requires a session id (`useMedicalAgent.ts:152-157`). This is UI-only | VERIFIED |
| 5 | Token acquisition | `frontend/` (all) | — | No call to `getIdToken` / `getIdTokenResult` | **NOT FOUND** |
| 6 | Token transmission | `frontend/hooks/useMedicalAgent.ts:170-185` | `sendMessage` | `fetch(.../chat/stream)` with `headers: { 'Content-Type': 'application/json' }` only; **no `Authorization` header**. The body carries `session_id`, `user_id` (the client-side uid, or null), `user_input`, `status` and `session_state.user_profile` | VERIFIED (absence of header VERIFIED) |
| 7 | Backend token verification | `ai_service/` non-test code | — | Grep for `firebase_admin`, `verify_id_token`, `verify_firebase_token`, `Authorization`, `Depends(`, `HTTPBearer`, `OAuth2` and `Security(`: **0 hits** in application code. The only hit is a descriptive string in `evaluation/agent_eval/build_scenarios_v1_1.py:102` | **NOT FOUND** |
| 8 | Identity extraction | `ai_service/main.py:629-637` | `_profile_from_request` | `user_id = request.user_id or raw.get("user_id") or request.session_id`, all client-supplied; falls back to the session id | VERIFIED |
| 9 | Identity in API handler | `main.py:711-744` | `chat_stream_endpoint(request: NextStepRequest)` | No dependency, header or identity parameter. The only gate is service readiness (503) | VERIFIED |
| 10 | Identity in graph execution | `main.py:675-679`; `graph/state.py:458-459, 531-532` | `_prepare_stream_input`; `GraphState` / `GraphConfig` | The client-derived `user_id` reaches the graph only inside `user_profile` on a **new** run. `GraphState.user_id/session_id` and `GraphConfig.user_id` are declared but never set by `main.py`. No graph code reads `.user_id` or `.session_id` (grep over `ai_service/src/agentic`: 0 hits) | VERIFIED |
| 11 | Checkpointer interaction | `main.py:718`; `graph/server.py:59-75`; `graph/checkpointing.py:49-50` | `GraphServer.initialize`, `memory_checkpointer` | `config = {"configurable": {"thread_id": request.session_id}}`. Checkpoints are keyed by `thread_id` only: `MemorySaver` by default, `AsyncPostgresSaver` when `POSTGRES_URI` is set. No owner key, namespace or ownership table | VERIFIED |
| 12 | Network boundary | `main.py:88-100`; `README.md:44`; `main.py:746` | CORS middleware | CORS allow-list is localhost:3000 unless `CORS_ORIGINS` is set, with `allow_credentials=True`; CORS does not stop non-browser clients. README launches with `--host 127.0.0.1`, but the comment at `main.py:746` says `--host 0.0.0.0`. The binding of any future run depends on the command used | VERIFIED (config); runtime binding **UNKNOWN** (backend not running) |
| 13 | Firestore data authorisation | `firestore.rules:21-25` | rules | Read and write only under the pinned appId when `request.auth.uid == userId`. Applies to Firestore documents only, not to backend checkpoints | VERIFIED (repo text). Deployed rules: owner-reported; evidence not in repo (`b2-firebase-ownership-rules.md`) |

## 4. Conclusion
- **Frontend authentication exists. Backend authentication does not.**
  - Firebase Auth in the browser establishes who the user is to the frontend and to Firestore only.
  - No credential crosses to the backend.
  - The backend accepts any well-formed `NextStepRequest` and treats `session_id` as the sole key to plan state.
- **Implemented controls that reduce exposure:**
  - R3 step validation;
  - S1 rejection of a redo for an unknown session (`main.py:450-459`);
  - random UUID session ids (`SessionContext.tsx:426-428`);
  - the localhost CORS default;
  - demo mode with synthetic data.

  None of them is an identity boundary.
- **Not determinable statically (UNKNOWN):**
  - actual runtime host binding;
  - whether `CORS_ORIGINS` is set in `.env` (not read);
  - the deployed Firestore rules text;
  - whether session ids have leaked anywhere (logs, run reports, screenshots).
