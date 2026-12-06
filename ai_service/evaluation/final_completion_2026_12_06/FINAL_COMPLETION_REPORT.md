# GoWell MY: final engineering, evaluation and production-gap closure (2026-12-06)

**Status: `ENGINEERING_COMPLETE — LIVE EVALUATION BLOCKED_BY_OWNER_APPROVAL`**

> **Pass 2 (same day, §12) supersedes parts of this pass.**
> - It found and fixed **two P1 defects** with the local model and real errors, so "no reproducible P0 or P1" holds for pass 1 only.
> - It ran real external tools (Serper, ExchangeRate-API, Open-Meteo, MCP fetch) within a USD 10 ledger (≈ USD 0.01 used).
> - It ran a real-browser signed-out E2E and a full backend suite on disposable PostgreSQL (3893/0/2).
> - Pass 2 status: **`STAGED_AND_REAL_TOOL_EVALUATION_COMPLETE — HOSTED LLM AND SIGNED-IN E2E BLOCKED`**.

> **Pass 3 (§13)** integrated MCP into the agents (opt-in), fixed S-04, S-05/S-08 and S-06 plus an ended-run HOLD gap found by the local LLM, and re-ran everything (backend 3947/0/2, frontend 350/350). Status: **`ENGINEERING_CLOSED — MCP INTEGRATED (OPT-IN) — SIGNED-IN E2E AND HOSTED LLM BLOCKED`**.

This pass re-verified the committed, pushed state of `overhaul/2026-11` (b3f8989) rather than an uncommitted working tree. It ran every evaluation that is safe and locally executable and found no reproducible P0 or P1 code defect. It corrects one stale governance figure and records one operational gap: the scheduled workflows have never run.

- No hosted model, external tool, real Firebase project or deployment was touched.
- The only network use was one read-only read of public GitHub Actions run metadata.

The project is ready for a **reproducible portfolio demonstration in scripted mode**. It is **not production-ready**: see §9.

---

## 1. Baseline (Phase A)

| Item | Observed |
|---|---|
| Branch / HEAD | `overhaul/2026-11` @ `b3f8989`, equal to `origin/overhaul/2026-11` |
| `main` | `e5bc791` (= `origin/main`); the branch is 4 commits ahead (feab369, 226f795, ef29727, b3f8989) |
| Tracked tree | clean at start |
| Untracked owner paths (preserved, not committed) | `.claude/`, `1`, `c`, `Claude outputs/`, `GoWell MY UIUX.pdf`, `current uiux.odp`, the FYP report PDF, `docs/reference/original-fyp`, the 32 MB walkthrough `.webm` |
| CI on b3f8989 | run 47534138502 **success** (backend, backend-postgres, frontend) |
| CI on main e5bc791 | run 47468528795 **success** |
| Free RAM | 3.09–3.16 GB at heavy-step start (gate met); dipped to 1.67 GB during the backend run because of other applications (Defender, VS Code, Discord), then recovered |

**Inventory (implementation → evidence → gap):**

| Area | Existing implementation | Evidence (this pass) | Remaining gap | Risk | Action |
|---|---|---|---|---|---|
| Agent graph | LangGraph, 3 R3 interrupts, verifier binding, intent-sovereignty labels | 30/30 scenarios, 137/137 checks (scripted agents) | live-model reasoning unmeasured | M | blocked (owner approval) |
| RAG | BM25 runtime default (FTS5), keyword override, record-level governance | 6-method ablation reproduced, 0 metric diffs | faithfulness/citation metrics; no cross-encoder; author-only labels | M | documented |
| Model routing | per-role factory, environment admission, qualification registry, runtime profiles | runtime-profile tests inside 3860 | 0 production-qualified models | H (prod) | blocked (H1) |
| Tools | `async_http` fail-closed switch + host allow-list; 5 tools + internal insurance estimate | SYS-06: all 5 fail closed (mocked) | no live tool evidence in a journey; flights BLOCKED | M | blocked (H3/H4) |
| Auth | Firebase ID-token verifier; `/sessions`, `/chat/stream` protected; ownership as 404 | SYS-12/13, auth group 460/0, emulator 6/6 | no real Firebase sign-in | M | blocked (H6) |
| Persistence | Postgres checkpointer + `PostgresSessionRegistry`; memory mode otherwise | 76/0/0 on disposable PG 18 | migrations DRAFT (owner SQL review); single worker | H (prod) | documented |
| Rate limits / cost | per-uid/IP limits, CostGuard, run timeout 900 s | in full suite | process-local counters | H (multi-worker) | documented |
| Monitoring | daily/weekly deterministic checks; `/health` with runtime + session_store | local daily run HEALTHY | **workflows not on default branch → never executed on GitHub** | M | owner merge decision |
| Governance | dispositions, promotion gate, owner-only approval, output guard | qualification registers regenerated; 0 LIVE_APPROVED | 0 independent reviews; rights unclear for 19/30 sources | H (live data) | preserved |
| Deployment | runbook only | — | no container, host, managed DB, alerting | H (prod) | out of scope (OA-09) |

---

## 2. Findings and actions (Phases B, I)

| ID | Finding | Priority | Evidence | Action |
|---|---|---|---|---|
| F-01 | `daily-monitoring.yml` and `weekly-evaluation.yml` exist only on `overhaul/2026-11`. GitHub runs `schedule` workflows only from the default branch, and `workflow_dispatch` also needs the file on the default branch to be offered. **Neither workflow has ever run on GitHub.** The README's "haven't run on GitHub yet" is accurate. | P1 (operations) | `git ls-tree main .github/workflows/` lists only `ci.yml` and `dependency-gate.yml` | Not fixable without a merge to `main` (owner decision). The monitor logic was executed locally instead: HEALTHY (§6). |
| F-02 | 14 Dependabot PRs (#1–#17) are open against `overhaul/2026-11`. #17 (langchain group, 9 updates) fails CI at `pip install -r requirements-dev.txt` in both backend jobs. Its `Dependency update gate` run ended in `startup_failure` with 0 jobs; the logs need authentication. | P2 | public Actions API: runs 47534472298, 47534468905 | Owner: close or hold the major bumps (fastapi 0.120→0.165, google-genai 1→3, firebase 12→13, tailwind 3→4, eslint-config-next 15→16). Do not merge #17 as is. To diagnose the gate failure, open the run page signed in. |
| F-03 | `dependency-gate.yml` uses `pull_request_target` with write permissions. | — (reviewed, safe) | It never checks out PR code; the PR body is passed via `env`, not interpolated; the job runs only for `dependabot[bot]` PRs | none |
| F-04 | Governance baseline in the brief is stale: "135 claims: 25 supported / 5 weak / 7 not found / 7 excluded / 91 not checked". The current register gives **26 / 5 / 8 / 7 / 89** (total 135). | P2 (evidence accuracy) | `governance/governance_tally_2026-12-06.json` | Corrected here. Source and rights figures match exactly. |
| F-05 | Demo dates (departure 2026-12-01, treatment 2026-12-03, return 2026-12-22) are now partly in the past. No backend or frontend rule rejects past dates, so the scenario still runs (30/30, demo tests in 3860). | P2 (presentation) | `ai_service/src/agentic/demo/scenario.py:40-42` | No code change (a change would alter frozen fixtures and hashes). In the demo, present them as **fixed synthetic inputs**, not availability. |
| F-06 | Monitor decision lists `blocked: []` while `external_config_flight` is BLOCKED. | — (by design) | `monitoring/health.py:64`: only *critical* blocked checks enter the decision | none |
| F-07 | `docs/engineering/production-readiness/10_DEPLOYMENT_AND_OPERATIONS.md` says CI has "no Postgres service". The `backend-postgres` job has existed since e5bc791. | P3 | `.github/workflows/ci.yml` | Not edited (dated historical document); superseded by this report. |

**No P0 defect was found.** No code change was made: the backend, frontend, auth, persistence and security suites all pass at the pushed commit, and the brief forbids refactoring working code.

---

## 3. Engineering status (Phase B)

| Area | Status | Basis |
|---|---|---|
| Backend: validation, errors, SSE, timeouts, rate limits, runtime profiles, admission, redaction | **VERIFIED (offline)** | 3860/0/26; daily monitor groups auth_security 460, rag_governance 308, agent_workflow 163, api_contract 9 |
| Frontend: journey, streaming, error/loading states, confirmation, unknowns | **VERIFIED (unit/contract)**; browser E2E **NOT_VERIFIED this pass** | 347/347, tsc strict 0, lint clean, contract current; signed-out Playwright 12/12 last on 2026-12-05 |
| Authentication | **PARTIALLY_VERIFIED** | real verifier code with test doubles; Firebase **emulator** 6/6; no real project sign-in |
| Persistence | **VERIFIED on disposable PG**; production **NOT_VERIFIED** | 76/0/0 incl. process restart, durable registry, redo session, retry-ledger migration; SQL migrations are DRAFT pending owner review |
| Multi-worker | **NOT safe** (documented) | RunManager, CostGuard ledger and rate-limit counters are per process |
| Security / privacy | **VERIFIED for tested surfaces** | secret scan 1480 tracked files, 0 hits; trace, `/health` and report redaction tests; output guard on every SSE event. No claim of comprehensive redaction. |
| Monitoring | logic **VERIFIED locally**; scheduled operation **NOT_VERIFIED** (F-01) | `daily_monitor.log` |
| Deployment | **NOT_APPLICABLE / BLOCKED_BY_OWNER_APPROVAL** | no deployment config; OA-09 |

---

## 4. Evaluation results

Each category is reported separately. **No combined pass rate is given.**

| # | Category | Status | Result |
|---|---|---|---|
| 1 | Deterministic unit/integration (backend) | VERIFIED | 3860 passed, 0 failed, 26 skipped (skips listed in `regression/TEST_SUMMARY.txt`) |
| 2 | Scripted integration (real FastAPI + LangGraph, scripted agents, socket-level network block) | VERIFIED; **not model reasoning** | 30/30 scenarios, 137/137 checks |
| 3 | Mocked tool evaluation | MOCKED | SYS-06: all 5 tools fail closed with typed "unavailable" results |
| 4 | Real LLM evaluation | **BLOCKED_BY_OWNER_APPROVAL** | not run (§5) |
| 5 | Real external tools / MCP | **BLOCKED_BY_OWNER_APPROVAL** (Serper, currency); flights **BLOCKED_BY_EXTERNAL_DEPENDENCY** | not run |
| 6 | Whole-system E2E with live model + real auth | **NOT_VERIFIED** | needs H1 + H6 |

### 4.1 RAG (Phase C)

**Setup:** `final-eval-v1.0`, 101 chunks from 43 open-licence documents; 41 queries (36 answerable or conflicting-evidence, 5 unanswerable). Labels are binary and author-written, **not independently reviewed**. Dense vectors were precomputed on 2026-12-01 with local all-MiniLM-L6-v2 (ONNX); **no embedding or generative inference ran today**. BM25 uses FTS5 (k1 1.2, b 0.75); RRF k = 60; no tuning.

**Reproduced today, with 0 metric or ranking differences from 2026-12-05:**

| Method (NL queries) | P@3 | R@3 | MRR@3 | nDCG@5 | Recall@10 | p50 per-query latency (ms) |
|---|---|---|---|---|---|---|
| KW_R0 (strict-AND keyword) | 0.000 | 0.000 | 0.000 | 0.000 | — | 16.76 |
| KW_OVERLAP | 0.333 | 0.811 | 0.764 | 0.766 | 0.933 | 0.10 |
| TFIDF | 0.343 | 0.863 | 0.810 | 0.821 | 0.914 | 0.11 |
| **BM25 (runtime default)** | 0.324 | 0.821 | 0.796 | 0.816 | **0.985** | 1.70 |
| DENSE (precomputed vectors) | 0.370 | 0.898 | 0.838 | 0.862 | 0.973 | 0.03 |
| **HYBRID (BM25 + dense, RRF)** | **0.380** | **0.922** | **0.931** | **0.925** | 0.971 | 1.76 |

Latency is the median per-query first-stage time on this laptop, after the index is built (index build is not timed). KW_R0 goes through the full production tool path, logging included. DENSE excludes query encoding because the vectors were precomputed, so DENSE and HYBRID latencies understate a live deployment. Indexing latency and embedding cost were not measured.

**Trade-off:**
- Hybrid ranks best at the top-3/top-5 depths that the planner consumes.
- BM25 has the best candidate recall@10, needs no model, and ships with SQLite. The runtime therefore uses BM25, because no encoder is shipped (owner decision 2026-12-02).
- Hybrid would add an ONNX runtime, a model artefact and an embedding-refresh duty.
- P@3 is capped by small relevant sets (|R| is often 1), so R@3, MRR and nDCG carry more information.

**Correctness properties, verified by tests rather than this benchmark:**
- Provider and aggregate separation: OD-DATA-01, about 120 tests.
- Restricted, prohibited and withheld records are never served: the KB governance check shows 6667 records and 0 eligible.
- The output guard replaces prohibited-provider text.
- The planner is told when no record matches every query word (PARTIAL).
- **Retrieval cannot abstain:** all methods return candidates for the 5 unanswerable queries. Abstention happens downstream (0 LIVE_APPROVED → empty runtime result).

**Not measured:** answer faithfulness, citation correctness, unsupported-claim rate, embedding cost, cross-encoder reranking.

### 4.2 Agent and system (Phase D)

30 scenarios: 16 in-process, 9 API end-to-end over `/chat/stream`, 2 tool-object, 3 security. The result JSON records commit b3f8989.

Covered:
- normal path, missing information, unknown cost never zero (AG-03), budget and currency (AG-04), dates (AG-05)
- missing recovery evidence stays INCOMPLETE (AG-06)
- USER_SELECTED change with no silent replacement (AG-07)
- free text at each R3 pause stays HOLD (AG-08 ×3)
- resume (AG-09)
- transient, terminal and retry-budget failures (AG-10 ×3)
- clinical request declined (AG-11, fixed 2026-12-01)
- AGENT_SUGGESTED never shown as verified (AG-12)
- the SYS-01..14 system properties, including 401, cross-user 404 and the restart limitation

**Orchestration latency (SYS-01, n = 30, scripted agents):** journey p50 188.7 ms, p95 203.6 ms, max 216.5 ms; per request p50 about 47 ms. This is application overhead, **not LLM latency**. Tokens and cost: none.

**Limit:** each scenario's expected outcome is author-defined. The evaluation dataset (`final_eval_v1`) carries scenario id, input, expected behaviour, checks, observed values, outcome and failure classification per case. No expectation was changed in this pass.

### 4.3 Live LLM (Phase E): BLOCKED_BY_OWNER_APPROVAL

**Preparation in place (verified by reading the code):**
- **Harness:** `live_bounded_v1/harness.py`, 10 scenarios L01–L10, scenario sha256 `dc7d099e…60fa`.
- **Hard caps in code:** `MAX_TOTAL_CALLS = 150`, `MAX_SCENARIO_CALLS = 25`; a pre-dispatch `GOWELL_MAX_COST` money guard; pinned models with no fallback.
- **Credentials:** a test key is required (`GOWELL_TEST_GOOGLE_API_KEY`), with no fallback to the production key.
- **Rate limits:** raised for the harness process only.
- **Authorisation file (`validate_authorisation`) requires:**
  - `decision = "LIVE_RUN_AUTHORISED"`
  - `authorised_by`, plus `authorised_on ≤ today ≤ expires_on`
  - `planner_model` and `verifier_model`
  - `max_total_calls ≤ 150` and `max_scenario_calls ≤ 25`
  - `max_cost > 0`
  - `pricing[model].input_per_1m` and `output_per_1m` (both > 0) for each pinned model
  - `output_limit_includes_thinking = true`
  - `scenario_set_sha256` matching the scenario file

  The previous authorisation files expired on 2026-12-04 and 2026-12-05.
- **Call plan (within the brief's ceilings):** at most 10 scenarios × at most 15 calls = **at most 150 calls**, under one cap of **USD 10**.
- **Cost:**
  - **Historical reference:** 110 calls cost about USD 0.15 by provider usage, while the guard charged USD 2.49 because it reserves worst-case output.
  - **Estimate for a new run:** **UNCERTAIN** until the owner supplies current per-model prices. The harness refuses to run without them.
- **Model status (registry):**
  - gemini-3.8-flash and gemini-3.6-flash: EVALUATION_BLOCKED (429 quota)
  - gemini-3.5-flash-lite and groq gpt-oss-120b: REJECTED
  - production-qualified: 0
- **Tracing:** LangSmith tracing is gated and redacted; the key is present but no request was made.

**To execute, the owner must:**
1. Raise quota on the test Google project.
2. Create a dated authorisation JSON with the fields above.
3. Run `GOWELL_LIVE_EVAL=1 GOWELL_RUNTIME_PROFILE=LIVE_MODEL_EVALUATION` per `live_llm_preparation_2026_12/LIVE_EVALUATION_COMMANDS.md`.

### 4.4 External tools and MCP (Phase F)

| Dimension | Direct API (current) | MCP (`fetch` server, trialled earlier) |
|---|---|---|
| Setup / auth | one `async_http` client; env-var key | extra server process; same key handling |
| Discovery / schema | static, typed tool schemas in code | dynamic discovery; adds indirection |
| Errors / timeouts | typed "unavailable", 10–15 s timeouts, no fabricated success | depends on server; extra failure point |
| Security boundary | stub by default, exact-host allow-list, credential-preserving redirect refusal | would need an equivalent allow-list at the server |
| Latency | provider only | about 7.8 s per page measured, with no quality gain over search snippets |
| Recommendation | **keep direct API** | not adopted; revisit only if many heterogeneous tools must be discovered at runtime |

Real-service status:
- Serper and currency: **BLOCKED_BY_OWNER_APPROVAL**. The last live probe, 7/7 on 2026-12-05, belongs to an earlier authorisation.
- Weather: not authorised.
- Flights: **BLOCKED_BY_EXTERNAL_DEPENDENCY** (no provider plan).
- Airport list: data quarantined (no licence).
- Insurance: internal `ESTIMATE_ONLY`.

Tool output cannot bypass the confirmation boundary: options remain AGENT_SUGGESTED until the user selects them (AG-07, AG-12).

### 4.5 Firebase (Phase G)

| Layer | Status |
|---|---|
| Unit (verifier, missing, invalid or expired token, ownership) | VERIFIED (in 3860; SYS-12/13) |
| Emulator (account deletion: sessions, profile, photo, auth user; idempotent; cross-user rules; signed-out refusal; partial failure) | **VERIFIED: 6/6 today**, `demo-gowell-e2e` project, emulators only |
| Real Firebase project sign-in / signed-in E2E | **BLOCKED_BY_OWNER_APPROVAL**: needs a test account (`GOWELL_E2E_EMAIL` / `PASSWORD`) |
| Production auth | NOT_VERIFIED |

The backend refuses the auth emulator by design. Authentication was not weakened for testing.

---

## 5. Data governance (Phase H)

Regenerated today, offline, from `qualification/build_qualification.py`. Counts only; see `governance/governance_tally_2026-12-06.json`.

| Measure | Current figure |
|---|---|
| Sources | 30: **9 Verified, 16 Partially Verified, 5 Unverified** |
| Rights | **19 RIGHTS_UNCLEAR, 8 RESTRICTED, 2 PROHIBITED, 1 ATTRIBUTION_REQUIRED**; 0 rights-approved |
| Suitability | 25 candidate pending review and rights; 2 inaccessible; 2 automated access prohibited; 1 limited (UK general guidance) |
| Claims | 135: **26 SUPPORTED, 5 WEAK, 8 NOT_FOUND, 7 EXCLUDED (doctor personal data, OD-03), 89 NOT_CHECKED** |
| Review | 128 PENDING_INDEPENDENT_REVIEW; **0 independent reviews**. No reviewer is available, and none was fabricated. |
| Contradictions | 16 register entries (12 not found on the official page, 2 conflicts, 1 outdated, 1 supported); 10 claims with OPEN contradiction |
| Runtime KB | 6667 records: 6659 QUARANTINED_PENDING_RIGHTS, 7 WITHHELD_PERSONAL_DATA, 1 EXCLUDED_PROHIBITED; **LIVE_APPROVED 0** |
| MOH Hospital Beds 2024 | restricted candidate (68 records, CC BY 4.0 statement seen; portal terms unconfirmed; no legal review). Historical aggregate data only: never individual capability, specialist availability, price, appointments or real-time capacity. **OD-DATA-01 pending.** |

No PROHIBITED or RESTRICTED status was changed. Public accessibility was not treated as permission.

---

## 6. Monitoring and operations (Phase I)

| Workflow | Trigger | Permissions | Secrets | Output | Executed successfully? |
|---|---|---|---|---|---|
| `ci.yml` | push, pull_request | read | none | job status | **yes**: b3f8989 run 47534138502; main run 47468528795 |
| `daily-monitoring.yml` | cron 01:17 UTC, dispatch | contents: read | none (`GOOGLE_API_KEY=dummy`) | `daily-monitoring-report` artifact (JSON) | **no**: not on default branch (F-01). Logic run locally today: HEALTHY |
| `weekly-evaluation.yml` | cron Mon 02:41 UTC, dispatch | contents: read | none | JSON artifact | **no** (F-01) |
| `dependency-gate.yml` | pull_request_target (Dependabot) | contents/PR write | `GITHUB_TOKEN` | labels / auto-merge | **failed to start** on PR #17 (F-02) |

**Runtime visibility:** `/health` exposes graph engine, `session_store`, `runtime {profile, execution, tools}` and `demo_mode`, with no secrets or paths (tested). Provider failures are classified in decision traces; token and cost telemetry come from the callback ledger. **No alerting stack exists** (GAP-OPS-1).

### Deployment gap matrix (prioritised)

| Priority | Gap | Why it blocks production | Owner action |
|---|---|---|---|
| P0 (prod) | No production-qualified model; 0 LIVE_APPROVED data | the planner would return only governed-empty results | H1 live admission; OD-DATA-01 / rights evidence |
| P0 (prod) | Single-worker only (RunManager, CostGuard ledger, rate limits per process) | horizontal scaling breaks run locking and cost caps | shared store (e.g. Postgres/Redis) for these, a future engineering item |
| P0 (prod) | No hosting, managed DB, backups or secret manager | nothing to deploy to | OA-09 |
| P1 | SQL migrations DRAFT (session registry, retry ledger) | the durable registry needs an operator-applied schema | owner SQL review |
| P1 | No alerting; scheduled checks never run (F-01) | failures would be silent | merge to main, then dispatch once; choose an alerting stack |
| P1 | No real Firebase production project | auth untested end to end | OA-10 / H6 |
| P2 | Rollback and restore untested | runbook exists only on paper (`docs/engineering/production-readiness/10_…`) | staging drill |
| P2 | Dependabot backlog (F-02) | supply-chain freshness | triage |

---

## 7. Demo readiness (Phase J)

**Scenario `gocare-demo-jakarta-kl-knee-v1` is valid:**
- Jakarta → Kuala Lumpur, knee replacement, wheelchair access, USD 15,000 budget.
- Dates 2026-12-01 / 2026-12-03 / 2026-12-22, giving 19 recovery days.
- Every facility, airline and hotel is fictional and carries "(synthetic)"; `is_mock_data = true`; no booking or availability is claimed.

**Run:**
1. Backend: `GOCARE_DEMO_MODE=1` (non-production environment), `python run_server.py`.
2. Frontend: `npm run dev` in `frontend/`.
3. Free RAM of at least 3 GB for both servers.

`/health` must show `demo_mode: true` and `runtime.execution: "scripted_replay"`, `tools: "mock"`.

**Recording sequence** (journey steps 1–10):
1. Show `/health` disclosure.
2. Enter the intent.
3. Medical options (first R3 pause): show provenance labels.
4. Type free text at the pause, and show it is held.
5. Select an option: USER_SELECTED.
6. Travel pause, then logistics pause.
7. Show unknown cost displayed as unknown, not zero.
8. Show recovery-evidence status.
9. Finalised plan, with confirmation status and "Suggestion only · not booked".
10. Optional: a provider-outage scenario (AG-10/SYS-11) from the test suite, for failure handling.

**Say on camera:**
- "scripted demo mode: real API and LangGraph graph; agents are scripted; data is synthetic"
- "dates are fixed example inputs"

**Existing assets:** replay `artifacts/demo/replay-20261128`; recording (owner file, untracked) `artifacts/demo/recording-20261128/output/…webm`.

**Known limits:** no live model, no live tools, no real sign-in in the demo. Nothing was recorded or uploaded in this pass.

---

## 8. Interview evidence matrix (Phase L)

This supersedes `final_eval_v1/final/interview_evidence_summary.md` (2026-12-01), which predates the AG-11 fix and the BM25 default.

| Topic | Engineering decision | Evidence | Measured result | Limitation | Explanation |
|---|---|---|---|---|---|
| Agent architecture | supervisor-style LangGraph with medical, travel and logistics planners plus a deterministic verifier | `ai_service/src/agentic/graph/`; scenarios | 30/30, 137/137 (scripted) | live reasoning unmeasured | rules that must hold (budget, dates, recovery) live in code, not prompts |
| LangGraph state | typed state, checkpointer, 3 interrupts, `Command(resume)` | AG-08/09, SYS-14; PG 76/0 | free text at a pause changes nothing | single worker | interrupts make HITL a state transition, not a prompt convention |
| RAG strategy | BM25 default; hybrid evaluated | ablation JSON | hybrid nDCG@5 0.925 vs BM25 0.816; BM25 R@10 0.985 vs 0.971 | n = 41, author labels | choose by the depth the consumer uses and by operational cost, not one metric |
| Hybrid trade-off | not shipped | same | — | needs encoder + refresh | +0.11 nDCG@5 against a new model dependency and a reindex duty |
| Model selection | per-role models, environment admission, qualification registry | `model_registry.py`, runtime profiles | 0 production-qualified; 2 rejected; 2 quota-blocked | no current live evidence | a model is admitted by evidence, not by being configured |
| Tokens and cost | pre-dispatch CostGuard, call cap, pinned models, price > 0 | harness + tests | historical 110 calls ≈ USD 0.15 actual | estimates need current prices | reserve worst-case output so the cap cannot be overshot |
| HITL | R3 pauses; free text = HOLD; USER_SELECTED vs AGENT_SUGGESTED | AG-07/08/12 | all pass | — | a suggestion never silently becomes a decision |
| Tool integration | fail-closed `async_http`, host allow-list, typed unavailability | SYS-06 | 5/5 fail closed | mocked; flights blocked | no fabricated success on failure |
| MCP vs direct API | direct API | earlier MCP trial | about 7.8 s per page, no gain | single trial | MCP pays off for dynamic multi-tool discovery, not for 5 fixed tools |
| Auth and isolation | Firebase token verification; another user's session looks like an unknown one (404) | SYS-12/13, emulator 6/6 | pass | no real-project sign-in | don't leak resource existence across users |
| Persistence | Postgres checkpointer + durable registry; memory fallback in dev | PG 76/0 | restart recovery passes | migrations DRAFT; single worker | durable state proven on a disposable DB, not in production |
| Failure handling | 3-attempt retry budget; terminal errors not retried | AG-10, SYS-11 | pass | injected failures | bounded retries protect cost and latency |
| Evaluation method | six separated categories; no pooled pass rate | §4 | as listed | author-written ground truth | mocked ≠ live; scripted ≠ reasoning |
| Data governance | record-level dispositions; owner-only promotion; output guard | registers, about 120 tests | 0 LIVE_APPROVED; 19/30 rights unclear | no independent review | public ≠ licensed; the system abstains rather than invents |
| Monitoring | deterministic daily/weekly checks; `/health` runtime disclosure | local daily HEALTHY | 0 critical failures | never scheduled on GitHub; no alerting | monitoring code ≠ operating monitoring |
| Production trade-offs | ship a demo-grade, fail-closed system; defer scale-out | §6 matrix | — | not production-ready | honest scoping is itself an engineering decision |

**Defensible with evidence:** HITL and intent sovereignty, code-enforced business rules, fail-closed tools and data, the RAG method trade-off, persistence on Postgres, the evaluation separation, and governance.

**Present as future work:** live-model quality, latency and cost; live tools; real sign-in; multi-worker scale; alerting and deployment; independent ground-truth and rights review.

---

## 9. Outstanding issues

| Item | Priority | Why unresolved | Owner action / dependency | Blocks |
|---|---|---|---|---|
| Live LLM evaluation (H1) | P1 | no authorisation; quota exhausted 5 Dec | dated authorisation JSON + quota | portfolio claim of live quality; production |
| Live tools (H3) / flights (H4) | P1 / P2 | no authorisation; no flight provider | approval + keys; provider choice | live-tool claim; production |
| Real Firebase E2E (H6) | P1 | no test account | create test account + env vars | production; not the demo |
| Scheduled workflows never run (F-01) | P1 | require default branch | merge to `main` (owner) | operational-monitoring claim |
| OD-DATA-01 / rights evidence | P1 | no legal or rights approval | owner decision with evidence | any LIVE_APPROVED data; production |
| Multi-worker safety | P1 (prod) | needs shared state store | future engineering | production |
| SQL migration review | P1 (prod) | owner SQL review pending | review `migrations/session_registry/0001_*` | production |
| Dependabot backlog, #17 install failure (F-02) | P2 | owner triage | close or hold majors | nothing now |
| Independent ground-truth / claim review | P2 | no reviewer | external reviewer | stronger RAG claim |
| Local Ollama graph pass | P3 | RAM gate (needs ≥ 4.5 GB free) | close other apps | nothing |

**Nothing blocks a scripted-mode portfolio demo.**

---

## 10. Evidence package

| Path | Purpose |
|---|---|
| `FINAL_COMPLETION_REPORT.md` | this report |
| `run_manifest.json` | commit, CI run, counts, result hashes, inputs |
| `regression/TEST_SUMMARY.txt` | exact commands and pass/fail/skip counts (raw `.log` files are git-ignored) |
| `rag/rag_ablation_2026-12-06.json` | RAG reproduction, identical metrics to 2026-12-05 |
| `agent_system/agent_system_2026-12-06T013101Z.json`, `security_2026-12-06T013102Z.json`, `junit_final_eval_v1.xml` | 30 scenarios / 137 checks at b3f8989 (hostname redacted) |
| `governance/governance_tally_2026-12-06.json` | regenerated source, rights and claim counts |
| `../unified_evaluation_2026_12_05/UNIFIED_EVALUATION_REPORT.md` | runtime profiles, authorisation register H1–H8 |
| `../moh_beds_restricted_readiness_2026_12_05/EVIDENCE_PACKAGE.md` | MOH restricted candidate |
| `../live_llm_preparation_2026_12/` | live plan, budget, commands, approval requirements |
| `../../../docs/engineering/production-readiness/` | runbook, persistence, security, and performance documents (2026-12-04) |
| `../final_regression_audit_2026_12/FINAL_PROJECT_INTERVIEW_QA.md` | interview Q&A practice |

---

## 11. Owner decision

- **Merge readiness:** `overhaul/2026-11` is **technically ready to merge into `main`**. CI is green on b3f8989, and the local full regression reproduces it exactly. The merge would also activate the scheduled workflows (F-01). The merge is an owner decision; it was not performed.
- **Approvals still required:**
  - push of this evidence commit
  - merge to `main`
  - H1 (live LLM), H3/H4 (tools), H6 (Firebase test account), OD-DATA-01
  - SQL migration review
  - Dependabot triage
- **External live evaluation pending:** yes. Live LLM, live tools and real Firebase E2E have not been executed.
- **Freeze:** yes. After this evidence commit, freeze the repository for engineering work. Reopen only when a listed owner approval arrives, and then run only that approved item.

---

## 12. Pass 2: real integration and evaluation closure (2026-12-06, 01:55–02:35 UTC)

**Code under test:** `b3f8989` + `d7dbb78` (pass-1 evidence), plus two uncommitted P1 fixes.

**Not done (constraints held):**
- no hosted LLM call, hosted key or hosted quota
- no model download
- no production Firebase
- no account created or changed
- no push, merge or deploy

### 12.1 Results by workstream

| WS | Item | Class | Result | Detail |
|---|---|---|---|---|
| A | Evidence-package integrity | NEWLY_EXECUTED | 3 of 5 pass-1 hashes were CRLF working-tree hashes, not committed bytes. **Fixed:** all hashes are now LF-normalised (= `git cat-file blob`). No secrets, hostnames or user paths in tracked files. | `run_manifest.json` |
| B | Ollama `llama3.2:1b`, application level, 2 KB modes × 12 runs | NEWLY_EXECUTED | governed 5 PASS / 1 FAIL / 6 UNCERTAIN; rights-neutral 3 / 5 / 4; median call 21–23 s; 31.6 output tok/s; RAM ≥ 3.09 GB | `ollama_local_llm_evaluation.md` |
| B | Ollama failure modes (O0–O8) | NEWLY_EXECUTED | unreachable, missing model, timeout, non-loopback and non-JSON outputs all handled; timeout, connection and 404 misclassified before the fix | same, §3 |
| C | Serper, ExchangeRate-API, Open-Meteo through project tools | NEWLY_EXECUTED (REAL_EXTERNAL) | 8/8 Serper queries, currency and weather successes; typed failures for invalid key, timeout, unsupported code, unknown place, out-of-window date; allow-list refusal before any socket | `provider_evaluation_matrix.md` |
| C | MCP fetch server | NEWLY_EXECUTED (REAL_EXTERNAL, protocol level) | 8/8 expected outcomes; not wired into the agent | same |
| C | RapidAPI flights | BLOCKED_BY_PERMISSION_OR_UPGRADE | pricing not establishable; 0 calls | same |
| C | Budget | NEWLY_EXECUTED | ≤ USD 0.01 of USD 10 | `external_api_budget_ledger.md` |
| D | Signed-out browser E2E, real Chromium | NEWLY_EXECUTED (STAGED) | 12 passed, 3 skipped, 1 deselected | `authentication_e2e_report.md` |
| D | Signed-in E2E; cross-user with 2 identities | BLOCKED (no credentials; no second identity) | — | same |
| D | Persistence on disposable PG 18 | NEWLY_EXECUTED (inside R3) | 24 PG-only tests pass; restart, registry, redo and migration on a throwaway DB | `persistence_e2e_report.md` |
| E | MOH Beds | NEWLY_EXECUTED (review only) | **PARTIALLY_VERIFIED for review; EXCLUDED from the Live KB**; data quality profiled (6,828 rows, 0 missing, totals consistent; 54 % zeros of unknown meaning; public sector only) | `moh_beds_governance_review.md` |
| F | Environment separation | NEWLY_EXECUTED (staging runs with cloud keys empty) + suite | dev/staging/prod fail-closed; staging Ollama has no cloud fallback; prod 0 qualified models | `security_and_operational_review.md` §3 |
| G | Security and monitoring | NEWLY_EXECUTED | 0 credential leaks in logs and evidence; 401s uniform; scheduled workflows still never run (not on `main`) | same |
| H | Regression | NEWLY_EXECUTED | **3893 passed / 0 failed / 2 skipped** (full backend plus PG); 93 classifier; 4 city-stop | `regression_test_summary.md` |

### 12.2 Defects fixed (P1 only; narrowest fix + regression test + before/after evidence)

| ID | Defect | Fix | Before → after |
|---|---|---|---|
| P1-A | After the IC-2 city stop, typed text was accepted as a travel redo, so travel and logistics were planned with no medical plan | `ai_service/main.py`: `_city_stop_redo_refusal` + `REDO_AT_CITY_STOP` (+17/−1) | 2 tests `DID NOT RAISE` → 4/4 pass |
| P1-B | Local Ollama (OpenAI SDK) timeout, connection and 404 errors were classified UNKNOWN, so transient errors were never retried | `retry_classification.py`: OpenAI-SDK branch mirroring Groq (+13) | real probe: unknown/terminal ×3 → read_timeout/transient, connect/transient, http_terminal/terminal; 5 new test rows |

P2/P3 findings (S-04 to S-08) are documented, not changed: see `security_and_operational_review.md` §1.

### 12.3 Interview evidence inventory

| Claim you can make | Evidence | Class |
|---|---|---|
| "The workflow runs end to end on a local LLM with no cloud dependency" | `ollama/local_staging_*.json` (21 real model calls) | STAGED |
| "Deterministic guards hold even when the model is poor" | IC-1 removed an eye option for a knee request; IC-2 removed out-of-city clinics; currency gate; blocked/unrecognised intents with 0 model calls | STAGED |
| "Evaluation found real bugs, which I fixed with tests" | P1-A, P1-B with before/after | NEWLY_EXECUTED |
| "Real web, currency and weather APIs are integrated behind a fail-closed switch" | `external/real_tool_probe_2026-12-06.json` | REAL_EXTERNAL |
| "I evaluated MCP and decided against it with data" | `external/mcp_fetch_probe_2026-12-06.json` | REAL_EXTERNAL |
| "External spending is capped and recorded" | ledger, ≈ USD 0.01 | NEWLY_EXECUTED |
| "Unauthenticated access is refused in a real browser" | `e2e/signed_out_e2e_2026-12-06.json` | STAGED |
| "Sessions survive a process restart on PostgreSQL" | R3 with disposable PG | STAGED |
| "I reviewed a government dataset and kept it out of the KB" | `moh_beds_governance_review.md` | NEWLY_EXECUTED (review) |
| RAG metrics and the 30 scenarios | pass 1 artefacts | HISTORICAL_REUSED (same day) |
| **Do not claim:** production-ready, live hosted LLM quality, clinically validated, independently reviewed, signed-in E2E, flight search | — | — |

### 12.4 Owner decisions now needed
1. **E2E test account:** provide it via `GOWELL_E2E_EMAIL` / `GOWELL_E2E_PASSWORD` in the shell only, and confirm the Firebase project in `frontend/.env.local` is non-production. A second identity is needed for cross-user tests.
2. **Push / merge:** today's fixes and evidence (local only).
3. **Product decision on the city-stop pause** (S-06): close the composer, or route a typed reply to a medical redo.
4. **API contract** for model-authored provenance on unmatched options (S-04).
5. **Flights:** confirm a RapidAPI plan with its price, or choose another provider.
6. **OD-DATA-01** (MOH Beds): unchanged; remains excluded.
7. **Hosted LLM evaluation (H1):** still not authorised.
8. Whether to register `llama3.2:1b` as a STAGING-only model.
## 13. Pass 3 (2026-12-06): MCP agent integration, safety remediation, E2E and evidence audit

**Pass 3 status: `ENGINEERING_CLOSED — MCP INTEGRATED (OPT-IN) — SIGNED-IN E2E AND HOSTED LLM BLOCKED`. Not production-ready.**

### 13.1 Answers

| Question | Answer | Evidence |
|---|---|---|
| Is MCP connected to the agents? | **Yes, opt-in.** The official `mcp-server-fetch` is registered as `fetch_webpage` on the travel-arrangement and logistics agents only when `EXTERNAL_TOOLS=live` and `GOWELL_MCP_FETCH_PYTHON` are both set; it then fetches only hosts in the exact allowlist (`EXTERNAL_TOOLS_ALLOW`), and with an empty allowlist it refuses every host. (Wording corrected at release, 2026-12-06: the allowlist limits the tool but does not decide whether it is registered.) Real end-to-end through the real agent: 2/2 | `mcp_agent_integration.md` |
| Are MCP outputs untrusted? | **Yes.** Fenced as external page text, labelled `untrusted_content`, instruction-like text flagged, never written into verified fields; host allowlist, IP literals refused, minimal child environment | same; M01–M15 |
| Can unsupported model claims enter trusted results? | **No.** Model provenance and evidence ids are quarantined to audit fields; only catalogue-matched ids remain | `agent_safety_closure.md` §1 |
| Does free text during HOLD resume planning? | **No.** Held at pending steps, at the budget and city stops, and (new this pass) at every pause shown from an ended run | §2, §2a |
| Signed-in authentication | **BLOCKED** (no `GOWELL_E2E_*` credentials). Signed-out browser and HTTP 401 checks PASS | `authentication_e2e_report.md` |
| Cross-user isolation (real identities) | **BLOCKED** (no second identity); unit and emulator coverage PASS | same |
| Ollama `llama3.2:1b` | **EVALUATED_NOT_APPROVED** | `ollama_local_llm_evaluation.md` §6 |
| Hosted LLMs | **Not called** (0 calls; not authorised) | ledger |
| External providers | Serper, ExchangeRate-API, Open-Meteo, MCP fetch: real calls PASS; error paths re-checked | `provider_evaluation_matrix.md` |
| Flights | **BLOCKED_BY_PERMISSION_OR_UPGRADE**; `SKYSCANNER_API_KEY` present but unused, provider unknown | same |
| MOH Beds | **`PARTIALLY_VERIFIED — REVIEW_ONLY — EXCLUDED_FROM_LIVE_KB`**, re-verified (0 KB rows) | `moh_beds_governance_review.md` |
| Persistence | PostgreSQL session, restart and ledger tests pass on a disposable PG 18 (STAGED); no production database | P3-R1 |
| Production deployment / migration | **None performed**; retry-ledger SQL remains DRAFT | G-08, G-11 |
| Production-ready? | **No** | `production_gap_register.md` |

### 13.2 Changes
- **MCP:** new `tools/mcp_fetch_tool.py` (stdio JSON-RPC client, retries only transport timeouts/connection loss, typed `failure_source`), registered in two agents.
- **Source claims (S-04):** `quarantine_source_claims` in `models/medical.py`, called by the medical planner node.
- **Stops and HOLD (S-06):** `medical_stop` in the interrupt contract; `STOP_HOLD`; ended-run pauses held; frontend closes the composer at a city stop.
- **Errors (S-05/S-08):** plain, typed provider messages; `AUTH` category; no tracebacks for expected HTTP errors.
- **Tests:** 54 new backend tests, 3 new frontend tests; demo fixture regenerated (only the new fields).

### 13.3 Results
Backend **3947/0/2** (PG + real MCP); frontend **350/350**, tsc, lint, type sync clean; signed-out E2E 12 passed; Ollama lanes 5/1/6 each, L09 fixed. Details: `regression_test_summary.md` (pass 3).

### 13.4 Cost
Pass 3 estimated **USD 0.00**; cumulative estimated **≤ USD 0.01** of USD 10. Actual billed: **not available** (no provider-side billing evidence).

### 13.5 Interview evidence inventory (additions)
| Claim | Evidence | Class |
|---|---|---|
| "An MCP server is wired into my agents behind fail-closed controls, and its output is treated as untrusted" | REAL_MCP tests, M01–M15 | REAL_EXTERNAL / NEWLY_EXECUTED |
| "Model-invented sources cannot become evidence" | B01–B10 before/after | NEWLY_EXECUTED |
| "Evaluating a local LLM found a real HITL defect, which I fixed" | L09 before/after, 6 tests | STAGED |
| **Do not claim:** production-ready, signed-in E2E, hosted LLM quality, local model tool use, flight search, clinical validation, rights approval | — | — |

### 13.6 Owner decisions
1. Provide E2E credentials via `GOWELL_E2E_EMAIL` / `GOWELL_E2E_PASSWORD` (shell only) and a second identity for cross-user tests.
2. Push / merge the three local commits.
3. Redact the already-pushed hostname, username and gsessionid in a new commit with manifest errata (no history rewrite recommended).
4. Flights: approve a RapidAPI plan within budget or another provider; confirm the provenance of `SKYSCANNER_API_KEY`.
5. OD-DATA-01 (MOH Beds): unchanged, excluded.
6. Hosted LLM evaluation: still not authorised.
7. Deployment and the DRAFT migration: review before any production step.
8. Whether to enable MCP fetch in any environment (it is off by default).
