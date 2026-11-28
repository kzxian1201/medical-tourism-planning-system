# Remediation Change Log (2026-11-28)

## 1. Product changes made

**None.** No tracked product file (backend, frontend, tests, configuration) was modified by this assessment. That was verified against the initial `git status` and `git diff --stat` snapshot (`10` §1).

Files this task added are all new and untracked: `docs/assessment/*`, `artifacts/assessment-20261128/*` and `artifacts/demo/*`. One of them, `artifacts/demo/recording-20261128/record_walkthrough.py`, is a recording tool, not product code.

## 2. Confirmed defects, and why each was deferred rather than fixed

| ID | Defect | Root cause | Smallest fix (proposed, not applied) | Why it was not applied in this task |
|---|---|---|---|---|
| G-P1-05 | A blocked or unrecognised request renders as a full itinerary ("Status: Not supported", "Print this plan", "Still to check"), and the clarifying question sits at the bottom | `pages/plan/index.tsx:186` sends every SSE `result` to `FinalizedPlanDisplay`, which has no separate refusal layout | In `FinalizedPlanDisplay` (or the page), when `toPlanView(plan).status === 'blocked'`, render a `Notice` with the backend message and the "New plan" action instead of the itinerary. Add an FE test that a blocked plan shows the message and no "Print this plan". | It changes what users see for a whole outcome class, which is a design decision on the Final Plan (Phase 2 design ownership; possible B3/OD-P2-02 coupling). It isn't demo-blocking, because the message is shown and the demo narrates it. |
| G-P1-07 | Account deletion leaves `profile_photos/{uid}` in Firebase Storage | `deleteAccount` (`SessionContext.tsx:487-497`) deletes Firestore docs and the user, but has no `deleteObject` for the photo | Before `currentUser.delete()`, call `deleteObject(ref(storage, 'profile_photos/' + uid))`, ignoring `storage/object-not-found`. Add an FE unit test with the Firebase SDK mocked (pattern: `s6b0_firebase_sdk.test.mjs`). | The fix can't be verified against real Storage rules here (no emulator or test project authorised), and a wrong error-handling choice could block account deletion entirely. It needs an owner-run check. |
| G-P1-04 | The hero copy "trip **to** Malaysia" excludes domestic travellers | Copy written for the international persona (the 26 Nov closure treated domestic users as secondary) | Change "to" to "in", or similar, following `UX_WRITING_GUIDE.md` | Owner copy decision (brand voice); the primary-user decision changed on 28 Nov |
| G-P1-03 | MYR budgets are unsupported | The profile field is USD-only; the backend never converts currencies (by design) | An owner decision on currency policy | It changes a protected budget behaviour (currency evidence, D-4c). The 20% tolerance must remain. |

## 3. Non-product issue fixed during the task (recording tooling only)

| Issue | Root cause | Fix | Evidence |
|---|---|---|---|
| Take 1 of the walkthrough showed the banner "Service mode unknown" while the caption said "demo mode", so it would have been misleading | The frontend ran on port 3100, outside the backend's default CORS allow-list (`localhost:3000`, `127.0.0.1:3000`), so the browser blocked `/health` | The backend was restarted with `CORS_ORIGINS=http://127.0.0.1:3100`. The recorder now **aborts** if the banner does not start with "DEMO MODE". Take 1 was rejected and moved out of the repository (session scratchpad). | `artifacts/demo/recording-20261128/output/recording_log.json` (`service_banner`) |
| The replay template is dark, while the Rain & Paper components are drawn for a light canvas, so some headings had low contrast in the video | The 25 Nov replay template predates the redesign | The recorder injects one presentation-only style (a light canvas behind the "what the user sees" column). `frontend/scripts/build_demo_replay.mjs` is unchanged. | Frames in `artifacts/assessment-20261128/screens/` |

## 4. Regression evidence after the task

No product code changed, so the run of record in `02` is also the final state. The tracked-file diff at the end of the task is identical to the initial snapshot (`10` §1).
