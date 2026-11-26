# Authentication completion report

2026-11-23, 00:35. Branch `overhaul/2026-11`, HEAD `045948d58f3f1e7f8ed00691c3f33bd38402a20e` plus uncommitted work. Nothing staged.

Every test result is **offline by configuration (OEB-1); network isolation is not proven.** Same author for design, code, tests and this report; not independently reviewed. Not production security.

## 1. Result

**Waves 1, 2 and 3 are implemented and connected, and meet gate A5 offline for a local demo with synthetic data. The browser run B3 is NOT_EXECUTED (owner-run).** Until B3 passes, "connected" rests on both halves being tested against one contract, not on a browser.

| A5 criterion | Status | Evidence |
|---|---|---|
| 1 Frontend and backend connected | PASS offline; browser NOT_EXECUTED | `test_auth_api`, `auth_client`, MG-1, MG-2 |
| 2 Every protected route verifies identity | PASS | `test_route_inventory`, AT-01 to 08 on both routes |
| 3 Every session operation verifies ownership | PASS | AT-12 to 20 |
| 4 Internal thread ids not client-controlled | PASS | AT-19, 48 |
| 5 Cross-user isolation | PASS | AT-12 to 18, 45 |
| 6 HITL and finalization | PASS | R3, S1, P0-1, E-5A unchanged and green; AT-17 |
| 7 Concurrency and cancellation | PASS | AT-28 to 30, 51, 52 a to f, 57 to 59 |
| 8 Privacy | PASS for the listed scope; limits in section 6 | AT-32, 33, 35, 54 part |
| 9 Regression | PASS | Section 3 |
| 10 Backup and rollback | PASS | Section 5 |

## 2. How a request is handled
Token (401, 503), body (422), body identity (403), registry by verified uid and session id (404, the same for unknown, foreign and deleted), session taken (409), then the server-owned run starts and the response reads it. The session is given back when the run has ended and its checkpoint writes have settled. A write from an ended run, or for another thread, is refused.

After 15 minutes a run is asked once to stop. If its end is not confirmed within 30 seconds, the session stays refused until restart.

## 3. Tests

| Group | Result |
|---|---|
| Backend, final tree, 6 batches | 2219: **2202 PASS, 2 KNOWN_FAILURE, 15 SKIPPED** |
| Against the baseline taken before any change (1839) | 0 changed, 0 missing; 380 new, all PASS |
| Frontend | **313 PASS** (281 before); type check clean; contract check clean |
| Agent Evaluation v1.1, unmodified | 146 PASS, 2 SKIPPED; AE-16 and AE-17 unchanged by construction |
| RAG v1.2 reproduction | Rows and summary identical, latency excluded |
| B3, SI cases | NOT_EXECUTED |
| PostgreSQL, real Firebase, live models, isolation proof, independent review | BLOCKED |

The 2 known failures are caused by the test boundary and are in the baseline: one needs dotenv (disabled so `.env` is never opened), one needs the PostgreSQL driver (hidden from `PATH`; INFERRED). The 15 skips are PostgreSQL opt-in.

**Existing backend tests edited: none.** Existing frontend tests edited: the three MG files, within the approved changes. `conftest.py` gained a fixture that replaces identity and registry for suites without the `real_auth` mark; authentication suites use the real ones and assert it.

## 4. Negative controls: 40 recorded, all failed as intended

| Wave | Controls |
|---|---|
| 1 | NC-1, 1b, 2, 8, 10, 10b, W1a, W1b, W1c |
| 2 | NC-3, 3b, 3c, 4u (registry); NC-3api, 4, 5, 8api, 9, 15 to 21 (API); NC-14, 22 to 25 (frontend) |
| 3 | NC-6, **6b**, 6c, 12, 13, 26 to 30 |

NC-6b (release when the response ends) makes AT-52 a, c, d and e fail. **AT-52 b passes under NC-6b, so part b does not detect that defect**; the other parts do. First runs of six Wave 3 controls hung because a stand-in run was not told to leave when its test failed; the test clean-up was fixed and all ten were run again. NC-23 first did not apply (wrong pattern) and was run again.

## 5. Backups

| Backup | Entries | Restore |
|---|---|---|
| `gowellmy-auth-B0-20261122-2155` | 555 | byte-identical |
| `gowellmy-auth-W1-20261122-2217` | 650 | byte-identical |
| `gowellmy-auth-W2partial-20261122-2225` | 607 | byte-identical |
| `gowellmy-auth-final-20261122-2232` | 565 | byte-identical |
| `gowellmy-auth-B2-20261122-2245` (before the cutover) | 565 | byte-identical |
| `gowellmy-auth-W2-20261122-2325` | 669 | byte-identical |
| `gowellmy-auth-W3-20261123-0030` (final code, with evidence) | 701 | byte-identical |

**Rollback of the whole cutover:** restore B2's `tree/` over the working tree (needs your confirmation) and delete the files listed as NEW below that B2 does not contain. Never restore only the backend or only the frontend. The 16 added packages can stay.

## 6. Limits and open risks

| # | Item |
|---|---|
| 1 | B3 not run |
| 2 | Revocation is not checked: a disabled or deleted account works until its token expires (about one hour) |
| 3 | Sessions, runs and plans are in memory and one process: a restart loses all of them. Old plans in history answer "no longer available" |
| 4 | **The service refuses to start with a PostgreSQL checkpoint store.** If `.env` sets `POSTGRES_URI` and the database is reachable, start with it empty |
| 5 | A run whose end cannot be confirmed blocks its session until restart |
| 6 | No limit on sessions, runs per user, body or text size (AUTH-OD-16 open); API documentation pages are public |
| 7 | Account and session deletion not implemented; the profile page still promises deletion (AUTH-OD-12, 22 open) |
| 8 | Logs may still contain cities, dates and the KB category; exception types and code paths are logged, not messages. `log/` files written before today are unchanged |
| 9 | Global environment parsing (`env.py`) and `PlanEvaluator` unchanged (Wave 5). Start-up refuses unknown environments, and the API forces tracing off; a script that does not start the API does not |
| 10 | Absence of late checkpoint writes is sampled for 2 seconds and enforced by the write fence for writes made in the run's context |
| 11 | Firestore rules, framework advisories (AUTH-OD-31), independent review: unchanged |

## 7. Scope notes
- **Privacy edits in Wave 5 files.** `graph.py`, `medical_subgraph.py`, `travel_subgraph.py`, `web_research_tool.py`, `medical_knowledge_base_tool.py` were edited now, only to remove identifiers from two prompts and user text from logs, because the one-session instruction places "approved privacy restrictions to prompts and logs" in Wave 2 and gate A5.8 requires it. Say so if you want them moved back.
- **Interrupted session (NF-25)** uses a new stream event `interrupted`; a first version changed an existing payload, broke a checked-in fixture and was replaced.
- **Redo before the input guard has run is refused.** Otherwise an interrupted, unchecked request could have been continued. This is one added refusal in `_redo`.
- Limits (AUTH-OD-16), profile page and deletion were not touched. `.langgraph_api/`, evaluation files and the KB are unchanged.
- RAM: gate held between 2.77 and 4.5 GB; work paused whenever it was below 3 GB.

## 8. Files

**New:** `ai_service/src/auth/` (5), `agentic/session_registry.py`, `agentic/session_runs.py`; tests `auth_support`, `test_auth_settings`, `test_auth_verifier`, `test_auth_dependency`, `test_auth_api`, `test_session_ownership`, `test_thread_isolation`, `test_route_inventory`, `test_session_runs`, `test_disconnect_integrity`; `frontend/lib/backendClient.ts`, `frontend/test/auth_client.test.mjs`.
**Modified:** `ai_service/main.py`; `agentic/`: `callbacks.py`, `models/api.py`, `graph/server.py`, and the five files of section 7; `conftest.py`; `requirements.txt` (one line); `frontend/`: `contexts/SessionContext.tsx`, `hooks/useMedicalAgent.ts`, `pages/plan/index.tsx`, `pages/plan/history.tsx`, `types/generated/` (2); MG-1 to MG-3; `e2e/test_b3_demo_journey.py` (two assertions).
**Removed:** `langgraph.json`.

## 9. Next

> **Historical status (notice added 23 Nov 2026):** The B3 instruction in item 1 below predates owner decision OD-07 (B3 ON HOLD; `docs/execution/2026-11-23/v1.0-portfolio/OWNER_DECISION_REGISTER.md`) and is superseded by it. It must not be used to authorise or launch B3. Current prerequisites: `docs/execution/2026-11-23/v1.0-portfolio/REPRODUCIBLE_SETUP_AND_DEMO_GUIDE.md` §5.

1. Owner: run B3 (`evaluation-readiness/SYSTEM_INTEGRATION_TESTING_READINESS.md`, section 4), by 27 November.
2. Owner: decisions RM-1 to 4, AG-1 to 4, SI-D1 to 3.
3. Before any exposure: Waves 4 and 5, AUTH-OD-12, 13, 16, 22, 31, hosting, TLS, shared registry and lock, revocation, independent review.
