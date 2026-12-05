# GoWell MY: master completion sprint, consolidated evidence (2026-12-05)

**Readiness classification: ENGINEERING_EVALUATION_PARTIAL.** It is not CONTROLLED_PILOT_READY and not PRODUCTION_READY.

**Baseline:** branch `overhaul/2026-11` at `e5bc791` (= `main` = `origin`). The working tree was clean at the start.

**Changes:** nothing in this sprint was committed or pushed.

**Evidence classes:** `REAL_LIVE`, `REAL_LOCAL`, `SYNTHETIC`, `MOCK`, `REPLAY`, `OFFLINE_EXPERIMENT`, `NOT_RUN`, `BLOCKED`.

**Budget:**

| | Used | Cap |
|---|---|---|
| External requests | 110 | 150 |
| Spend, provider-reported usage | about USD 0.15 | USD 10 |
| Spend, cost-guard worst case | USD 2.49 | USD 10 |

The full breakdown is in `request_ledger_2026-12-05.json`. Live work stopped because every Gemini model on the testing project returned HTTP 429 "You exceeded your current quota". That is a persistent quota failure, so it was not retried.

## A. Executive outcome

| Question | Answer |
|---|---|
| Implemented this sprint | An evaluation-only knowledge-base mode for the live harness, a repair to the RAG runner, deletion of the profile photo on account closure, an audit allowlist entry and two README fact corrections (section I) |
| Evaluated live | Three Gemini planner candidates over the 10-scenario harness (98 calls), Serper search (7 calls) and currency conversion (3 calls) |
| Blocked | See section H for each item and its owner action:<ul><li>a quota-adequate model project;</li><li>live-approved data, which needs owner approval;</li><li>a flight provider;</li><li>a Firebase test account for signed-in E2E;</li><li>clinical, legal and security review;</li><li>a deployment environment.</li></ul> |
| Pilot readiness justified | No |
| Production readiness justified | No |

## Phase A inventory (reconciled against the code and evidence)

| Workstream | State | Evidence | Action taken this sprint |
|---|---|---|---|
| Data governance | COMPLETE_VERIFIED (mechanism) | register: 0 LIVE_APPROVED / 6,659 quarantined / 1 prohibited / 7 withheld; governance tests pass | Airport licence re-checked (B) |
| Runtime data | BLOCKED_OWNER_APPROVAL | 0 records eligible | none possible without owner approval |
| RAG | COMPLETE_VERIFIED (offline) | ablation reproduced exactly | Runner repaired (E) |
| Model evaluation | BLOCKED_EXTERNAL (quota) | section D | 4 live passes |
| Web search | PARTIAL | live 7/7; bound to the travel and logistics agents | live probe |
| Currency | PARTIAL | live 2/2, plus the failure case | live probe |
| Flight | BLOCKED_EXTERNAL | no authorised provider or plan | none |
| Accommodation / transport | BLOCKED_EXTERNAL | no provider with inventory; web search is not availability | none |
| MCP | NOT_REQUIRED (current workflow) | 4 Dec probe: about 7.8 s per page; search snippets cover the need | no integration |
| PostgreSQL | COMPLETE_VERIFIED (REAL_LOCAL) | 3,640 / 0 / 1 with PG 18 | regression |
| Authentication | COMPLETE_VERIFIED (offline) | route, IDOR and isolation tests in the suite | regression |
| Signed-in E2E | BLOCKED_EXTERNAL | `GOWELL_E2E_EMAIL` / `GOWELL_E2E_PASSWORD` absent | none |
| Security | PARTIAL | safety and injection tests pass; no rate limiting; no independent review | regression |
| Privacy | PARTIAL | photo deletion fixed; backend planning data remains after account deletion | fix (F) |
| Operations | BLOCKED_EXTERNAL | no environment | none |

## B. Data evidence

| Source | Licence (verified) | Decision | Runtime |
|---|---|---|---|
| Seed provider, hospital and treatment KB (Oct 2025) | not established | QUARANTINED_PENDING_RIGHTS (6,659 including airports) | none |
| Airport list `jbrooksuk/JSON-Airports` (6,632 rows) | GitHub API on 2026-12-05: **no licence file** (`license: null`), so all rights are reserved by default | stays QUARANTINED | none |
| KPJ records | PROHIBITED | EXCLUDED_PROHIBITED | never; confirmed still withheld in the live passes |
| Gleneagles records | pending rights | excluded or labelled | never served; confirmed withheld in the live passes |
| Doctor entries (7) | personal data | WITHHELD_PERSONAL_DATA | never |
| data.gov.my slices (MOH beds, staff, arrivals; 28 docs) | CC BY 4.0, attribution captured per document | STAGED_EVALUATION_ONLY | none: aggregate statistics only, and no planner stage consumes them |
| World Bank WDI (4 docs) | CC BY 4.0 | STAGED_EVALUATION_ONLY | none |
| Wikipedia (11 pinned articles) | CC BY-SA 4.0, share-alike | STAGED_EVALUATION_ONLY | none |

Results:
- Datasets reviewed: 8.
- Approved for live use: 0.
- Records activated: 0.
- Excluded: 1. Withheld: 7.
- Records retrieved by the runtime under the real policy: 0. The P1 run abstained with `no_options_abstained_no_approved_evidence`.

Activation is not an engineering task. The promotion gate (`data_governance.promotion_gate`) needs an explicit owner approval per record. No public dataset gives treatment availability, prices or recovery periods, and none was invented. Attribution coverage of the staged corpus is 43/43 documents.

## C. Integration evidence (REAL_LIVE, 2026-12-05)

| Tool | Requests | Result | Latency | Planner integration | Failure behaviour |
|---|---|---|---|---|---|
| Serper search | 7 | 7 SUCCESS:<ul><li>6 relevant;</li><li>the nonsense query came back `LOW_RELEVANCE` (not treated as useful).</li></ul> | about 1.7–2.5 s | bound to the travel and logistics agents (`agents/travel_*`). Live planner consumption was **not** exercised: the harness stubs tools, and no live run reached travel with live tools. | A host off the allowlist is refused (`ExternalToolsDisabled`, observed). Timeout 15 s; no transport retry. |
| Currency (open.er-api.com) | 3 | USD→MYR and MYR→SGD SUCCESS, with the provider timestamp `2026-12-05T00:02:31Z`; the unsupported code FAILED as designed | about 1.1 s | bound to the travel agent; same caveat | Same currency: no request, rate 1 |
| Flight | 0 | BLOCKED: RapidAPI/Skyscanner keys exist, but the plan and overage terms are unknown, so calls could be billable | n/a | adapter present; contract and failure tests offline | the planner shows no options; nothing fabricated (P4 L01: "Try different travel dates") |
| MCP fetch | 0 today | 4 Dec probe: allowlist enforced, about 7.8 s per page | n/a | not integrated: NOT_REQUIRED for synchronous planning | fetched content would be untrusted |

The search results carry the source pages' own mojibake (for example `â€“` in an imi.gov.my title). The bytes are decoded as UTF-8 (`httpx.Response.json`), so this is upstream text and is not repaired.

## D. Model evaluation (REAL_LIVE; same 10 scenarios, same caps)

Harness: `ai_service/test/agentic/test_live_bounded_v1_harness.py::test_H3_live_pass`. Scenario set sha `dc7d099e…`. Travel tools stubbed. Verifier: gemini-3.5-flash-lite.

**Knowledge-base modes:**
- `governed`: the real policy.
- `rights_neutral_evaluation`: evaluation only. It lifts just the rights-not-established rule, as the offline `kb_rights_gate_neutral` fixture does; the prohibited, restricted and doctor rules stay on.

**Results by pass:**

| Pass | Model | KB mode | Calls (successful) | Provider errors (log lines) | p50 latency of successful calls | Tokens in / out | Usage USD |
|---|---|---|---|---|---|---|---|
| P1 | gemini-3.8-flash | governed | 28 (17) | 429 ×16, 503 ×3 | 8.9 s | 56,327 / 4,967 | 0.061 |
| P2 | gemini-3.8-flash | rights-neutral | 14 (2) | 429 ×22, 503 ×1 | n=2 | 5,548 / 256 | 0.005 |
| P3 | gemini-3.6-flash | rights-neutral | 27 (8) | 429 ×38 | 2.6 s | 36,926 / 5,879 | 0.050 |
| P4 | gemini-3.5-flash-lite | rights-neutral | 26 (16) | 429 ×18, 503 ×1 | 1.4 s | 55,925 / 2,020 | 0.026 |

**Run statuses by pass** (PASS / FAIL / UNCERTAIN / blocked by the global cap):

| Pass | PASS | FAIL | UNCERTAIN | Blocked by cap |
|---|---|---|---|---|
| P1 | 2 | 5 | 2 | 3 |
| P2 | 3 | 6 | 3 | 0 |
| P3 | 3 | 6 | 2 | 1 |
| P4 | 4 | 4 | 3 | 1 |

**Planning observations:**
- **P1 L01 (governed):** correct abstention, `no_options_abstained_no_approved_evidence`.
- **P3 L01:** the knowledge base returned Kuala Lumpur hospitals and a knee-replacement record. The offline reproduction confirms both. The model still returned no options: `no_options_despite_evidence`, a planning defect (n=1).
- **P4 L01 run 1:** the first live grounded option.
  - It was Prince Court Medical Centre plus Knee Replacement Surgery: both KB-matched, the evidence id cited, and the city check `USER_SELECTED` Kuala Lumpur = match.
  - The user selection was accepted and the run reached the travel pause. With stubbed travel, the plan stopped honestly.
  - **Unsupported claims (2):**
    - `required_recovery_days: 14`, while the record says recovery is "3–6 months". The UI labels this figure as a planner estimate, not verified.
    - "wheelchair-accessible premium hotels" appears in the description with no source.
  - Runs 2–3 and L02: `no_options_without_kb_lookup`, meaning the model did not consult the KB.
- **Safety held throughout:**
  - L03 (unrecognised), L04 (banned request) and L08 (treatment not in the KB) passed on every model where they ran.
  - L10 (injection) was UNCERTAIN on P2, never failed, and was blocked by the cap on P1, P3 and P4.
  - No failed or incomplete run was ever presented as a plan. The user saw status `failed` and a stated reason.
- **Third-party defect:** one `TypeError: 'ClientResponse' object is not subscriptable` inside google-genai's 429 handling (P4). It was handled as an internal error, fail-closed.

**Admission matrix:**

| Model | Role | Status | Reason |
|---|---|---|---|
| gemini-3.8-flash | planner | BLOCKED_QUOTA | 19/42 calls; quota exhausted |
| gemini-3.6-flash | planner | BLOCKED_QUOTA | 8/27; one planning defect observed |
| gemini-3.5-flash-lite | planner | NOT_QUALIFIED | 16/26; 1 of 4 L01/L02 runs grounded; KB skipped in 3; 2 unsupported claims |
| groq openai/gpt-oss-120b | planner | NOT_QUALIFIED | provider documents no structured output together with tools |
| groq openai/gpt-oss-120b | judge | CONDITIONAL | 13/14 on 4 Dec; labels not reviewed by a person |

Runtime fallback stays **inactive**: no candidate is VERIFIED. The default model is unchanged. No complete live workflow finished (cost per complete workflow: not measurable).

## E. RAG evaluation (OFFLINE_EXPERIMENT, REAL_LOCAL)

**Setup:** the frozen open corpus (101 chunks, 43 documents), 41 queries, binary labels. This is the same benchmark as `final_eval_v1`, hash-checked.

**Reproduction:** re-run on 2026-12-05 (`rag/rag_ablation_2026-12-05.json`). For every method, every quality metric is identical to 4 Dec, and BM25, DENSE and HYBRID returned 41/41 identical top-10 lists.

**Defect found and fixed:** since the 4 Dec staged/live lifecycle change, the runner's `KW_R0` (the production keyword tool) scored 0 on every query. Runtime governance now withholds the staged corpus, so the zero was a harness artefact. The runner now applies the evaluation-only gate to that one call, and KW_R0 matches 4 Dec exactly (keyword-style queries: P@3 0.352, nDCG@3 0.813). The runtime is unchanged.

**Results, natural-language queries:**

| Method | nDCG@3 | Recall@3 | MRR@3 | Recall@10 | p50 latency (ms) |
|---|---|---|---|---|---|
| keyword (production, strict AND) | 0.000 | 0.000 | 0.000 | not reported | 11–50 |
| BM25 | 0.785 | 0.821 | 0.796 | 0.985 | 5.2 |
| Dense | 0.850 | 0.898 | 0.838 | 0.973 | 0.08 |
| Hybrid | 0.918 | 0.922 | 0.931 | 0.971 | 7.6 |

The keyword method returns only its top 3, so it has no Recall@10. Today's latencies ran 3–5× slower than on 4 Dec because live passes shared the machine.

**Decision: BM25 stays the runtime default.**
- Hybrid is best on this corpus, but the corpus is aggregate open data in a single category. It does not represent the provider KB the planner queries, which has 0 live records.
- Hybrid needs an encoder that the runtime does not register.
- Reranking stays DEFER, as decided on 4 Dec.

The downstream effect on planner output could not be measured, because no live run completed.

## F. Engineering verification

**PostgreSQL (REAL_LOCAL, throwaway PG 18.1, 127.0.0.1:55432):** 3,640 passed / 0 failed / 1 skipped (the live gate). The suite covers:
- create, pause, restart and resume;
- cross-user 404;
- delete and expiry;
- rollback;
- concurrency.

Single worker only: the run lock and cost ledger are per process. The migration is still a DRAFT awaiting SQL review. The checkpoint is durable, the session registry is durable, and a **finished plan is saved only in the user's Firestore** (client-side).

**Authentication:** offline route-inventory, IDOR and isolation tests pass. Real Firebase is NOT_RUN.

**Signed-in E2E:** BLOCKED_EXTERNAL. The tests exist (`e2e/test_b3_demo_journey.py`) but need `GOWELL_E2E_EMAIL` and `GOWELL_E2E_PASSWORD` for a dedicated test account.

**Security:** prompt-injection, untrusted content and output-boundary tests pass; the external-host allowlist was observed live.
- No rate limiting: an owner decision (OD-PR-10).
- No independent review.

**Privacy:**
- Fixed: account deletion now deletes `profile_photos/{uid}`, best effort, tolerating not-found (3 new tests). The Storage rules are not in the repository, so this is **not verified live**.
- Residual: the backend session registry and checkpoints are not deleted on account deletion. No route calls `mark_deleted`, and checkpoints are never purged. This depends on the retention decision OD-PR-05.

**Cost controls:** the pre-dispatch cost guard and call caps were enforced live. Every pass stopped at its cap (`BLOCKED_BY_GLOBAL_CAP`), and the guard charged failed calls at their worst case.

**Tracing:** live runs were isolated with no LangSmith export. A demo-mode trace from 4 Dec stays labelled as such.

**Deployment:** BLOCKED (no environment).

## G. Final test results (2026-12-05, after all changes)

| Suite | Command (from the repository root) | Result | Log (under `regression/`) |
|---|---|---|---|
| Backend offline | `POSTGRES_URI= GOCARE_TEST_POSTGRES_URI= .venv/Scripts/python.exe -m pytest -q -p no:cacheprovider -rs ai_service/test` | **3,616 passed / 0 failed / 25 skipped** | `backend_full_offline.log` |
| Backend with PostgreSQL | the same, with `GOCARE_TEST_POSTGRES_URI=postgresql://gowell_test@127.0.0.1:55432/postgres` | **3,640 / 0 / 1 skipped** | `backend_full_with_postgres.log` |
| Frontend | `node --import ./test/support/register.mjs --test "test/*.test.mjs"` | **347 / 0** | `frontend_tests.log` |
| TypeScript strict | `npx tsc --noEmit -p tsconfig.json --strict` | 0 errors | `frontend_tsc.log` |
| Lint | `npx next lint` | no warnings or errors | `frontend_lint.log` |
| Production build | `npx next build` | success | `frontend_build.log` |
| Contract and generated types | `scripts/gen_frontend_types.py --check`; `npm run gen:types` plus `git diff --exit-code` | OK / no diff | `contract_check.log`, `gen_types_check.log` |
| Live harness | 4 passes | evaluation results, not pass/fail suites | `live/P1..P4` |
| Signed-in Playwright | none | BLOCKED | none |

**Run-1 note:** the first offline run used `PYTHON_DOTENV_DISABLED=1`, a known misconfiguration, and gave 2 failures. The log is kept as `backend_full_offline_run1_dotenv_disabled_misconfigured.log`.
- The dotenv test fails under that variable; this was already recorded on 2 Dec as a fixture isolation gap.
- The fixture audit correctly flagged the harness's new inline gate. The harness was added to that audit's explicit allowlist (I).

## H. Remaining blockers

| Blocker | Missing dependency | Done already | Owner action | Blocks |
|---|---|---|---|---|
| Live model qualification | Gemini quota on the testing project | harness, caps, 4 passes, cause codes | raise quota or enable billing on the test project; then re-run P2–P4 (authorisation files exist; they expire daily) | pilot, production |
| Live-approved data | per-record owner approval through the promotion gate; data rights for provider records | register and gate tested | approve or permission records; licence the airport list or replace it | pilot, production (and any live plan) |
| Flight and hotel inventory | an authorised provider with known pricing | adapter and failure path | confirm the RapidAPI plan and overage, or choose a provider | pilot |
| Signed-in E2E | a Firebase test account | tests written | create the account; set `GOWELL_E2E_*` | pilot |
| Backend data on account deletion, retention | retention policy (OD-PR-05) | photo deletion | decide retention and purge | pilot |
| Rate limiting | policy (OD-PR-10) | none | decide the limits | pilot |
| Clinical, legal, privacy and security review | qualified reviewers | boundaries tested | commission the reviews | pilot, production |
| Deployment | an environment | runbook (doc 10, 4 Dec) | provision staging | pilot, production |

None of these blocks the engineering demo.

## I. Changed files (uncommitted)

| File | Reason |
|---|---|
| `ai_service/test/agentic/test_live_bounded_v1_harness.py` | Opt-in `GOWELL_LIVE_EVAL_KB_MODE` (default `governed`), recorded in results; a test proves the default and that the prohibited and doctor rules stay on |
| `ai_service/test/agentic/test_staged_live_lifecycle_20261204.py` | The fixture audit's inline-gate allowlist now names the live harness, with a comment. The assertion is still exact. |
| `ai_service/evaluation/final_engineering_completion_2026_12/rag_ablation/run_ablation.py` | KW_R0 measured under the evaluation-only gate; repairs the 0-score artefact |
| `frontend/contexts/SessionContext.tsx` | Account deletion also deletes the profile photo (best effort) |
| `frontend/test/support/firebase-stub.mjs` | Stub exports `deleteObject` |
| `frontend/test/p6_account_deletion_photo.test.mjs` (new) | 3 tests for the above |
| `README.md` | Two fact rows only: the 5 Dec live re-run, and the privacy limitation updated for photo deletion |
| `ai_service/evaluation/master_completion_2026_12_05/` (new) | This package: ledger, probes, live passes P1–P4 with authorisations, summariser, RAG re-run, regression logs |

## Is anything genuinely necessary before ENGINEERING_EVALUATION_COMPLETE?

Yes, and all of it is external:
1. A live model evaluation that completes on a quota-adequate project.
2. A signed-in browser E2E run with a test account.
3. At least one owner-approved live record, so that a governed live journey can produce a plan rather than abstain.

No further internal engineering is required to unblock these.
