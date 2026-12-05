# GoWell MY: unified staged/live evaluation and demo readiness (2026-12-05)

## A. Executive outcome

**Status: `PARTIALLY_READY_PENDING_OWNER_AUTHORIZATION`**

**Done:**
- Every offline evaluation that the current authorisation allows was executed: RAG, agent and system scenarios, the full backend suite, the PostgreSQL modules on a disposable local DB, and the frontend.
- The dataset, model and tool lifecycles are now tied together by one validated runtime profile.

**Not done, and not claimable as evidence:**
- **Hosted-model evaluation:** no authorisation for this sprint.
- **Local-model graph pass:** blocked by the 3 GB RAM gate.
- **Live or sandbox tool evaluation:** no authorisation, no sandbox adapter, 0 LIVE_APPROVED data, no production-approved model.
- **Signed-in browser E2E:** no Firebase test account.

This is not a production-readiness statement.

## B. Baseline

**Repository:** `overhaul/2026-11` at HEAD `e5bc791` (equal to main and origin at the last push), dirty tree.
- 48 modified or untracked entries from earlier uncommitted sessions were preserved. None was reverted or reformatted.

**RAM:**
- 2.69 GB free at the start, **below the gate**, so only audit work ran until it recovered.
- Every heavy step re-checked the gate (`regression/ram_gate.jsonl`): 3.11–3.42 GB. The machine has 15.7 GB, used mostly by the owner's own applications.

**Existing architecture reused (no new registry or framework):**

| Dimension | Existing source of truth |
|---|---|
| Dataset | `policies/data_governance.py`: five dispositions, promotion gate, policy 2.2 aggregate rules; `runtime_record_register.json` |
| Environment | `agentic/env.py`: dev/staging/prod; an unknown value stops start-up |
| Model | `model_registry.py`: capability and qualification statuses; `admission()` per environment, called from `models_factory` |
| Tools | `tools/async_http.py`: `EXTERNAL_TOOLS` (only `live` enables calls) plus an exact host allow-list |
| Demo | `GOCARE_DEMO_MODE`: scripted agents; `/health` shows `demo_mode` and the scenario id |
| Evaluation | `final_eval_v1` (RAG, agent and system), `rag_ablation`, `live_bounded_v1` harness (authorisation-gated), `monitoring/` |

**Pre-existing limitations:**
- 0 LIVE_APPROVED records.
- No QUALIFIED_FOR_PRODUCTION model.
- Single worker (run lock and cost ledger are per process).
- In-memory sessions unless `POSTGRES_URI` is set.
- No deployment.

## C. Implementation (this sprint)

| File | Reason | Requirement | Tests |
|---|---|---|---|
| `ai_service/src/agentic/runtime_profile.py` (new) | `GOWELL_RUNTIME_PROFILE` ∈ {OFFLINE_EVALUATION, LIVE_MODEL_EVALUATION, LIVE_TOOL_EVALUATION, WHOLE_SYSTEM_EVALUATION}, validated against the existing switches. An unknown name or a violated rule stops start-up. Unset keeps today's behaviour (`UNSPECIFIED`). It reports model states (SCRIPTED / LOCAL_STAGED / HOSTED_EVALUATION / PRODUCTION_APPROVED), the tool state (MOCK / LIVE_APPROVED) and the register's LIVE_APPROVED count, with no secrets. | §3.4–3.5: profiles, fail-closed configuration, a replay is not a live model, hosted is not production, identity is observable | `test_runtime_profile_20261205.py` (40) |
| `ai_service/main.py` (adds about 13 lines to an already-modified file) | Calls `validate()` at start-up after the cost-guard check, logs the identity, and adds `runtime` (`profile`, `execution`, `tools`) to `/health`. | §3.5 observability | same; `test_e5b_b1_demo_disclosure.py` |
| `ai_service/test/agentic/test_e5b_b1_demo_disclosure.py` | `HEALTH_KEYS` gains `runtime`. The test still asserts that no secret, path or URI appears. | spec update, not loosened | same |
| `ai_service/evaluation/unified_evaluation_2026_12_05/` (new) | `run_manifest.json`, RAG and agent/system results, regression logs, this report | §6, §11 | n/a |

OD-DATA-01 controls were verified, not re-implemented. They were completed and fixed earlier on 2026-12-05 (`moh_beds_restricted_readiness_2026_12_05/EVIDENCE_PACKAGE.md`, D1–D4). Their 120 tests ran again inside the full suite.

No defect was found in tool fallback behaviour:
- Failed calls return a typed "unavailable" result.
- The insurance tool is an internal estimate labelled `ESTIMATE_ONLY`.
- No fabricated success data exists.

## D. Lifecycle and runtime matrix (as enforced in code)

**State vocabularies**

| Dimension | States |
|---|---|
| Dataset | STAGED = `STAGED_EVALUATION_ONLY` (evaluation corpora; reachable only by runners that build their own KB); `LIVE_APPROVED` (promotion gate plus owner approval; **0 today**); QUARANTINED = `QUARANTINED_PENDING_RIGHTS` / `EXCLUDED_PROHIBITED` / `WITHHELD_PERSONAL_DATA` (6,667 runtime records; the MOH candidate is not in the KB) |
| Model | `SCRIPTED` (demo); `LOCAL_STAGED` (Ollama, never production); `HOSTED_EVALUATION` (every hosted model today); `PRODUCTION_APPROVED` (owner-set `QUALIFIED_FOR_PRODUCTION`; **none**) |
| Tools | `MOCK` (default; unset, any typo, or `live` without an allow-list); `LIVE_APPROVED` (`live` plus allow-list); `SANDBOX`: no adapter offers one (gap, never reported) |

**Profiles**

| Profile | Dataset | Model | Tools | Other | Allowed today? |
|---|---|---|---|---|---|
| UNSPECIFIED (default) | governed (0 live) | any admitted by environment | as configured | existing gates | yes, unchanged behaviour |
| OFFLINE_EVALUATION | staged corpora via runners; runtime KB governed | SCRIPTED or LOCAL_STAGED only | MOCK only | not prod | **yes** (tested; used for this sprint's runs) |
| LIVE_MODEL_EVALUATION | governed / staged inputs | HOSTED_EVALUATION for every role | MOCK only | `GOWELL_LIVE_EVAL=1` + `GOWELL_CLOUD_EVAL=1` (harness lane) + `GOWELL_MAX_COST`; not prod | configuration valid; **execution needs owner authorisation** |
| LIVE_TOOL_EVALUATION | ≥ 1 LIVE_APPROVED record | PRODUCTION_APPROVED for every role | LIVE_APPROVED | cost cap; not prod | **no**: refused (0 live records, 0 approved models) |
| WHOLE_SYSTEM_EVALUATION | governed | any; hosted needs a cost cap | MOCK (live needs the LIVE_TOOL conditions) | isolated `POSTGRES_URI`; not prod | yes with a test DB (tested in config) |
| any evaluation profile in `prod` | — | — | — | — | **no** (refused) |

Fail-closed cases are tested:
- unknown profile names
- a demo or local model under LIVE_MODEL
- hosted models under OFFLINE
- live tools under OFFLINE or LIVE_MODEL
- a missing lane or cost cap
- an unreadable register (treated as no live data)
- start-up with a bad profile
- `/health` exposing only fixed vocabulary

## E. Evaluation results

### E1. RAG retrieval
**Category:** deterministic offline retrieval. The DENSE and HYBRID methods read embedding vectors that were **precomputed earlier** (2026-12-01) by a local embedding model. **No model inference of any kind ran in this run**, and the runtime environment does not even include `onnxruntime`. An embedding (bi-encoder) model is **not** a generative LLM; this benchmark says nothing about planner or agent LLM inference. No API, no download.

**Setup:**
- Runner: `rag_ablation/run_ablation.py` (sha `39799950…`).
- Dataset `final-eval-v1.0`: chunks sha `5332413a…`, ground truth sha `f51ccc35…`. 101 chunks; 41 queries (36 answerable or conflicting-evidence, 5 unanswerable).
- Labels: binary, author-written, **not independently reviewed**.
- Embedding vectors: `final_eval_v1/rag/embeddings/minilm_l6_v2.npz` (101 chunk, 41 NL-query and 41 keyword-query vectors; 384 dimensions, cosine), produced by all-MiniLM-L6-v2 ONNX (sha `4f148ba8…`) in the isolated dense venv. BM25 via FTS5 (k1 1.2, b 0.75). RRF k = 60. Depth 50. No tuning.
- Cross-encoder: NOT RUN (no local model; downloading one needs approval).

| Method (NL queries, first stage) | P@3 | R@3 | MRR@3 | nDCG@5 |
|---|---|---|---|---|
| KW_R0 (production strict-AND keyword) | 0.000 | 0.000 | 0.000 | 0.000 |
| KW_OVERLAP | 0.333 | 0.811 | 0.764 | 0.766 |
| TFIDF | 0.343 | 0.863 | 0.810 | 0.821 |
| BM25 (runtime default) | 0.324 | 0.821 | 0.796 | 0.816 |
| DENSE | 0.370 | 0.898 | 0.838 | 0.862 |
| HYBRID (BM25 + dense, RRF) | 0.380 | 0.922 | 0.931 | 0.925 |

**Reading the results:**
- **Reproducibility:** **0 numeric differences** from the frozen 4 December run, so today's governance changes did not alter retrieval.
- **KW_R0 = 0:** known strict-AND behaviour on natural-language queries. On keyword-form queries it scores P@3 0.352 and R@3 0.838.
- **P@3 ceiling:** P@3 is capped by small relevant sets (|R| is often 1), so R@3, MRR and nDCG are more informative.
- **Hybrid** leads on every top-3 and top-5 metric. It does not lead on candidate recall@10, where BM25 scores 0.985 against hybrid's 0.971. It is not the runtime default: the runtime ships no encoder, so BM25 is the default (owner decision 2026-12-02).
- **Unanswerable queries:** retrieval cannot abstain; every method returns candidates.
- **Not measured** (scope: retrieval only): answer faithfulness, citation correctness, unsupported-claim rate.

**Provider versus aggregate separation:** measured by tests, not by this benchmark. 116 OD-DATA-01 tests cover every KB reader and the planner graph.

### E2. Agent and system scenarios (`final_eval_v1`, 30 scenarios)
**Category:** deterministic offline. The FastAPI app and LangGraph graph are real; the **agents are scripted** (`GOCARE_DEMO_MODE=1`, `model_identifier: none`), and the network is blocked at the socket layer. This is **not** model reasoning.

**Levels:** 16 in-process integration, 9 API end-to-end over `/chat/stream`, 2 tool-object, 3 security/persistence.

**Result: 30/30 scenarios, 137/137 checks passed.**

| Dimension | Scenarios |
|---|---|
| Normal planning path | AG-01 |
| Missing information | AG-02 |
| Unpriced / unavailable evidence (unknown cost is not zero) | AG-03 |
| Budget and currency | AG-04 |
| Dates | AG-05 |
| Missing recovery evidence stays incomplete | AG-06 |
| `USER_SELECTED` change | AG-07 |
| Free text at each R3 pause stays on HOLD | AG-08 ×3 |
| Resume after confirmation | AG-09 |
| Transient / terminal provider failure and retry | AG-10 ×3 |
| Unsupported or clinical request | AG-11 |
| `AGENT_SUGGESTED` never shown as verified | AG-12 |
| 30-journey latency | SYS-01 |
| User correction | SYS-02 |
| Invalid input | SYS-03 |
| Evidence unavailable | SYS-04 |
| KB missing / no match | SYS-05 |
| All 5 external tools fail closed | SYS-06 |
| Banned topic | SYS-07 |
| Session isolation | SYS-08 |
| Plan integrity | SYS-09 |
| Stream usability | SYS-10 |
| Provider outage | SYS-11 |
| 401 without or with an invalid token | SYS-12 |
| Cross-user session ownership | SYS-13 |
| Restart / persistence limitation | SYS-14 |

**Latency (SYS-01, n = 30):** journey p50 187 ms, p95 201 ms; per request p50 about 47 ms. This is **orchestration overhead with scripted agents**, not LLM latency.

**Tokens and cost:** none (no model call).

Results: `agent_system/agent_system_2026-12-05T123026Z.json`, `security_…json`, `junit_final_eval_v1.xml`.

### E3. Hosted model
**NOT EXECUTED: pending owner authorisation.** The dated authorisation files (P1–P4) belong to the earlier 2026-12-05 master-completion passes and their budget. They are not treated as authorisation for this sprint.

Latest recorded statuses (`model_registry.QUALIFICATIONS`):

| Model (planner role) | Status |
|---|---|
| gemini-3.8-flash | EVALUATION_BLOCKED (429 quota) |
| gemini-3.6-flash | EVALUATION_BLOCKED (429 quota) |
| gemini-3.5-flash-lite | REJECTED |
| groq gpt-oss-120b | REJECTED |
| Production-qualified | 0 |

### E4. Local model
**NOT EXECUTED: RAM gate.** About 3.1 GB was free; llama3.2:1b needs about 1.3 GB, and the last attempt reached a minimum of 2.91 GB. Status stays EVALUATION_BLOCKED (resource, not quality). The lane is `GOWELL_LOCAL_EVAL=1 LOCAL_EVAL_MODEL=llama3.2:1b`; run it after closing other applications.

### E5. External tools

Mock and fixture tests run inside the full suite. SYS-06 confirms that all 5 tools fail closed under the default `MOCK` switch.

| Adapter | Host | Credential | Timeout | On failure | Live authorised? |
|---|---|---|---|---|---|
| `web_research_tool` (Serper) | google.serper.dev | `SERPER_API_KEY` | 15 s | typed unavailable | no (last live probe 5 Dec: 7/7) |
| `currency_converter_tool` | open.er-api.com | none | 15 s | typed error; stale/unknown timestamps reported | no |
| `get_weather_data_tool` | open-meteo.com | none | 10 s | "Weather provider is unavailable" | no |
| `search_flights_tool` | RapidAPI | `RAPID_API_KEY` | 15 s | "Flight provider is unavailable" | **BLOCKED** (no plan or provider) |
| `city_to_iata_code_tool` | raw.githubusercontent.com (airport list) | none | download timeout | unavailable; data quarantined (no licence) | no |
| `insurance_quote_tool` | none (internal) | none | n/a | `ESTIMATE_ONLY` label | n/a |

**Sandbox:** none of these adapters has a sandbox mode.

**MCP:** the `fetch` server measured about 7.8 s per page in an earlier sprint, with no benefit over direct search snippets; not adopted.

### E6. Persistence, authentication and the frontend

**Persistence:**
- PostgreSQL 18, **disposable local instance**: 127.0.0.1:55432 (loopback only), trust authentication, data directory in the session scratchpad, deleted after the run.
- **This is a separate run from the offline full suite.** In the offline full suite the 24 PG-only tests were **skipped** (no `GOCARE_TEST_POSTGRES_URI`). They were then run against the disposable database: the 5 PG modules (55 tests, including those 24) plus monitoring (21) gave **76 passed, 0 skipped** (`regression/postgres_modules.log`). Coverage: restart, durable registry, persistence API, redo session and the retry-ledger migration on the throwaway DB.

**Authentication:**
- 401s (SYS-12), cross-user 404 (SYS-13) and the auth suites (inside the full suite) use the real verifier code with test doubles.
- **No real Firebase sign-in was tested** (no test account).

**Frontend:**
- `node --test`: **347/347**.
- `tsc --strict`: 0 errors.
- Contract check (`gen_frontend_types.py --check`): exit 0.

**Not re-run this sprint:** the signed-out browser E2E. It last passed 12/12 earlier on 2026-12-05 and needs both dev servers, which the RAM headroom did not allow.

## F. Test evidence (all offline; `.venv`; no network, no credential)

| Command | Passed / failed / skipped | Exit |
|---|---|---|
| `pytest ai_service/test/agentic/test_runtime_profile_20261205.py ai_service/test/agentic/test_e5b_b1_demo_disclosure.py` | 52 / 0 / 0 (console only, no saved log; these tests are also in `backend_full_offline.log`) | 0 |
| `python -m ai_service.evaluation.final_engineering_completion_2026_12.rag_ablation.run_ablation --date 2026-12-05 --out …/rag` (`PYTHON_DOTENV_DISABLED=1 POSTGRES_URI=`) | completed; 0 differences from the 4 Dec run | 0 |
| `FINAL_EVAL_RESULTS_DIR=…/agent_system pytest test_final_eval_v1_scenarios.py test_final_eval_v1_security.py --junitxml=…` | 30 / 0 / 0 | 0 |
| `pytest -q -p no:cacheprovider -rs ai_service/test` (full backend; free RAM 3.15 GB) | **3860 / 0 / 26** | 0 |
| `GOCARE_TEST_POSTGRES_URI=postgresql://postgres@127.0.0.1:55432/gowell_test pytest` on the 5 PG modules plus monitoring | 76 / 0 / 0 | 0 |
| `pytest test_e5_demo_mode.py test_e5a_workflow.py test_e5b_b1_demo_disclosure.py` | 73 / 0 / 0 (console only, no saved log; these tests are also in `backend_full_offline.log`) | 0 |
| `node --import ./test/support/register.mjs --test test/*.test.mjs` (frontend) | 347 / 0 / 0 | 0 |
| `npx tsc --noEmit -p tsconfig.json --strict`; `python scripts/gen_frontend_types.py --check` | 0 errors; OK | 0; 0 |

**Skipped (26 in the full suite):**
- 24 need `GOCARE_TEST_POSTGRES_URI`; they then ran separately and passed.
- 1 live Gemini lane: not authorised.
- 1 local Ollama lane: not configured.

Skipped tests are not counted as passed.

**Full-suite count:** 3820 earlier today plus the 40 new runtime-profile tests gives 3860.

**CI:** not checked (nothing pushed).

Logs are in `regression/`.

## G. Governance and risk status

- **MOH Hospital Beds 2024:** remains a **restricted candidate**: `QUARANTINED_PENDING_RIGHTS`, failing only `approval_evidence`. Not in the KB, not in the register.
  - The CC BY 4.0 statement was found on the dataset page.
  - **Portal terms remain unconfirmed** (404), and **no legal review** was done. The dataset is not described as legally cleared.
- **Aggregate statistics are never provider evidence.** Every reader defaults to `PROVIDER_EVIDENCE`, an unknown purpose excludes everything, and the macro-statistics path is opt-in only with an allowlist query gate. No runtime component opts in.
- **Other sources are unchanged:**
  - KPJ: prohibited.
  - Gleneagles: excluded pending rights.
  - Doctor records: withheld.
  - Synthetic records: STAGED_EVALUATION_ONLY and labelled synthetic.
  - LIVE_APPROVED stays 0.
- **No owner approval was created** on the owner's behalf. No dataset was promoted.
- **Secrets:** a scan of the new evidence and code found no secrets; the one match is a deliberate fake value in a negative test. Log redaction is covered only to the extent of existing tests (trace redaction, `/health`, run reports). No claim of comprehensive redaction.

## H. Authorisation register (grouped)

| # | Operation | Why | Environment / credentials | Data sent | Cost / cap | Risks | Approval needed |
|---|---|---|---|---|---|---|---|
| H1 | **Hosted model admission**: `live_bounded_v1` L01–L10 on 1–2 Gemini models, `GOWELL_LIVE_EVAL=1`, profile `LIVE_MODEL_EVALUATION` | the only way to qualify a planner model; produces tokens, latency and cost evidence | staging; isolated **testing** key (`GOWELL_TEST_GOOGLE_API_KEY`); quota must be raised (it hit 429 on 5 Dec) | the fixed synthetic scenarios and governed KB excerpts; no personal data | harness caps: USD 10, 150 calls, 25 per scenario (earlier sprint: about USD 0.15 by usage, USD 2.49 guard-charged per 110 calls) | quota exhaustion; model-quality failure | a dated authorisation file naming models, cap and pass, plus a quota increase on the test project |
| H2 | **Local model graph pass** (llama3.2:1b, offline) | local-staging evidence | this PC; no credential | none (loopback) | none | RAM below the gate | close other applications for at least 4.5 GB free (no external authorisation needed) |
| H3 | **Live tools**: Serper and currency through `EXTERNAL_TOOLS=live` with an allow-list | real tool evidence in a journey | test keys; allow-listed hosts | search queries and currency codes | Serper per-query pricing (owner's plan) | data leaving the machine; cost | approval and keys. An adapter-level tool test needs only this approval (see Verification addendum). The `LIVE_TOOL_EVALUATION` journey profile additionally needs H5 and a production-qualified model |
| H4 | **Flight provider** | flights are BLOCKED | to be chosen | itinerary | unknown | contract and cost | choose a provider and plan |
| H5 | **OD-DATA-01**: approve or reject the MOH restricted promotion, plus ingestion | the first LIVE_APPROVED data | owner's own approval record | none | none | rights uncertainty (portal terms, no legal review) | owner decision with approval evidence (see the MOH package) |
| H6 | **Firebase test account** for signed-in E2E and Storage deletion | real authentication integration | dedicated test project or account | test identity only | none | misuse of production auth if wrong | create a test account; provide `GOWELL_E2E_EMAIL` / `PASSWORD` and the Storage rules |
| H7 | **Commit / push** (also enables CI and the scheduled workflows) | evidence is uncommitted | GitHub | the repository | none | public exposure of evidence | an explicit commit and push instruction |
| H8 | Live check of the licence page and portal terms | rights confirmation | network | none | none | none | network authorisation |

## I. Demo and interview evidence

| Topic | Demonstrated (with evidence) | Planned or unverified |
|---|---|---|
| RAG | 6-method ablation reproduced exactly; hybrid best on every metric; BM25 runtime default with documented reasons; governance never alters ranking | faithfulness / citation metrics; cross-encoder; independent ground-truth review |
| Agent workflow | real LangGraph graph through the API: 30 scenarios, 137 checks (scripted agents) | live-model reasoning quality |
| Human in the loop | R3 pauses, free text on HOLD, resume, user-selected and agent-suggested semantics | — |
| Data governance | dispositions, promotion gate, owner-only approval, KPJ / Gleneagles / doctor rules, aggregate isolation (120 tests) | any LIVE_APPROVED data |
| Model routing | per-role providers, environment admission, qualification registry, runtime profiles (40 tests) | a production-qualified model |
| Tool integration | fail-closed switch; typed unavailable results; all 5 tools fail closed (SYS-06) | live tools in a journey; flights |
| Persistence and auth | PG registry and checkpoints on a disposable DB (24 tests); 401 and cross-user boundaries | real Firebase sign-in; multi-worker |
| Latency and cost | orchestration p50 187 ms (scripted); cost guard and caps implemented | real model latency, tokens and cost (only historical runs exist) |
| Failure handling | transient, terminal and outage scenarios; retry budget | — |
| Trade-offs | no LiteLLM (duplicates the factory); no MCP (7.8 s per page); BM25 over hybrid (no runtime encoder); fail-closed data over coverage | — |

**Demo:**
- Scenario `gocare-demo-jakarta-kl-knee-v1` is valid, and the 73 demo-mode tests pass.
- `/health` now discloses `runtime: {profile, execution: "scripted_replay", tools: "mock"}`.
- The replay (`artifacts/demo/replay-20261128`) and recording (`recording-20261128`) exist. They must be presented as **scripted demo mode**, not live AI.

**Remaining demo blockers:** none for a scripted-mode recording. A live-AI recording needs H1.

## Repository discipline

**Changed this sprint:**
- `runtime_profile.py` (new)
- `main.py` (about 13 lines)
- `test_e5b_b1_demo_disclosure.py` (1 line)
- `test_runtime_profile_20261205.py` (new)
- this evidence folder

All other earlier uncommitted work is untouched.

**Not done:** commit, push, merge, deploy, production migration, dataset promotion, README edit, hosted-model call, external tool call, or Firebase change. The only database touched was a disposable loopback PostgreSQL instance in the scratchpad, deleted afterwards.

## Verification addendum (2026-12-05, final narrow check; no code changed)

### 1. RAG model classification
- **Confirmed:** the ablation used precomputed local embedding vectors (see E1). No embedding inference and no generative LLM inference ran.
- **Correction:** the sprint's chat summary said "using a locally stored embedding model". The accurate wording is "using embedding vectors precomputed earlier by a local embedding model". E1 is corrected above, and so is the "every metric" claim.

### 2. Runtime profile semantics
- **Intended meaning:** `LIVE_TOOL_EVALUATION` follows the sprint specification's own definition (§3.4: "Approved dataset. Approved model profile. Explicitly authorized real or sandbox tools."). It is a **production-like journey profile**, so it requires `dataset_live_approved ≥ 1` and every role `PRODUCTION_APPROVED`. That is intentional, not a conflation.
- **Independent tool integration testing is not blocked.** Testing a single adapter against a live or sandbox endpoint, with staged or synthetic inputs, is not a runtime profile and does not need one. It runs under `UNSPECIFIED` with `EXTERNAL_TOOLS=live` plus an explicit `EXTERNAL_TOOLS_ALLOW`; this is how the 5 December Serper and currency probe ran.
  - The safety boundary stays the fail-closed `async_http` switch: stub by default, exact-host allow-list, credential-preserving redirect refusal.
  - Owner authorisation (H3) is still needed.
- **Genuine gap:** there is no **named, validated** profile for a journey with a hosted evaluation model, live tools and staged or governed inputs. `LIVE_MODEL_EVALUATION` forces mock tools, and `LIVE_TOOL_EVALUATION` forces approved data and models. Such a run is possible today only under `UNSPECIFIED`, without profile validation.
- **Smallest correction (recommended only if the owner wants that named profile; NOT implemented):**
  - Add a fifth, additive profile, `TOOL_INTEGRATION_EVALUATION`, in `runtime_profile._violations`:
    - tools must be `LIVE_APPROVED`;
    - models may be SCRIPTED, LOCAL_STAGED or HOSTED_EVALUATION;
    - a hosted model requires the lane flags plus `GOWELL_MAX_COST`;
    - never in `prod`;
    - no dataset condition, because runtime data governance still applies record by record.
  - Leave the `LIVE_TOOL_EVALUATION` conditions (`dataset_live_approved`, all `PRODUCTION_APPROVED`) **unchanged**, so `test_live_tool_evaluation_is_blocked_today_by_data_and_model_approval` and the three LIVE_TOOL rows in `PROHIBITED` stay as they are.
  - Tests to add: ALLOWED rows (scripted + live tools; hosted + lane + cap + live tools) and PROHIBITED rows (mock tools; hosted without the lane or cap; prod).
  - Relaxing `LIVE_TOOL_EVALUATION` itself is **not** recommended: it would change the meaning the owner defined.

### 3. Evidence accuracy (checked against saved artifacts)

| Claim | Artifact | Verified |
|---|---|---|
| Full backend 3860 / 0 / 26 | `regression/backend_full_offline.log` | yes; the skips are 24 PG + 1 hosted lane (not authorised) + 1 local lane (not configured) |
| PG run 76 / 0 / 0 | `regression/postgres_modules.log` | yes; a separate run, 55 PG-module tests + 21 monitoring |
| Agent/system 30/30, 137 checks | `agent_system/*.json`, `junit_final_eval_v1.xml` (tests 30, failures 0, errors 0, skipped 0) | yes; `model_identifier: none`, scripted agents, network blocked |
| Frontend 347/347, tsc 0, contract OK | `regression/frontend_tests.log`, `frontend_tsc.log`, `contract_check.log` | yes |
| RAG 0 differences from 4 Dec | `rag/rag_ablation_2026-12-05.json` vs the 4 Dec file | yes |
| 52 and 73 focused runs | console only | corrected above (no saved log) |

**No hosted LLM call, live external API call or real Firebase authentication test is claimed.** Hosted (E3) and local (E4) are marked NOT EXECUTED, tools ran in MOCK mode, and authentication used test doubles (E6).

### 4. Repository state
Changes from the sprint:
- `ai_service/src/agentic/runtime_profile.py` (new)
- `ai_service/test/agentic/test_runtime_profile_20261205.py` (new)
- `ai_service/main.py`: profile validation and the `/health` `runtime` key, on top of earlier uncommitted changes, which were preserved
- `ai_service/test/agentic/test_e5b_b1_demo_disclosure.py`: `HEALTH_KEYS`
- this evidence folder

No commit, push, deploy, migration or README change was made.

**Code change necessary?** No. The `TOOL_INTEGRATION_EVALUATION` profile is optional and needs the owner's choice first.
