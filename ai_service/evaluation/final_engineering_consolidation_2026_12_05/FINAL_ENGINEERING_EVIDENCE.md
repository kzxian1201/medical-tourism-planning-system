# GoWell MY: final engineering consolidation and environment separation (2026-12-05)

**Status: an engineering demo with governed data, explicit environments, controlled model switching, and daily and weekly monitoring.** It is not production-ready, not clinically validated and not independently reviewed.

**Baseline:** branch `overhaul/2026-11`, HEAD `e5bc791` (= `main` = `origin`). The working tree carried the uncommitted changes of the master completion sprint, which were preserved. Nothing was committed or pushed.

**No external model or API call was made in this execution**, because no live authorisation was given. The only external traffic was Firebase Auth's public endpoints, loaded by the browser during the signed-out E2E.

**Evidence classes:** `DETERMINISTIC` (offline tests), `REAL_LOCAL` (local PostgreSQL, local browser), `MOCK` (scripted agents or HTTP mocks), `BLOCKED`, `NOT_RUN`.

## 1. Architecture and environment boundaries

Three independent dimensions:

| Dimension | Values | Where | Enforcement |
|---|---|---|---|
| Data governance | `LIVE_APPROVED`, `STAGED_EVALUATION_ONLY`, `QUARANTINED_PENDING_RIGHTS`, `EXCLUDED_PROHIBITED`, `WITHHELD_PERSONAL_DATA` (existing; no new status) | `policies/data_governance.py`, `runtime_record_register.json` | per-record check on every runtime read; promotion only through `promotion_gate` with owner approval |
| Application environment | `dev`, `staging`, `prod` (**new: `staging`**) | `agentic/env.py`, `auth/settings.py` | explicit; an unknown value stops start-up (it used to fall back silently to `dev`); production is never inferred from an API key |
| LLM provider and model | providers `google`, `groq`, `ollama` (**new: `ollama`**); qualification statuses (**new**) | `config.py`, `utils/models_factory.py`, `model_registry.py` | environment admission gate on the configured primary; no silent substitution |

**Model admission by environment** (`model_registry.admission`):

| Environment | Admits |
|---|---|
| `prod` | only `QUALIFIED_FOR_PRODUCTION` models, and never a local model. None is qualified, so a production start is refused: the planner is built when the graph is built. |
| `staging` | local (Ollama) models. A cloud model only in the explicit evaluation lane (`GOWELL_CLOUD_EVAL=1`, off by default) or when qualified. |
| `dev` | as before, except a model `REJECTED` for a role. Such a model can be re-evaluated only in the evaluation lane. |

**Provider rules:**
- A non-default provider (Ollama or Groq) for a role is exactly one candidate. There is no cloud fallback behind a local model.
- Construction-time fallbacks the environment does not admit are dropped. Example: gemini-3.5-flash-lite (`REJECTED` for the planner role) is no longer a planner fallback.

**Secrets:** no key is hard-coded or written to reports.
- The monitoring reports record only whether a variable is set, and treat CI's `GOOGLE_API_KEY=dummy` as not configured.
- No secret is passed to the scheduled workflows.
- The secret scan covers all 1,381 tracked files: 0 hits.

## 2. Data governance (re-verified, not assumed)

Every KB record was read through the real policy (`monitoring.checks.governance_kb`).

**Result: 6,667 records.**

| Disposition | Records |
|---|---|
| `LIVE_APPROVED` | **0** |
| `QUARANTINED_PENDING_RIGHTS` | 6,659 |
| `WITHHELD_PERSONAL_DATA` | 7 |
| `EXCLUDED_PROHIBITED` | 1 |

**Checks that passed:**
- The KB sha256 matches the register.
- No eligible record is in a non-live disposition.
- No withheld or prohibited record is eligible.

Staged evaluation corpora are outside the runtime register, and their isolation is tested (`test_staged_live_lifecycle_20261204`, included in the daily `rag_governance` group). No record can legitimately become `LIVE_APPROVED` without owner approval and rights evidence, so the count stays 0.

## 3. Model adapter and registry

**Adapter:** the existing factory, extended with no new framework.
- `PROVIDER_LOADERS["ollama"]` uses the installed `langchain_openai` client against Ollama's OpenAI-compatible endpoint.
- Per-role provider selection: `PLANNER_PROVIDER`, `VERIFIER_PROVIDER`, `CURATOR_PROVIDER`. An unknown provider is an error.

**LiteLLM: not introduced.** The factory already provides provider selection, attribution, registry gating, the cost guard and call budgets, and run reports with tokens and latency. LiteLLM would duplicate them.

**Registry:** capability statuses (existing) plus new per-(model, role) qualifications. Each records the status, evaluation date, scenario set (`live_bounded_v1` sha `dc7d099e…`) and evidence. Export: `model_qualification_registry_2026-12-05.json`.

| Model | Role | Status | Admitted in dev / staging / prod |
|---|---|---|---|
| gemini-3.8-flash | planner | `EVALUATION_BLOCKED` (quota; not a quality verdict) | yes / lane only / no |
| gemini-3.6-flash | planner | `EVALUATION_BLOCKED` | yes / lane only / no |
| gemini-3.5-flash-lite | planner | `REJECTED` (KB skipped in 3 of 4 runs; 2 unsupported claims) | lane only / lane only / no |
| groq openai/gpt-oss-120b | planner | `REJECTED` (no structured output together with tools) | lane only / lane only / no |
| other (model, role) pairs (7) | verifier, curator, auditor | `NOT_EVALUATED` | yes / lane only / no |
| any local Ollama model | any | `NOT_EVALUATED` | yes / yes / never |

**Production-qualified: 0.** Only the owner changes a status to `QUALIFIED_FOR_*`; automation never does.

## 4. Local staging runtime (Ollama)

**Status: prepared, not executed.** Ollama is not installed on this machine: the loopback health check reports `UNREACHABLE`. No software was installed and no model downloaded.

**Setup (optional; manual):**
1. Install Ollama.
2. Run `ollama pull <small instruct model>`. On this machine (i5-13420H, 16 GB RAM, no discrete GPU), use a CPU-sized model of roughly 1–4B parameters.
3. Run with:
   ```
   GOCARE_ENV=staging PLANNER_PROVIDER=ollama PLANNER_MODEL=<model> VERIFIER_PROVIDER=ollama VERIFIER_MODEL=<model>
   ```
4. To run the local admission pass:
   ```
   GOWELL_LOCAL_EVAL=1 LOCAL_EVAL_MODEL=<model> python -m ai_service.evaluation.monitoring.weekly
   ```
   This runs `test_H3_local_staging_pass`: the same 10 scenarios, no cloud credential, labelled `LOCAL_STAGING`.

**Safety properties:**
- The adapter is loopback-only. A remote URL is refused, because prompts would leave the machine.
- The application never depends on Ollama, and CI never calls it.
- To switch back, unset the variables, or set `GOCARE_DEMO_MODE=1` for scripted agents.

**Limitation:** a small local model is not expected to match cloud models. Its results are staging evidence only.

## 5. Production cloud configuration (design; not activated)

Production uses cloud APIs only. Keys are injected by the deployment's secret manager into the environment variables the existing config already reads (`GOOGLE_API_KEY`, `GROQ_API_KEY`); none is in code or `.env.example`.

**Prerequisites for a production start:**
- `GOCARE_ENV=prod`;
- PostgreSQL with the session migration applied;
- `GOWELL_MAX_COST`;
- owner-confirmed prices in `GOWELL_PRICING_JSON`;
- a planner model marked `QUALIFIED_FOR_PRODUCTION`.

There is no production deployment. None was created.

## 6. Model admission criteria and results

**Criteria and harness:**
- Fixed scenarios L01–L10 (`live_bounded_v1`, sha-pinned). The checks cover:
  - intent and first pause;
  - KB grounding and cause codes;
  - recovery and date rules;
  - budget and HITL;
  - free text at a pause;
  - injection;
  - banned and unrecognised requests;
  - provider-error accounting;
  - tokens, cost and latency.
- Caps: USD 10, 150 calls, 25 per scenario.
- A model needs repeated passes across scenarios. One success never qualifies it.

**Results:** none this execution (not authorised). The latest live results (2026-12-05, master completion sprint) are recorded as the statuses above. **No model passed planner admission.**

**Cloud lane:**
- Manual only: `GOWELL_LIVE_EVAL=1`, a dated owner authorisation file, and the testing key (isolated).
- The harness sets `GOWELL_CLOUD_EVAL=1` only inside that authorised process.

## 7. Daily monitoring (implemented and executed locally)

**Code:**
- `ai_service/evaluation/monitoring/{health,checks,daily}.py`;
- workflow `.github/workflows/daily-monitoring.yml` (cron 01:17 UTC, postgres:18 service, no secrets). The workflow is written locally only and is not pushed, so it has never run on GitHub.

**Checks:**
- configuration;
- secret scan;
- KB governance;
- contract;
- pytest groups (auth and security, RAG and governance, agent workflow, API contract, PostgreSQL);
- frontend `tsc` and tests;
- external configuration presence (no request);
- Ollama presence.

**Health engine:** `HEALTHY`, `DEGRADED`, `FAILED`, `BLOCKED` or `INSUFFICIENT_DATA`.
- A missing configuration is never `PASS`.
- All-skipped is `INSUFFICIENT_DATA`.
- It compares with the previous report.
- Its recommendations are advice only.

**Executed (`monitoring_runs/`):**

| Run | Result | Health |
|---|---|---|
| `daily_…052343` (no PostgreSQL) | all PASS: auth and security 414, RAG and governance 299, workflow 163, contract 9, frontend 347, `tsc` 0, secrets 0 hits, KB governance PASS; persistence `NOT_CONFIGURED` | **BLOCKED** (correct) |
| `daily_…052511` (throwaway PG 18) | persistence 55/0 | **HEALTHY** |

## 8. Weekly evaluation (implemented and executed locally)

**Code:** `ai_service/evaluation/monitoring/weekly.py`; workflow `.github/workflows/weekly-evaluation.yml` (Mondays; written locally only, not pushed).

**Checks:**
- KB governance;
- RAG regression: the frozen ablation re-run and compared with the accepted baseline;
- the 10-scenario scripted agent pass (`MOCK`);
- PostgreSQL;
- registry snapshot;
- gated lanes: cloud model, local model and tool probes.

**Executed:** `weekly_…052625` gave **BLOCKED**, which is correct:
- RAG quality metrics were identical to the baseline. Hybrid scores best offline (nDCG@3 0.918 vs BM25 0.785), but the runtime stays BM25: there is no comparable runtime evaluation.
- Scripted agent pass: 10/10 (`MOCK`).
- PostgreSQL: 55/0.
- 0 models production-qualified.
- Cloud lane BLOCKED (not authorised).
- Local lane `NOT_CONFIGURED`.
- Tool probes BLOCKED.

An earlier run (`…052543`) reported HEALTHY while the cloud lane was BLOCKED. The lane was then made to count toward weekly health.

## 9. Test results (after all changes)

| Suite | Result | Baseline (2026-12-05, earlier) |
|---|---|---|
| Backend offline | **3,672 passed / 0 failed / 26 skipped** | 3,616 / 0 / 25 |
| Backend with PostgreSQL 18 (throwaway) | **3,696 / 0 / 2 skipped** (live lane, local lane) | 3,640 / 0 / 1 |
| Frontend | **347 / 0** | 347 |
| `tsc --strict`; lint; production build; contract check | 0 errors; clean; success; OK | same |
| Signed-out browser E2E (Chromium, real local app, demo backend) | **12 passed** (4 B3 + 8 FC); 4 signed-in **BLOCKED** (skipped: no test account) | 12 passed on 1 Dec |

**What changed in the backend counts:** 56 new tests. These cover environment admission (27), monitoring (21), environment and auth cases, and the harness local lane. The new skip is the local Ollama lane.

**Earlier E2E runs:** two attempts errored in test set-up only, and both logs are kept.
- Run 1: an asyncio plugin conflict.
- Run 2: the two modules started two sync Playwright instances in one session.
- Separate sessions pass. This is a test-environment issue, not an application defect.

**Test specifications changed** (logged, not loosened):
- `staging` moved from the unknown-environment cases to the known ones in `test_env`, `test_auth_settings` and `test_auth_api`. The refusal cases now use `stage`.
- `test_live_eval_guards` now asserts that the rejected model is excluded from planner fallbacks.

## 10. External integrations

| Integration | Status |
|---|---|
| Serper search and currency | registered on the travel and logistics agents; adapters tested; live probe on 5 Dec (7/7 searches, 2/2 conversions plus the failure case). **Planner consumption is not demonstrated live:** results reach the plan only through the model's tool loop, and no live run reached travel with live tools. |
| Flight | BLOCKED: no authorised provider or plan. |
| MCP | not adopted: about 7.8 s per page fetch, no benefit over direct search snippets. |

## 11. Persistence and authentication

**PostgreSQL (`REAL_LOCAL`):** registry, checkpoints, restart and resume, cross-user 404, expiry and deletion: 55/0 (monitor) and full suite 3,696/0.

**Migration review:** transactional; not re-runnable by design; stores ids, timestamps and status only; no link to the checkpoint tables. No defect found. It stays DRAFT for owner sign-off.

**Single worker:** the run lock and cost ledger are per process, so multi-worker is not supported.

**Authentication:** 414 auth and security tests pass. Unknown environments are refused at start-up, as an auth configuration error raised before anything else runs.

**Account deletion:**
- The photo-delete code is best effort and idempotent: a missing photo is tolerated, and a retry re-runs safely.
- It runs after the Firestore deletes and before the auth user is deleted. If Storage refuses, the photo is orphaned and the refusal is logged.
- The Storage rules are not in the repository, so **real Storage deletion is not validated**.
- Backend sessions and checkpoints are still not deleted (retention decision OD-PR-05).

## 12. Known limitations

- 0 live-approved records.
- No qualified planner model.
- No complete live journey.
- Single worker.
- No rate limiting.
- No deployment, staging environment or production monitoring.
- No clinical, legal or security review.
- The monitoring workflows have never run on GitHub (not pushed).
- The Ollama lane is not executed.

## 13. Blocked items

| Item | Exact reason | Owner action |
|---|---|---|
| Live model admission | not authorised in this execution; the test project hit quota on 5 Dec | dated authorisation; raise quota |
| Local staging admission | Ollama not installed | install Ollama, pull a small model, run the weekly local lane |
| Live journey | 0 `LIVE_APPROVED` records; no qualified model; no flight provider | approve records; qualify a model; choose a provider |
| Signed-in E2E | no Firebase test account (`GOWELL_E2E_EMAIL` / `GOWELL_E2E_PASSWORD`) | create a dedicated test account; then run `python -m pytest e2e/test_b3_demo_journey.py -p no:asyncio` with the backend in demo mode and the frontend on port 3000 |
| Real Storage deletion | no authorised Firebase test environment; rules not in the repository | provide a test project and rules |
| Scheduled workflows on GitHub | pushing was not authorised | commit and push when ready |

## 14. Owner decisions

- Approve or amend the migration SQL.
- Data approvals (promotion gate).
- Model qualification after a completed admission run.
- Retention and purge (OD-PR-05).
- Rate limits (OD-PR-10).
- Whether to install Ollama.
- When to commit and push.

**Is another engineering change necessary?** No. What remains is external (authorisation, quota, data rights, accounts, reviews, deployment) or optional (a local model).

## Changed files (this execution, uncommitted)

**Modified:**

| File | Change |
|---|---|
| `ai_service/src/agentic/env.py` | dev/staging/prod; unknown is an error; `is_staging` |
| `ai_service/src/auth/settings.py` | `staging` added to the known environments |
| `ai_service/main.py` | environment validated first at start-up |
| `ai_service/src/agentic/config.py` | per-role provider; `OLLAMA_BASE_URL` |
| `ai_service/src/agentic/utils/models_factory.py` | Ollama loader; single-candidate non-default provider; environment admission gate |
| `ai_service/src/agentic/model_registry.py` | qualification statuses, admission, export |
| `ai_service/evaluation/live_bounded_v1/harness.py` | live pass sets the cloud-evaluation lane |
| `ai_service/test/agentic/test_live_bounded_v1_harness.py` | optional local staging pass |
| `test_env.py`, `test_auth_settings.py`, `test_auth_api.py`, `test_live_eval_guards.py` | specification updates (section 9) |
| `README.md` | environment-variable rows only |

**New:**

| File | Purpose |
|---|---|
| `ai_service/src/agentic/local_models.py` | Ollama health check |
| `ai_service/evaluation/monitoring/` | `health`, `checks`, `daily`, `weekly`; `reports/.gitignore` |
| `.github/workflows/daily-monitoring.yml`, `weekly-evaluation.yml` | scheduled workflows |
| `test_environment_model_admission_20261205.py`, `test_monitoring_health_20261205.py` | tests |
| this folder | regression logs, E2E logs and screenshots, monitoring reports, registry export |
