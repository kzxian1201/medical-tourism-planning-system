# Session ownership and checkpointer design

Date: 2026-11-22. **PROPOSED; nothing implemented.** Labels, paths and finding ids: `AUTH_THREAT_MODEL_AND_ROOT_CAUSE.md`. Decisions AD-n: `AUTH_TARGET_ARCHITECTURE.md`. Owner decisions: `AUTH_OWNER_DECISION_REGISTER.md`.

## 1. Requirements
1. The client cannot choose or learn the internal thread id.
2. Sessions are created by the server for a verified UID.
3. Ownership is checked on every operation, before any checkpoint read and before a stream starts.
4. Unknown, foreign and deleted sessions are indistinguishable.
5. Existing step validation is unchanged.

## 2. Ownership models compared

| Criterion | A. Derived thread id from UID + session id | B. Registry keyed by global `session_id` | H. Registry keyed by `(owner_uid, session_id)` |
|---|---|---|---|
| Isolation mechanism | Structural: a foreign id addresses the caller's own key | An equality check that every path must make | The lookup key contains the UID, so a foreign record cannot match |
| Missed-check risk | Low for isolation | A missed path is a hole (C-11) | Low: there is no function that resolves a session without a UID |
| First-creation race between users | None | Needs an atomic insert; one user can occupy another's id | None: separate records |
| Existence known | No; unknown and empty look alike, so 404 parity needs a checkpoint read | Yes | Yes |
| Deletion by user | Needs a prefix scan outside the saver API, or a client list | Query by owner | Query by owner |
| Lifecycle state | None | Yes | Yes |
| Sources of truth | One (key) | One (table) | One (table) |
| UID in storage keys | Yes (or a hash) | No | In the registry only, not in checkpoint keys |
| Extra storage | None | Table or map | Table or map |
| Durable restart | Follows the saver | Needs a durable table | Needs a durable table |
| Migration of old threads | Unreachable, not deleted | Deny or back-fill | Deny or back-fill |
| Wave-0 ledger `thread_id` (draft, unapplied) | Inherits a UID-bearing key | Unchanged | Inherits the internal id |

**A + B combined** was reviewed and is not recommended: the key and the table can disagree (C-11 M-6, C-13).

**Recommended: H.** Reasons: structural lookup safety like A, plus the existence and lifecycle information that GAP-DEL-1 needs. Cost: a registry must exist and be as durable as the checkpointer. If the owner wants the smallest change without deletion support, **A is a valid alternative**, with an explicit existence check for parity. AUTH-OD-04.

Compatibility with approved conditions: AC-14 approved both variants; H behaves like its Option A variant ("two independent threads") while keeping an explicit record.

## 3. Registry record

| Field | Notes |
|---|---|
| `owner_uid` | Verified UID. Part of the key |
| `session_id` | Public, server-generated UUIDv4. Part of the key |
| `thread_id` | Internal UUIDv4, unique, never sent or logged in clear |
| `status` | `ACTIVE`, `DELETING`, `DELETED` |
| `created_at`, `updated_at` | Server time |
| `version` | Optimistic check for status changes |

- Workflow status is **not** copied here; the checkpoint stays authoritative for it.
- Separate account record: `uid_hash`, `deleting_since`, used to refuse new sessions during and after deletion (deletion document §3).
- **Interface:** `create(identity)`, `resolve(identity, session_id)`, `begin_delete`, `finish_delete`, `list_owned(identity)`. No method resolves by `session_id` alone.

```
PostgreSQL shape (PROPOSED, for later owner SQL review; not a migration)
  session_registry(owner_uid, session_id, thread_id UNIQUE, status, version, created_at, updated_at,
                   PRIMARY KEY (owner_uid, session_id))
  account_tombstone(uid_hash PRIMARY KEY, state, created_at, updated_at, purge_after)
```

### 3.1 Creation: explicit or implicit

| | Explicit `POST /sessions` (recommended) | Implicit on first chat |
|---|---|---|
| Server-authorized creation | Yes | Only a label inside the caller's namespace |
| Uniform 404 on free text | Yes | No: an unknown id starts a run |
| Frontend change | `startNewPlan` asks the backend first | None |
| Backend down | A plan cannot be started (it can today) | As today |
| Unused records | One per auto-started session (GAP-SESS-1) | None |

AUTH-OD-05. Unused `ACTIVE` records with no checkpoint need an expiry rule (AUTH-OD-13).

## 4. Checkpointer isolation

**Guarantee (PROPOSED):** every checkpointer call made by the API uses a `thread_id` obtained from `resolve(identity, session_id)`. Adding a UID to the request alone gives no such guarantee; the guarantee comes from removing every path from client input to `thread_id`.

| Call site today | After |
|---|---|
| `main.py:718` config from `request.session_id` | Config from the resolved handle |
| `:454, :489, :663, :683` `aget_state` | Same config object |
| `:480, :507, :530, :552, :571` `aupdate_state` | Same |
| `:586` `astream`, `:727` `astream_events` | Same |
| `:719` `RunReportHandler(request.session_id)` | Hashed reference |
| `:735` error log | Hashed reference |

The client cannot supply `checkpoint_id` or `checkpoint_ns`: the config is built server-side (VERIFIED `:718`).

| Topic | MemorySaver | PostgreSQL saver |
|---|---|---|
| Separation | By `thread_id` key | By `thread_id` column; no owner column (VERIFIED `postgres/base.py:41-69`) |
| Owner knowledge | None | None |
| Restart | "all checkpoints are lost" (DOCUMENTED) | Kept. Validated 18 Nov on a disposable database (historical) |
| Registry pair | Memory: both lost together, so old ids give 404 | PostgreSQL: both kept |
| Unknown thread read | Allocates an entry (AF-10) | Reads nothing |
| Delete | `adelete_thread` (`memory/__init__.py:608`) | `adelete_thread`: three deletes in one pipeline (`aio.py:329-350`) |
| Atomic delete | Single process step | PostgreSQL pipelines form an implicit transaction, rolled back on error (DOCUMENTED); for this saver's autocommit pool: **must be verified** on a disposable database |
| Other tables | - | Does not touch the draft retry-ledger tables |
| Direct database access | Not applicable | Anyone with database credentials bypasses the API (SEC-02; firewall not fully verified) |

**Consistency cases**

| Registry | Checkpoint | Meaning | Handling |
|---|---|---|---|
| `ACTIVE` | None | Created, not yet run, or (memory saver replaced) lost | New run allowed; redo keeps the S1 answer |
| `ACTIVE` | Present | Normal | - |
| `DELETING` | Any | Interrupted deletion | 404 to the client; retried |
| `DELETED` or none | Present | Orphan (crash, old key, resurrection) | Unreachable; removed by a sweep |
| None | None | Unknown | 404 |

- **Ordering:** create registry first, checkpoint later; delete checkpoint first, registry last. No cross-store transaction is assumed.
- **Orphan sweep (PostgreSQL):** compares checkpoint thread ids with the registry. The saver's `alist` could supply thread ids; using it with no thread filter must be verified. A direct SQL query is the alternative. Not designed further here.
- **Legacy threads** keyed by a bare session id become unreachable but are **not deleted**. AUTH-OD-14.

## 5. Operation authorization

Common gate for every row: verify token; mismatch check; `resolve(identity, session_id)`; lock where stated; only then any checkpoint call.

| Operation | Request | Gate | First state access after the gate | Existing rule kept |
|---|---|---|---|---|
| Create | `POST /sessions` | Token; account not deleting | Registry insert | - |
| New run | Free text, nothing pending | Common + lock | `aget_state :663` | Profile date checks `:600-626` |
| Free text while paused | Free text | Common + lock | `:663` then `_closing_event` | R3: HOLD, nothing runs or is written |
| Pause | Graph interrupt | Within an authorized run | Checkpoint write | `graph.py:440` |
| Select | `{"type":"select"}` | Common + lock | `:489` | R3, no unknown-option fallback |
| Redo | `{"type":"redo"}` | Common + lock | `:454` | S1, target check |
| Resume | After select or redo | Same request | `:727` | Same |
| Reapproval | Inside select at logistics | Same request | `:586` | Old-session reapproval |
| Finalize | Select at logistics | Common + lock | `:489` | Finalize guards, accepted PASS |
| Retrieve | None today; HOLD re-sends the pause | If a read endpoint is added: common gate, no lock needed for a snapshot | `aget_state` | Read only |
| Delete session | `DELETE /sessions/{id}` | Token + resolve + lock | `adelete_thread` | - |
| Delete account data | `POST /account/deletion` | Token; recent sign-in (deletion document) | Registry list | - |

**Streaming:** the handler returns `StreamingResponse` only after the gate. A rejected request therefore produces no partial stream. Once streaming, a token that expires mid-run does not stop the run; the next request is checked again. INFERRED consequence, accepted unless the owner decides otherwise (AUTH-OD-03).

**R7:** logistics routing and finalization pauses (R7a/OD-3, under owner review) are graph behaviour and are not touched.

## 6. Concurrency (AD-8; separate from authorization)

| Case | Required behaviour (PROPOSED) |
|---|---|
| Two requests, one session | One runs; the other gets 409 and reads or writes no checkpoint |
| Two resumes | Same; validation uses state read under the lock |
| Resume during a run | 409 |
| Different sessions, same user | Parallel |
| Delete during a run | Mark `DELETING` (new requests get 404); wait a bounded time for the lock or cancel the run; then delete and re-check |
| Client disconnect | Lock released |
| Worker crash | Memory lock disappears with the process; advisory lock is released when its database session ends (DOCUMENTED) |

| Mechanism | Scope | Note |
|---|---|---|
| `asyncio.Lock` per internal thread id | One process | RD-14 option A; enough for a single worker |
| PostgreSQL session-level advisory lock | Several workers | RD-14 option B: "held until explicitly released or the session ends"; needs a dedicated connection per stream. Transaction-level locks do not span the stream |
| Idempotency key | Complement | RD-14 option D |

- **Where to acquire:** RD-14 preferred inside the generator because acquiring earlier can leak the lock if the generator never starts. With authorization moved before the stream, acquiring before the response allows a true 409. The leak is addressed by a response subclass that releases in `finally` around its `__call__`, plus release on any exception before the response is returned. This differs from RD-14's preference: AUTH-OD-11.
- The existing decision is design-only (RD-14). Nothing is implemented.
- **Single worker** is a stated limit until the shared registry and lock exist. With several workers and memory components the result is missing sessions (404), not cross-user access. INFERRED.
- The PostgreSQL saver serialises its own operations with one internal lock (`aio.py:364`), which does not make read-validate-write atomic. VERIFIED.

## 7. Status transitions
```mermaid
stateDiagram-v2
  [*] --> ACTIVE: POST /sessions
  ACTIVE --> ACTIVE: runs, pauses, finalize
  ACTIVE --> DELETING: delete requested
  DELETING --> DELETING: retry after failure
  DELETING --> DELETED: checkpoint absent, verified
  DELETED --> [*]: purge after retention
```
Finalized plans stay `ACTIVE` in the registry; "finished" is workflow state.

## 8. Unknowns to verify before implementation

| ID | Item |
|---|---|
| V-1 | Atomicity of `adelete_thread` on this pool, and behaviour when an error occurs midway |
| V-2 | `alist` without a thread filter for the sweep |
| V-3 | That a cancelled run writes nothing after deletion |
| V-4 | Lock release on disconnect before the first chunk, with Starlette 0.49.3 |
| V-5 | Cost and limits of a dedicated connection per stream |
| V-6 | Subgraph namespaces are removed with the thread (deletes filter by `thread_id` only: VERIFIED in source; behaviour to be tested) |
| V-7 | U3-U5 runtime observations (not executed) |

Sources: https://docs.langchain.com/oss/python/langgraph/persistence; https://docs.langchain.com/oss/python/langgraph/checkpointers.md; https://www.postgresql.org/docs/current/libpq-pipeline-mode.html; https://www.postgresql.org/docs/current/explicit-locking.html
