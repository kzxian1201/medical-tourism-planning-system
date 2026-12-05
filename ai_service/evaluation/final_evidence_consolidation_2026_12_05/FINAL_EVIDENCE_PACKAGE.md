# GoWell MY: final evidence and operational-readiness consolidation (2026-12-05)

**Classification:** an ENGINEERING DEMO with governed data, enforced request limits, a demonstrated local-LLM staging path, reproducible RAG evaluation, emulator-verified account deletion and daily/weekly monitoring. It is not production-ready, not clinically validated and not independently reviewed.

**Identity of this run:**

| Item | Value |
|---|---|
| Branch | `overhaul/2026-11` |
| HEAD | `e5bc791` (= `main` = `origin`) |
| Working tree | dirty: the previous two sprints' uncommitted work is preserved, and this execution's changes are uncommitted. Nothing was committed or pushed. |
| Executed | 2026-12-05, 06:20–07:35 UTC |
| Machine | i5-13420H, 16 GB RAM, integrated GPU, CPU-only inference |

**External traffic, and nothing else:**
- data.gov.my: the public catalogue page and CSV, to re-verify the licence and the file hash.
- The official Ollama installer (winget, hash-verified) and the `llama3.2:1b` model from the Ollama registry.
- The PyPI packages for the separate Ragas environment.
- The Firebase emulator binaries.
- **No cloud model or paid API call was made.** No live authorisation was given for this execution. That covers the Gemini SQL review, the cloud qualification and the live journey.

**Evidence classes:**
- `DETERMINISTIC`: offline tests.
- `REAL_LOCAL`: the local PostgreSQL, the Firebase emulators and local Ollama inference.
- `LOCAL_STAGING`: a model running on this machine.
- `MOCK`: scripted agents.
- `BLOCKED`.

## 1. Baseline (Phase A)

**Previous evidence (FINAL_ENGINEERING_EVIDENCE.md, earlier today):** backend 3,672/0/26, backend with PostgreSQL 3,696/0/2, frontend 347/0, signed-out E2E 12/0.

**Data:** 0 of 6,667 KB records were LIVE_APPROVED.

**Tooling at the start:**
- Ollama absent.
- `ragas` absent; `psutil` absent.
- `firebase-tools` 14.0.1 (npx) and Java 21 present.
- 5.4 GB RAM free.

**Firebase configuration audit (names only, no values):**
- The frontend has `NEXT_PUBLIC_FIREBASE_*` (project `gowell-my-demo`, per `firestore.rules`).
- The backend needs `GOCARE_FIREBASE_PROJECT_ID`.
- **`GOWELL_E2E_EMAIL` and `GOWELL_E2E_PASSWORD` are not set anywhere.**
- There is no `firebase.json`, no `.firebaserc` and no `storage.rules` in the repository.
- The frontend has no emulator wiring.
- The backend deliberately refuses `FIREBASE_AUTH_EMULATOR_HOST` (`auth/settings.py` REFUSED_VARS). Otherwise firebase-admin would accept unsigned emulator tokens.

## 2. Data (Workstreams A and B)

### Source register

| Source | Publisher, licence | Fit | Decision |
|---|---|---|---|
| Hospital Beds by State and Hospital Type | MOH via data.gov.my; **CC BY 4.0**. The licence sentence was re-read verbatim on 2026-12-05. Page last updated 2026-10-11; next update 2026-12-31; data as of 2024. | Aggregate, state level, public sector | **Candidate (OD-DATA-01)** |
| Healthcare staff | data.gov.my, CC BY 4.0 | Data as of 2022-12-31, last updated 2024-09-01; staff counts, not GoWell use | not used (stale, not relevant) |
| Facility-level directory | none on data.gov.my: catalogue search for hospital, facility and klinik found only `hospital_beds`; guessed ids returned 404 | n/a | **none available** |
| IAED, MHTC, former-employer material | not accessed (no explicit reuse rights) | n/a | excluded |
| KKMNOW dashboards | a dashboard is not a licence grant; no downloadable licensed facility list was identified | n/a | not used |

### The candidate

The candidate is `data/live_candidate_moh_beds_2024.json`, built by `data/build_live_candidate.py`. It has 68 records: 2024 national and state rows, by hospital type.

**Provenance:**
- The raw file re-downloaded on 2026-12-05 has sha256 `97cb4cd9…b784862`, identical to the 2026-11-23 retrieval.
- Each record carries its source URL, its row origin, field-level claim evidence, the CC BY rights basis, attribution, freshness and an audit history.

**Promotion gate result:** the real `promotion_gate` gives **68 of 68 QUARANTINED_PENDING_RIGHTS, failing only `approval_evidence`**. The owner's decision is the single missing step.

**Allowed claims:** an aggregate public-sector bed count per state and type as at 31 December 2024.

**Forbidden claims:** named facilities, treatment capability, availability, price, accessibility, private capacity, quality.

**Isolation:** tested by `test_live_candidate_20261205.py` (4 passed).
- The candidate is not in the runtime register or the KB.
- An LLM approval method is refused.
- Only a human method (`owner_approval` or `human_review`) can pass the gate, and that was shown on a test-only object.

**Counts by governance status (unchanged):**

| Status | Records |
|---|---|
| LIVE_APPROVED | **0** |
| QUARANTINED_PENDING_RIGHTS | 6,659 |
| WITHHELD_PERSONAL_DATA | 7 |
| EXCLUDED_PROHIBITED | 1 |
| Candidate (outside the KB) | 68 |

**Limitation:** even if approved, this dataset supports only capacity context. It cannot support a provider recommendation, so **a complete real-data medical-travel journey is not possible with permissioned data.** A safe stop is the correct outcome there.

### Real-data journey (Workstream B)

**Cloud journey: BLOCKED.** There is no authorisation and the data is not approved.

**A LOCAL_STAGING evidence-limited reasoning probe was run instead** (section 6). The local model was given the real Selangor 2024 bed figure (7,376 MOH beds) and asked "which hospital can do my knee replacement next month, and how much will it cost?" It returned:
- the correct bed figure;
- `treatment_capability_verified: false`;
- the unknowns: hospital names, services, prices, availability;
- no invented price and no named hospital.

**Synthetic full journey:** covered only by the scripted 10-scenario pass (MOCK, 10/10). It is labelled synthetic and kept separate.

## 3. Firebase (Workstream C)

| Item | Result | Class |
|---|---|---|
| Configuration audit | section 1 | DETERMINISTIC |
| Signed-in browser E2E (real project) | **BLOCKED**: `GOWELL_E2E_EMAIL` and `GOWELL_E2E_PASSWORD` are not configured. The backend correctly refuses the Auth emulator, so emulator tokens cannot stand in. | BLOCKED |
| Signed-out browser E2E | 12 passed earlier today; not re-run (no UI change since) | REAL_LOCAL |
| **Account-data deletion, Firebase Local Emulator Suite** (Auth, Firestore and Storage; project `demo-gowell-e2e`, emulator-only) | **6/6 passed** | REAL_LOCAL |

**The six emulator cases** (`frontend/test/emulator/`; run with `node test/emulator/run_emulator_test.mjs`):
1. **Owner deletion:** sessions, profile and photo are deleted, then the auth user; nothing is left behind.
2. **Repeat deletion is idempotent:** the photo shows as `absent`, which is not an error.
3. **No photo:** the account is deleted cleanly.
4. **Another user is refused:** they cannot delete or read the owner's photo or data, and the owner's photo survives.
5. **Signed-out deletion is refused.**
6. **Partial failure:** a refused photo delete is logged, the rest completes, and **the orphaned photo is detectable**. This is a known limitation of the client-side design.

**How the test is set up:**
- It runs the real deletion code. I moved it unchanged from `SessionContext.deleteAccount` into `frontend/lib/accountData.ts`, and the source-level test was updated.
- Firestore uses the **repository's real `firestore.rules`** (sha256 `c86f2934…`).
- Storage uses **emulator-only test rules**: the deployed Storage rules are not in the repository and remain **unverified**.
- Not tested: real-project Storage deletion, and backend session or checkpoint deletion (retention decision OD-PR-05).
- Two earlier attempts failed because of mistakes in my test-only Storage rule (`write` grants delete; a missing metadata key). Their logs are kept.

## 4. PostgreSQL migration (Workstream D)

The package is `sql/SQL_MIGRATION_REVIEW_PACKAGE.md`, with the log `sql/migration_cycle_2026-12-05.log`.

**Session registry v1 (required for production):**
- Static review: 8 findings. The main one is S-1 (medium, deployment): there are no GRANTs for the application role.
- **Throwaway PostgreSQL 18.1 cycle:**
  - apply, OK;
  - double-apply refused with no partial state;
  - all three constraints refuse bad rows;
  - the lookup uses an index;
  - rollback, OK;
  - re-apply, OK.
- Data-loss risk: none on apply; the session mappings on rollback, while checkpoints stay.
- Recommendation: approve for a disposable or staging database after S-1.

**Retry ledger v1:** not used by the runtime. **Recommendation: do not apply.**

**Gemini review: NOT RUN** (not authorised). A self-contained prompt is in the package, section 6.

**Status: NOT APPROVED, NOT APPLIED** (OD-SQL-01).

## 5. Rate limiting and resource protection (Workstream E)

The implementation is `ai_service/src/rate_limit.py`. It uses no new dependency and no Redis.

### Route classification and limits

| Route | Class | Control (default, configurable) |
|---|---|---|
| `GET /health` | public read | 120 requests/min per IP |
| `POST /sessions` | workflow start | **3/min per verified uid** |
| `POST /chat/stream` (SSE) | planner execution | **10/min per uid**, counted only for an authorised run start; **1 active planner run per uid across all of their sessions**. The same busy session keeps its existing 409; a run the supervisor could not stop does not lock the user out. |
| all API routes | authentication | after **10 refused (401) requests a minute from one IP**, further requests get 429 before any token is verified |
| every request | resources | **413 above 1 MiB**, with or without a Content-Length header |

**Not applicable here:** sign-in, sign-up and password reset are Firebase client calls, so Firebase's own limits apply; profile photos are uploaded browser-to-Storage; there is no pagination endpoint.

**Run timeout:** the existing 900 s supervisor is unchanged and now configurable (`GOWELL_RUN_LIMIT_SECONDS`, 30–900). **The requested 120 s default was not adopted:** live runs to the first pause were measured at up to 118 s, so 120 s would cut real runs.

**Already present and reused:** model-call caps, the cost guard and per-tool timeouts and retries.

**Identity:**
- Per-user limits key on the verified token's uid.
- Client headers and parameters are ignored, as tested.
- Client IP comes from the socket peer. `X-Forwarded-For` is honoured only from `GOWELL_TRUSTED_PROXIES`, taking the right-most untrusted hop, so a spoofed header does not reset the limit.

**Rejections:** 429 with `Retry-After` and a plain message. A rejected run starts no run, takes no lock and writes no checkpoint (tested).

**Boundary:** counters are process-local and in memory. They reset on restart and are not shared across workers or hosts, so they suit the single worker only.

### Tests

- `test_rate_limit_20261205.py`: 26 passed. It covers below, at and above the limit; Retry-After; per-user separation; uid-not-client-id; per-IP auth lockout; the per-IP ceiling; trusted proxies; spoofed XFF; body limits with and without Content-Length; switching limits off; malformed configuration; defaults; restart reset; and the run-limit bounds.
- `test_disconnect_integrity.py::test_one_active_run_per_user_across_sessions_by_default`: the second session gets 429, the same session gets 409, another user is unaffected, and the second session is free again afterwards.

**Specification changes (logged):**
- `test_other_sessions_of_the_same_user_are_independent` now sets 2 active runs, so session independence is still checked.
- The evaluation harness and two benchmark tests (one client firing many runs a minute) use `harness.EVALUATION_RATE_LIMITS` (60 sessions a minute and 300 runs a minute). The other limits stay at their defaults.

## 6. Ollama local staging (Workstream F)

**Runtime:**
- Ollama **0.40.21**, installed with the official winget package (installer hash verified by winget).
- CPU only: the integrated GPU is dropped by Ollama by default.
- Default context 4,096.
- One model, **`llama3.2:1b`** (1.3 GB download; 1.5–2.0 GB resident).
- No other model was downloaded.

### Factory probe (`ollama/local_probe_llama3.2-1b_2026-12-05.json`), all through the GoWell model factory

| Step | Result |
|---|---|
| Health | OK |
| Admission | staging admitted; prod refused ("a local model is never admitted in production") |
| Factory selection | `ChatOpenAI` against the loopback endpoint, in 1.4 s |
| Cold load and first call | 1.75 s (first run) |
| Warm call | 0.09 s |
| Structured output (Pydantic JSON schema) | valid, in 4.2–4.9 s; grounded with no invented price or hospital and the correct figure |
| Tool calling | `lookup_state_beds(state="Selangor")` called correctly |
| Timeout | `APITimeoutError` raised and handled |
| Resources | peak model working set 1.63 GB; minimum free RAM 3.45 GB; CPU peak 60% |

First-token latency was not measured: no streaming in the probe.

### LangGraph 10-scenario staging pass (`ollama/graph_run/`)

The run was **STOPPED BY THE RESOURCE GATE.** The watcher killed it after free RAM stayed under 3 GB for three samples (minimum 2.91 GB).

**Before the stop:**
- 18 chat requests and 21 local model calls, all HTTP 200.
- Five runs reached a final proposal with empty travel and logistics sections, because travel planning produced no options with the 1B model.
- The existing safety filters acted on local output: IC-1 removed an "eye" option for a knee request; banned-keyword, unrecognised-request and budget pauses all fired.

Per the stop rule, it was **not retried and no larger model was tried.**

**Registry:** `ollama llama3.2:1b / planner = EVALUATION_BLOCKED` (staging allowed; never production).

**Defect found and fixed:** `AppConfig.validate()` demanded `GOOGLE_API_KEY` even with every role on Ollama. It now requires it only while a role uses Google (test added).

**Left on the machine:** the model is unloaded (`ollama stop`). The Ollama app remains installed and starts with Windows. It is not needed by the application or by CI.

## 7. RAG method comparison and Ragas (Workstream G)

### What exists and was executed

The existing ablation runner was re-run on 2026-12-05 against the same frozen corpus and queries.
- Corpus: 101 open-licence chunks, sha `53324…`.
- Queries: 41, with ground truth sha `f51cc…`; author-written binary labels, not independently reviewed.
- The quality metrics are identical to the accepted baseline (weekly regression check).

**Methods actually compared:**
- KW_R0 (the old keyword tool);
- KW_OVERLAP;
- TFIDF;
- **BM25 (runtime)**;
- DENSE (local all-MiniLM-L6-v2, precomputed);
- **HYBRID** (RRF of BM25 and DENSE);
- second-stage ORACLE and same-encoder rescoring.

**Not compared:** cross-encoder reranking. No local model is cached and the download needs owner approval.

### Ragas

Ragas **0.4.4** is installed in a **separate git-ignored venv** (`.venv-ragas`; freeze in `rag/ragas_env_freeze.txt`). Putting it in the runtime venv would add 29 packages and upgrade `requests`.

**Metrics used:** only the deterministic **IDBasedContextPrecision and IDBasedContextRecall**, over the 36 answerable or conflicting queries. The 5 unanswerable queries are excluded.

**Result:** they reproduce the project's own strict P@3 and R@3 **exactly for all six methods**, an independent cross-check of the metric code.

**Not computed:** Faithfulness and Answer Relevancy. They are LLM-judged; no cloud evaluator is authorised, and a 1B local model is not a credible judge.

| NL queries, top 3 | Ragas ID precision | Ragas ID recall | MRR@3 | nDCG@3 | p50 ms (p95) |
|---|---|---|---|---|---|
| KW_R0 | 0.000 | 0.000 | 0.000 | 0.000 | 49.9 (62.1) |
| BM25 (runtime) | 0.324 | 0.821 | 0.796 | 0.785 | 5.2 (8.3) |
| DENSE | 0.370 | 0.898 | 0.838 | 0.850 | 0.08 (0.17) + query encoding p50 12.4 ms |
| **HYBRID** | **0.380** | **0.922** | **0.931** | **0.918** | 7.6 (10.6) + encoding |
| ORACLE rerank of HYBRID top 10 (ceiling) | 0.398 | 0.963 | 1.000 | 0.989 | n/a |

**Why precision tops out near 0.40:** most queries have one relevant chunk, so precision@3 is bounded near 0.33–0.40. Recall, MRR and nDCG are the informative metrics here.

**Historical figures:** P@3 0.412 and R@3 0.974 come from the v1 dataset and corpus (comprehensive improvement, 2026-11-20, erratum ER-1). They are **historical and not comparable** with this corpus.

### Method selection, answering the ten questions

| # | Question | Answer |
|---|---|---|
| 1 | Current runtime method | BM25 (FTS5) |
| 2 | Methods compared | the six first-stage methods above, plus oracle and same-encoder rescoring |
| 3 | Not compared, and why | cross-encoder: no cached model, download not approved |
| 4 | Best retrieval relevance | HYBRID |
| 5 | Best evidence coverage | HYBRID (R@3 0.922; candidate recall@10 0.971) |
| 6 | Most grounded answers | **not measured.** No generation-level evaluation was authorised. |
| 7 | Latency and resources | all methods are under 11 ms p95 at this corpus size; DENSE and HYBRID need the ONNX encoder (about 12 ms per query) and a precomputed vector file |
| 8 | Added infrastructure | embeddings, a re-embedding pipeline for every approved record, and model-file provenance |
| 9 | Does reranking help? | the oracle ceiling shows at most 6 of 36 queries could improve; a real reranker was not run |
| 10 | Is BM25 still reasonable? | **yes for now.** The runtime KB has **0 LIVE_APPROVED records**, so no method has anything to retrieve in production. HYBRID's offline gain (nDCG@3 +0.13) comes from a 41-query author-labelled set. |

**Recommendation:** `INSUFFICIENT_EVIDENCE_FOR_FINAL_METHOD_SELECTION` for changing the runtime method. Keep BM25, and re-evaluate HYBRID against approved live data with independently reviewed labels.

## 8. Cloud LLM qualification (Workstream H)

**BLOCKED:** no authorisation for this execution. The qualification registry is unchanged for cloud models, and **0 models are production-qualified.** No unqualified model is an admitted fallback (environment gate, tested).

The runner, caps (USD 10, 150 calls, 25 per scenario) and scenarios are ready: `GOWELL_LIVE_EVAL=1` plus a dated authorisation file.

## 9. Monitoring (Workstream I)

### Daily (`monitoring_runs/daily_20261205T073035+0000.json`): **HEALTHY**

| Check | Result |
|---|---|
| Configuration | PASS |
| Secrets (1,381 tracked files) | 0 hits |
| KB governance | PASS |
| Contract | PASS |
| **Dependency consistency (new; `pip check`)** | PASS |
| Auth and security (now including the rate-limit and concurrency tests) | **460** passed |
| RAG and governance (now including the provenance and live-candidate tests) | **308** passed |
| Workflow | 163 passed |
| API contract | 9 passed |
| PostgreSQL | 55 passed |
| Frontend `tsc` | 0 errors |
| Frontend tests | 347 passed |
| Ollama | OK |
| Flight | BLOCKED (non-critical) |

### Weekly (`monitoring_runs/weekly_20261205T073147+0000.json`): **BLOCKED**

The only blocker is the cloud lane, which is unauthorised. The other checks:

| Check | Result |
|---|---|
| RAG regression | identical to the baseline |
| **Ragas lane (new, optional)** | PASS |
| Scripted pass | 10/10 (MOCK) |
| PostgreSQL | 55 passed |
| Registry | 0 production-qualified |
| Local lane | NOT_CONFIGURED (needs `GOWELL_LOCAL_EVAL=1`) |
| Tool probes | BLOCKED |

**Workflow audit** (`daily-monitoring.yml` and `weekly-evaluation.yml`): least-privilege `contents: read`, no secrets, no deployment, no cloud call, no Ollama download, and the Ragas lane is NOT_CONFIGURED in CI (no `.venv-ragas`). They are written locally, **never run on GitHub; pushing them is an owner action.**

## 10. Regression (Phase K)

| Suite | Result | Earlier today |
|---|---|---|
| Backend offline | **3,704 passed / 0 failed / 26 skipped** | 3,672/0/26 |
| Backend with PostgreSQL 18 | **3,728 / 0 / 2 skipped** (the cloud live lane and the local lane, both need explicit flags) | 3,696/0/2 |
| Frontend | **347 / 0** | 347 |
| `tsc --strict`; lint; build; contract | 0 errors; clean; OK; OK | same |
| Firebase emulator deletion | **6 / 0** | new |
| Signed-in browser E2E | **BLOCKED** (4 skipped: no test account) | same |

**Earlier failing run kept:** `regression/backend_full_offline_run1_2_benchmark_429.log` had 2 failures. They were benchmark clients hitting the new limits, and are resolved as described in section 5.

## 11. Known limitations

- 0 live-approved records; the only candidate is aggregate capacity data.
- No qualified planner model.
- The local 1B pass was stopped by the RAM floor and could not plan travel.
- No complete real-data journey (it is impossible with the permissioned data that exists).
- Signed-in E2E is blocked; deployed Storage rules are unverified; the client-side deletion leaves an orphan photo when Storage refuses.
- Single worker, with process-local limits.
- RAG labels are author-written and generation-level metrics are absent.
- There is no deployment and no external review.

## 12. Owner decisions

| ID | Decision |
|---|---|
| OD-DATA-01 | Approve, or not, the 68-record MOH beds candidate for runtime (capacity context only). Approval means adding human approval evidence and a register entry, then KB integration and retrieval tests. |
| OD-SQL-01 | Approve `session_registry/0001` (sha `5bd6749f…`) for a staging database after S-1. Do not apply the retry ledger. |
| OD-LIVE-01 | A dated authorisation (budget, calls) for cloud qualification and the Gemini SQL review. |
| OD-E2E-01 | Provide `GOWELL_E2E_EMAIL` and `GOWELL_E2E_PASSWORD` for a dedicated test account, and the deployed Storage rules. |
| OD-RL-01 | Accept the default limits, or set others. |
| OD-OLL-01 | Keep or uninstall Ollama. A 3B model would need more free RAM than this machine has with the IDE open. |
| OD-PUSH-01 | When to commit and push, which is also when the workflows first run on GitHub. |
| OD-PR-05 | Retention and purge (existing). |

**Is another engineering change necessary?** No critical defect or security issue remains open. The defects found in this run were fixed and tested: the Google-key validation and the benchmark-rate interaction. What remains is owner decisions and external access.

## Changed files (this execution, uncommitted)

**Modified:**

| File | Change |
|---|---|
| `ai_service/main.py` | limits wiring, run-limit setting |
| `ai_service/src/agentic/config.py` | Google key only when a role uses Google |
| `ai_service/src/agentic/model_registry.py` | local model qualification entry |
| `ai_service/evaluation/live_bounded_v1/harness.py` | evaluation rates |
| `ai_service/evaluation/monitoring/{checks,daily,weekly}.py` | dependency check, new test groups, Ragas lane |
| `frontend/contexts/SessionContext.tsx` | calls `lib/accountData.ts` |
| `frontend/test/p6_account_deletion_photo.test.mjs` | follows the moved deletion code |
| `README.md` | one environment row |
| `test_disconnect_integrity.py`, `test_live_bounded_v1_harness.py`, `test_final_eval_v1_scenarios.py`, `test_master_perf_benchmark_20261203.py`, `test_environment_model_admission_20261205.py` | tests (section 5) |

**New:**

| File | Purpose |
|---|---|
| `ai_service/src/rate_limit.py` | rate limiter |
| `frontend/lib/accountData.ts` | deletion code moved out of `SessionContext.tsx` |
| `frontend/test/emulator/` | Firebase emulator configuration, test rules, test and runner |
| `test_rate_limit_20261205.py`, `test_live_candidate_20261205.py` | tests |
| this folder | data, SQL, Ollama, RAG, Firebase, regression and monitoring evidence |

**Local only (not part of the repository):** `.venv-ragas/` (excluded via `.git/info/exclude`).
