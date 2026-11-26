# WS-01D Phase 0: controlled persistence and recovery verification readiness

Date: 2026-11-21. Read-only preflight.
- No service was started, stopped or reconfigured.
- No Firebase, Firestore, PostgreSQL or checkpoint data was accessed.
- `.env` and `frontend/.env.local` were not opened.
- No test was run.
- **U1-U5 were not started.**

**No authentication option is selected:** OD-R4 remains UNDECIDED.

Statuses used: **READY_FOR_OWNER_APPROVAL**, **BLOCKED**, **NOT_ASSESSED**, **NOT_REQUIRED**. None of them means a check was executed or passed.

## 1. Environment and backup integrity
| Item | Observation |
|---|---|
| Branch / HEAD | `overhaul/2026-11` / `045948d58f3f1e7f8ed00691c3f33bd38402a20e` (as expected) |
| Git | 0 staged, 61 modified, 246 untracked before this report |
| WS-01 document hashes | All match the values recorded at the end of WS-01C (corrections `42d7246b…`, WS-01B record `224e1601…`, WS-01C `f701a392…`, the five originals and the review unchanged, `docs/gap-register.md` `8d1688bd…`) |
| Primary backup `backup/gowellmy-preserve-20261121` | Exists; `MANIFEST.sha256` 517/517 OK; not modified |
| Addendum `backup/gowellmy-eval-addendum-20261121` | Exists; 4/4 OK; not modified |
| **Not in any backup** | The 10 WS-01 documents in this folder (and this report), plus the WS-01B version of `docs/gap-register.md` (the backup holds the earlier version). Repo-root `1` and `c` are in the backup's `quarantine/`; the full-run JSON is in the addendum |
| Resources | 2.35 GB free RAM; C: and E: more than 165 GB free |
| Listeners | :5432 PostgreSQL service (PID 11708; **off-limits**); :8080 an unrelated `java.exe` (PID 10172, running since 2026-11-11, command line does not mention Firebase or an emulator; **not touched**). Free: :3000, :3001, :8000, :8001, :55432, :9099, :4000 |

## 2. U1-U6 readiness matrix
| ID | Check (from WS-01C §9) | Status | Main reason |
|---|---|---|---|
| U1 | Contents of the synthetic demo account's Firestore session documents | **BLOCKED** | The synthetic account cannot be confidently identified from repository evidence (credentials come only from environment variables), and no read-only inspection method is configured (§3.1) |
| U2 | Browser refresh during a HITL pause | **READY_FOR_OWNER_APPROVAL** (with prerequisites A-1, A-2, A-6) | B3 infrastructure exists (Playwright, cached browsers, demo-mode backend). The run writes **new** synthetic session documents to the demo project, and it needs a RAM gate and a new test procedure (§3.2) |
| U3 | Backend restart under MemorySaver | **READY_FOR_OWNER_APPROVAL** | An isolated demo-mode backend on 127.0.0.1:8001, driven over HTTP, without Firebase or a frontend (§3.3) |
| U4 | Backend restart under PostgreSQL | **BLOCKED** | No disposable PostgreSQL database is available now (nothing on :55432; `GOCARE_TEST_POSTGRES_URI` not set). The installed service is off-limits (§3.4) |
| U5 | Residual checkpoint data after account deletion | **BLOCKED** | Isolation cannot be guaranteed: `deleteAccount` runs in the frontend against the real demo Firebase project, and the frontend has no emulator wiring (§3.5) |
| U6 | Whether `handleAgentResponse` was ever reachable | **NOT_REQUIRED** | Resolved statically in WS-01C (git history) |

## 3. Evidence, resources and isolation per check

### 3.1 U1: BLOCKED
**Evidence:**
- **The account is identified only by environment variables.** B3 takes credentials only from `GOWELL_E2E_EMAIL` and `GOWELL_E2E_PASSWORD` (`e2e/test_b3_demo_journey.py:20, 27-28`), and the docstring calls it "the synthetic test account" of `gowell-my-demo` (`:8-10`). The repository holds no email or uid.
- **The "synthetic only" basis is the owner's report**, not repository evidence. `docs/progress/b2-firebase-ownership-rules.md` says "one synthetic account", and its cloud evidence is owner-reported and not stored in the repository.
- **Older documents may hold plan data.** Pre-November frontend code wrote chat and plan data to session documents (WS-01C §2, git `1274d09`), so documents from that era could contain earlier, non-synthetic test content. UNKNOWN.
- **No read-only tooling is configured:**
  - no Admin SDK credentials or service-account files in the repository (name search: none);
  - no `firebase.json` or `.firebaserc`;
  - no read script.

  The Firebase CLI and Java are installed, but CLI login state was not checked (it would contact Firebase).
- **Minimum permission for U1:** read-only on `artifacts/{appId}/users/{synthetic uid}/sessions/*` only.
  - (a) The owner reads in the Firebase console, or
  - (b) a client signed in as the synthetic user reads, which the rules allow for the owner path only (`firestore.rules:21-25`).

  No admin credential is needed.

**Unblock conditions:** approval items A-1 and A-3 (§6).

### 3.2 U2: READY_FOR_OWNER_APPROVAL (prerequisites A-1, A-2, A-6)
**Evidence:**
- **Infrastructure:** `e2e/test_b3_demo_journey.py` (Playwright, Python), with frontend `http://127.0.0.1:3000` and backend `http://127.0.0.1:8000` (overridable, `:47-48`), and scenario `gocare-demo-jakarta-kl-knee-v1` (`:49`).
- **Its safeguards:**
  - requires `/health` to report `demo_mode=true` and the expected scenario, otherwise it skips (`:14-15`);
  - blocks every host except the local app and the Firebase Auth, Firestore and Fonts hosts (`:18`, `:70`).
- **Tooling:** Playwright is installed in the **global** Python (not in `.venv`); Chromium and Firefox browsers are cached.
- **Avoiding existing documents:**
  - A fresh browser context has no `lastActiveSessionId_{uid}` in localStorage, so after sign-in the app auto-starts a **new** session (`SessionContext.tsx:621-629`, `:648-653`) and does not load an existing one.
  - The history page (which lists existing documents) need not be opened.
  - **But the run writes:** a new session document (`startNewPlan` `setDoc`, `:453`), and B3 also writes the profile (`:22-23` of the test file).
- **No refresh test exists.** B3 stops at the logistics pause (GAP-B3-1) and has no refresh step. U2 needs either an owner-run manual procedure or a new Playwright script, which would be new test code (approval A-6).
- **RAM:** frontend dev server, browser and backend together are heavy; 2.35 GB free now.

**Isolation boundaries:**
- synthetic account only;
- demo-mode backend only (scripted agents; no AI provider);
- no history page;
- no account deletion;
- no backend restart during U2.

**Residual risk:** new synthetic documents remain in the demo project, unless the owner deletes them (a write).

### 3.3 U3: READY_FOR_OWNER_APPROVAL
**Evidence:**
- **Configuration controls:**
  - MemorySaver is used when `POSTGRES_URI` is empty (`graph/server.py:64-75`).
  - Process environment variables win over `.env` (`env.py:31`, `override=False`), so setting `POSTGRES_URI=""` in the launch environment prevents any `.env` value from being used, without opening `.env`.
  - Demo mode: `GOCARE_DEMO_MODE` (`config.py:43-49`). `assert_demo_ready` refuses production and builds the four scripted agents at startup (`demo/scripted_agents.py:99-102`; `main.py:65-68`).
  - Run reports off: `GOCARE_RUN_REPORTS=0` (`callbacks.py:34-38`). Environment: `GOCARE_ENV=dev` (`env.py:49`).
- **Separate port:** :8001 is free. The existing :8000 is free too (no backend running), so no existing process is affected. A plain HTTP client (`httpx` 0.28.1 in `.venv`) drives `/chat/stream`; no frontend, no Firebase.
- **Restart:** stop and start **that** process only.
- **Not fully isolated:**
  - the logger always writes a new file under the repository's `log/` (git-ignored; `logger/__init__.py:11-28`), and this cannot be redirected without a code change;
  - `.env` is still loaded for other variables (not read by this assessment).
- **Network:** E-5A showed the demo workflow completes with outbound network blocked (`docs/progress/e5-demo-mode-offline-workflow.md:16-18`). Whether a **live** demo process attempts any outbound call is UNKNOWN.

**Isolation boundaries:**
- one new process on 127.0.0.1:8001;
- MemorySaver;
- synthetic scenario and session ids generated for the test;
- no Firebase;
- no PostgreSQL.

### 3.4 U4: BLOCKED
**Evidence:**
- No listener on :55432.
- `GOCARE_TEST_POSTGRES_URI` is not set.
- The 18 Nov disposable cluster (initdb, trust authentication, `listen_addresses=127.0.0.1`, port 55432, database `gocare_disposable_test`) was **stopped at the end of Phase 0** (`docs/progress/wave0-phase0-status-2026-11-18.md:7-12, 22`).
- The Windows service on :5432 must not be used.

**Unblock:** approval A-4 (§6).

### 3.5 U5: BLOCKED
**Evidence:**
- `deleteAccount` (`SessionContext.tsx:578-602`) deletes the Firestore documents and the **Firebase user** in the real `gowell-my-demo` project. Running it with the B3 synthetic account would **destroy the account B3 depends on**.
- The application has no Auth or Firestore emulator wiring. Only the rules test uses `connectFirestoreEmulator` (`frontend/test/rules/firestore-rules.test.mjs:35-67`), so an emulator-backed run needs a code change, which is prohibited.
- No disposable second account is authorised.
- The backend half (checkpoints are not cleaned up because no backend call exists) is already established statically (WS-01C §7). A runtime check would add evidence only about the residual data itself.

**Unblock options** (owner choice; both need approval): A-5.

## 4. Required resources
| Check | Processes | Ports | Data written | Tools present |
|---|---|---|---|---|
| U1 | none (console) or one signed-in client | — | none (read only) | browser / Firebase console |
| U2 | Next.js dev server, demo backend, Playwright browser | 3000, 8000 (B3 defaults; overridable) | demo-project Firestore: new synthetic session and profile; repository `log/` | Playwright (global Python), cached browsers, `node`, `npx` |
| U3 | one demo backend | 8001 | repository `log/` only | `.venv` (uvicorn 0.38.0, httpx 0.28.1) |
| U4 | disposable PostgreSQL cluster (scratch folder), test process | 55432 | disposable database only | installed PostgreSQL 18 binaries (`initdb`, `pg_ctl`) |
| U5 | — | — | — | blocked |

## 5. Risks and unresolved assumptions
| ID | Risk / assumption |
|---|---|
| R-1 | The "synthetic only" status of the demo account rests on the owner's report (B2). If wrong, U1 and U2 touch real data |
| R-2 | Pre-November code wrote chat and plan data to Firestore. U1 may surface earlier content; it must be read in place, not copied out |
| R-3 | Live demo-mode outbound network behaviour is UNKNOWN (E-5A proved only that the workflow runs with network blocked) |
| R-4 | U2 and U3 add files to the repository's `log/` (git-ignored, outside every backup); no log-directory override exists |
| R-5 | RAM: 2.35 GB free. U2 (dev server, browser, backend) may exceed the available memory. U3 alone is light |
| R-6 | The unrelated `java.exe` on :8080 is unidentified. Any future emulator use must avoid :8080 |
| R-7 | The WS-01 documents and the current `docs/gap-register.md` are not in any backup |
| R-8 | U2 leaves synthetic documents in the demo project unless cleaned up (a write) |

## 6. Approval requests (nothing below has been done)
| ID | Request | For |
|---|---|---|
| A-0 | Supplementary backup of the 10 WS-01 documents, this report and the current `docs/gap-register.md` to a new folder outside the repository (as for the evaluation addendum) | R-7; before any U-check |
| A-1 | Owner confirmation that the `gowell-my-demo` account used by B3 is synthetic, that the project holds no real user data, and the uid to which reads and writes are limited | U1, U2 |
| A-2 | Approval to write new synthetic documents (session and profile) to the demo project during U2, and a decision on cleaning them up afterwards | U2 |
| A-3 | Approval of a read-only U1 inspection by method (a) owner-run Firebase console, or (b) a client signed in as the synthetic user, limited to that uid's `sessions` path; results recorded as field names and counts, no content copied | U1 |
| A-4 | Approval to re-create a disposable PostgreSQL cluster per the 18 Nov recipe (scratch folder, 127.0.0.1:55432, never :5432), set `GOCARE_TEST_POSTGRES_URI` for the test process only, run the DB-01 opt-in tests (test execution), then stop the cluster | U4 |
| A-5 | Choose one: (a) a **second, disposable** synthetic account created for one-time deletion in the demo project; or (b) test-only emulator wiring for the frontend (a code change, separately authorised). Otherwise U5 stays BLOCKED | U5 |
| A-6 | Approval for U2 and U3 procedures: start, stop and restart only the processes launched for the check (U3: one demo backend on 127.0.0.1:8001; U2: dev server and demo backend on 3000/8000 or overridden ports). For U2, either an owner-run manual procedure or a new Playwright script in the scratch folder (outside the repository) | U2, U3 |

## 7. Proposed execution sequence (after approval; each step stops on any deviation)
1. **A-0** supplementary backup and its manifest verification.
2. **U3** (lowest risk):
   1. Start the demo backend on 127.0.0.1:8001 with `GOCARE_DEMO_MODE=on`, `POSTGRES_URI=""`, `GOCARE_RUN_REPORTS=0`, `GOCARE_ENV=dev`.
   2. Check that `/health` reports `demo_mode=true` and the expected scenario.
   3. Drive one synthetic session to the travel pause over HTTP.
   4. Stop and restart that process.
   5. Send free text, then select, then redo on the same session id.
   6. Record each response against WS-01C §6 predictions (expected: a new run; "Nothing is waiting…"; `SESSION_NOT_FOUND`).
   7. Stop the process.
3. **U2**, only if A-1, A-2 and A-6 are granted and at least 3 GB RAM is free:
   1. Start the backend (demo) and the frontend dev server.
   2. Sign in as the synthetic account in a fresh browser context.
   3. Reach each pause, then refresh.
   4. Record what the UI shows and what the next request returns.
   5. Stop both processes.
   6. Apply the A-2 clean-up decision.
4. **U1**, only if A-1 and A-3 are granted: read-only inspection; record field names and counts only.
5. **U4**, only if A-4 is granted: disposable cluster → DB-01 opt-in tests → stop the cluster → record results (skips reported as skips).
6. **U5**, only if A-5 is granted: a design-specific procedure, to be written then.
7. A WS-01D results report; no remediation; OD-R4 stays UNDECIDED.
