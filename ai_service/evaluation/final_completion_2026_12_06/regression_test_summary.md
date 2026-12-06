# Regression test summary (2026-12-06, pass 2)

**Setup:** Windows 11, Python 3.11 (`.venv`), Node 22.
- Code under test: `b3f8989` plus the two uncommitted P1 fixes (`ai_service/main.py`, `ai_service/src/agentic/graph/retry_classification.py`) and their tests.
- Raw logs are in the session scratchpad. They are git-ignored by convention and contain local paths.

| # | Suite | Command | Result | Class | Window (UTC) |
|---|---|---|---|---|---|
| R1 | Classifier (changed module) | `pytest ai_service/test/agentic/test_retry_classification.py` | **93 passed** (88 earlier + 5 new OpenAI-SDK rows) | NEWLY_EXECUTED | pass 2, before R3 (not separately timestamped) |
| R2 | City-stop redo (new) | `pytest ai_service/test/agentic/test_city_stop_redo_20261206.py` | **4 passed after the fix**; **2 failed, 1 passed** (`DID NOT RAISE`) with HEAD `main.py` restored (before evidence; the unit test cannot import without the fix) | NEWLY_EXECUTED | pass 2, before R3 (not separately timestamped) |
| R3 | **Full backend suite including PostgreSQL** | `GOCARE_TEST_POSTGRES_URI=postgresql://postgres@127.0.0.1:55432/gowell_test POSTGRES_URI= pytest -q -p no:cacheprovider -rs ai_service/test` (disposable PG 18, deleted afterwards) | **3893 passed, 0 failed, 2 skipped** in 231 s | NEWLY_EXECUTED | 02:26:40–02:30:33 |
| R4 | Signed-out browser E2E | see `authentication_e2e_report.md` | **12 passed**, 3 skipped (no account), 1 deselected (production-Firebase risk) | NEWLY_EXECUTED | 02:25:05–02:25:38 |
| R5 | Local Ollama staging lane (harness) | `test_H3_local_staging_pass`, ×2 KB modes | ran: governed 5/1/6, rights-neutral 3/5/4 (PASS/FAIL/UNCERTAIN); see `ollama_local_llm_evaluation.md` | NEWLY_EXECUTED (model-quality evaluation, not a pass/fail gate) | 02:01–02:15 |
| R6 | Frontend unit tests, `tsc --strict`, lint, type-sync check | pass 1 commands | 347/347, exit 0, clean, exit 0 | HISTORICAL_REUSED (pass 1 today at b3f8989). **No frontend file changed since** (`git diff --stat` touches only `ai_service/`). | pass 1 (see `regression/TEST_SUMMARY.txt`) |
| R7 | RAG ablation reproduction, 30 scripted scenarios (137 checks), daily monitor | pass 1 commands | identical metrics; 30/30, 137/137; HEALTHY | HISTORICAL_REUSED. The scenarios and RAG are inside R3's suite run too: the scenario test files are part of `ai_service/test`. | pass 1 |

**R3 reconciliation:** 3860 passed + 26 skipped in pass 1.
- 24 PostgreSQL-only tests now run instead of skipping: 3884.
- Plus 4 city-stop tests and 5 classifier rows: **3893**.
- Skipped: 26 − 24 = **2**, both by design:
  - `test_live_bounded_v1_harness.py:328` "REAL GEMINI API CALLS NOT AUTHORISED"
  - `:402` "LOCAL STAGING PASS NOT CONFIGURED" (that lane was run separately with its flags, R5)

**Groups covered by R3 and relevant to the changes:**
- R3 HITL input and redo
- IC-2 intent sovereignty
- budget redo refusal
- e5a workflow
- graph flow
- retry budget and chain
- auth (expired, invalid, missing token; cross-user)
- persistence on PG (restart, registry, redo session, ledger migration)
- governance (record-level, MOH restricted readiness 116)
- runtime profile and environment separation

**Not run:**
- hosted LLM lanes (not authorised)
- signed-in E2E (no credentials)
- GitHub CI on the new changes (nothing pushed)

## Pass 3 (2026-12-06)

Code under test: `35d6c60` plus the uncommitted pass-3 changes. Logs: `pass3/regression/`, `pass3/e2e/`, `pass3/ollama/` (local paths redacted).

| # | Suite | Result | Class | Window (UTC) |
|---|---|---|---|---|
| P3-R1 | **Full backend suite on disposable PostgreSQL 18, with the real MCP server env set** | **3947 passed, 0 failed, 2 skipped** in 271.6 s | NEWLY_EXECUTED | 04:58:13–05:02:47 |
| P3-R2 | Frontend unit tests | **350/350** (347 + 3 new) | NEWLY_EXECUTED | ≈ 04:40 |
| P3-R3 | `tsc --noEmit --strict`, ESLint, `gen_frontend_types --check` | exit 0, clean, exit 0 | NEWLY_EXECUTED | ≈ 04:40 |
| P3-R4 | Signed-out browser E2E | 12 passed, 3 skipped (no account), 1 deselected | NEWLY_EXECUTED | 04:41:35–04:41:59 |
| P3-R5 | Ollama staging lanes after all fixes | governed 5/1/6, rights-neutral 5/1/6 | NEWLY_EXECUTED (model quality, not a gate) | 05:02:59–05:13:26 |
| P3-R6 | Real error-path re-check | 3/3 as expected | NEWLY_EXECUTED, REAL_EXTERNAL | pass 3 |

**Reconciliation:** 3893 (pass 2) + 24 MCP (22 offline + 2 real) + 10 source-claim + 7 city-stop (11 − 4 existing) + 7 provider-error + 6 ended-run HOLD = **3947**. Skipped: the same 2 by design (Gemini lane not authorised; local lane needs its flags and was run separately as P3-R5).

**Failures met and how they were resolved (no assertion weakened):**
1. An earlier full run (04:29:57Z): 2 failed. (a) The pinned demo fixture lacked the new `medical_stop: null` key: regenerated from backend output, diff limited to that key ×3. (b) A governance test forbids the `kb_rights_gate_neutral` fixture outside designated modules; the new source-claim test used it: the test was changed to keep the gate on, the governance test untouched.
2. A rerun at 04:35:29Z passed (3941/0/2). The ended-run HOLD fix and its 6 tests followed, then P3-R1.

**Ordering:** P3-R2 to P3-R4 ran before the final backend-only change to `ai_service/main.py` (ended-run HOLD). That change touches no frontend file or contract; P3-R1 and P3-R5 ran after it.

**Not run:** hosted LLM lanes (not authorised), signed-in and cross-user E2E (no credentials or second identity), GitHub CI (nothing pushed).
