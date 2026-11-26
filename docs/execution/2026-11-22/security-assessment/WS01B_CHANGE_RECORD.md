# WS-01B change record: owner decisions and security gap consolidation

Date: 2026-11-21. Branch `overhaul/2026-11`, HEAD `045948d58f3f1e7f8ed00691c3f33bd38402a20e`.

**Scope:** documentation only.
- No source, test, database, Firebase, checkpoint, service, dependency or configuration was touched.
- No test was run.
- Nothing was staged or committed.

## Decisions applied
| Decision | Status | Where recorded |
|---|---|---|
| OD-R6: C-13, C-14 | APPROVED | `WS01_ASSESSMENT_CORRECTIONS.md` §6 |
| OD-R7: GAP-DEL-1 in the master register | APPROVED | `docs/gap-register.md` (new row after GAP-OBS); cross-reference appended to `SECURITY_DATA_LIFECYCLE_GAP_REGISTER.md` |
| OD-R8: AC-10 = 100 UUID samples, AC-14 = 50 iterations | APPROVED as initial minimum thresholds | `AUTH_SESSION_TEST_MATRIX.md` §5 |
| OD-R9: identity mismatch → HTTP 403; absent → verified uid; never overridden | APPROVED (proposed acceptance requirement; not implemented) | `AUTH_SESSION_TEST_MATRIX.md` §5 (AC-16) |
| OD-R10: token revocation | NOT DECIDED | `AUTH_SESSION_TEST_MATRIX.md` §5 (AC-7 comparison) |
| OD-R4: authentication architecture | UNDECIDED | — |
| OD-R5: independent review | DEFERRED | — |

## Files changed
| File | Change | Before (sha256, bytes) | After (sha256, bytes) |
|---|---|---|---|
| `WS01_ASSESSMENT_CORRECTIONS.md` | Appended §6; the before-bytes are an exact prefix | `60440b43…c91c4e4`, 12,905 | `795646f9926b46f59537420d82d8e8ac9c6d4c1740ab19cbce1cb30469a7c705`, 15,417 |
| `AUTH_SESSION_TEST_MATRIX.md` | Appended §5; the before-bytes (12,502) and the original 6,076-byte prefix (`7e82059a…`) are exact prefixes | `280cd9a8…600f089`, 12,502 | `f846b554422daaf149d8f662bfc64fc1c692a75fac0b462ca0c44aea6b904749`, 16,033 |
| `SECURITY_DATA_LIFECYCLE_GAP_REGISTER.md` | Appended a cross-reference; the before-bytes are an exact prefix | `ef8b74f0…945a66b4`, 6,377 | `0a434142eaec740795203fe0706242c7891ec389c0131c341bc7445cf94b80bc`, 6,724 |
| `docs/gap-register.md` | Inserted one row (GAP-DEL-1, new line 16) and extended the "updated" date on line 3; no other line changed (line diff); 24 gap IDs before, 25 after, none removed; GAP-M1 kept | `e208c914…059285266e`, 8,055 | `8d1688bdb4e6957eb46f1a9eea802a38858f9255693990987c5253b5b1aa0870`, 8,914 |
| `WS01B_CHANGE_RECORD.md` | New (this file) | — | reported in the WS-01B final report (a file cannot contain its own hash) |

## Files verified unchanged
| File | sha256 |
|---|---|
| `AUTHENTICATION_ARCHITECTURE_ASSESSMENT.md` | `99f878f36b886415954d6a93d35ca59ee94db575dfb30e94b597fd938bb59b42` |
| `SESSION_OWNERSHIP_DATA_FLOW.md` | `1da00d56e61f63fd8f429be54348fa339d853eb2bc862741ef7f1fe9450c4212` |
| `SECURITY_THREAT_MODEL.md` | `88c86c567a86678db717965b0804bdff3b7e2b30f4b8b00e068e55c75500aaa7` |
| `AUTH_SESSION_REMEDIATION_OPTIONS.md` | `fab072ff46cd0ba220c131c10dbb175b039896b540b97e78b0a13a9c8236c9fb` |
| `WS01_ASSESSMENT_INTEGRITY_REVIEW.md` | `df5037701a75761fb074e81b60246f0103711695311441f40eb9fba2d1a81d61` |

## Git
Before WS-01B: 0 staged, 61 modified, 244 untracked. All changed files are untracked, so the counts move only by the new change record (expected after: 0 / 61 / 245).

## New finding during WS-01B (NOT applied; needs owner approval)
**C-15 (proposed):** `SESSION_OWNERSHIP_DATA_FLOW.md` §4 says Firestore `sessions/{id}` documents "hold the frontend's copy of the plan (written in `handleAgentResponse`, `SessionContext.tsx:349`)". That is not correct for the current code:
- `handleAgentResponse` is defined (`frontend/contexts/SessionContext.tsx:277`) and exported through the context value (`:688`, `:693`), but **nothing in `frontend/` calls it** (grep; VERIFIED).
- Firestore session documents therefore receive only the initial state from `startNewPlan` (`setDoc`, `:453`).
- This agrees with the existing master-register entry **FE-01** (`docs/gap-register.md`: "handleAgentResponse has no caller; history holds greetings only").

**Effect on other WS-01 statements:**
- The backend's checkpoints are the **only** store of plan content, which strengthens GAP-DEL-1 DEL-1c/1d. DEL-1b (Firestore deletion) is unaffected.
- No WS-01 conclusion about authentication or ownership changes.

**Proposed handling:** record C-15 in the corrections note after owner approval.

## Other observations (no change made)
- No project handoff document exists under `docs/`. The latest roadmap is `docs/execution/2026-11-20/comprehensive-improvement/MASTER_ENGINEERING_ROADMAP_V2.md`.
- That roadmap, row 8, lists "Firebase Admin" as the SEC-01 dependency. The verification library is still an open choice (SEC-01 plan §6; OD-R10 is linked to it). The roadmap was not edited.

---

## WS-01C follow-up (appended 2026-11-21): C-15 approved, one statement withdrawn
- **OD-R11:** C-15 is APPROVED WITH SCOPE LIMITATION. Recorded in `WS01_ASSESSMENT_CORRECTIONS.md` §7.
- **Withdrawn:** the sentence above in "New finding during WS-01B", "The backend's checkpoints are the **only** store of plan content, which strengthens GAP-DEL-1 DEL-1c/1d", is **withdrawn as not independently supported**. The static evidence and its limits are in `WS01C_PERSISTENCE_EVIDENCE_ASSESSMENT.md`.
- The text above this section is unchanged (append-only).
