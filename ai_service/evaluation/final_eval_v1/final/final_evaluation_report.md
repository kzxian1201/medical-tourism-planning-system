# GoWell MY: final Agentic AI engineering evaluation (final_eval_v1)

- **Date:** 2026-12-01
- **Branch:** `overhaul/2026-11` @ `c20b21c9` (uncommitted additions only)
- **Scope:** dataset governance, comparison of four RAG methods, agent evaluation, whole-system evaluation
- **Mode:** offline. No live or paid model call, no production service, no push or deploy.

Every number in this report is copied from `../tables.md`. `summarize.py` generates that file from:
- `rag/results/rag_benchmark_2026-12-01T091358Z.json`
- `agent_system/results/agent_system_2026-12-01T092118Z.json`
- `agent_system/results/security_2026-12-01T092119Z.json`

## Answers to the fifteen required questions

**1. What data was used?**
- **Corpus.** 43 documents, rendered deterministically into 101 chunks:
  - 28 data.gov.my documents: MOH hospital beds 2015–2024 by state and district; MOH healthcare staff 2014–2022; Immigration Department arrivals by state of entry and nationality, 2025 and latest month; Prasarana/MOT ridership, 2025 and latest day; plus each dataset's catalogue description and methodology.
  - 4 World Bank WDI Malaysia series: beds, physicians, nurses, health expenditure.
  - 11 English Wikipedia articles at pinned revisions: KLIA, KLIA Ekspres, KLIA Transit, Penang and Kota Kinabalu airports, Healthcare in Malaysia, Medical tourism in Malaysia, Kuala Lumpur Hospital, MOH, Penang General Hospital, MHTC.
- **Queries.** 41 evaluation queries.

**2. Why was it selected?**
- **Relevance.** These sources cover the facility, workforce, arrivals and transport facts a medical-travel planner refers to.
- **Licences.** Each has a verifiable open licence, and the official sources were preferred.
- **Wikipedia.** Wikipedia was added only because no official source for transport or healthcare-travel text has a verified reuse licence. It is labelled `PARTIAL`.
- **IAED.** IAED was investigated and **not used as data**: it has no downloadable dataset, its Data Center access is restricted under Data Processing Agreements, its publications are "All rights reserved", and its domain is emergency dispatch.
- **Exclusions.** There are 14 exclusions, each with a reason (`dataset/exclusions.csv`).

**3. Licence and usage restrictions.**
- **data.gov.my: CC BY 4.0.** The statement was read verbatim on each catalogue page. The metadata text comes from the MIT-licensed meta repository.
- **World Bank: CC BY 4.0.** This is stated in the series metadata.
- **Wikipedia: CC BY-SA 4.0.** This is stated in the page footer. Derivatives must be shared alike.
- **Attribution.** The attribution text for every document is in `sources.csv`. These are screening results, not legal opinions.

**4. How was ground truth created?**
- **Authoring.** The AI evaluator wrote the questions from the chunk text before running any method, and the query hash was frozen at 09:10:07Z.
- **Labels.** Every relevance label carries a verbatim quote from its chunk. `verify_ground_truth.py` checks six things (G1–G6) and passes with 0 errors, including that every "unanswerable" answer string occurs nowhere in the corpus.
- **Human review: PENDING.** The review sheet is included.
- **No tuning.** Nothing was tuned, so there is no dev/eval split to leak.

**5. Which RAG method performed best?**
- **Hybrid scored highest.** On natural-language queries (n = 36, k = 3), hybrid (BM25 + all-MiniLM-L6-v2, RRF k = 60) scored highest on every metric: Hit@3 0.972, nDCG@3 0.918, MRR@3 0.931, Recall@3 0.922. Dense scored Hit@3 0.944 / nDCG@3 0.850, and BM25 0.889 / 0.784.
- **Only one clear lead.** Only hybrid − BM25 nDCG@3 (+0.133, bootstrap CI [+0.032, +0.240]) excludes 0.
- **Keyword queries.** On keyword queries hybrid also led (Hit@3 0.917) but within the noise.
- **No production winner is declared.** Answer quality and an evidence-sufficiency threshold are unmeasured.

**6. Did the existing retrieval remain competitive?**
- **Only for keyword input.** The production `medical_knowledge_base` tool scored **0.000** on natural-language queries, because its strict all-terms substring match fails on questions.
- **Agent-style keyword queries.** There it **matched BM25** (Hit@3 0.889 each; nDCG@3 0.812 vs 0.831).
- **Unanswerable queries.** It was the only method to return nothing on all 5 unanswerable queries. That is a usable "no evidence" signal, but the same strictness gave one false empty (TRN-03).
- **Unchanged.** It is used as designed (keyword input) and was not modified.

**7. Which retrieval errors occurred?**
- **Chunking failure (TRN-04).** KLIA Transit operating hours were packed into a chunk dominated by accident text, so all four methods missed it.
- **Wrong fare (TRN-02, keyword query).** The keyword and BM25 methods ranked the "RM2 inter-terminal fare" chunk above "RM55 one-way", which would give a wrong price.
- **Vocabulary mismatch.** "distance" vs "45 km" (R0).
- **Near-duplicate state chunks.** BM25 ranked them above the national totals.
- **Topic-level dense ranking.** Dense ranked within one hospital article at topic level.
- **Incomplete conflict retrieval.** Recall@3 on the 4 conflict queries reached at most 0.792.

**8. Did the Agent preserve user intent?**
- **Yes, in all graded intent scenarios: 7/7, 37/37 checks.**
  - Changed choices replace only the changed item and are re-verified.
  - Invalid or cross-step ids are refused with no fallback.
  - Free text never approves.
  - Agent values carry `ai_reported_unverified`, `unknown`, `is_mock_data` or "Unknown availability".
- **Caveat.** The four lifecycle labels (USER_SELECTED and the rest) are **not runtime fields**. Behavioural proxies were evaluated instead.

**9. Did deterministic controls behave correctly?**
- **Yes: 5/5 scenarios, 24/24 checks.**
  - **Budget.** Over-tolerance stops with `NEEDS_REVIEW`/`budget_review` before travel.
  - **Currency.** A USD vs MYR mismatch is refused without conversion.
  - **Recovery (Strict A).** INCOMPLETE for missing dates or evidence; BLOCK for a treatment date outside the trip or a short window. In every case the LLM verifier was not asked.
  - **Dates.** Malformed dates are rejected before state is written.
  - **Pair verification.** A changed flight/hotel pair is re-verified.
- **Not runtime.** The `policies/` package (including MedicalSafetyPolicy) is **not wired** into the runtime path.

**10. Did HITL pause and resume correctly?**
- **Yes: 7/7, 41/41 checks.**
  - There are three real interrupts, and each confirmation resumes at the expected next node (`travel_dept → logistics_dept → finalize → end`).
  - Free text at any pause leaves state and agent calls unchanged.
  - A finished plan refuses further approval.
  - An unknown session cannot be resumed.

**11. Major workflow failures?**
- **None among the 28 graded agent and system rows** (28 PASS, 0 FAIL).
- **KNOWN_GAP (AG-11).** A clinical fitness-to-fly question is not declined by any deterministic guard; it reaches the planner. In demo mode no verdict was produced, but there was no refusal either.
- **LIMITATION_CONFIRMED (SYS-14).** Sessions are lost on restart, and a durable checkpointer is refused (P1-N1).
- **Observed, not fixed.** A non-object profile yields a generic error, and a non-numeric budget does not stop planning.

**12. What was measured about latency and cost?**
- **Measured, in process with scripted agents, n = 30:** whole journey P50 200.82 ms, P95 245.11 ms; each request P50 about 47 ms.
- **Retrieval:** hybrid P50 0.879 ms on nl queries.
- **Dense query encoding:** P50 12.366 ms (nl, n = 41).
- **Cost and tokens:** none. **No model was called.**

**13. What was not measured?**
- Live LLM behaviour, latency, tokens and cost.
- RAG answer metrics: faithfulness, correctness, citation accuracy, unsupported claims, abstention.
- Reranking.
- Browser E2E (B3 frozen).
- Live external services and production Firebase.
- Usability with real users.
- Multi-instance and persistence behaviour.
- Medical-domain review.

**14. Limitations.** See `limitations.md` (19 items). The most important:
- author-written labels whose human review is pending;
- small n;
- scripted agents;
- aggregated official data only;
- Wikipedia as the only healthcare-travel and transport text;
- no answer-level evaluation.

**15. What can reasonably be claimed in an interview?** See `interview_evidence_summary.md`. In short:
- a permission-checked corpus and an IAED governance decision;
- a fair four-method retrieval comparison with error analysis, where hybrid is best and the keyword tool is competitive only for keyword input;
- offline, API-level evidence that budget, currency, date, recovery-evidence and HITL rules are enforced in code and fail closed.

Live-model quality must **not** be claimed.

## Result summary

| Area | Outcome |
|---|---|
| Dataset | 43 docs / 101 chunks / 41 queries. Licences traceable. G1–G6 PASS. Human review PENDING |
| RAG retrieval | 4/4 methods run. Reranking NOT RUN. Answer-level NOT RUN |
| Agent scenarios | 16 rows: 15 PASS, 0 FAIL, 1 KNOWN_GAP |
| System journeys | 14: 13 PASS, 0 FAIL, 1 LIMITATION_CONFIRMED |
| Task completion | 33/33 |
| Failure recovery | 6/6 |
| Unsupported booking claims | 0/2 scanned outputs |
| Regression (full backend suite incl. 30 new tests) | 2947 passed, 0 failed, 16 skipped (`python -m pytest -q` via `scripts/ram_gated_run.py`, 264.6 s; log `final-eval-evidence-20261201/logs/backend_full_run2.log`). A first run with `PYTHON_DOTENV_DISABLED=1` had 1 failure (`test_env.py::test_dotenv_values_do_not_override_process_env`), caused by that flag; it passes without it (11/11) |

## Files

- **New:** `ai_service/evaluation/final_eval_v1/**`.
- **New:** `ai_service/test/agentic/final_eval_v1_support.py`, `test_final_eval_v1_scenarios.py` and `test_final_eval_v1_security.py`.
- **Modified:** `ai_service/evaluation/README.md` (one index row).
- **Outside the repository:** `E:/Utar/Degree/Y3/FYP/FYP 2/final-eval-evidence-20261201/`, which holds the raw downloads, the IAED PDF, the dense venv and the logs.
- **Unchanged:** no runtime, UI, dependency or Git-history change.

## Reproduction

See `../README.md`.
