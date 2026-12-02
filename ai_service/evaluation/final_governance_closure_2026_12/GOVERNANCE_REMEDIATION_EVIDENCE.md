# GoWell MY — Data-Governance Remediation Evidence (2026-12-02)

Baseline: `overhaul/2026-11` HEAD `c20b21c` + uncommitted working tree. Nothing committed, pushed or deployed. No model,
Firebase or network call. Free RAM at start 5.25 GB.

## 1. What changed and why

| File | Change | Reason |
|---|---|---|
| `ai_service/src/agentic/policies/data_governance.py` (new) | Deterministic exclusion rule: entity id `hosp_my_joh_02`, any record whose name contains the whole word `KPJ` (PROHIBITED source, R-2), and the whole `doctor` category (personal names of unknown origin, R-3). No override. | Provenance matrix R-2, R-3 |
| `ai_service/src/agentic/tools/medical_knowledge_base_tool.py` | Withheld category returns PARTIAL with no records; withheld records are dropped before matching/ranking in every strategy; new output fields `withheld_by_governance`, `withheld_category`; message tells the planner not to name withheld records | Planner lookup path |
| `ai_service/src/agentic/tools/medical_catalogue.py` | Withheld records never become a catalogue match (E-4) | A model-proposed KPJ option must not be labelled "in the catalogue" |
| `ai_service/src/agentic/policies/intent_sovereignty.py` | Withheld records give no IC-2 place or accessibility evidence | Same |
| `policies/data_governance.py` (pass 2) | `names_prohibited_provider`, `redact` (whole string value → visible marker `[Withheld: …]`), stop message and code `prohibited_provider_withheld` | Pass 2: text naming the provider inside allowed records or model output |
| `tools/medical_knowledge_base_tool.py` (pass 2) | Record data and conflict notes are redacted before matching, ranking and output | Amari Johor Bahru's "nearby KPJ Puteri" landmark and distance values |
| `graph/subgraphs/medical_subgraph.py` (pass 2) | `prohibited_provider_filter`: an option whose clinic name or location names the provider is withheld; such text in a kept option's treatment name, description or visa notes is replaced; none left → stop with the reason (IC-1 stop pattern), no substitute | Model-generated provider names |
| `ai_service/main.py` (pass 2) | `sse()`, the single serializer for every event of `/chat/stream` (the only output route besides `POST /sessions`), redacts any remaining value naming the provider; clean events are byte-identical | Final output guard |
| `ai_service/test/agentic/test_prohibited_provider_output_guard.py` (new, pass 2) | 13 tests: rule, Amari record (bm25 and keyword), real graph with scripted planner (KPJ-only stop, mixed options, mention inside a permitted option), SSE pause/result/token paths, byte identity | Pass 2 requirement |
| `README.md` | 3 sentences (pass 1) + 1 sentence (pass 2): retrieval paragraph, rights bullet, gaps row now say the records are withheld at runtime, not removed | Those sentences became inaccurate with this change |
| `ai_service/test/agentic/test_data_governance_exclusion.py` (new) | 68 regression tests (synthetic KB and a copy of the runtime KB; all four strategies) | Phase 1 requirement |
| `ai_service/test/agentic/kb_governance_delta.py` (new) | The explicit 3-row change on the frozen 30-case lookup baseline (KB-05 kb_tool and catalogue, KB-16 kb_tool), same pattern as `kb_h2_delta.py` | Baselines stay as recorded; any other change still fails |
| `test_data02_deterministic_kb.py`, `test_gap_kb1_record_dates.py` | Apply the governance delta after the H-2 delta; keyword result count 30 → 28 | These pinned the KPJ and doctor results that are now withheld |
| `test_data06_provenance_status.py` | Doctor lookup now asserted withheld; the unsupported-fields / unknown-date check moved to the rebuilt treatment record | Mechanism coverage kept on a record that is still returned |
| `test_kb_schema_compat.py` | Doctor case replaced by a "withheld on the rag_setup schema" test; the JSON conflict-note check moved to a new fixture hospital row | Schema coverage kept |

The stored KB is unchanged: `ai_service/src/db/medical_knowledge.db` sha256 `0784932f63534f09…` (same as the provenance
matrix), 6,667 rows. Historical evaluation datasets, results and baselines are unchanged.

## 2. Data-governance counts (runtime lookup)

| Category | Stored | Returnable before | Returnable after | Withheld |
|---|---|---|---|---|
| hospital | 8 | 8 | 7 | 1 (`hosp_my_joh_02`, PROHIBITED source) |
| doctor | 7 | 7 | 0 | 7 (personal data, unknown origin) |
| treatment / accommodation / visa / airport / metadata | 5 / 8 / 5 / 6,632 / 2 | unchanged | unchanged | 0 |

Pass 2: `acc_my_joh_02` (Amari Johor Bahru) is still returned, but its two values naming "KPJ Puteri" are replaced at
runtime (stored record unchanged). `frontend/public/accommodations.json` names "KPJ Ampang Puteri Specialist Hospital" as
a landmark; no page, component or script fetches or imports it (the profile page imports
`ai_service/src/data/accommodations.json`), so it is not consumed. Final minor closure: **removed** from the working tree
(sha256 `7afe48c4…`, 10,419 bytes, tracked blob `9ffc469b` at HEAD, so recoverable from Git). Consumer search before
removal: pages, components, lib, contexts, hooks, `next.config`, Playwright config, `package.json`, CI workflows, tests,
`kb_rebuild.py` and `rag_setup.py` (both read `ai_service/src/data/`), and `tsconfig.tsbuildinfo` (only the
`ai_service/src/data` path): no consumer. `test_final_minor_closure.py` asserts it is absent and that no text file under
`frontend/public` names a prohibited provider. The profile
page uses only treatment names, specialties and accessibility-feature tags from the seed files: no provider or doctor.
All other real-named records remain RIGHTS_NOT_ESTABLISHED (R-1); none is presented as verified (asserted by test).

## 3. Tests executed

| Run | Command / scope | Result |
|---|---|---|
| Full backend, run 1 (after the code change, before test updates) | RAM-gated `pytest -q` (`POSTGRES_URI=`), `regression/run1_before_test_deltas/` | 3,220 passed / **6 failed** / 16 skipped. All 6 pinned the KPJ or doctor results now withheld (KB-05, KB-16, doctor lookups) |
| Affected files after test updates | data02, data06, gap_kb1, kb_schema_compat, governance | 140 passed / 0 failed |
| **Full backend, final** | RAM-gated `pytest -q` (`POSTGRES_URI=`), 12:11:54–12:17:04 UTC, min free RAM 4.58 GB; `regression/backend.log`, `backend_junit.xml`, `ram_gate.jsonl` | **3,226 passed / 0 failed / 16 skipped** (3,158 before + 68 new) |
| Governance tests after a header-comment edit | `test_data_governance_exclusion.py` → `regression/junit_governance_final.xml` | 68 passed |
| Contract | `scripts/gen_frontend_types.py --check` | exit 0 (KB output is not in the frontend contract) |
| Frontend | not re-run: no frontend file or shared contract changed (last: 340/340, `tsc`/lint/build exit 0 on 2026-12-02) | — |

| Pass 2, targeted | `test_prohibited_provider_output_guard.py` + `test_data_governance_exclusion.py` | 81 passed (after one fix: the first version of the new stop used status NEEDS_INPUT and its reason was lost; see §7) |
| **Pass 2, full backend (final)** | same RAM-gated command, `regression_output_guard/`; 12:29:32–12:34:27 UTC; free RAM 5.12 GB before, min 4.01 GB during; exit 0 | **3,239 passed / 0 failed / 16 skipped** (3,226 + 13 new) |

| Minor closure, targeted | `test_final_minor_closure.py` before the fix | 1 failed (IC-2 user message = generic prompt: reproduced), 2 passed |
| Minor closure, affected | final_minor_closure, ic2, output_guard, data_governance, api_contract, graph_flow, e5a_workflow | 168 passed / 0 failed |
| **Minor closure, full backend (final)** | same RAM-gated command, `regression_minor_closure/`; 12:39:10–12:44:06 UTC; free RAM 3.82 GB before, min 3.29 GB during (gate 3.0); exit 0 | **3,242 passed / 0 failed / 16 skipped** (3,239 + 3 new) |
| Minor closure, frontend (a `frontend/public` file was removed) | `node --import ./test/support/register.mjs --test "test/*.test.mjs"`; `npx next build` | unit 340/340, exit 0; build exit 0 ("Compiled successfully") |

No test reads `README.md` (its one-sentence pass-2 edit was made while that run was starting). Frontend: no frontend source
or shared contract changed in either pass, so it was not re-run.

The 16 skips are the same as before, none new: 15 need `GOCARE_TEST_POSTGRES_URI` (a throwaway Postgres database) and 1
(`test_H3_live_pass`) needs live-call authorisation.

## 4. Runtime safety (Phase 2)

| Property | Evidence |
|---|---|
| BM25 remains the default; keyword override works | `test_bm25_runtime_default.py` (in the full run); `test_real_kb_kpj_name_query_is_partial_under_default` |
| Prohibited records cannot be returned (bm25, keyword, dense/hybrid fall-back; direct, indirect and generic queries) | `test_data_governance_exclusion.py` |
| Wrong treatment never a selected candidate; wrong city never a final plan | IC-1 / IC-2 suites (in the full run) |
| Unknown provider remains unresolved | KPJ name query → PARTIAL, no substitute presented as it; catalogue gives no match |
| Insufficient evidence → explicit stop or incomplete | existing close_early / verifier / IC-2 suites (in the full run) |
| No record presented as verified | `test_real_kb_no_record_presented_as_verified` |

## 5. Live readiness (Phase 3, inspection only)

- Configured planner model: `gemini-3.7-flash` (`ai_service/src/agentic/config.py:218`); `.env` sets no model override.
  This id is not on the official models page (`live_llm_preparation_2026_12/MODEL_COMPATIBILITY_MATRIX.md`), so a live
  run with the default configuration is expected to fail.
- Structured output + tool calling in one request (how the planners call the model): documented (Preview) for
  `gemini-3.8-flash`, never exercised in this project; unverified for `gemini-3.5-flash-lite` (1 Dec live run: 18 tool
  calls, 0 valid structured plans).
- Price source: official Gemini pricing page as read on 2026-12-02 (`gemini-3.8-flash` USD 0.75 in / 3.75 out per 1M,
  through 2026-12-31). Gate 0 smoke (1 scenario, ≤ 10 calls): expected about USD 0.03, hard ceiling USD 0.10 via
  `GOWELL_MAX_COST`. Prices must be re-read on the run day.
- Verdict: **live smoke is prepared but NOT READY to run without owner action** (choose the model via `PLANNER_MODEL`,
  authorise Gate 0). The governance exclusion is in the runtime path a live run would use.

## 6. Demo (Phase 4)

Demo mode (`GOCARE_DEMO_MODE`) uses scripted agents that call no tool and the fictional scenario in
`ai_service/src/agentic/demo/scenario.py`, where every name carries "(synthetic)" and the source reads "GoWell MY synthetic
demo scenario (fictional; not a real hospital, supplier or price)". No KPJ or doctor name appears in the scenario, the
frontend demo fixture or the offline replay site. Recording the demo is safe with the disclosures in
`final_regression_audit_2026_12/FINAL_DEMO_READINESS_AND_RUNBOOK.md`.

## 7. Remaining limitations

- R-1: the other real-named records still have no recorded source or permission (withholding is limited to the
  prohibited provider and doctors).
- The prohibited-provider match is a reviewed word list (`KPJ`). A provider named only by a different brand or a
  misspelling is not caught; a streamed token split inside the word could pass `sse()` (department agents stream no chat
  tokens; only free chat text is streamed).
- Fixed in the final minor closure: the IC-2 city stop (status NEEDS_INPUT) was finalised as a draft whose next step read
  "Tell us your departure city and preferred travel dates". `graph._early_next_steps` now returns the stop's own message
  when the last error carries `clinic_city_mismatch`; the IC-2 rule, its status and retry are unchanged; every other
  NEEDS_INPUT stop keeps the travel-details prompt. Reproduced first (test failed), then fixed;
  `test_final_minor_closure.py` checks the proposal, the `/chat/stream` interrupt payload and the SSE line.
- The INC-01 primary record is still missing; `LICENSE` authorship (OD-13) still open.
- Pilot / production blockers unchanged otherwise: durable sessions, privacy and legal review, signed-in E2E, independent
  label review, completed live journey, deployment and monitoring.

## 8. Publication notes

- `*.log` files are git-ignored (`.gitignore:60`), so the run logs (`backend.log`, `frontend_unit.log`, `frontend_build.log`)
  stay on the developer machine. The committed record of each run is its JUnit XML, exit code, timestamps and RAM log.
  `SHA256SUMS.txt` lists only committed files.
- The README changed after `final_regression_audit_2026_12/FINAL_CLOSURE_SHA256SUMS.txt` was written, so that manifest's
  `README.md` line no longer matches. The historical manifest is left unchanged; this folder's manifest covers the current
  README.
- Release alignment: the README now also states the backend figure of the final run (3,242 / 0 / 16), notes that two of the
  21 lookup cases are withheld by design since the exclusion, the limits of the provider-name filter, that no redistribution
  right is established, and two differentiation bullets (knowledge-base lookup; requested treatment and city never
  substituted).
