# Known gaps and risks (consolidated)

2026-11-22. Adds to, and does not replace, `../authentication-master-execution/KNOWN_GAPS_AND_RISKS.md` (NF-01 to NF-14, R-01 to R-19, V-1 to V-18). AF-01 to AF-28 remain open. Static reading only; no test or probe was run.

## 1. Are the earlier findings still accurate?

| Check | Result |
|---|---|
| `git diff` hash | `e27652431d83b0f4`, unchanged since the architecture review |
| Files against the 11:54 backup | Only the five Wave 0.1 records differ, each a byte-exact append |
| Findings re-read in current source | AF-01 to AF-09, AF-11 to AF-16, AF-19, AF-21 to AF-24, AF-27: still accurate. AF-10, 17, 18, 20, 25, 26, 28: not re-read in full; the source hash is unchanged |
| Architecture document hashes | All eight equal the recorded values |
| Frozen evaluation artefacts | All nine equal the recorded values |
| FastAPI `yield` scope (plan addendum C.4) | Confirmed: the response is awaited inside the exit stack (`fastapi/routing.py`, `request_response`) |

## 2. New findings

| ID | Finding | Label | Severity | Handling |
|---|---|---|---|---|
| NF-15 | **Releasing the lock on disconnect is not enough.** uvicorn reports ASGI 2.3 (`h11_impl.py:203`), so Starlette cancels the stream task, and it never closes the body iterator (`responses.py`, `StreamingResponse`). `main.py:727` iterates `astream_events` without `aclosing`. The graph runs in its own task (`langchain_core/tracers/event_stream.py:1067`), cancelled only when that generator is cancelled or closed (`:1096-1105`). If the disconnect lands while a chunk is being sent, closing may wait for garbage collection, so the run could still write checkpoints after the lock is free | Source VERIFIED; combined effect INFERRED | High for Waves 3 and 4 | Close the run explicitly (`aclosing` at `main.py:727`, and close the body iterator), wait a bounded time, **then** release; otherwise keep the session busy. New AT-52. Also a likely mechanism behind AF-17 and V-3 |
| NF-16 | **Studio was used and left about 348.5 MB on disk** in `.langgraph_api/` (`.langgraph_checkpoint.1` to `.3.pckl`: 8.8, 120.5, 219.1 MB; `.langgraph_ops.pckl`), dated 2026-04-10, ignored by Git, with files of identical size in `backup/gocare_2026-11-01/`. The Studio runtime loads these pickles at start (`langgraph_runtime_inmem/checkpoint.py:58-76`, `langgraph/checkpoint/memory/__init__.py:694-695`, global Python) | VERIFIED names, sizes, code; contents not opened, UNKNOWN | Medium (local): privacy and code loading | **Corrects NF-05 and plan addendum B**, which saw only the two 6-byte `store*.pckl` files. AUTH-OD-23, 29 |
| NF-17 | `env.py:35-37` forces off `LANGCHAIN_TRACING_V2` and `LANGSMITH_TRACING`, but LangSmith reads `LANGSMITH_TRACING_V2` first (`langsmith/utils.py`, `get_env_var`). If it is `true`, for example from `.env`, the opt-out is bypassed and prompts, including profiles and identifiers, could go to a third party | Mechanism VERIFIED; whether set: UNKNOWN (`.env` not opened) | High if set | Known from the U3 investigation but never placed in a Wave. Wave 5 with AUTH-OD-20. **The owner can check now** that `.env` does not contain that name |
| NF-18 | Logging scope is wider than AF-12. Besides the sites listed there, these write user-derived, health-related or trip text: `web_research_tool.py:198`, `medical_knowledge_base_tool.py:247`, `city_to_iata_code_tool.py:212`, `search_flights_tool.py:285`, `get_weather_data_tool.py:139`, `insurance_quote_tool.py:56`, `calculate_budget_tool.py:155-158`, `travel_subgraph.py:313, 320` (verifier feedback) | VERIFIED code; log contents not read | Medium | AUTH-OD-19 decides the scope |
| NF-19 | A start-up check for the Firebase project id affects the 16 test files that run the application start-up, and CI (`.github/workflows/ci.yml`), which is in no earlier file register | VERIFIED | Medium | Supply it in the test fixture so that CI is not edited |
| NF-20 | Nothing caps `POST /sessions`: an authenticated user could grow the memory registry without limit, and the app auto-creates sessions (GAP-SESS-1) | Design gap | Medium | Cap and unused expiry (AUTH-OD-16, 13) |
| NF-21 | The five Wave 0.1 appendices and this folder are in no backup | VERIFIED for the appendices against the newest backup | Low | Wave 1 start backup (AUTH-OD-25) |
| NF-22 | PostgreSQL listens on `0.0.0.0:5432` and `[::]:5432` (process 7500; earlier records say 11708) | VERIFIED listener; reachability UNKNOWN (SEC-02) | Not changed | Not contacted. Owner topic |

**Confirmed, no change:** only the medical and travel **planner** prompts serialise the whole profile (`medical_subgraph.py:207-218`, `travel_subgraph.py:84`). The logistics prompt uses selected fields only. There are no Next.js API routes.

**Answered:** V-12 and R-17. B3 already allows `securetoken.googleapis.com` (`e2e/test_b3_demo_journey.py:71-72`), so its allow-list does not block a token refresh. Runtime NOT_TESTED.

## 3. Contradictions in the new instruction

| ID | Contradiction | Proposed handling |
|---|---|---|
| CT-15 | Studio is in Wave 5 of the instruction; Wave 2 needs the answer for its claim | AUTH-OD-23 asked now; without it Wave 2 proceeds and withholds the claim |
| CT-16 | "Workflow behaviour remains intact" and "S1 tests" against approved AUTH-OD-07: unknown sessions get 404 on every path, so free text no longer starts a run on an unknown id, and redo at the API no longer shows the S1 text for one | AUTH-OD-07 stands. S1 stays, and is tested, for a registered session with no checkpoint |
| CT-17 | "Continue automatically" against AUTH-OD-21 | AUTH-OD-25 |
| CT-18 | OS-level isolation or BLOCKED, while every OS-level method is prohibited or unproven | AUTH-OD-24. **The most important question in this package** |
| CT-19 | Two of the 13 deliverable names already exist | New folder; old records untouched |
| CT-20 | NC-1 to NC-9 listed; NC-10 was added in Wave 0 | NC-10 kept |
| CT-21 | "Protect all HTTP routes" against an accepted public `/health` | `/health` stays public with its five pinned keys |

## 4. Programme risks (changes only)

| ID | Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|---|
| R-13 | RAM: 1.976 GB free against 3 GB | **Occurring** | Tests cannot start | Owner frees memory; small batches |
| R-14 | Eight days to the 30 November demo | High | A half-finished cutover breaks the demo | Waves 1 to 3 first; snapshot before Wave 2; B3 must pass before the cutover is kept |
| R-20 | The cutover makes a restart visible: every session, including history, gives 404 (memory registry) | Certain | Demo interruption | Clear message and "start a new plan"; no restart during the demo |
| R-21 | Plan start will need the backend, and the auto-start effect does not handle a failed start (`SessionContext.tsx:648-653`) | High | Unhandled error on sign-in when the backend is down | Handle in Wave 2; AT-44 |
| R-22 | Same author again for this review | Certain | Missed defects | AUTH-OD-18 |

## 5. Verification items

Open: V-1 to V-7, V-9 to V-11, V-13 to V-18. V-8 answered from v7.8.0 source, to be repeated on installed files. V-12 answered. New:
- **V-19** The run stops before lock release, on disconnect during `send` and during a node (NF-15).
- **V-20** Real request size against 64 KB.
- **V-21** Dependency chaining: the lock must depend on the resolved session, because FastAPI goes on to later dependencies after a validation error in an earlier one (`dependencies/utils.py`, `solve_dependencies`).

## 6. Limits that remain after all Waves

Token window without revocation; one process; memory sessions; unverified profile content; no rate limiting; legacy threads not deleted; `log/`, backups and provider retention not cleaned; PostgreSQL paths untested; no OS-level network proof unless AUTH-OD-24 (d) is used; no independent review. **A passing local demo is not production readiness.**
