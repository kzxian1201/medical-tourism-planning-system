# 06 — Security, Privacy and Persistence

**Scope:** a code and evidence review, plus the local offline tests (`02`) and the local real-HTTP checks (`03` §2). No penetration testing, external-service testing or database mutation was done.

## 1. Authentication and authorisation

| Control | Implementation | Evidence | Status |
|---|---|---|---|
| Identity validation | Firebase ID token verified server-side (`auth/firebase_verifier.py`); one `Authorization: Bearer` header only (`auth/dependency.py`); 401 / 503 with fixed messages | `test_auth_*`; real HTTP 401 today | **PASS** (offline + local HTTP) |
| No auth-off switch; emulator and credential variables refused | `auth/settings.py` | `test_auth_settings.py` | **PASS** |
| Session ownership | Registry keyed by (uid, session id); foreign = unknown → 404 | `test_session_ownership.py`, `test_thread_isolation.py` | **PASS** |
| Body identity can't override the token | `user_id` ≠ verified uid → **403**; identity fields are rewritten from the token (`main.py:927-953`) | `test_auth_api.py` | **PASS** |
| API access control | One public route (`/health`), and it exposes no configuration values | `test_route_inventory.py` | **PASS** |
| Firestore data ownership | `firestore.rules` per-uid | Emulator tests **not run** today (owner-reported earlier) | **PARTIAL** |
| Privilege boundaries | There are no roles or admin APIs. Production refuses demo mode and synthetic evidence. | `test_e5_demo_mode.py`, ISO1–3 | **PASS** |
| CORS | Default allow-list is the localhost:3000 origins, with credentials; overridden by `CORS_ORIGINS` | Observed today (fails closed for other origins) | **PASS** (must be set per deployment) |

## 2. Prompt injection and untrusted content

| Concern | Current state | Status |
|---|---|---|
| Retrieved or tool content treated as instructions | The planners use structured output. Deterministic code (not the model) decides budget, recovery, valid choices and finalization, so a manipulated model output **can't** bypass approval or the evidence gates. The prompts contain **no explicit instruction** to treat retrieved or user text as data (`prompt/*.txt`: no "untrusted"/"injection" guidance; PG-37). | **PARTIAL**: structural mitigation; prompt-level mitigation missing |
| User input bypassing business rules | Free text never resumes a pause; unknown choices are refused; banned words are refused before any model call | **PASS** (DRY L04, L09, L10) |
| Model susceptibility to injection | L10 ran with a **scripted** agent | **NOT TESTED** (live) |
| Unsafe or unsupported requests | Banned and unrecognised requests are refused deterministically, with 0 model calls | **PASS** |

## 3. Sensitive data and privacy

| Topic | Finding | Status |
|---|---|---|
| Health data collected | Profile: medical purpose, medical history, allergies, dietary and accessibility needs, budget, trip and treatment dates, stored in Firestore under the user's uid | Collected |
| Data minimisation | The backend receives the profile with each request and keeps it in the in-memory checkpoint. Run reports are **metadata-only** by design (`decision_trace.py`: no health details; R-2 removed model-written ids) | **PARTIAL** |
| **Consent mechanism** | The Privacy Policy says data is collected "with your explicit consent" (`privacy-policy.tsx:21`). The actual mechanism is one registration checkbox, "I agree to the Privacy Policy and Terms of Service" (`register.tsx:133-141`). It is validated client-side, **not recorded anywhere**, and **not specific to health data**. | **GAP** (`G-P1-06`). The page is now marked "Draft, pending legal review". |
| Privacy disclosures | The Privacy and Terms pages are drafts, not legally reviewed (PG-36) | **GAP** for pilot |
| Data retention | No retention policy is implemented. Backend state is in memory (lost on restart); Firestore data persists until the user deletes it. | **GAP** |
| Account deletion | Frontend `deleteAccount` re-authenticates, then deletes the Firestore sessions, the profile document and the Firebase user (`SessionContext.tsx:487-497`). **Not deleted:** (a) the profile photo uploaded to Firebase Storage at `profile_photos/{uid}` (`SessionContext.tsx:458-464`; no `deleteObject` anywhere; **new finding, `G-P1-07`**); (b) backend planning data (in memory until restart; AE-26 Wave 4 not authorised). | **PARTIAL** |
| Session expiry | Token expiry → 401 "Sign in again to continue." The server sessions have no TTL; they live until restart. | **PARTIAL** |
| Logging and sensitive-data exposure | The stream-failure log records the exception type and code path only, "not the message: it can quote the user's text" (`main.py:955-958`). The KB tool logs the category and entity ids. There is **no general redaction layer**, and third-party library logs were not audited. | **PARTIAL** (README: "logs are not redacted") |
| Secrets in the repository or artefacts | Scanned today's new artefacts for key patterns and e-mail: **0 hits**. `.env` is git-ignored and was not opened. | **PASS** |

## 4. Persistence and recovery

| Layer | Design | Verified | Status |
|---|---|---|---|
| Finished-plan persistence | None: the browser tab only. The UI says "This plan is kept only in this browser tab. It is not saved to your account…" (seen in the recording). | n/a | **GAP** (owner decision D-A0 / P7-OD-04) |
| Session state (LangGraph checkpoints) | Memory by default. `AsyncPostgresSaver` if `POSTGRES_URI` is set and reachable; in dev it **silently falls back** to memory if Postgres fails (`server.py:73`). In production it raises if Postgres isn't configured (`server.py:63`). | Postgres restart tests **skipped** today (15). The last verified run was on 18 Nov with a disposable DB (historical). | **NOT VERIFIED** for the current tree |
| Session registry | Memory, single process (AUTH-OD-06) | By design | **Not durable** |
| Restart behaviour | All sessions and pauses are lost; a stale session id gets 404 | memory-variant tests | As designed |
| Multi-user consistency | Per-session run lock (`session_runs.py`); thread isolation tests | `test_thread_isolation.py`, `test_session_runs.py` | **PASS** (single process) |
| Multi-instance | Not supported: each worker would have its own registry | — | **GAP** (production) |

The code design (Postgres checkpointer, production guard) must not be presented as verified durability.
