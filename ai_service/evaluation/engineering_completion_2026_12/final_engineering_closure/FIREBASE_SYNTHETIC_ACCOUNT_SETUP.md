# Firebase synthetic account setup (for the owner)

| Field | Value |
|---|---|
| Date | 2026-12-02 |
| Code baseline | `overhaul/2026-11` HEAD `c20b21c` + uncommitted working tree (see `BASELINE_STATE.md`) |
| Evidence class | Instructions - nothing performed |


1. Firebase console -> project **gowell-my-demo** (never a production project) -> Authentication -> Users -> Add user.
2. Email: a dedicated synthetic address (no personal data); password: long random. No admin role, no custom claims,
   no service-account key, no MFA exemption changes.
3. Permissions needed: none beyond what `firestore.rules` gives every signed-in user (own documents under
   `artifacts/<web app id>/users/<uid>/...`).
4. For the run only, in your own shell: `$env:GOWELL_E2E_EMAIL = "<synthetic email>"`,
   `$env:GOWELL_E2E_PASSWORD = "<password>"`. Never commit, paste into chat, or put them in `.env`.
5. Run the commands in `SIGNED_IN_E2E_READINESS.md`.
6. Cleanup: delete the account's Firestore documents (`artifacts/<app>/users/<uid>`) and either delete the user or
   rotate its password; clear the two variables (`Remove-Item Env:GOWELL_E2E_*`).
Expected outputs: pytest results (4 signed-in tests), screenshots under the test's artifact folder (no credentials).
