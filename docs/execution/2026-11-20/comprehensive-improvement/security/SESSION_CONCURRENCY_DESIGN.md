# Per-session concurrency design (PROPOSED; not implemented)

## Need (verified)
`POST /chat/stream` reads the checkpoint, validates the decision, writes with `aupdate_state` and resumes with
`astream_events` (`main.py:450-744`). Nothing serialises two requests for the same `thread_id`. R3 rejects a
**second sequential** identical submit (`test_SN2_second_identical_submit_is_rejected`), but two requests that
both read the same paused state before either writes can both pass validation and both resume.
Risks: duplicate resumes, interleaved checkpoint writes, two concurrent model runs (cost), stale state shown.

## Proposed design
1. **Lock per thread**: in-process `asyncio.Lock` keyed by `thread_id` (single worker); for multiple workers
   or PostgreSQL deployments, a PostgreSQL advisory lock `pg_try_advisory_xact_lock(hashtext(thread_id))`
   held for read-validate-write; the stream itself runs after the write.
2. **Busy response**: if the lock is held, return `409 busy` (SSE error event) immediately; never queue.
3. **Idempotency key**: the frontend sends a decision id; the server stores the last applied id in state and
   treats a repeat as a no-op that re-sends the current pause.
4. **Ordering**: validation always against the state read under the lock.
5. **Failure recovery**: lock released in `finally`; transaction-scoped advisory lock releases on disconnect;
   a crash mid-stream follows the existing OD-4 resume semantics.
6. Key the lock by owner-keyed thread id once SEC-01 lands.

## Acceptance criteria
- Two concurrent identical selections → exactly one `aupdate_state`, one resume; the other gets busy/no-op.
- Two concurrent different selections → one applied, the other rejected against the new step.
- Concurrent redo + select → one wins; state consistent; no duplicate model calls (fake-model call count).
- Lock released after errors and client disconnects (test with a failing fake provider).
- Existing R3, P0-1, OD-4, E-5a suites unchanged and green.

Authorization: production change to `main.py` → owner approval. Dependencies: none for the in-process lock;
SEC-01 for owner-keyed locks.
