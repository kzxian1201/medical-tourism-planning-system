# WS-01C persistence evidence assessment (read-only)

Date: 2026-11-21. Branch `overhaul/2026-11`, HEAD `045948d`.

**Scope:** static source reading only.
- No Firestore, Firebase, PostgreSQL or checkpoint contents were accessed.
- No service was started.
- No test was run.

**No architecture option is selected:** OD-R4 remains UNDECIDED.

Labels:
- **VERIFIED** = read in the current source at the cited lines;
- **NOT FOUND** = absent after the search defined in §1;
- **UNKNOWN** = needs runtime or external evidence;
- **PROPOSED** = not implemented.

## 1. Search definitions (basis for every NOT FOUND)
| ID | Search | Scope | Result |
|---|---|---|---|
| S1 | Modules importing Firestore: `firebase/firestore`, `firebase-admin`, `firestore` | `frontend/`, `ai_service/`, `e2e/`, `scripts/` (`.ts`, `.tsx`, `.js`, `.mjs`, `.py`); excluding `node_modules`, `.next`, `__pycache__`, unit-test folders | `frontend/contexts/SessionContext.tsx`; `frontend/pages/profile/index.tsx` (imports `deleteField` only, `:12`, used for profile fields `:194-197`); `e2e/test_b3_demo_journey.py` (allow-lists Firestore hosts, `:70`, `:81`; no writes found) |
| S2 | Firestore API calls: `setDoc`, `updateDoc`, `addDoc`, `deleteDoc`, `runTransaction`, `transaction.set/update/get/delete`, `getDoc`, `getDocs`, `onSnapshot`, `writeBatch`, `deleteField` | `SessionContext.tsx` | the call sites listed in §2 |
| S3 | References to `handleAgentResponse`, `updateSessionState`, `deleteSession`, `startNewPlan`, `loadPlan`, `fetchUserPlans`, and to `useContext(SessionContext)` | `frontend/` (same exclusions, plus `frontend/test/`) | §2-§3. `handleAgentResponse`: only its definition (`:277`) and the context value (`:688`, `:693`) |
| S4 | Backend Firestore or Firebase use | `ai_service/` non-test code | **NOT FOUND**: the backend never reads or writes Firestore |
| S5 | Backend checkpoint deletion or listing: `delete_thread`, `adelete_thread`, `alist`, `get_state_history` | `ai_service/main.py`, `ai_service/src/agentic/graph/` | **NOT FOUND** |

**Limits:**
- Static search cannot see dynamically built property names, code outside this tree, earlier deployed versions, or other clients.
- Every "no writer" statement below is limited to the current tree.

## 2. Firestore write-path inventory (session documents `artifacts/{appId}/users/{uid}/sessions/{sessionId}`)
| # | Function | Operation | Lines | Reachable from UI? | Writes | Status |
|---|---|---|---|---|---|---|
| W1 | `startNewPlan` | `setDoc(sessionDocRef, initialState)` (full overwrite) | `SessionContext.tsx:420-466`, write `:453` | Yes: auto-start effect (`:648-653`), `/plan` page (`pages/plan/index.tsx:62`), history page (`history.tsx:84`) | `getInitialSessionState(uid, profile)` (`:117-159`: empty medical, travel and logistics fields, `final_report: null`) plus `sessionId`, `chat_history: [greeting]`, `timestamp` | VERIFIED |
| W2 | `handleAgentResponse` | `runTransaction` → `transaction.set(…, {merge: true})` (append to `chat_history`, merge `updated_session_state`) | `:277-395`, write `:351-376` | **No caller found** (S3) | — | VERIFIED definition; active path **NOT FOUND** |
| W3 | `deleteSession` | `deleteDoc` | `:185-202`, delete `:196` | Yes: history page (`history.tsx:71`) | removes one document | VERIFIED |
| W4 | `deleteAccount` | `deleteDoc` for each session, then the profile | `:578-602`, `:587-590` | Yes: profile page (context member `deleteAccount`, `profile/index.tsx:35`) | removes all session documents and the profile | VERIFIED |

**Not Firestore writes:**
- `updateSessionState` (`:179-183`) changes **React state only** (`setSessionState`).
- Its only external caller is the chat hook: `updateSessionState({ final_report: parsed.data })` on a `result` event (`hooks/useMedicalAgent.ts:93`). VERIFIED.

**Consequence (static, current tree):**
- No reachable code path writes the conversation, the pause options or `final_report` to a session document after W1.
- Whether existing Firestore documents contain such data (written by earlier code or other clients) is **UNKNOWN**: not inspected.
- **Git history (read-only, U6):** in the first commit `1274d09` (2025-10-21, JavaScript frontend), `handleAgentResponse` **was called** from `frontend/pages/plan/index.js:45, 50` and from `startNewPlan` (`frontend/contexts/SessionContext.js:470`). From `8c39020` (2026-11-01 snapshot) onward, no caller exists outside `SessionContext`. **VERIFIED** (`git log -S handleAgentResponse`; `git grep` per commit). So session documents created by the earlier frontend may contain chat and plan data. Whether any such documents exist in the demo project is still UNKNOWN (U1).

## 3. Firestore reads and listeners
| # | Function | Lines | Behaviour | Status |
|---|---|---|---|---|
| R1 | `loadPlan` | `:397-418` | `getDoc`; if the document exists, replaces React `sessionState` with its data and stores `lastActiveSessionId_{uid}` | VERIFIED |
| R2 | Auth listener restore | `:621-629` | On sign-in or reload: `lastActiveSessionId_{uid}` from localStorage → `loadPlan`; on failure, clears it | VERIFIED |
| R3 | `fetchUserPlans` | `:468-483` | `getDocs` (ordered query) of the user's sessions for the history page | VERIFIED |
| R4 | Session listener | `:655-685` | `onSnapshot` on the active document; merges remote data into React state only if the remote `timestamp` is newer and no save is in progress (`:669-676`) | VERIFIED (read only) |
| R5 | History card | `components/displays/HistoricalPlanCard.tsx:15-16` | Renders `plan.final_report` from the saved document (the comment says "The plan itself sits under final_report on the saved session document") | VERIFIED expectation; no reachable writer sets `final_report` (§2) |

## 4. Frontend plan-state synchronisation
| Data | Held in | Persisted? | Evidence |
|---|---|---|---|
| Chat messages shown on `/plan` | `useMedicalAgent` `messages` (`useState`, `hooks/useMedicalAgent.ts:21`); rendered by `ChatHistory messages={messages}` (`pages/plan/index.tsx:77-78`) | **No** write found; lost on reload | VERIFIED (static) |
| Pending pause (options to choose) | `interruptData` (`useMedicalAgent.ts:25`, set `:83`) | **No** write found | VERIFIED |
| Finalised plan | `sessionState.final_report` via `updateSessionState` (`:93`); rendered `pages/plan/index.tsx:55-60` | **No** Firestore write found (W2 unreachable) | VERIFIED |
| Session id | React state; `localStorage lastActiveSessionId_{uid}` (`:456`, `:408`); Firestore document id | Yes (localStorage, Firestore id) | VERIFIED |
| Profile | Firestore `profile/public` (`:485-552`) | Yes | VERIFIED |

## 5. Backend graph invocation and checkpoint writes
| Step | Evidence | Behaviour | Status |
|---|---|---|---|
| Thread key | `ai_service/main.py:718` | `thread_id = request.session_id` | VERIFIED |
| Checkpointer selection | `graph/server.py:59-75`; `config.py:158, 342` | `AsyncPostgresSaver` when `POSTGRES_URI` is set and the driver is installed; otherwise `MemorySaver` (`checkpointing.py:49-50`). Outside production, a PostgreSQL failure falls back to memory (`server.py:68-72`). Production requires PostgreSQL (`checkpointing.py:57-66`) | VERIFIED |
| HITL pauses | `graph/graph.py:436-449` | Compiled with `interrupt_before=["travel_dept", "logistics_dept", "finalize"]` when a checkpointer is present. The paused state is held in the checkpoint | VERIFIED |
| Checkpoint writes | `main.py:727` (`astream_events`), `:480, 507, 530, 552, 571` (`aupdate_state`) | Each run and each choice writes checkpoints for the thread (LangGraph semantics); `_closing_event` reads the final snapshot (`:682-700`) | VERIFIED call sites; storage-level row contents UNKNOWN (not inspected) |
| Resume | `main.py:650-679` | select or redo → `aupdate_state`, then `astream_events(None)`; free text while paused → HOLD (re-sends the paused payload, writes nothing) | VERIFIED |
| Deletion / listing | S5 | none | NOT FOUND |
| Backend read endpoint for restore | `main.py:103, 711` (only `/health` and `/chat/stream`) | There is no endpoint that returns a session's state without sending input | VERIFIED |

## 6. Restoration after refresh or restart (static reasoning; runtime UNKNOWN)
| Scenario | What the code does | What is not known |
|---|---|---|
| Browser refresh (backend still running) | R2 reloads the Firestore document (W1 content). `messages`, `interruptData` and `final_report` start empty. The session id is kept, so the next request reaches the same backend thread. Free text while that thread is paused returns HOLD with the paused payload (`main.py:663-673`, `:682-700`), so the options can re-appear only after the user sends something | Whether the UI handles this as a usable recovery; not run (INFERRED from code) |
| Backend restart, `MemorySaver` | All checkpoints are lost (process memory). The frontend still holds the session id. A redo then gets `SESSION_NOT_FOUND` (`main.py:455-459`); a select gets "Nothing is waiting…" (`:501-502`); free text starts a **new** run on the same id (`:675-679`) | User-visible effect not run |
| Backend restart, PostgreSQL | Checkpoints persist, so pause and resume continue after a restart. This was validated on a disposable database on 2026-11-18 (DB-01; `docs/progress/wave0-phase0-status-2026-11-18.md`; `test_db01_postgres_process_restart.py`, which is skipped without the opt-in) | Not re-run in WS-01C. Production configuration UNKNOWN |
| History page → open a plan | R1 loads the Firestore document (greeting and initial fields only, per §2); then the same backend thread is used by id | Whether old Firestore documents carry `final_report` from earlier code: UNKNOWN |

## 7. Architecture consequences (assessment only; no option selected)
| Question | Finding | Status |
|---|---|---|
| Is Firestore metadata storage, plan storage, or both? | In the current tree's reachable code it is **session metadata** (id, initial profile snapshot, greeting, timestamps) **plus a plan-storage design that is not wired**: W2 and R5 expect plan data, but no reachable writer provides it. "Plan storage" is not established | VERIFIED (static); stored contents UNKNOWN |
| Are LangGraph checkpoints authoritative workflow state? | Yes for workflow execution: every decision, pause and resume reads and writes the checkpoint keyed by the session id (§5). Whether they are the *only* copy of plan content is **not established** (C-15 scope; §2 limits) | VERIFIED (workflow); exclusivity UNKNOWN |
| MemorySaver after restart | Workflow state is lost; the frontend has no backend state to restore | VERIFIED (code); UI effect INFERRED |
| PostgreSQL | Workflow state survives restart (DB-01, disposable database) | VERIFIED historically (18 Nov); production UNKNOWN |
| Does frontend restoration depend on Firestore or on backend checkpoints? | Session id and initial fields: on Firestore (R1, R2). Pause options and the plan: **neither is restored automatically**; they re-appear only through a new backend request on the same id. There is no backend read endpoint | VERIFIED (static) |
| Does account deletion leave residual backend state? | Yes: W4 removes Firestore documents and the Firebase user; no backend call exists (S4, S5). Checkpoints remain until restart (memory) or indefinitely (PostgreSQL). See GAP-DEL-1 | VERIFIED (code); existing rows UNKNOWN |
| Migration risk if thread-id construction changes | Every existing checkpoint is keyed by the bare session id (`main.py:718`), as are the Wave-0 ledger tables (`0001_create_retry_ledger.sql:10, 14`; not applied). A new key (e.g. owner-prefixed) makes existing threads unreachable but **not deleted** (residual data, GAP-DEL-1). The frontend keeps using the bare id from Firestore and localStorage, so either the backend derives the key or both sides change. Run-report names would change (64-character truncation, `callbacks.py:222`) | VERIFIED (code); impact sizing UNKNOWN (no data inspected) |

## 8. Roadmap dependency discrepancy (not edited)
- **File:** `docs/execution/2026-11-20/comprehensive-improvement/MASTER_ENGINEERING_ROADMAP_V2.md` (sha `7f4cd1a2…`).
- **Line 56 (row 8):** `| 8 | SEC-01 identity + owner-keyed threads | P0 for production / P2 for demo | prod change | OWNER DECISION | Firebase Admin | AE-17 PASS |` (columns: # | Item | Pri | Class | Bucket | **Depends on** | Acceptance).

| Discrepancy | Evidence | Proposed wording (for later owner approval) |
|---|---|---|
| "Depends on: Firebase Admin" names one library. The verification library is undecided: `google-auth` `verify_firebase_token` (installed 2.62.0, unpinned) or `firebase-admin` (not installed) | `docs/security/sec-01-implementation-plan.md:18, 81`; OD-R10 (revocation) is linked to this choice | Depends on: "Firebase ID-token verification library (UNDECIDED: `google-auth` or `firebase-admin`; see SEC-01 plan §6, OD-R10)" |
| The item title "SEC-01 identity + owner-keyed threads" presupposes Option A (owner-keyed threads). OD-R4 is UNDECIDED | `AUTH_SESSION_REMEDIATION_OPTIONS.md`; `WS01_ASSESSMENT_CORRECTIONS.md` §6 | Item: "SEC-01 backend identity verification + session ownership enforcement (architecture UNDECIDED, OD-R4)" |

## 9. Unknowns requiring controlled runtime verification (PROPOSED; not performed)
| ID | Unknown | Proposed controlled check (owner approval needed) |
|---|---|---|
| U1 | Do existing Firestore session documents contain chat, pause or `final_report` data (from earlier code or other clients)? | Owner-run read of the **synthetic** demo account's session documents in the Firebase console or emulator; no real user data |
| U2 | User-visible behaviour after a browser refresh mid-pause | Demo-mode run (synthetic scenario) with refresh at each pause; record what the UI shows and what the next request returns |
| U3 | Behaviour after a backend restart under MemorySaver | Demo-mode run, restart the backend mid-pause, then send free text, select and redo; compare with §6 |
| U4 | PostgreSQL restart behaviour in the current tree | Re-run the DB-01 opt-in tests on a **disposable** database only (as AE-14) |
| U5 | Residual checkpoint data after account deletion | On a disposable database or MemorySaver with a synthetic account: delete the account, then inspect through the checkpointer API |
| U6 | Whether `handleAgentResponse` was ever reachable | **Resolved statically in WS-01C:** reachable in `1274d09` (2025-10-21), unreachable from `8c39020` (2026-11-01) onward (§2). Which build was deployed or used with the demo Firebase project remains UNKNOWN |
