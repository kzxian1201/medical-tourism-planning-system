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
