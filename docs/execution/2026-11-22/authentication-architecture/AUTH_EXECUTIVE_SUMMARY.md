# Executive summary: authentication and session security

Date: 2026-11-22. Branch `overhaul/2026-11`, HEAD `045948d` plus uncommitted work. Architecture review only; **nothing is implemented, tested or approved.**

**Status: ARCHITECTURE_REVIEW_COMPLETE_WITH_GAPS.** The architecture is coherent and complete as a design. The gaps are owner decisions and facts that need authorised tests (section 6).

## 1. Current posture
- The browser signs users in. **The backend identifies nobody.** VERIFIED (AF-01).
- A client-chosen session id opens, changes and finalizes a plan. VERIFIED in code (AF-02 to AF-07). Cross-user exploitation has not been demonstrated: INFERRED.
- Workflow checks (R3, S1, finalization, recovery, budget) are strong but judge *what* is sent, not *who* sends it.
- Deleting an account does not touch backend data, and the deletion button appears not to work (AF-14, AF-15).
- AE-17 and HG-CROSS-SESSION remain KNOWN_FAIL.
- **Suitable only for a trusted local machine with synthetic data.**

## 2. Root causes
1. No backend identity. 2. One value serves as name, key and storage address. 3. No server record of sessions. 4. State is read after the response has started. 5. The browser owns deletion. 6. Safety depends on environment labels.

## 3. New in this review

| Finding | Label |
|---|---|
| The account-deletion page passes no credentials (AF-15) | VERIFIED mismatch; effect INFERRED |
| `user_id` and `session_id` are included in model prompts (AF-13) | VERIFIED |
| `google-auth`'s Firebase helper omits issuer, subject and auth-time checks and caching (AF-20) | VERIFIED |
| A new run replaces, not merges, the stored profile (AF-07) | VERIFIED reducer |
| Firestore session documents are client-writable, so they cannot prove ownership (AF-21) | VERIFIED |
| A mistyped environment name is treated as development (AF-19) | VERIFIED |
| Reading an unknown id allocates memory in MemorySaver (AF-10) | VERIFIED code |
| A running stream may recreate deleted data (AF-17) | INFERRED |

## 4. Recommended target (PROPOSED)
1. Verify the Firebase ID token on every route except `/health`; default deny; **no off switch**.
2. One immutable verified identity; mismatched body id is 403.
3. A server registry keyed by **(UID, session id)** with a random internal thread id the client never sees.
4. All checks finish **before** the stream starts; unknown, foreign and deleted sessions get the same 404.
5. A separate lock gives 409 for a busy session.
6. Deletion: tombstone, checkpoints, registry, Firestore, then the Auth user.
7. Identifiers removed from logs and prompts.
8. Memory registry with MemorySaver now; PostgreSQL registry with the PostgreSQL saver later. No hosting choice is assumed.

## 5. Document map

| Document | Holds |
|---|---|
| `AUTH_TARGET_ARCHITECTURE.md` | Current reconstruction, AD-1 to AD-10, storage comparison |
| `AUTH_THREAT_MODEL_AND_ROOT_CAUSE.md` | AF-01 to AF-28, 18-threat coverage |
| `SESSION_OWNERSHIP_AND_CHECKPOINTER_DESIGN.md` | Options A, B, H; isolation; operations; concurrency |
| `ACCOUNT_DELETION_AND_DATA_LIFECYCLE.md` | Deletion sequence, failures, saver differences |
| `AUTH_SECURITY_ACCEPTANCE_MATRIX.md` | AT-01 to AT-51 (51 ids), NC-1 to NC-9, evaluation plan |
| `AUTH_FILE_LEVEL_IMPLEMENTATION_PLAN.md` | WP-01 to WP-25, waves 0-6 |
| `AUTH_OWNER_DECISION_REGISTER.md` | AUTH-OD-01 to AUTH-OD-22 |

## 6. Remaining gaps
- **Owner decisions:** 22, of which 10 block P0.
- **Unverified facts:** V-1 to V-12 (atomic thread deletion, cancelled-run writes, lock release on disconnect, the deletion-button effect and others).
- **Runtime evidence:** U3 not executed; no cross-user test exists.
- **Independent review:** none. This review has the same author as the earlier assessments.
- **Documentation:** quotes came from extracts; `firebase-admin` is not installed and was not read in source.

## 7. Remaining risk after implementation
Stolen valid tokens until expiry; compromised devices; unverified profile content; no rate limiting; one worker until shared storage exists; backups and provider retention; direct database access.

## 8. Implementation readiness

| Area | Readiness |
|---|---|
| Design | Ready for owner decision |
| P0 code | **Not ready**: blocked by 10 decisions |
| P1 lifecycle and concurrency | Designed; needs P0 and verification |
| PostgreSQL parts | Blocked by deployment |
| Tests | Specified, none written |
| Exposure beyond localhost | **Not acceptable** until P0, AE-17 evidence, the lock and an independent review are complete |

This summary requests no approval and authorises no action.
