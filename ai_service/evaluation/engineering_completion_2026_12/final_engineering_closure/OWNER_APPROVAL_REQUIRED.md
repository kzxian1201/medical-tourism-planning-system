# Owner approvals required

| Field | Value |
|---|---|
| Date | 2026-12-02 |
| Code baseline | `overhaul/2026-11` HEAD `c20b21c` + uncommitted working tree (see `BASELINE_STATE.md`) |
| Evidence class | Approval package - nothing executed |


| # | Operation | Target | Model / service | Requests | Max cost | Credentials | Outputs | Containment |
|---|---|---|---|---|---|---|---|---|
| 1 | Live LC-A + LC-B runs | local harness, Gemini API | gemini-3.5-flash-lite | <= 260 (2 x 130) | USD 3.00 (2 x 1.50, cost guard) | `GOWELL_TEST_GOOGLE_API_KEY` (isolated) + 2 authorisation files dated the run day | per-call tokens/latency, traces, scored checks | pinned model, call caps, pre-dispatch cost guard, no retry, synthetic scenarios |
| 2 | Choose an officially listed planner model for `config.py` (`gemini-3.7-flash` is not listed) | configuration | owner choice (e.g. a listed Flash model) | 0 | 0 | none | config change by owner decision | rollback: revert the variable |
| 3 | Switch default retrieval to BM25 | deployment config `GOWELL_KB_RETRIEVAL=bm25` | - | 0 | 0 | none | - | rollback: unset the variable |
| 4 | Create the synthetic Firebase account | `gowell-my-demo` Authentication | Firebase | - | 0 | owner's console access | 4 signed-in E2E results | delete/rotate after the run |
| 5 | Durable persistence (P1-N1) | infrastructure | Postgres | - | - | - | needed only for a pilot | - |
| 6 | Commit / push of this work | git | - | - | - | - | - | owner action only |

Recommended order: 2 -> 1 (LC-A, LC-B) -> 3 (if LC-B is not worse) -> 4.
