# Account deletion and data lifecycle

Date: 2026-11-22. **PROPOSED; nothing implemented.** Addresses GAP-DEL-1 (DEL-1a to DEL-1g) and findings AF-14 to AF-17. Labels and paths: `AUTH_THREAT_MODEL_AND_ROOT_CAUSE.md`. Registry: `SESSION_OWNERSHIP_AND_CHECKPOINTER_DESIGN.md`.

## 1. Current behaviour

| Step | Source | Status |
|---|---|---|
| The page calls `deleteAccount()` without email or password | `frontend/pages/profile/index.tsx:410` | VERIFIED (AF-15) |
| The function re-authenticates first | `SessionContext.tsx:584-585` | VERIFIED |
| Expected result: failure before any deletion | - | INFERRED; not run |
| If it succeeded: sessions deleted in parallel, then profile, then Auth user, then localStorage | `:587-595` | VERIFIED code |
| Backend, checkpoints, reports, logs | Not contacted | VERIFIED |
| Storage `profile_photos/{uid}` | Not deleted; Storage is disabled in the demo | VERIFIED code |
| Single plan deletion | Firestore document only (`:185-202`) | VERIFIED (AF-16) |

The page text says "All medical plans and data will be destroyed" (`profile/index.tsx:419`). The code does not do that. VERIFIED.

## 2. Data inventory

| Data | Store | Today | Target |
|---|---|---|---|
| Account | Firebase Auth | Client delete | Last step |
| Profile | Firestore `profile/public` | Client delete | Client step, or server in D2 |
| Session documents | Firestore `sessions/*` | Client delete; subcollections are not removed by a document delete (DOCUMENTED); none is written by current code | Same, with a subcollection check |
| Photos | Storage | Not deleted | Deleted if Storage is enabled |
| Session registry | Backend | Does not exist | Deleted, tombstone kept |
| Checkpoints, blobs, writes | Checkpointer | Kept | `adelete_thread` per owned thread, then verified absent |
| Retry-ledger rows | Draft tables, not applied | - | Delete by internal thread id if ever applied |
| Run reports | `log/runs/` | Contain the session id | Hashed reference; retention limit |
| Logs | `log/` | Contain session ids and some user text (GAP-OBS) | Redacted; retention limit |
| Evaluation artefacts | Repository | Synthetic | Not in scope |
| Backups | `backup/` | May contain logs or database copies: UNKNOWN | Policy needed |
| Model provider | External, live mode | Prompts include profile, `user_id`, `session_id` (AF-13) | Minimise; provider retention is outside this system: UNKNOWN |

Retention periods and legal obligations (for example PDPA) are not assessed: OWNER_DECISION_REQUIRED (AUTH-OD-13).

## 3. Design

### 3.1 Principles
1. **Authority first, identity last.** The Auth user goes last, because without it the user can no longer make an authenticated retry.
2. **Refuse before removing.** A tombstone stops new sessions and runs before data is removed.
3. **Idempotent steps**, each safe to repeat.
4. **Report the true state.** "Deleted" is shown only after verification.
5. **No cross-store transaction is assumed.**

### 3.2 Variants

| | D1 Client-coordinated (recommended first) | D2 Server-run |
|---|---|---|
| Backend deletes | Registry, checkpoints | Also Firestore, Storage, Auth user |
| Admin credentials | Not needed | Needed (OWNER_DECISION_REQUIRED) |
| Browser closes midway | Resumes at next sign-in | Server continues |
| Library | None beyond AD-2 | Admin SDK or equivalent; server clients bypass Firestore rules (DOCUMENTED) |
| Deployment neutrality | High | Lower |

AUTH-OD-12.

### 3.3 D1 sequence
```mermaid
sequenceDiagram
  participant U as Browser
  participant B as Backend
  participant R as Registry
  participant C as Checkpointer
  participant F as Firestore/Storage
  participant A as Firebase Auth
  U->>A: re-authenticate (password)
  U->>B: POST /account/deletion (fresh token)
  B->>B: verify token, recent auth_time
  B->>R: tombstone: DELETING
  B->>R: list owned sessions, mark DELETING
  loop each session
    B->>C: acquire lock or cancel run, adelete_thread, verify absent
    B->>R: mark DELETED
  end
  B-->>U: complete | incomplete (retry)
  U->>F: delete sessions, profile, photo; re-list to verify
  U->>A: delete user
  Note over B,R: tombstone kept until residual tokens expire
```

| Step | Failure | State left | Retry |
|---|---|---|---|
| S0 re-authenticate | Wrong password | Nothing changed | User |
| S1 tombstone | Registry unavailable | Nothing changed; 503 | User |
| S2 each thread | Saver error | `DELETING`, count remaining returned | Same call |
| S3 verify | Checkpoint still present | `DELETING` | Same call |
| S4 Firestore | Network or rules | Backend done; account in `DELETING` | Next sign-in shows "deletion not finished" |
| S5 Auth user | `requires-recent-login` (DOCUMENTED) | Data gone, account remains | Re-authenticate and repeat |
| S6 local cleanup | Browser closed | Local keys | Cleared at next start |

**API (PROPOSED):** `POST /account/deletion` returns `{state: "complete"|"incomplete", remaining: n}`; `GET /account/deletion` returns the state; both need a token. A recent `auth_time` is required (limit: AUTH-OD-12). `DELETE /sessions/{id}` uses steps S2-S3 for one session.

**During deletion:** new sessions and chat are refused for that UID (409 to that user only). Other users are unaffected.

**After Auth user deletion:** an issued ID token may stay valid until expiry ("existing ID tokens may remain active until their natural expiration (one hour)", DOCUMENTED for revocation; applied to deletion by INFERENCE). The tombstone, keyed by a hash of the UID, refuses it (401, PROPOSED) and must outlive the token lifetime plus clock skew. Its purge time is AUTH-OD-13.

### 3.4 Cancelling an account deletion
Not supported after S2 begins, because checkpoints are gone. Before that, the user may stop and the tombstone is cleared. OWNER_DECISION_REQUIRED within AUTH-OD-12.

## 4. MemorySaver and PostgreSQL

| Aspect | MemorySaver + memory registry | PostgreSQL saver + PostgreSQL registry |
|---|---|---|
| Delete call | `adelete_thread` (`memory/__init__.py:608-617`) | `adelete_thread` (`postgres/aio.py:329-350`) |
| Durable deletion | **None.** State is removed from this process only; nothing durable existed | Rows removed; backups, replicas and WAL are not affected |
| Restart during deletion | Checkpoints, registry **and tombstone** vanish. No residual plan data remains in that process. A still-valid token of a deleted account could create a new empty session until it expires: accepted limit | Continues from stored state |
| Residual before the change | Until restart | Indefinite |
| Several workers | Each has its own data: unsupported | Shared |
| Verify | `aget_tuple` is None for the thread | Same, plus row counts on a **disposable** database in tests |
| Not proven | - | Atomicity of the three deletes (V-1); space reclaim |

No PostgreSQL deletion API beyond the installed `adelete_thread` is assumed. Base-class methods `delete_for_runs`, `copy_thread` and `prune` raise `NotImplementedError` in the base (VERIFIED); whether the PostgreSQL saver implements them was not checked and they are not used.

**Running streams:** deletion takes the session lock or cancels the run first. Otherwise a late write can recreate the thread (AF-17). After deletion, absence is checked again.

**Orphans:** threads with no registry record (old keys, crashes) are outside per-user deletion. They need the sweep or an owner-approved one-off removal (AUTH-OD-14).

## 5. Logs, reports and audit
- Reports and logs written before this change contain session ids. They cannot be found reliably by UID. A retention limit is the practical control (AUTH-OD-13).
- **Audit evidence (PROPOSED):** event name, time, hashed UID, counts, outcome, build. No UID, session id, token or content. The record shows that deletion ran and what it verified.
- Audit records need their own retention period.

## 6. Mapping to GAP-DEL-1

| Sub-concern | Design answer | Open |
|---|---|---|
| DEL-1a order and partial failure | §3.3 | AF-15 fix (AUTH-OD-22) |
| DEL-1b Firestore, Storage | Client step with verification | Storage if enabled |
| DEL-1c MemorySaver | §4 | - |
| DEL-1d PostgreSQL | §4 | V-1; deployment |
| DEL-1e access after deletion | Registry 404 and tombstone | Token window |
| DEL-1f retention policy | - | AUTH-OD-13 |
| DEL-1g failure and retry | §3.3 | - |

GAP-DEL-1 stays **OPEN**. This design does not close it. Tests: AT-36 to AT-43.

## 7. Not claimed
- That any real user's data exists in any store: nothing was inspected.
- That deletion is complete against backups, provider retention or operating-system copies.
- Legal compliance.

Sources: https://firebase.google.com/docs/auth/web/manage-users; https://firebase.google.com/docs/firestore/manage-data/delete-data; https://firebase.google.com/docs/reference/admin/python/firebase_admin.auth; https://firebase.google.com/docs/firestore/security/get-started
