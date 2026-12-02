# Firebase signed-in E2E preparation

| Field | Value |
|---|---|
| Date | 2026-12-02 |
| Code baseline | `overhaul/2026-11` HEAD `c20b21c` + uncommitted working tree |
| Evidence class | Preparation only |
| Accounts created | 0 |
| Firebase operations | 0 |
| Signed-in tests executed | 0 |


- Inspected: frontend Firebase initialisation (7 `NEXT_PUBLIC_FIREBASE_*` variables), backend verification
  (`src/auth`: RS256 ID tokens, project audience/issuer, refused emulator/credential variables), `/sessions` and
  `/chat/stream` (router-level `current_identity`), session ownership (`_authorized_session`), the B3 Playwright file
  (allow-list, credential hygiene, demo-mode guard), cleanup behaviour (none in the tests: manual).
- The four blocked tests and their prerequisites: `SIGNED_IN_E2E_TEST_MATRIX.md`.
- Existing authentication evidence is unchanged; re-run today: auth / isolation / security 107 passed / 0 failed / 0 skipped (93.9 s)
  (deterministic, locally signed tokens - not browser E2E).
