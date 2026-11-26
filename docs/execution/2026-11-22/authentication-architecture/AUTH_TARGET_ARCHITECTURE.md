# Target authentication, authorization and session architecture

Date: 2026-11-22. HEAD `045948d` plus uncommitted work. **Nothing here is implemented.** Authentication direction (OD-R4), deployment and revocation (OD-R10) remain undecided; every AD-n is PROPOSED and depends on the decisions in `AUTH_OWNER_DECISION_REGISTER.md`.

Labels and path abbreviations: see `AUTH_THREAT_MODEL_AND_ROOT_CAUSE.md`. Findings are AF-nn.

## 1. Sources reconciled

| Material | Status |
|---|---|
| All 13 named files in `security-assessment/` | Present. VERIFIED. `WS01D_PHASE0_READINESS_REPORT.md` was read in part; the WS-01D and AppContainer reports bear on runtime isolation and do not change the architecture |
| Also read: `WS01B_CHANGE_RECORD.md`, `WS01_ASSESSMENT_INTEGRITY_REVIEW.md` (part), `docs/gap-register.md`, `docs/security/backend-auth-session-ownership-design.md`, `docs/security/sec-01-implementation-plan.md`, 20 Nov auth and concurrency documents, `RD14_PER_SESSION_LOCK_DESIGN.md`, `CROSS_SESSION_KNOWN_FAIL_EVIDENCE.md`, Agent Evaluation v1.1 dataset and full result | Present. VERIFIED |
| "OD-R14" named in the brief | **NOT FOUND.** The matching record is **RD-14** (per-session lock, design only), listed with OD-E in the 20-21 Nov documents. RD-14 is used here |
| "Agent Evaluation v1.1" scenarios | 20 rows: AE-01 to AE-19 with AE-05 split into 05a and 05b. VERIFIED |
| A project handoff document | Not found by WS-01B; not searched again here |

**Differences from earlier documents** (which are unchanged)

| Earlier statement | Current evidence |
|---|---|
| A new run "merges" the attacker's profile (C-4, INFERRED) | The reducer replaces it (AF-07) |
| The two verification libraries are interchangeable | `verify_firebase_token` does not check the issuer, `sub` or `auth_time` (AF-20) |
| Account deletion is reachable (WS-01C W4) | The only caller passes no credentials (AF-15) |
| No graph code reads `user_id` | Serialised profiles put `user_id` and `session_id` in prompts (AF-13) |
| `GOCARE_AUTH_MODE=off` for local tests (SEC-01 §7) | Not recommended: no switch (AD-1, AUTH-OD-08) |
| Owner-keyed `uid:session_id` threads (SEC-01 A-2) | Not recommended as the primary design (AD-5, AUTH-OD-04) |
| Lock acquired inside the generator (RD-14 (i)) | Reconsidered, because checks move before the stream (AD-8, AUTH-OD-11) |
| Ownership record plus owner-keyed thread (17 Nov "better") | Two sources of truth (C-11 M-6); the composite key gives one (AD-5) |

## 2. Current state

### 2.1 Data flow (VERIFIED unless marked)
```mermaid
flowchart LR
  subgraph Browser
    A[Firebase Auth SDK<br/>SessionContext 611-646]
    S[SessionContext state<br/>session id 426-428]
    H[useMedicalAgent<br/>fetch 180-185]
  end
  FA[(Firebase Auth)]
  FS[(Firestore<br/>users/uid/profile, sessions)]
  subgraph Backend
    EP["/chat/stream 711"]
    GEN[event_generator 717]
    G[LangGraph graph]
  end
  CP[(Checkpointer<br/>MemorySaver or PostgreSQL)]
  LG[log/ and run reports]
  A <-->|sign-in| FA
  S <-->|rules: own uid path| FS
  A -->|uid, client state only| S
  S --> H
  H -->|"JSON: session_id, user_id, profile. No token"| EP
  EP -->|"200 committed first"| GEN
  GEN -->|"thread_id = session_id"| CP
  GEN --> G --> CP
  GEN --> LG
```
**Account deletion today:** browser to Firebase only; no path to the backend (AF-14). **Backend to Firestore:** none (VERIFIED, WS-01C S4).

### 2.2 Lifecycle trace

| Stage | Current code | Reachability |
|---|---|---|
| Firebase init | `SessionContext.tsx:8-53` | Active |
| Login, register, reset, logout | `:227-275` (email and password) | Active |
| Token refresh | Handled inside the SDK; the app never requests a token | NOT FOUND in app code |
| UID | `onAuthStateChanged`, `:611-640` | Active |
| Session creation | `startNewPlan` `:420-466`: client id, Firestore `setDoc` `:453`; auto-start `:648-653` | Active |
| Chat request | `useMedicalAgent.ts:151-208` | Active; only caller is `pages/plan/index.tsx` |
| Refresh or restore | `:621-629`, `loadPlan :397-418`, snapshot listener `:655-685` | Active; restores Firestore data, not checkpoint state |
| Plan history | `fetchUserPlans :468-483`, `deleteSession :185-202` | Active |
| Chat persistence to Firestore | `handleAgentResponse :277-395` | **No caller found** (historical) |
| Account deletion | `:578-602` | Called without arguments (AF-15) |
| Backend routes | `/health` `main.py:103`, `/chat/stream` `:711`, default docs routes (AF-22) | Active |
| Identity | `_profile_from_request :629-647` | Active, client-supplied |
| Checkpointer | `agentic/graph/server.py:59-75` | Active |
| Session registry | - | NOT FOUND |

### 2.3 Responsibility matrix (current)

| Responsibility | Frontend | Firestore rules | Backend | Checkpointer |
|---|---|---|---|---|
| Authenticate the user | Yes | Uses Auth | **No** | No |
| Authorize Firestore documents | - | Yes (repository text; deployed text owner-reported) | - | - |
| Authorize plan state | No | No | **No** | **No** (DOCUMENTED: no user isolation is stated for threads [L1]) |
| Create session ids | Yes | - | No | - |
| Know which sessions exist | Firestore list | - | **No** | Implicit |
| Workflow state | Display copy | No active plan writer found | Validates steps (R3, S1) | Stores it |
| Delete plan state | Firestore only | - | **No** | Unused `adelete_thread` |

**Authoritative stores** (from active read and write paths): Firebase Auth for accounts; Firestore for the profile and the session list; the checkpointer for workflow state. Whether checkpoints are the only copy of plan content is not established (C-15). **No store is authoritative for session ownership.**

## 3. Target overview
```mermaid
sequenceDiagram
  participant B as Browser
  participant API as FastAPI
  participant V as Token verifier
  participant R as Session registry
  participant L as Session lock
  participant G as Graph + checkpointer
  B->>API: POST /chat/stream, Authorization: Bearer token
  API->>V: verify
  alt missing or invalid
    API-->>B: 401
  else keys unavailable
    API-->>B: 503
  end
  API->>API: body user_id differs? 403
  API->>R: resolve(uid, session_id)
  alt unknown, foreign or deleted
    API-->>B: 404 (identical)
  end
  API->>L: try acquire(internal thread id)
  alt busy
    API-->>B: 409
  end
  Note over API,B: only now is a stream returned
  API-->>B: 200 text/event-stream
  API->>G: R3/R7 validation, resume or new run on internal thread id
  G-->>B: events
  API->>L: release
```

### 3.1 Responsibility matrix (target)

| Responsibility | Owner |
|---|---|
| Account identity | Firebase Auth |
| Token verification | Backend verifier |
| Identity in a request | `VerifiedIdentity`, immutable |
| Session existence, ownership, lifecycle | Session registry |
| Workflow state | Checkpointer, under an internal thread id |
| Step validity, finalization rules | Existing R3, S1, P0-1, R7a code, unchanged |
| Exclusion between requests | Session lock |
| Profile and history display | Firestore (unchanged) |
| Deletion orchestration | `ACCOUNT_DELETION_AND_DATA_LIFECYCLE.md` |

## 4. Decisions

### AD-1 Default deny, no off switch
- All routes except `/health` sit on a router whose dependency requires a `VerifiedIdentity`. A test lists every route and fails if a new one is unprotected.
- **No `GOCARE_AUTH_MODE=off`.** Tests replace the identity dependency; application code has no bypass. Demo mode still requires sign-in (B3 already signs in).
- Startup fails without a Firebase project id. Authentication never depends on `GOCARE_ENV` (AF-19).
- CORS stays outermost so that 401 responses carry CORS headers and preflight works.
- Alternative: a switch refused in production (SEC-01 §7). Rejected because AF-19 makes "production" an unreliable signal. AUTH-OD-08.

### AD-2 Token verification behind one interface
`TokenVerifier.verify(token) -> VerifiedIdentity`, or one of two failures: *invalid* (401) and *unavailable* (503).

| | V1 `firebase-admin` | V2 `google-auth` core + explicit checks | V3 general JWT library |
|---|---|---|---|
| Installed | No. VERIFIED | Yes, 2.62.0 transitive, **not pinned**. VERIFIED | No (PyJWT, jose, Authlib absent). VERIFIED |
| Signature, `exp`, `iat`, `aud` | Yes. DOCUMENTED | Yes, with an explicit audience. VERIFIED in source | By configuration |
| `iss`, `sub`, `auth_time`, required `kid`, RS256 only | Yes (issuer etc. per Firebase rules: DOCUMENTED; not read in source) | **Wrapper must add** (AF-20) | Must add |
| Revocation, disabled user | `check_revoked=True`; "an expensive operation, requiring an extra network round trip" [D2] | Not provided | Not provided |
| Key caching | Library (not verified here) | **Wrapper must add**: the helper fetches every time [D3] | Must add |
| Credentials | "you must have a service account" [D1] | Public keys and project id only | Public keys and project id only |
| Deployment coupling | Credential provisioning | Outbound HTTPS to the key endpoint | Same |
| Offline tests | Needs stubbing | Local RSA keys (`cryptography` installed) | Local RSA keys |

- **Recommended: V2 now**, with the interface kept so V1 can replace it if OD-R10 or server-run deletion needs the Admin SDK. Reasons: no credential, no hosting decision, smallest dependency change. Cost: the project owns security-sensitive checks, so AT-02 to AT-05 and review (AUTH-OD-18) are mandatory. If the owner prefers the officially supported library over credential-free operation, V1 is the alternative. AUTH-OD-02.
- **Wrapper rules (V2):** header `alg` must be RS256 and `kid` present before decoding; audience = project id, never `None`; `iss` exact; `sub` a non-empty string of at most 128 characters; `auth_time` and `iat` not in the future; small fixed clock skew; every unexpected exception is *invalid*, never success.
- **Keys:** cached using `Cache-Control: max-age` (DOCUMENTED rule [D1]); refresh on unknown `kid` at most once per short interval (prevents forced refetching); bounded timeout; fetched off the event loop. Unexpired cached keys keep working during an outage. No usable key: 503.
- **Emulator tokens:** not accepted by application code. Emulator behaviour was not stated on the page read: UNKNOWN.
- **Responses:** 401 with `WWW-Authenticate: Bearer` (RFC 6750 §3) and one fixed message. Tokens only in the header, never in a URL (RFC 6750 §5.3).

### AD-3 Immutable verified identity
- A frozen object: `uid`, `auth_time`, `issued_at`, `expires_at`. No email or other claims.
- Created only by the verifier; passed as an argument from the handler. Agent nodes receive no identity object and make no authorization decision.
- `_profile_from_request` receives it. `user_profile.user_id` is always `identity.uid`; the three-way fallback is removed.

### AD-4 Request contract

| Input | Behaviour | Basis |
|---|---|---|
| Body `user_id` absent or null | Verified UID used | OD-R9 |
| Equal | Accepted | OD-R9 |
| Different | 403, no state access | OD-R9 |
| Empty string | Treated as different: 403 | PROPOSED, AUTH-OD-10 |
| `session_state.user_profile.user_id` / `session_id` | Ignored and overwritten | PROPOSED, AUTH-OD-10 |
| `session_id` not a UUID | 422 | PROPOSED |
| `user_input` length, total body size | 422 / 413, with the size limit applied before routing (AF-09) | PROPOSED limits from SEC-01 §3 (4,000 characters, 64 KB) |
| Order | 401/503, then 422, 403, 404, 409, then stream. Malformed JSON is parsed by FastAPI before dependencies, so 422 may precede 401 for it; no state is touched | VERIFIED framework order |

### AD-5 Composite-key session registry (recommended ownership model)
- Records keyed by **(owner_uid, session_id)**, holding a random internal `thread_id` and a lifecycle status. Full comparison with Options A and B: `SESSION_OWNERSHIP_AND_CHECKPOINTER_DESIGN.md` §2.
- `POST /sessions` creates a server-generated session id. Unknown, foreign and deleted sessions give one identical 404.
- **Why:** lookups cannot return another user's record because the UID is part of the key; there is no first-creation race between users; and one authoritative record supports deletion. It is not claimed to be the only safe design.

### AD-6 Internal thread id
- `uuid4`, generated by the registry, unique, never accepted from or returned to the client, never logged in clear.

### AD-7 Authorize before streaming (the lock step arrives with Wave 3)
- Verification, mismatch, ownership and lock acquisition finish before `StreamingResponse` is constructed. No `yield` dependency is used for the lock, because its teardown relative to streaming depends on the framework version.
- The generator receives a resolved handle, never `request.session_id`.

### AD-8 Concurrency is separate from authorization
- One active request per internal thread. Second request: 409, nothing written. Design: session document §6. AUTH-OD-11.

### AD-9 Data lifecycle
- Tombstone, then checkpoints, then registry, then Firestore, then the Auth user. `ACCOUNT_DELETION_AND_DATA_LIFECYCLE.md`. AUTH-OD-12.

### AD-10 Observability without identifiers
- Logs and reports use a keyed hash of the internal thread id and UID. No tokens, session ids, or user text. Audit events for denied and lifecycle operations. Identity fields removed from prompts (AUTH-OD-19).

## 5. Error contract (PROPOSED)

| Status | When | Body |
|---|---|---|
| 401 | Missing, malformed, expired, invalid, (if adopted) revoked token | "Sign in again to continue." |
| 403 | Body `user_id` differs | "This request does not match your account." |
| 404 | Unknown, foreign or deleted session | "This planning session was not found." |
| 409 | Session busy, or deletion in progress for the caller's own account | "This plan is already being updated." |
| 413 / 422 | Limits or malformed input | Fixed text; no echo of values |
| 503 | Verifier keys or registry unavailable; service not ready | "The service is temporarily unavailable." |

Inside an authorized stream, R3 and profile messages stay SSE error events, as today.

## 6. Storage and deployment neutrality

| | In-process memory | PostgreSQL (same database as the checkpointer) | Firestore |
|---|---|---|---|
| Transactions | Single event loop | Full | "Transactions never partially apply writes" (DOCUMENTED) |
| Atomic with the checkpointer | Same process; not transactional | Same database, but the saver uses its own autocommit pool (`server.py:46-57`, VERIFIED): **not atomic** | No: different systems |
| Ownership query | Dictionary | Index | Query |
| Concurrent access | One process | Yes | Yes |
| Trust | Server only | Server only | Needs server credentials and a server-only collection; the present user paths are client-writable (AF-21) |
| Restart | Lost with `MemorySaver` (consistent pair) | Kept with `AsyncPostgresSaver` (consistent pair) | Kept while `MemorySaver` is lost (inconsistent pair) |
| Deployment needs | None | PostgreSQL approval, DDL review | Service account, client library (not installed: VERIFIED) |
| Tests | Offline | Disposable database | Emulator |
| Migration | None | New table | New collection and rules |

- **Recommended:** one `SessionRegistry` interface; the **in-memory** implementation first, paired with `MemorySaver`; the **PostgreSQL** implementation when that deployment is approved. Firestore is not recommended. AUTH-OD-06.
- **Pairing rule:** the registry type follows the saver actually in use, including the development fallback (`server.py:68-75`). A durable saver with a memory registry is refused at startup.
- **Unavoidable dependencies on later decisions:** durable sessions and restart survival; more than one worker (registry and lock must be shared); Admin credentials (revocation, server-run deletion); outbound HTTPS for keys; TLS and network exposure; log retention location.

## 7. Integrity of existing behaviour
- R3 (free text holds; no unknown-option fallback), S1, finalization guards, old-session reapproval, recovery, budget and evidence rules are **not modified**. They run after authorization, on the same functions.
- **Intended visible changes:** unknown sessions get 404 on every path (free text no longer starts a run on an unknown id; redo no longer returns the S1 text for an unregistered session). S1 still applies to a registered session with no checkpoint. AUTH-OD-07.

## 8. Unresolved owner decisions
All 22 are in `AUTH_OWNER_DECISION_REGISTER.md`. P0 work cannot start before AUTH-OD-01, 02, 04, 05, 07, 08, 10, 14, 17 and 21.

## 9. Sources
- [D1] https://firebase.google.com/docs/auth/admin/verify-id-tokens; [D2] https://firebase.google.com/docs/auth/admin/manage-sessions; [D3] https://google-auth.readthedocs.io/en/latest/reference/google.oauth2.id_token.html
- [L1] https://docs.langchain.com/oss/python/langgraph/persistence and https://docs.langchain.com/oss/python/langgraph/checkpointers.md
- https://firebase.google.com/docs/firestore/manage-data/transactions; https://www.rfc-editor.org/rfc/rfc6750
