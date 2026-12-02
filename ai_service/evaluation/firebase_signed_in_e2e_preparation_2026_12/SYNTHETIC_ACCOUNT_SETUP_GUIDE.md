# Synthetic account setup guide (owner)

| Field | Value |
|---|---|
| Date | 2026-12-02 |
| Code baseline | `overhaul/2026-11` HEAD `c20b21c` + uncommitted working tree |
| Evidence class | Instructions - nothing performed |


1. **Project:** `gowell-my-demo` - the repository's demo project (`firestore.rules` header; frontend config). It is the
   project the demo and tests already target. If you intend a separate test-only project instead: OWNER INPUT REQUIRED
   (and its web config would have to replace the frontend values).
2. **Create the user manually:** Firebase console -> gowell-my-demo -> Authentication -> Users -> Add user. Use a
   dedicated synthetic address you control (e.g. a plus-address of a test mailbox); no real name, no personal data.
3. **Password:** long, random, stored only in your password manager. Never paste it into chat, a report, a commit or `.env`.
4. **Permissions:** none to add. No admin role, no custom claims, no service-account key, no IAM changes. Firestore
   rules already restrict any signed-in user to `artifacts/<web app id>/users/<own uid>/...`.
5. **Local configuration:** in the shell that runs pytest only: `$env:GOWELL_E2E_EMAIL = "<synthetic email>"` and
   `$env:GOWELL_E2E_PASSWORD = "<password>"`.
6. **Same project:** backend started with `GOCARE_FIREBASE_PROJECT_ID=gowell-my-demo`; frontend `.env.local` already
   points at gowell-my-demo (checklist).
7. **No production / personal data:** use only the demo profile the tests type (synthetic Jakarta -> Kuala Lumpur
   persona); nothing is booked; no real patient information.
8. **Cleanup:** Firestore console -> delete `artifacts/<web app id>/users/<synthetic uid>` (profile and sessions the
   tests wrote); Authentication -> delete the user or reset its password; `Remove-Item Env:GOWELL_E2E_*`. The tests
   do not delete their own Firestore documents (verified by inspection); backend sessions are memory-only and vanish
   when the backend stops.
