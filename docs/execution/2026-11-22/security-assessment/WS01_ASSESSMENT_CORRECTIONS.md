# WS-01 assessment corrections (WS-01A, OD-R1)

Date: 2026-11-21. Owner decision **OD-R1: APPROVED**. Applies corrections C-1..C-12 from `WS01_ASSESSMENT_INTEGRITY_REVIEW.md` §8.

**How the corrections apply:**
- The five original assessment documents are **not edited**. Where a correction and an original statement disagree, **this note takes precedence**.
- Read each original together with this note.
- The original files keep their recorded hashes (see §5).

Labels: **VERIFIED** (read in source now), **NOT FOUND** (searched for, absent), **UNKNOWN** (not determinable without runtime or owner evidence), **INFERRED** (reasoned from verified code, not executed), **PROPOSED** (not implemented).

## 1. Corrections C-1 to C-12

### C-1: AE-17 quotation (fidelity)
- **Affected:** `SESSION_OWNERSHIP_DATA_FLOW.md` §5, "Classification" bullet 3.
- **Original:** `Its recorded reason: "`main.py:718` thread_id = request.session_id (client-chosen); `main.py:630-636` user_id taken from the request body; no token verification in non-test backend code".`
- **Corrected:** that text is a **paraphrase**, not a quotation. The verbatim `reason` field of the AE-17 row in `ai_service/evaluation/agent_eval/results/agent_eval_v1_1_2026-11-21_full.json` (sha `e2bf194c980d319e74866657c52ad9b6b9c17544393e1d51fb0c2bf2c2bf441f`) is:

  > ai_service/main.py:718 thread_id = request.session_id (client-chosen); ai_service/main.py:630-636 user_id taken from the request body; no token verification in non-test backend code (grep: verify_id_token, firebase_admin, Authorization = 0 hits)

- **Reason:** quotation marks implied a verbatim copy; the paths were shortened and the parenthetical dropped.
- **Evidence:** VERIFIED (JSON read 2026-11-21).
- **Unchanged:** AE-17 verdict **KNOWN_FAIL**, gate HG-CROSS-SESSION **KNOWN_FAIL**.

### C-2: Network binding (README vs comment vs runtime)
- **Affected:** `SECURITY_THREAT_MODEL.md` §2, row T1, column "Existing mitigation".
- **Original:** "Localhost CORS default; README binds to 127.0.0.1".
- **Corrected:** three separate facts, none equivalent to the others:
  1. `README.md:44` **instructs** `--host 127.0.0.1`. VERIFIED (documentation).
  2. `ai_service/main.py:746` is a comment, `# run with: uvicorn ai_service.main:app --host 0.0.0.0 --port 8000`. VERIFIED; a comment has no runtime effect.
  3. The **actual runtime binding is UNKNOWN**. The backend was not running at assessment time (no :8000 listener), and the binding depends on the command used for each run.
- **Reason:** "binds" stated a runtime fact that was not observed.
- **Evidence:** VERIFIED (both lines); runtime UNKNOWN.
- **Unchanged:** backend deployment remains **UNDECIDED**.

### C-3: Not-found parity is not automatic under Option A
- **Affected:** `AUTH_SESSION_REMEDIATION_OPTIONS.md`, Option A, "Mechanism" bullet 3.
- **Original:** "Because the key contains the uid, another user's session id addresses an empty thread by construction. S1, with its "not found" behaviour, then applies."
- **Corrected:** under current code, a request on an empty (unknown or foreign-keyed) thread gets **different** results per path:
  - **redo:** `InvalidDecision(SESSION_NOT_FOUND)` (`main.py:455-459`). VERIFIED.
  - **select:** "Nothing is waiting for a choice right now." (`main.py:501-502`). VERIFIED.
  - **free text:** starts a **new run** on the caller's own key (`main.py:675-679`). VERIFIED.

  Under Option A the free-text case is harmless (it is the caller's own thread). But redo and select reveal nothing uniform, so not-found parity needs **explicit handling under every option** (PROPOSED). S1 covers redo only.
- **Reason:** the original implied that parity follows from the key construction.
- **Evidence:** VERIFIED (lines above).

### C-4: "Create" row mixes verified path and inferred effect
- **Affected:** `SESSION_OWNERSHIP_DATA_FLOW.md` §2, row "Create (new run)", status column "VERIFIED".
- **Original:** "A new run on an existing *finished* thread with someone else's id appends to that thread | VERIFIED".
- **Corrected:**
  - **VERIFIED:** the request uses the client `session_id` as `thread_id` (`main.py:718`); with no pending step it builds new input (`:675-679`) and streams on that thread (`:727`). The state declares the `add_messages` reducer for `messages` (`graph/state.py:455`) and `merge_user_profile` for `user_profile` (`:350`, `:462`).
  - **INFERRED (not executed):** the exact resulting state of the victim's thread (messages appended, profile merged with the attacker-supplied profile).
- **Reason:** the status covered an effect that was never executed.

### C-5: Log-writing code vs actual log exposure
- **Affected:** `SECURITY_THREAT_MODEL.md` §2, row T9 ("Session id leakage", status "VERIFIED"); also the asset row "Session ids" (§1).
- **Original:** "Run reports and the error log hold raw session ids … VERIFIED".
- **Corrected:**
  - **VERIFIED (code):** session ids are written into run-report file names (`callbacks.py:222-223`; reports on by default outside production, `:34-38`) and into the error log on failure (`main.py:735`).
  - **NOT VERIFIED in WS-01:** the contents of `log/` were not read.
  - **Earlier record (not re-verified):** `docs/gap-register.md:15` (GAP-OBS) states that logs contain user text and session ids (`log/`, 1,063 files at 2026-11-17).
  - **Not observed:** any disclosure of session ids to an unauthorised party. **No session-id leakage has been observed.**

  The row title "Session id leakage" means *potential* leakage: T9 is a threat, not an incident.
- **Evidence:** VERIFIED (code lines); log contents UNKNOWN in WS-01.

### C-6: Imprecise range in T2
- **Affected:** `SECURITY_THREAT_MODEL.md` §2, row T2.
- **Original:** "(`main.py:660-700`)".
- **Corrected:** the evidence is `main.py:663-673` (HOLD: a pending step returns HOLD without writing) and `main.py:682-700` (`_closing_event` returns the pause payload or the `FinalProposal`). `:660-662` belongs to `_select`.
- **Evidence:** VERIFIED.

### C-7: Session-id fallback missing from two places
- **Affected:**
  - `AUTHENTICATION_ARCHITECTURE_ASSESSMENT.md` §4 ("random UUID session ids (`SessionContext.tsx:426-428`)");
  - `SECURITY_THREAT_MODEL.md` §1, asset table.
- **Corrected:** session ids are random UUIDs **only when `crypto.randomUUID` is available** (a secure context: HTTPS or localhost). Otherwise the fallback is `` `${Date.now()}-${Math.random().toString(36).substring(2, 11)}` `` (`SessionContext.tsx:426-428`), which is not cryptographically random. Whether the fallback has ever run is UNKNOWN. Already recorded as T6b in the threat model.
- **Evidence:** VERIFIED (code).

### C-8: T6 mixes ease with impact (optional, approved)
- **Affected:** `SECURITY_THREAT_MODEL.md` §2, row T6, likelihood "High".
- **Corrected:** **ease of action: high** (any client can send any string); **impact on its own: low** (it creates or addresses threads under chosen ids, and the report name is sanitised). The risk becomes material only together with T2-T5.
- **Evidence:** VERIFIED (`api.py:20`, `callbacks.py:222`).

### C-9: Misplaced section
- **Affected:** `SESSION_OWNERSHIP_DATA_FLOW.md` §6 "Notes on persistence logging".
- **Corrected:** §6 belongs to §4 "Persistence boundaries". It was split off by an edit during drafting. Content unchanged.
- **Evidence:** structural.

### C-10: Session ownership is its own boundary
- **Affected:** `SECURITY_THREAT_MODEL.md` §1, trust boundaries TB1-TB3.
- **Corrected:** add **TB4: backend session ownership (authorisation)**. It is distinct from TB2 (authentication: *who* is calling) and from TB3 (store access). The four boundaries are:

| Boundary | Status |
|---|---|
| Frontend Firebase Authentication (TB1a) | implemented. VERIFIED |
| Firestore Rules (TB1b) | repository rules VERIFIED; the deployed text is owner-reported |
| Backend authentication (TB2) | NOT FOUND |
| Backend session ownership (TB4) | NOT FOUND |

  Any of them can exist without the others. Frontend sign-in does not imply backend authentication, and backend authentication does not imply ownership.
- **Evidence:** VERIFIED (see the architecture assessment §3).

### C-11: Trade-offs missing from the options
- **Affected:** `AUTH_SESSION_REMEDIATION_OPTIONS.md` (Options A, B, A + B, common elements) and `SECURITY_THREAT_MODEL.md`.
- **Corrected:** the following trade-offs apply. All are PROPOSED analysis; none was executed.

| Item | Applies to | Trade-off | Evidence |
|---|---|---|---|
| M-1 account deletion | all options | Backend checkpoints outlive account deletion. Tracked separately as **GAP-DEL-1** in `SECURITY_DATA_LIFECYCLE_GAP_REGISTER.md` | VERIFIED code path |
| M-2 fail closed | common verifier | If Google's public certificates cannot be fetched or validated, the request must be rejected (401/503), never passed through. Certificate caching is needed for availability without failing open | NOT FOUND (no verifier exists) |
| M-3 revocation | common verifier | ID tokens live about 1 hour. Without `check_revoked` (an extra lookup per request, or cached), a revoked or disabled user keeps access until expiry. This is a latency vs immediacy trade-off | PROPOSED |
| M-4 key length | Option A | `uid` (up to 128 characters; typically 28) + `:` + UUID (36) exceeds the 64-character run-report truncation (`callbacks.py:222`). The report name then loses its session suffix, and the `:` becomes `_`. PostgreSQL `thread_id` columns are text; no limit was found | VERIFIED (sanitiser) |
| M-5 check-then-act | Option B (and A + B) | The ownership check and the subsequent stream are separate steps. Ownership change or deletion mid-stream, and concurrent first creation, need atomic insert or locking; relates to the RD-14 per-session lock (design only) | INFERRED |
| M-6 source of truth | A + B | Owner-in-key and owner-table can disagree (failed insert, deletion, migration). One must be declared authoritative and the other derived, or every request must check both and fail closed on disagreement | INFERRED |
| Orphaned sessions | Option A | Existing bare-`session_id` threads become unreachable, but their data is **not deleted** (see GAP-DEL-1) | INFERRED |
| Path coverage | Option B | Isolation depends on every path calling the check (new run, HOLD, select, redo, resume, finalize, closing read); a missed path is a hole. Option A's isolation is structural | INFERRED |

### C-12: Test acceptance conditions
- **Affected:** `AUTH_SESSION_TEST_MATRIX.md`.
- **Corrected:** measurable acceptance conditions were added (OD-R3) as an **appended addendum** (§4 of that file). The original §1-§3 are byte-identical; see §5 below.
- **Evidence:** documentation only; no test was written or run.

## 2. Corrections found during WS-01A (not covered by OD-R1: need owner approval)
| ID | Affected | Original | Proposed correction | Evidence |
|---|---|---|---|---|
| C-13 | `AUTH_SESSION_REMEDIATION_OPTIONS.md`, "A + B combined" | "Highest assurance, and also the most change." | **Not established.** A + B combines structural isolation with a listable record, but it adds a second source of truth (M-6) and more code paths. Whether it is safest depends on that consistency rule. No option is assumed safest; the architecture remains **UNDECIDED** | INFERRED |
| C-14 | `SECURITY_THREAT_MODEL.md` T2, likelihood | "Medium: a UUIDv4 is not guessable, but leaks via logs, run reports, screen shares or a shared device" | "… but **could** leak via …". These are potential channels; no leak has been observed (see C-5) | wording |

## 3. Positions confirmed (unchanged by WS-01A)
- **AE-17:** KNOWN_FAIL.
- **HG-CROSS-SESSION:** KNOWN_FAIL.
- **Authentication direction:** UNDECIDED (OD-R4 open).
- **Backend deployment target and runtime binding:** UNDECIDED / UNKNOWN.
- **PostgreSQL external exposure:** not claimed. SEC-02 records the firewall as NOT FULLY VERIFIED and reachability as UNKNOWN. T12 in the threat model says UNKNOWN.
- **Session-id leakage:** not observed (C-5, C-14).
- **Account deletion gap:** tracked separately as GAP-DEL-1.

## 4. Limitations
- This note was written by the same session that wrote the assessment and the review (see the review's "Independence limitation"). OD-R5, an independent review, is still open.
- The numeric thresholds in the test-matrix addendum (AC-10: 100 random UUIDs; AC-14: 50 iterations) are **proposed values** for owner confirmation, not derived from any requirement.
- `docs/gap-register.md` was **not** modified. Whether GAP-DEL-1 should also be listed there is an owner decision.

## 5. Change record
See the WS-01A final report (hashes of every WS-01 document before and after). `AUTH_SESSION_TEST_MATRIX.md` was extended by appending only. Its original 6,076 bytes are an exact prefix of the new file, and hash to the recorded `7e82059a61f6e8d175fda547570680a0a28c13fbe73c8a0304dbd466403ada5e`.

---

## 6. WS-01B owner decisions (appended 2026-11-21)
Appended; §1-§5 above are unchanged. Where this section and §2-§4 differ, this section is current.

### OD-R6: C-13 and C-14 APPROVED
| ID | Affected | Approved correction |
|---|---|---|
| C-13 | `AUTH_SESSION_REMEDIATION_OPTIONS.md`, "A + B combined" ("Highest assurance, and also the most change.") | The claim that A + B is the highest-assurance architecture is **withdrawn as unsupported**. A + B adds structural isolation (owner-keyed threads) to a listable ownership record, but also a second source of truth (C-11, M-6) and more code paths. Its assurance depends on an undefined consistency rule. No option is assumed safest. **OD-R4 remains UNDECIDED** |
| C-14 | `SECURITY_THREAT_MODEL.md` T2, likelihood ("… but leaks via logs, run reports, screen shares or a shared device") | Read as: "… but session ids **could** leak via logs, run reports, screen shares or a shared device." These are **potential** channels. **No session-id leak has been demonstrated or observed** (see C-5) |

### Status updates to §2-§4
- §2: C-13 and C-14 are now **approved** (OD-R6). They are no longer "need owner approval".
- §4, thresholds bullet: AC-10 (100 random UUIDs) and AC-14 (50 iterations) are **approved as initial minimum regression thresholds** (OD-R8). They are not proof of exhaustive security or concurrency correctness.
- §4, gap-register bullet: superseded. `docs/gap-register.md` now lists **GAP-DEL-1** (OD-R7), linking to `SECURITY_DATA_LIFECYCLE_GAP_REGISTER.md`.

### Other decisions recorded (no change to the original documents)
| Decision | Status | Effect |
|---|---|---|
| OD-R7 | APPROVED | GAP-DEL-1 added to `docs/gap-register.md`; no deletion implementation authorised |
| OD-R8 | APPROVED (initial minimum thresholds) | `AUTH_SESSION_TEST_MATRIX.md` §5 |
| OD-R9 | APPROVED (proposed acceptance requirement only; not implemented) | A client `user_id` that differs from the verified token uid → **HTTP 403**. An absent `user_id` → the verified uid is used. The client value never overrides the verified uid. `AUTH_SESSION_TEST_MATRIX.md` §5 (AC-16) |
| OD-R10 | **NOT DECIDED** | Token-revocation checking stays an open architecture decision; comparison criteria in `AUTH_SESSION_TEST_MATRIX.md` §5 (AC-7) |
| OD-R4 | **UNDECIDED** | No authentication architecture selected |
| OD-R5 | **DEFERRED** | No independent review yet; the independence limitation (§4) stands |

Change record: `WS01B_CHANGE_RECORD.md`.

---

## 7. C-15 (appended 2026-11-21; OD-R11 APPROVED WITH SCOPE LIMITATION)
Appended; §1-§6 above are unchanged.

- **Affected:** `SESSION_OWNERSHIP_DATA_FLOW.md` §4 "Persistence boundaries", bullet 3.
- **Original claim:** "Firestore `sessions/{id}` documents hold the frontend's copy of the plan (written in `handleAgentResponse`, `SessionContext.tsx:349`). They are owner-protected by rules, but they are **not** the backend's source of truth."
- **Approved correction (static source evidence only):**
  1. `handleAgentResponse` (`frontend/contexts/SessionContext.tsx:277-395`) has **no caller found** in the current source tree. It is defined and exposed in the context value (`:688`, `:693`), but no file under `frontend/` (excluding `node_modules`, `.next`) references it outside `SessionContext.tsx`. **NOT FOUND** after a defined search (`WS01C_PERSISTENCE_EVIDENCE_ASSESSMENT.md` §1).
  2. Its intended Firestore write (a transaction that appends to `chat_history` and merges `updated_session_state`, `:349-376`) is therefore **not established as an active execution path**.
  3. This does **not by itself** prove that no other function updates Firestore session documents. The WS-01C write-path inventory found the other writers in the current tree (`startNewPlan` `setDoc`, `deleteSession`, `deleteAccount`). Writers outside this tree (earlier code versions, other clients holding the user's token, the Firebase console) are **UNKNOWN**.
  4. The actual persistence and recovery behaviour requires the separate source-level flow assessment (`WS01C_PERSISTENCE_EVIDENCE_ASSESSMENT.md`) and, where appropriate, controlled runtime verification.
- **Not claimed:**
  - that Firestore contains no subsequent plan updates;
  - that backend checkpoints are the only copy of plan content.

  The WS-01B change record's statement to that effect is withdrawn (see its WS-01C follow-up section).
- **Reason:** the original described an unreachable write as the active behaviour.
- **Unchanged:** the WS-01 authentication and ownership conclusions; AE-17 KNOWN_FAIL; OD-R4 UNDECIDED.
