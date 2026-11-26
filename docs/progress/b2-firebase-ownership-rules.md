# E-5B B2 — Firebase demo project and Firestore ownership rules: acceptance record

Part of the E phase (branch `overhaul/2026-11`). Base: `045948d`. Not committed (owner decision D-6).
Firebase project `gowell-my-demo`, web app `gowellmy-demo-web`, Firestore `(default)` in
`asia-southeast1`, email/password authentication with one synthetic account.

**Status: ACCEPTED** by the project owner. Local implementation and emulator verification were
accepted on 2026-11-17 ("B2 Local Implementation — Owner Acceptance"). The cloud part (rules deployed,
Rules Playground, live sign-in) was reported complete by the owner on 2026-11-17 and B2 Firebase was
confirmed as owner-approved in the 18–30 Nov execution brief. This repository record was written on
2026-11-17 from those decisions; it adds no new acceptance. Concept Demo milestone.

## Local implementation and emulator verification (accepted 2026-11-17)
- `firestore.rules` (repository root, source of truth): one match,
  `/artifacts/{appId}/users/{userId}/{document=**}`, allowing read and write only when `appId` equals
  the pinned `gowellmy-demo-web` App ID, `request.auth != null` and `request.auth.uid == userId`;
  everything else denied.
- `frontend/test/rules/firestore-rules.test.mjs`: 11 tests against the local Firestore emulator
  (cached JAR started directly with Java on 127.0.0.1, project `demo-gowell`): 11/11 passed, twice; a
  negative control with deliberately weakened rules made the cross-user, other-App-ID and outside-path
  tests fail as intended.
- `frontend/pages/profile/index.tsx`: "Profile photo updated." only when an upload URL is returned;
  otherwise "Profile photo upload is not available in this demo." (Storage disabled).
- Regression at acceptance: backend 1,618 passed / 9 skipped / 4 xfailed; frontend 276/276;
  TypeScript 0 errors; build 11/11. No Firebase cloud access during implementation.

## Cloud verification (owner-reported)
- Rules deployed to `gowell-my-demo`; Rules Playground: 4/4 expected results; live sign-in with the
  synthetic account verified manually.
- **Evidence limitation:** the deployed-rule text, Playground screenshots and sign-in evidence are not
  stored in this repository; this record relies on the owner's report.

## Not covered by B2
- **Backend authentication and LangGraph session ownership** (separate production readiness gap): the
  backend does not verify Firebase ID tokens, trusts the client's `user_id` and uses the client's
  `session_id` as the LangGraph thread. Firestore rules protect Firestore documents only.
- App Check, Storage, and content validation in the rules.
