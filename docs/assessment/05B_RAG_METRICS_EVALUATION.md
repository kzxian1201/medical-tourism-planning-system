# 05B — RAG Metrics Evaluation (quality of the runtime retrieval pipeline)

**Scope:** the runtime knowledge-base lookup (R0) on the **Active KB** (`ai_service/src/db/medical_knowledge.db`). The run is deterministic, offline and read-only (on a temp copy).

**Verdict:**
- **Retrieval metrics:** MEASURED.
- **Answer-level RAG quality** (faithfulness, answer relevance, citation correctness at the answer level): **NOT RUN**. No generation was evaluated (no live model).
- **Formal E2:** BLOCKED.

This is not a full RAG quality evaluation.

## 1. Data status (this decides how far any number can be trusted)

| Item | State |
|---|---|
| Active KB origin | Rewritten by an LLM step. A deterministic seed-faithful rebuild is staged and **not activated** (README; DATA-02). |
| Field-level evidence | 0 of 416 KB fields carry approved evidence (credential and data-integrity closure, 25 Nov) |
| Permissioned real data | **None in the runtime.** The confirmed reusable Ministry of Health dataset (68 rows: hospital beds by state and hospital type, CC BY) is a separate provenance slice (`evaluation/data_provenance_v1`). It has **no** treatments, doctors, prices or availability, and it is **not** integrated into the runtime KB. |
| Recovery evidence registry | Empty (`recovery_evidence.json`), so recovery facts are never answered from the KB |
| Evaluation dataset | `rag_v1_2/rag_eval_dataset_v1_2.json` (`gowellmy-rag-eval` 1.2.0, sha256 `6ec9901f…`). Developer-written. One duplicate case is excluded (R-C01). |
| Active KB hash | `0784932f…` (identical to the 21 Nov run; unchanged before and after today's runs) |

## 2. Results (run of record 2026-11-28 vs 21 Nov, same DB and dataset)

| Metric | 21 Nov | **28 Nov** | Unit / denominator | Note |
|---|---|---|---|---|
| Recall@3 | 0.974 | **1.000** | 38 cases | +1 case from the H-2 alias fix (KB-27 "Arthroplasty") |
| Recall@1 (single relevant) | 0.968 | **1.000** | 31 cases | |
| MRR | 0.974 | **1.000** | 38 | |
| nDCG@3 (binary) | 0.974 | **1.000** | 38 | |
| Hit rate@3 | 0.974 | **1.000** | 38 | |
| Precision@3 | 0.412 | **0.421** | 38 | Low by construction: the tool returns up to 3 records and most queries have 1 relevant |
| Result-set precision@3 | 0.991 | 0.991 | 38 | Relevance among the records actually returned |
| Spelling / synonym variants (R@3) | 0.75 | **1.00** | subset | The cases the H-2 fix targeted. **Overfitting risk:** the fix was designed with knowledge of these cases. |
| Abstention (not-in-KB → no match) | 1.0 | 1.0 | 10 cases | |
| Clarification signal (ambiguous) | 1.0 | 1.0 | 4 cases | |
| Source validity | 1.0 | 1.0 | 49 case-record pairs (22 unique) | A source field is present, which **does not** mean the source was verified |
| Provenance completeness | 1.0 | 1.0 | 49 pairs | |
| Date validity (parseable) | 1.0 | 1.0 | 49 pairs | |
| **Evidence coverage** (verification status as expected) | 0.577 | 0.577 | 26 pairs (19 unique) | 11 of 26 records don't carry the expected verification status |
| **Date-status match** (freshness status as expected) | 0.038 | 0.038 | returned relevant records | Freshness labels in the Active KB almost never match the expected status (LLM-rewritten dates; GAP-KB-1) |
| Cost range accuracy | 0.714 | 0.714 | cost cases | |
| Cost conformance (no invented numbers or currency; unknown never a number) | 1.0 | 1.0 | cost cases | |
| Unknown-value handling | 1.0 | 1.0 | | |

## 3. Requested RAG metrics: what was measured and what wasn't

| Metric | Status | Why |
|---|---|---|
| Context recall | **Measured** as Recall@K (above) | Record-level |
| Context precision | **Measured** as P@3 and result-set P@3 | Record-level |
| Faithfulness | **NOT RUN** | No answer generation evaluated (no live model; E2 BLOCKED) |
| Answer relevance | **NOT RUN** | Same |
| Citation / source correctness | **PARTIAL**: source validity and provenance completeness at record level (1.0). Whether a source is *correct* is unverified (0/416 evidenced fields). | |
| Unsupported-claim rate | **NOT RUN** at answer level. At display level, the UI labels every KB value with its provenance status and says "Knowledge-base matches cover names only" (seen in the recording) | |
| Abstention accuracy | **Measured**: 10/10 | |
| Retrieval-to-answer consistency | **NOT RUN** | Needs generation |
| LLM judge | **Not used** | If used later, judge error must be measured against human labels; the score is not ground truth |

## 4. Formal E2 status

BLOCKED (`final-internal-execution-closure-20261126/07`). The harness is implemented and tested. Its prerequisites are: an E1 selection, an independent Dataset B (110 reviewed cases; currently 0), annotators, and authorisation for live generation and judging (OD-10b, OD-11).

## 5. What may be claimed

- **May say:** "On a 38-case developer-written set, the runtime knowledge-base lookup finds the expected record in the top 3 every time and correctly returns nothing for all 10 not-in-KB queries. Answer-level RAG quality has not been evaluated."
- **Must not say:** "RAG evaluation passed", "verified medical information", or "faithfulness measured".
