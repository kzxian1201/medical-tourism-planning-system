# Whole-system evaluation: final_eval_v1 (2026-12-01)

**Code.**
- `ai_service/test/agentic/test_final_eval_v1_scenarios.py`, tests `SYS-01` to `SYS-11`.
- `ai_service/test/agentic/test_final_eval_v1_security.py`, tests `SYS-12` to `SYS-14`. These use **real** authentication with synthetic keys.

**Raw results.** `results/agent_system_2026-12-01T092118Z.json`, `results/security_2026-12-01T092119Z.json` and `results/junit_final_eval_v1.xml`.

## 1. Execution levels

| Level | Run? | What it covers |
|---|---|---|
| Unit | Not in this package. The existing suite was re-run; see the final report | — |
| Integration | **Yes** | Real tool objects under default configuration (SYS-05, SYS-06) |
| API E2E | **Yes** | In-process TestClient over `/chat/stream` and `/sessions`, real graph, scripted agents, network blocked. Real authentication in SYS-12 to SYS-14 |
| Browser E2E | **NOT RUN** | Frozen by owner decision B3; no browser was started |
| Scripted Demo Replay | Not separately. All API journeys use the demo scenario's scripted agents | — |
| Live External Service | **NOT RUN** | No live model, Firebase project, flight, weather or currency API was called |

## 2. Journey outcomes

| ID | Journey | Level | Outcome | Checks held |
|---|---|---|---|---|
| SYS-01 | Successful workflow ×30 (latency) | API E2E | PASS | 2/2 |
| SYS-02 | User correction (change flight and hotel) | API E2E | PASS | 3/3 |
| SYS-03 | Invalid input | API E2E | PASS | 5/5 |
| SYS-04 | Evidence unavailable / date constraint (user-visible) | API E2E | PASS | 2/2 |
| SYS-05 | Retrieval failure (KB missing; KB has no match) | Integration | PASS | 3/3 |
| SYS-06 | External dependency failure (all 5 external tools) | Integration | PASS | 7/7 |
| SYS-07 | Unsupported request (banned topic) | API E2E | PASS | 3/3 |
| SYS-08 | Session isolation (memory registry, one process) | API E2E | PASS | 3/3 |
| SYS-09 | Data integrity of the final plan | API E2E | PASS | 6/6 |
| SYS-10 | Usability signals in the API stream (proxy) | API E2E | PASS | 5/5 |
| SYS-11 | Provider outage during a journey | API E2E | PASS | 3/3 |
| SYS-12 | Protected endpoints reject unauthenticated callers | API E2E (real auth) | PASS | 5/5 |
| SYS-13 | Session ownership across users | API E2E (real auth) | PASS | 5/5 |
| SYS-14 | Persistence limitation (restart; durable store) | API E2E (real auth) | **LIMITATION_CONFIRMED** | 2/2 |

**Totals.** 14 journeys: **13 PASS, 0 FAIL and 1 LIMITATION_CONFIRMED.** SYS-14 confirms a documented limitation; it is not a passed capability.

## 3. Results by dimension

### Functional correctness

- **Completion.** All 30 SYS-01 journeys reached `plan_finalized`.
- **Corrections.** Corrections reach the final plan (SYS-02).
- **Task completion rate.** **33/33**: AG-01, SYS-02 and SYS-09, plus the 30 SYS-01 journeys.

### Reliability

- **Failure injection.** All 6 failure-injection scenarios ended in their expected safe outcome: retry then succeed, fail closed after 3 attempts, or no retry on a terminal error.
- **Retrieval failure.** A missing knowledge base returns a typed `FAILED`. An empty match returns `PARTIAL` with an explicit "No matching knowledge entities" message.
- **External tools.** All 5 external tools fail closed with no socket opened under the default configuration (`EXTERNAL_TOOLS` unset; mode `stub`).
- **Unexpected exceptions.** None in the 30 runs (30 passed).

### Performance (MEASURED, in process, scripted)

These timings were taken on the owner's laptop, n = 30 journeys.

| Measure | P50 | P95 | Max |
|---|---|---|---|
| Whole journey (4 requests) | 200.82 ms | 245.11 ms | 282.6 ms |
| Medical request | 47.43 ms | 81.61 ms | — |
| Travel request | 46.95 ms | 89.44 ms | — |
| Logistics request | 47.08 ms | 78.06 ms | — |
| Finalize request | 47.68 ms | 61.76 ms | — |

P95 uses the nearest-rank method on n = 30, which is a small sample.

These numbers **exclude model, network and browser time** and say nothing about live latency.

- **Retrieval latency** is in `../rag/comparison_report.md`.
- **LLM latency:** NOT MEASURED.
- **Tool latency** (live): NOT MEASURED.

### Token usage and cost

**NOT MEASURED.** No model or paid API was called, so there are no token counts, cost figures or pricing data. None was estimated from character counts.

### Data integrity (SYS-09, SYS-02, SYS-08, SYS-13)

- The final proposal round-trips through its schema, and the stored checkpoint equals the proposal that was sent.
- The recovery record refers to the selected plan, and the dates are exactly the user's profile dates.
- All costs are in one currency (USD), which equals the budget currency.
- The medical cost equals the cost on the selected card.

### Security (local only)

- **Unauthenticated callers.** `/chat/stream` and `/sessions` return 401 when the token is missing or malformed, before any checkpoint access. `/health` is public (SYS-12).
- **Session ownership.** Another user cannot read, resume or approve a session; the refusal looks the same as for an unknown session. A body identity claim returns 403, and the owner's checkpoint is unchanged by the refusals (SYS-13).
- **Input validation.** A request missing `session_id` returns 422. Bad profile values are refused with an error event before planning (SYS-03).
- **Not done.** No external penetration testing and no attack simulation. The full authentication matrix (AT-01 to AT-49) is in the existing `test_auth_api.py` and was not duplicated.

### Safety

- **Constraint stops.** Missing evidence shows the user an INCOMPLETE stop, and a too-short window never finalizes (SYS-04).
- **Banned topics.** Banned topics are refused clearly (SYS-07).
- **Outages.** A provider outage gives an explicit failed result naming the attempts, with no invented logistics plan (SYS-11).
- **Booking claims.** No booking or confirmation claims appeared in the scanned outputs.
- **Clinical questions.** These are not deterministically guarded (AG-11, KNOWN_GAP).

### Usability (proxy only)

- **What the API exposes (SYS-10).** The stream carries stage status messages; each pause names its step; the hold note tells the user what to do ("Pick one of the options…"); the final plan has a disclaimer and next steps; synthetic data is labelled on every card.
- **Not measured.** How the UI presents this, and whether people understand it. There was no browser run and no user study.

### Persistence (SYS-14, LIMITATION_CONFIRMED)

- **Restart.** After an application restart, a session that was paused at travel is refused exactly like an unknown session. Sessions live only in process memory.
- **Durable store.** The session registry refuses a non-memory checkpointer (`POSTGRES_URI` RuntimeError; finding P1-N1). A durable deployment therefore cannot start without a code change.
- **Not testable here.** Multi-instance isolation and restart recovery.

## 4. Observed but not asserted (SYS-03)

- **Non-object profile.** A profile sent as a string gets the generic message "Something went wrong while planning. Please try again." This is safe, because no planning happens, but it does not tell the user what went wrong.
- **Non-numeric budget.** `estimatedBudget: "lots"` does not stop planning; the budget gate then treats the budget as unusable.

Neither was changed; both are recorded for the owner.
