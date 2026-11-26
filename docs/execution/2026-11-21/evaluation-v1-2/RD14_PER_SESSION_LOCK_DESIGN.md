# RD-14 per-session lock design (DESIGN ONLY: nothing implemented; concurrency safety NOT achieved)

## Current behaviour (inspected)
`POST /chat/stream` (`main.py:711-744`) returns a `StreamingResponse` at once. All work happens inside
`event_generator()`:

1. `_prepare_stream_input` reads the checkpoint, validates the decision (R3) and writes with `aupdate_state`.
2. `astream_events(..., version="v2")` resumes the graph and streams events.
3. `_closing_event` reads the final state.

Nothing serialises two requests that share a `thread_id`. R3 rejects a second **sequential** submit (SN2), but two concurrent requests can both validate against the same pause.

## Requirements
| Concern | Required behaviour |
|---|---|
| Same-session concurrency | at most one request mutates or streams a thread at a time |
| Different sessions | fully parallel; no global lock |
| Duplicate submission | the second identical decision is a no-op that re-sends the current pause, or a "busy" event; never a second resume |
| HITL pause/resume | validation runs against state read **under** the lock; free text still HOLDs (R3 unchanged) |
| Checkpoint consistency | read → validate → `aupdate_state` → stream → closing read all under one lock |
| Streaming interruption / cancellation | client disconnect cancels the generator; the lock is released in `finally`; an interrupted run follows the existing OD-4 semantics (attempt count kept) |
| Timeout and stale locks | a lock held longer than a maximum run time (≥ OD-4 total time budget plus margin) is treated as stale; recovery = expire, log, allow the next request |
| Observability | log acquire, contention, busy responses, hold time and stale expiry per thread id (hashed), no profile data |

## Alternatives
| Option | Mechanism | Pros | Cons | Fit |
|---|---|---|---|---|
| A. In-process `asyncio.Lock` per thread id | dict of locks (weak references), acquired at the top of `event_generator` | no dependency, simple, matches the single-worker demo | only one process; not shared across workers or after restart | **demo / single worker** |
| B. PostgreSQL advisory lock | `pg_try_advisory_lock(hashtext(thread_id))` on a dedicated connection for the stream's duration | works across workers; released automatically when the connection closes | needs a session-scoped connection per stream; only on the PostgreSQL deployment | multi-worker production |
| C. Lease row (Wave-0 1C style) | row with `lease_until`, compare-and-set | explicit stale-lease recovery; auditable | schema change (1C still under review) | later, with 1C |
| D. Idempotency key only | client decision id stored in state; repeats ignored | handles retries and double clicks | does not stop two different concurrent decisions | complement to A/B |

Recommendation for approval: **A + D now**, B when a multi-worker PostgreSQL deployment exists.

Where to acquire:
- (i) Inside the generator: simple, and release always happens in `finally`. "Busy" can only be an SSE error event, because the 200 response has already started.
- (ii) Before returning `StreamingResponse`: allows HTTP 409. The lock must then be released if the generator never starts, which is more error-prone.

Prefer (i), with `try_acquire` (no waiting).

## Concurrency test plan (to write after approval; fake agents, in-memory checkpointer)
| ID | Scenario | Pass condition |
|---|---|---|
| CC-1 | two identical selects sent concurrently at the travel pause | one `aupdate_state`, one resume; the other gets busy or no-op; the fake agent call count equals a single run |
| CC-2 | two different selects concurrently | one applied; the other rejected against the new state |
| CC-3 | select and redo concurrently | one wins; state consistent; no duplicate planner calls |
| CC-4 | free text during a running resume | busy or HOLD; nothing written |
| CC-5 | two different sessions concurrently | both complete; neither blocked |
| CC-6 | client disconnect mid-stream | lock released; next request proceeds; attempt count per OD-4 |
| CC-7 | provider failure mid-run | lock released; FAILED per OD-4 |
| CC-8 | stale lock beyond the maximum hold time | expired and logged; next request proceeds |
| CC-9 | regression | R3, P0-1, OD-4, E-5a suites unchanged and green |

Dependencies: none for A + D. B needs a deployment decision; owner-keyed locks need SEC-01.
Authorisation needed: implementation touches `main.py` (production) and needs separate approval.
