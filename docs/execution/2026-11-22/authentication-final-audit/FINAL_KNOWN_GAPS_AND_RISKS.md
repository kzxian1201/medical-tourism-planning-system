# Final known gaps and risks

2026-11-22. One consolidated risk list. Severity is for an exposed deployment unless marked (programme). Detail stays in the cited records. AF-nn: architecture threat model. NF-nn: master-execution and consolidated registers; NF-23 to NF-27 are new here. Every item is OPEN.

## 1. Risk list

| ID | Severity | Risk | Sources | Handling |
|---|---|---|---|---|
| C1 | Critical | No backend identity | AF-01, 03, 28 | Waves 1, 2 |
| C2 | Critical | No session ownership: read, change, resume, finalize and overwrite another user's plan by id | AF-02, 04 to 07, 21; AE-17 | Wave 2 |
| H1 | High | No concurrency control | AF-11, CONC-01 | Wave 3 |
| H2 | High | Checkpoint writes may outlive the response and a response-scoped lock | NF-15, AF-17 | Wave 3, AUTH-OD-11, 30; AT-52 |
| H3 | High | No check can return an HTTP status before streaming | AF-08 | Wave 2 |
| H4 | High | Account deletion leaves backend data; the button does not work | AF-14, 15; GAP-DEL-1 | Wave 4 |
| H5 | High | Unknown environment names count as development | AF-19 | Wave 5 |
| H6 | High | Studio has no authentication (if ever started and reachable) | NF-01, 07 | AUTH-OD-23 |
| H7 | High | Tracing opt-out can be bypassed (if the variable is set) | NF-17 | Wave 5; owner check |
| H8 | High | Emulator and Google variables, including from `.env`, could weaken the SDK | NF-02, 03, 04 | Wave 1 refusals |
| H9 | High | SDK and `google-auth` leave checks to the wrapper | AF-20, NF-09, CT-03 | Wave 1; AT-02 to 05 |
| H10 | High (programme) | Recommended SDK release conflicted with a pinned package | NF-23 | 7.4.0; resolver stop |
| H11 | High (programme) | No approved OS-level isolation | CT-18 | AUTH-OD-24 |
| H12 | High (programme) | RAM below the gate; eight days to the demo; cutover in between | R-13, R-14 | Owner frees RAM; demo protection date |
| H13 | High (programme) | Same author for design, code, tests and audits | R-15, R-22 | AUTH-OD-18 |
| M1 | Medium | Unbounded bodies; unknown ids allocate memory | AF-09, 10 | Waves 2, 5 |
| M2 | Medium | Identifiers and user or health text in logs and reports | AF-12, NF-18, GAP-OBS | Waves 2, 5 |
| M3 | Medium | Identifiers sent to the model provider | AF-13 | Wave 5 |
| M4 | Medium | Single-plan deletion leaves checkpoints | AF-16 | Wave 4 |
| M5 | Medium | Restart: today divergent answers; after cutover 404 for every session | AF-18, R-09, R-20 | Wave 2; message |
| M6 | Medium | Frontend sends `user_id` from a document | AF-24 | Wave 2 |
| M7 | Medium | Certificate request could wait 120 s | NF-08 | Wave 1 |
| M8 | Medium | 348.5 MB of unprotected Studio state of unknown content; loading runs pickle | NF-16 | AUTH-OD-29 |
| M9 | Medium | Cutover touches many tests and start-up | R-06, NF-19 | AUTH-OD-27 |
| M10 | Medium | No cap on sessions or runs | NF-20 | AUTH-OD-16 |
| M11 | Medium | Interrupted run leaves a session that cannot recover from the page | NF-25 | AUTH-OD-30; AT-53 |
| M12 | Medium | Absence check recreates an empty thread | NF-26 | AT-55 |
| M13 | Medium | Starlette 0.49.3 advisories; `requests` 2.32.5 and `langsmith` 0.6.6 advisories | NF-27 | AUTH-OD-31 |
| M14 | Medium | Plan start will need the backend; auto-start does not handle failure | R-08, R-21 | Wave 2 |
| M15 | Medium | K1 is outside the documented path | R-03 | V-14; stop rule |
| M16 | Medium | PostgreSQL listens on all interfaces; firewall not fully verified | NF-22, SEC-02 | Out of scope; owner |
| M17 | Medium | Importing the test tree starts the application stack (`log/`, `.env`) | NF-11, 12 | OEB-1 |
| L1 | Low | Public API documentation | AF-22 | Wave 5 |
| L2 | Low | Wide CORS methods and headers | AF-23 | Wave 5 |
| L3 | Low | Chat stream not aborted on sign-out (re-searched: no abort call for it) | AF-25 | Wave 2 |
| L4 | Low | Predictable id fallback | AF-27 | Wave 2 |
| L5 | Low | Restored files differ in line endings; restore lacks run data | NF-13, 14, R-19 | B0 |
| L6 | Low | Recent records in no backup | NF-21 | B0 |
| L7 | Low | Dormant LangSmith feedback path | NF-24, PR-12 | Wave 5 |
| L8 | Low | Unwired Wave 1 may look like protection | R-05 | Statement in every record |
| L9 | Low | Prompt text change may alter model behaviour, unmeasured | R-16 | Stated |

**Counts: 2 critical, 13 high, 17 medium, 9 low (41).**
AF-26 (no outage behaviour today) is covered by C1. NF-05, NF-06 and NF-10 are closed: NF-05 replaced by NF-16, NF-06 by L6, NF-10 answered from source.

## 2. New findings

| ID | Finding | Label |
|---|---|---|
| NF-23 | `firebase-admin` 7.8.0 needs `google-api-core>=2.44.0`, which needs `requests>=2.33.0` (pinned 2.32.5) and adds `opentelemetry-api`. 7.5.0 to 7.7.0 cap `cryptography<44` (50.0.2 installed). 7.4.0 shows no conflict | DOCUMENTED (PyPI metadata, 2026-11-22); resolver NOT_EXECUTED |
| NF-24 | `evaluators/plan_evaluator.py:50` creates a LangSmith client regardless of the tracing switch; no caller | VERIFIED (first recorded 20 Nov, PR-12) |
| NF-25 | After an interruption in `medical_dept` (or a guard node) the closing event raises `ValueError` (`main.py:192`), shown as a generic error on every free text; no test covers that message | Error path VERIFIED; that an interruption leaves that next node INFERRED; NOT_EXECUTED |
| NF-26 | `aget_tuple` on a deleted thread recreates an empty MemorySaver entry | SOURCE |
| NF-27 | PyPI lists advisories for Starlette 0.49.3 (Host and path reconstruction, static files on Windows, `HTTPEndpoint`, form limits; fixed in 1.0.1 to 1.3.1), `requests` 2.32.5 (CVE-2026-25645, fixed 2.33.0) and `langsmith` 0.6.6 (three). The application uses no static files, forms, class endpoints, `request.url` decisions or `TracingMiddleware` (searched). Not in the 20 Nov dependency assessment by name search | DOCUMENTED; relevance VERIFIED by search |

## 3. NF-18 list (for AUTH-OD-19)
`main.py:735`; `callbacks.py:80, 105-108, 139, 222-223`; `graph.py:83`; `medical_knowledge_base_tool.py:148, 247`; `web_research_tool.py:198`; `city_to_iata_code_tool.py:212`; `search_flights_tool.py:285`; `get_weather_data_tool.py:139`; `insurance_quote_tool.py:56`; `calculate_budget_tool.py:155-158`; `travel_subgraph.py:313, 320`; browser console `SessionContext.tsx:231, 255, 457`. Generic exception logging may also carry text (not enumerated: UNKNOWN).

## 4. Contradictions

| ID | Status |
|---|---|
| CT-01 to CT-14 | As recorded; CT-07 withdrawn in Wave 0.1 |
| CT-15 Studio timing | Open: AUTH-OD-23 |
| CT-16 S1 and uniform 404 | Resolved by approved AUTH-OD-07 |
| CT-17 Automatic continuation | Open: AUTH-OD-25 |
| CT-18 Isolation | Resolved in principle by the audit instruction; boundary approval open: AUTH-OD-24 |
| CT-19, 20, 21 | Resolved (new folder; NC-10 kept; `/health` public) |
| CT-22 (new) | "Complete today" against a failed RAM gate and prohibited installs: not realistic; see the master plan |
| CT-23 (new) | 17 Nov design allowed the Auth emulator; AUTH-OD-08 and NF-02 refuse it. AUTH-OD-08 wins; category 6 is rules only |

## 5. Verification items

| Answered | Open | Blocked |
|---|---|---|
| V-8 (7.4.0 and 7.8.0 verifier identical), V-12, V-18 (source) | V-4, V-5, V-6, V-9 to V-11, V-13 (metadata done, resolver open), V-14 to V-17, V-19 (mechanism known, run open), V-20, V-21 | V-1, V-2 (PostgreSQL), V-3 until Wave 3, V-7 (U3) |

## 6. What remains after all Waves
Token window without revocation; one process; memory sessions; unverified profile content; no rate limiting; legacy threads, logs, backups and provider copies not deleted; PostgreSQL paths untested; framework advisories; network isolation not proven; no independent review. **A passing local demo is not production readiness.**

## 7. New findings (2026-11-22 evening, pre-flight)

| ID | Severity | Finding | Handling |
|---|---|---|---|
| NF-28 | High (programme) | Three frontend test files are outside the manifest and AUTH-OD-27 but cannot pass after the Wave 2 cutover (MG-1 to MG-3) | Owner approval before Wave 2 |
| NF-29 | Medium | Continue-to-safe-pause has no approved time limit; a run that never ends keeps its session at 409 until restart (MG-8) | Owner value before Wave 3 |
| NF-30 | Medium (programme) | RAM fell from 4.36 to 1.55 GB within two minutes of the first reading, while start-up programs loaded. One passing reading does not mean the gate stays open | Re-read before every gated step |
| NF-31 | Low (programme) | Scope contradictions MG-4 to MG-7 | Listed; not resolved by assumption |

Sections 1 to 6 are unchanged: every earlier item is still OPEN.

**Status change (2026-11-22, second owner message):** NF-28 and NF-29 are decided (MG-1 to MG-3, MG-8) and not yet implemented. Accepted limits for the local demo: a disabled or deleted account's token works until it expires; sessions are lost on restart; a run whose termination cannot be confirmed leaves its session unusable until restart.

## 8. After execution (2026-11-22)

| ID | Severity | Finding |
|---|---|---|
| WB-1 | High (programme) | Frontend scope contradiction blocks the Wave 2 cutover (`IMPLEMENTATION_PROGRESS.md` entry 3) |
| NF-32 | Info | Observed on SDK 7.4.0: unsigned token accepted under the emulator variable; `exp: NaN` accepted; `auth_time` ignored; `TypeError` on text times; unreadable certificate response reported as invalid token. All closed in the wrapper and tested |
| NF-33 | Low | A malformed certificate response that is valid JSON may give 401 instead of 503 (both deny). A cached bad response would last for its max-age (INFERRED) |
| NF-34 | Low | 16 packages added; gRPC, storage and Firestore clients come with the SDK and are not used |
| L8 | Low | Wave 1 and the registry are not wired: **they protect nothing yet** |

C1, C2 and H1 to H4 remain OPEN. H6 (Studio): project entry point removed; the global Studio package and the historical files remain. H8 and H9: closed at component level only.

## 9. After Waves 2 and 3 (2026-11-23)
C1, C2, H1 to H3, M5, M6, M11, L3, L4: closed **offline, for the local single-process demo**. H4, M1, M4, M10: open (Wave 4, AUTH-OD-16). H5, H7: closed for the API start-up only. M2, M3: closed for the listed scope. H6: project entry removed. H11, H13: open. NF-25: closed offline. NF-28 to NF-31: closed. Current limits: `../../2026-11-23/AUTHENTICATION_COMPLETION_REPORT.md`, section 6.

| ID | Severity | Finding |
|---|---|---|
| NF-35 | Medium | After the cutover the service refuses a PostgreSQL checkpoint store; a launch that relies on it stops with a message |
| NF-36 | Medium | Frontend and backend have not been exercised together over HTTP after the cutover (B3 pending) |
| NF-37 | Low | AT-52 b does not fail under NC-6b |
| NF-38 | Info | RAG dataset v1.2 cannot rank retrieval methods: recall@3 37/38; precision@3 0.412 of a possible 0.421 |
