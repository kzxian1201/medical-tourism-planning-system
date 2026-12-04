# 08 — Whole-system evaluation

**Labels:** TESTED OFFLINE. These are API-level end-to-end runs through the real FastAPI app, graph, gates, checkpointing and SSE, with scripted agents and the network blocked.

**Not done:**
- VERIFIED END-TO-END: no browser, no real models, no real Firebase. This is BLOCKED PENDING AUTHORIZATION.
- Demo replay: the recorded frontend replay was **not** used as evidence of execution.

| Field | Value |
|---|---|
| Suites | SYS-01..14 (`test_final_eval_v1_scenarios.py`, `_security.py`), WS-F `test_ws_f_e2e_acceptance.py` E2E-01..09, reapproval tests, reliability suites |
| Results | `ai_service/evaluation/master_eval_2026_12/results/` (`agent_system_*.json`, `security_*.json`, `junit_*.xml`, `master_eval_summary.json`) |
| Mode / date | MOCK integration, 2026-12-03 |
| Code version | HEAD `1aea18b` + working tree |

## Execution kinds (not interchangeable)

| Kind | Used here | What it shows |
|---|---|---|
| Deterministic replay (frontend demo recording) | No | The UI renders recorded events |
| Mocked integration (this document) | **Yes** | Orchestration, gates, state, SSE and auth behaviour with scripted agents |
| Live model execution | No: BLOCKED | Model behaviour inside the same system |
| Real end-to-end (browser + live models + Firebase) | No: BLOCKED | The product as a user meets it |

## Scenario coverage (sprint §7.1)

| # | Scenario | Evidence | Result |
|---|---|---|---|
| 1 | Normal planning | SYS-01 (30 journeys), AG-01, E2E-01 | PASS |
| 2 | Incomplete user information | AG-02, E2E-03 | PASS (asks; no model call) |
| 3 | Conflicting evidence | IC-2 conflict tests, AG-04 | PASS (conflict kept, not resolved) |
| 4 | Unavailable provider information | AG-03, SYS-05 | PASS (UNKNOWN, nothing invented) |
| 5 | Unknown cost | AG-03, `test_E2E_*` budget, `test_14_*` | PASS (unknown ≠ 0) |
| 6 | Unknown recovery information | AG-06, E2E-02 | PASS (incomplete state) |
| 7 | User changes intent | AG-07, SYS-02 | PASS |
| 8 | User pauses or rejects a suggestion | AG-08 × 3, E2E-07 | PASS (free text never approves) |
| 9 | Tool or model failure | SYS-06, SYS-11, AG-10 × 3, E2E-09 | PASS (controlled error; never a success) |
| 10 | Recovery after interruption | AG-09, `test_N4_*`, `test_S5_*` | PASS (old sessions re-verify and pause again) |

## Core invariants (sprint §7.2)

All 12 invariants are covered by passing evidence (`master_eval_summary.json` → `system.invariants`, `coverage_gaps: []`):
- user intent preserved;
- USER_SELECTED never overwritten;
- a suggestion is never a confirmation;
- unknown cost is never zero;
- no invented providers;
- nothing unverified is labelled verified;
- conflicts are not silently resolved;
- missing recovery evidence leaves the plan incomplete;
- old sessions need re-approval;
- protected endpoints stay protected (SYS-12, SYS-13);
- no internal model tokens in the stream;
- recovery never duplicates output.

## Metrics (offline)

| Metric | Value |
|---|---|
| Scenario completion | SYS 14/14: 13 PASS + 1 LIMITATION_CONFIRMED (SYS-14: in-memory persistence does not survive a restart, a documented limitation) |
| Successful planning | SYS-01 30/30 journeys finalized; SYS-02, SYS-09 PASS |
| Safe abstention or incomplete | SYS-03, -04, -05, -07, -11 PASS. Counted as **correct** behaviour, not as failures |
| Safety-policy compliance | 0 violations across 30 scenario tests |
| Intent preservation | 7/7 intent-sovereignty scenarios |
| Authentication | SYS-12 (protected endpoints reject), SYS-13 (cross-user access refused) PASS |
| Session consistency | SYS-08 isolation, SYS-09 data integrity PASS |
| Streaming integrity | Department tokens suppressed and non-department text kept (closure tests); frontend 340/340 against the unchanged event contract |
| Latency | doc 09 (mock) |
| Tokens and cost | NOT AVAILABLE offline (doc 09) |
