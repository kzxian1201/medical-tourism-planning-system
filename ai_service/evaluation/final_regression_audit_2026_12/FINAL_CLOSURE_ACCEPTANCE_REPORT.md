# GoWell MY — Final Closure Acceptance Report (2026-12-02)

**Final classification: FINAL CLOSURE COMPLETE WITH EXPLICIT EVIDENCE GAPS.**

The documentation and evidence are consistent with each other and with the code. The gaps listed in §9 are real
evidence gaps that cannot be closed by documentation. No production-readiness claim is made.

## 1. State

| Item | Value |
|---|---|
| Branch / HEAD | `overhaul/2026-11` / `c20b21c` (unchanged; no commit, push, merge, branch switch or reset) |
| Initial working tree | 54 status entries: 21 modified tracked files (code and tests from earlier cycles, uncommitted) + untracked evidence. `README.md` unmodified (= HEAD, sha `a1f654f4…`) |
| Final working tree | 55 entries: the same 21 tracked files, untouched by this task, + `README.md` modified + 5 new files in this folder (folder already untracked) |
| RAM | 3.11 GB free at start. Static work only: no test suite was launched |
| External operations | None (no API, model, Firebase or network call). One offline KB probe ran on a temporary copy of the KB |

## 2. Files

| Created (this folder) | Purpose |
|---|---|
| `FINAL_DATA_PROVENANCE_MATRIX.md` | Phase B |
| `FINAL_ENGINEERING_AND_PRODUCTION_EVIDENCE_MATRIX.md` | Phase D |
| `FINAL_PROJECT_INTERVIEW_QA.md` | Phase E (English and Chinese) |
| `FINAL_CLOSURE_ACCEPTANCE_REPORT.md` | this report |
| `FINAL_CLOSURE_SHA256SUMS.txt` | hashes of the deliverables above plus `README.md` |

**Modified:** `README.md` only (36 insertions, 27 deletions; 425 → 434 lines; 8 top-level sections and their order unchanged).

**Deliberately unchanged:**
- all source code and tests;
- `docs/` (including `FINAL_PROJECT_CLOSURE_EVALUATION.md`, `TEST_RESULT_INDEX.md` and `09_GAP_REGISTER_AND_READINESS.md`, which are now partly historical);
- every earlier evidence package and manifest, including `SHA256SUMS.txt` in this folder;
- `engineering_completion_2026_12/KNOWN_LIMITATIONS.md`, whose "runtime KB is synthetic" statement is inaccurate and is superseded by the provenance matrix, not edited;
- the superseded `FINAL_DEMO_RUNBOOK.md`.

## 3. README changes and rationale

The README was committed at 2026-12-01 00:55. Later work, which is uncommitted, made parts of it stale. Every change
below is a wording change backed by evidence.

| # | Section | Class | Change | Evidence |
|---|---|---|---|---|
| 1 | §2 Before planning | SHOULD FIX | Adds that fitness-to-travel requests are declined before any model call | `policies/clinical_boundary.py`; AG-11 51/0 |
| 2 | §3 table | MUST FIX | New row: treatment identity, clinic city and hotel accessibility evidence are decided by code | IC-1/IC-2 modules; 65/0 |
| 3 | §3 policies paragraph | MUST FIX | "The only one in use is the budget gate" was false; now lists the 4 runtime rules and the 4 unwired classes | runtime imports (`main.py`, `graph.py`, subgraphs) |
| 4 | §3 Retrieval | MUST FIX | Keyword lookup "kept" → BM25 default, keyword override, IC-1 filter, PARTIAL rule; why dense/hybrid aren't used | `kb_retrieval.DEFAULT_STRATEGY`; admission decision; BM25 switch package |
| 5 | §3 stack | MUST FIX | "SQLite, keyword lookup" → BM25 (FTS5) default, keyword option | as 4 |
| 6 | §4 data | MUST FIX | States that KB entities are real-named, of unrecorded origin, not synthetic, not verified | DB query; provenance matrix §1 |
| 7 | §4 rights bullets | MUST FIX | The prohibited provider's record is still in the KB; the open-licence evaluation corpus exists (the old claim "no rights-cleared text collected" was stale); the ~30 pages are not cleared; link to the matrix | provenance matrix §2.2, §3 |
| 8 | §4 models | MUST FIX | "Accessibility needs reach the models only" was false; code now grades hotel accessibility evidence, cannot confirm access | `travel_subgraph._intent_check_verdict` |
| 9 | §5 source + table | MUST FIX | Figures updated to the latest verified runs (3,158/0/16; FE 340; RKB-PQ; lookup cases; open corpus; bounded live run); the stale "lookup code unchanged since" row and the superseded synthetic-comparison row removed; older results kept as history by reference | audit §2–3; `RAG_FINAL_METHOD_COMPARISON.md`; `final_eval_v1/tables.md`; `LIVE_LLM_EVALUATION_REPORT.md` |
| 10 | §5 establish table | MUST FIX | "None of these have been measured" (live) was false after 1 Dec; the browser row now separates 12 signed-out passes from the 4 unrun signed-in tests; retrieval vs answer accuracy restated | `BROWSER_E2E_REPORT.md`; live report |
| 11 | §5 categories | MUST FIX | "Accessibility handling hasn't been evaluated" → code-level tests only | IC-2 tests |
| 12 | §6 gaps | MUST FIX | Data row names the real-named seed and the prohibited-provider record; product row "not enforced by code" → "checked only against unverified evidence"; verification row "no live-model evaluation" → "no completed live planning run" | as above |
| 13 | §7 variables | MUST FIX | CORS default also includes `127.0.0.1:3000` | `ai_service/main.py:140` |

KEEP: §1 (problem, value, chatbot comparison, users), §2 stages, failure handling, persistence, demo/live mode table,
§6 readiness table, §7 demo and setup, §8 evolution and documentation index.

Unsupported claims removed or qualified:
- "keyword lookup kept because none came out better" (superseded);
- "only the budget gate runs";
- "accessibility reaches the models only";
- "no live measurement";
- "no rights-cleared text";
- `localhost`-only CORS.

## 4. Dataset provenance conclusions

1. The runtime KB is the only data the application retrieves. It is **real-named, unverified, RIGHTS_NOT_ESTABLISHED, LLM-rewritten seed data**. It is not synthetic.
2. Public data (the MOH beds slice and the 43-document open corpus) is licence-screened, hashed and **EVALUATION_ONLY**.
3. Synthetic data (the demo scenario, the RAG v2 corpus and fixtures) is labelled and never presented as real.
4. All evaluation labels are developer- or AI-written. **No independent human or domain review exists.**
5. Retrieval can return records lacking provenance, including the KPJ record. The safeguards are labelling, the PARTIAL status and IC-1/IC-2. There is no rights filter.

## 5. Engineering evidence summary

| Evidence | Result |
|---|---|
| Backend full | 3,158 / 0 / 16 (reproduced 2026-12-02) |
| Focused tests | BM25 46/0; RAG/KB 305/0; IC-1/IC-2 65/0; auth 107/0; AG-11 51/0 |
| Frontend | 340/340; `tsc`, lint and build exit 0 |
| Browser | signed-out 12/0; signed-in 4 not run |
| Retrieval | RKB-PQ held-out nDCG@3 bm25 0.943 vs keyword 0.668 |
| Live | bounded free-tier run on 2026-12-01; no completed journey |

Full detail: `FINAL_ENGINEERING_AND_PRODUCTION_EVIDENCE_MATRIX.md`.

## 6. Production maturity

**A. Engineering / portfolio demonstration: defensible.** B (controlled pilot) and C (production): not ready.

## 7. Remaining gaps

- **P0:** none for the portfolio demonstration.
- **P1:**
  - provenance and permission for KB records (KPJ record, doctor names);
  - completed live journey;
  - durable sessions;
  - privacy and legal review;
  - signed-in E2E;
  - independent label review.
- **P2:**
  - rate limiting;
  - trace in the UI;
  - invalid-strategy trace;
  - airport and image licences;
  - same-city provider substitution;
  - encoder for hybrid;
  - deployment and monitoring.

## 8. Cross-document consistency check

| Check | Result |
|---|---|
| README data claims ↔ provenance matrix (counts 8/5/7/5/8, 6,632 airports, 43 documents, ~30 pages, prohibited provider retained) | PASS |
| Active KB claims ↔ runtime path (BM25 default, top 3, IC-1 before the top-3 cut, PARTIAL rule; KPJ probe) | PASS |
| Synthetic claims ↔ demo implementation (`scenario.py`; scripted agents call no tool) | PASS |
| RAG metrics ↔ latest reports (0.943/0.668; 0.918/0.850/0.784; 21/21; 6/6) | PASS |
| Backend and frontend figures ↔ JUnit and logs (3,158/0/16; 340) | PASS |
| BM25 claims ↔ runtime tests (`test_bm25_runtime_default.py`) | PASS |
| Scripted replay vs live execution never conflated (README §5, §7; Q&A F2; runbook §2) | PASS |
| Firebase: API protection (107/0) vs signed-in browser (not run) kept separate | PASS |
| Production claims ↔ architecture (memory sessions, no deployment) | PASS |
| Interview answers ≤ README and evidence (no "verified", no live success, no production claim; contribution rule stated) | PASS |
| Older documents in `docs/` with superseded figures (e.g. 2,917; "keyword kept") | **DISCLOSED, not changed**: README §5 marks them as history |

Two corrections were made during this check: "before ranking" became "before the top three are chosen", and the
"doctors have real names" claim was qualified.

## 9. Evidence that could not be obtained

- The primary record of incident INC-01: only secondary references exist (EX-05 cites project memory).
- The original sources of the 2024 seed data, and the date and prompts of the LLM curator run.
- The licence of the `jbrooksuk/JSON-Airports` dataset; image licences in `frontend/public`.
- Whether the 7 doctor entries are real persons.
- Any repository sign-off for the owner's 2026-11-18 acceptance of the KB lookup dataset.
- CI on the current tree; the signed-in browser run; a completed live planning run.

## 10. Owner decisions still required

1. Accept or amend the README wording changes, and commit them **together with** the 21 modified code and test files. The README now describes the working tree, not HEAD `c20b21c`.
2. KB data: remove or quarantine the KPJ and doctor records (R-2, R-3), or keep them with the disclosure as written.
3. Locate and file the INC-01 record; confirm the `LICENSE` authorship (OD-13).
4. Optional external steps, each needing its own approval:
   - Gate 0 live smoke test;
   - synthetic Firebase account and the 4 signed-in tests;
   - an independent reviewer for the evaluation labels.

Stopped here. No further work will start without an owner decision.
