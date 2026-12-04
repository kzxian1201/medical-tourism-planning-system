# 15 — Second sprint: reconciliation and change inventory (2026-12-04)

**Sprint:** "Final Data Architecture, MCP Tool Integration & Live Evaluation Closure". Docs 00–14 are the first sprint's record and were **not rewritten**. Docs 15–20 add to them.

## 1. Starting state (verified before any change)

| Item | Value |
|---|---|
| Branch / HEAD | `overhaul/2026-11` @ `1aea18b` (= main = origin at the last release) |
| Staged | nothing |
| Working tree | 35 modified, 36 untracked: the first sprint's uncommitted work |
| First-sprint manifest | `MANIFEST.sha256` 63/63 hashes matched the workspace |
| Runtime KB | sha256 `0784932f…`; unchanged through this sprint |

Nothing was committed, pushed, reset, stashed or cleaned. `main` was not touched.

## 2. Files changed by this sprint

**Production code**

| File | Change |
|---|---|
| `ai_service/src/agentic/policies/data_governance.py` | Policy 2.1: dispositions, `promotion_gate`, synthetic data → staged, restricted-provider label helper |
| `ai_service/src/agentic/policies/runtime_record_register.json` | v1.1: per-record disposition and failed promotion checks; staged datasets |
| `ai_service/src/agentic/graph/subgraphs/medical_subgraph.py` | `restricted_provider_label` after the prohibited filter |
| `ai_service/src/agentic/tools/currency_converter_tool.py` | Open v6 endpoint; provenance, timestamp, attribution and staleness keys (additive) |
| `ai_service/src/agentic/tools/external_contract.py` | **New:** normalised external-tool result contract |
| `ai_service/src/agentic/cost_guard.py` | Output bound also read from `ls_max_tokens` metadata (Groq fix; still fails closed) |
| `frontend/lib/profileVocabulary.ts` | **New:** project-authored pick-list vocabulary |
| `frontend/pages/profile/index.tsx` | Uses the vocabulary; no seed-file imports |

**Tests**

| File | Change |
|---|---|
| `governance_fixtures.py` | **New:** fictional, fully promoted provenance |
| `test_staged_live_lifecycle_20261204.py` | **New:** 31 tests |
| `test_external_contract_20261204.py` | **New:** 20 tests |
| `test_cost_guard_groq_bound_20261204.py` | **New:** 3 tests |
| `test_record_level_governance_20261204.py`, `test_data_governance_exclusion.py` | Promoted fixtures for the "eligible" path |
| `test_ic1_treatment_identity.py`, `test_kb_retrieval_integration.py` | Designated as mechanics modules (`kb_rights_gate_neutral`) |
| `http_mock_support.py` | Mock host `open.er-api.com` |
| `frontend/test/f1_profile_vocabulary.test.mjs` | **New:** 4 tests |
| `test_rag_method_eval_v2.py` | One test designated as mechanics (`kb_rights_gate_neutral`) |
| `langsmith_external_smoke_20261204.py` | **New:** external smoke script (not collected). It lives in the test tree because of AT-47 |

**Why test expectations changed:** synthetic records are no longer live-eligible. That is the owner-directed staged/live rule; no assertion was weakened. The "cleared" fixtures now carry a complete, human-approved promotion block, and the real-governance modules still run without the neutralising fixture.

**Evaluation and evidence** (all new): `ai_service/evaluation/final_architecture_closure_2026_12/`

| Item | Contents |
|---|---|
| Lifecycle register | Builder script and disposition matrix |
| External-tool probes | MCP fetch and live tools, with results |
| Live authorisations | A and B |
| Live runs | A and B results |
| Judge | Runner and outputs (three attempts kept) |
| LangSmith smoke | Smoke test and local correlation report |
| Summary | Live summary |
| Regression | Regression logs |

**Outside the repository:** `final-eval-evidence-20261201/mcp-venv`, an isolated Python 3.11 venv for MCP `fetch` (108 MB).

## 3. Phase → document map

| Phase | Document |
|---|---|
| A reconciliation | this document |
| B data lifecycle, frontend gate, output safety | 16 |
| C–G tools, MCP, contract, LangGraph integration | 17 |
| H–L models, fallback, Judge, LangSmith, E2E, RAG reconciliation | 18 |
| M regression | 19 |
| N–O evidence, manifest, readiness | 20 and `MANIFEST.sha256` |
