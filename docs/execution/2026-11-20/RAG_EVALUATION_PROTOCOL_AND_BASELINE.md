# RAG evaluation foundation: protocol and baseline (Phase 5, D-05)

Status: dataset and protocol **COMPLETED** (developer-authored, owner review pending); deterministic
baseline **COMPLETED**; answer-level and live-model metrics **NOT RUN**.

## Architecture under test (verified in source)
No embeddings, vector store, chunking, reranking or query rewriting exist. Retrieval is the production
`medical_knowledge_base` tool (`ai_service/src/agentic/tools/medical_knowledge_base_tool.py`): SQL filter by
category, then every whitespace term must be a case-folded substring of `name + str(data) + entity_id`;
results sorted by matched-term count then name, top 3. Each result carries `_date_status`,
`_verification_status`, `_unsupported_fields` (DATA-06). Cost uses E-2 `_treatment_seed`
(`calculate_budget_tool.py`). Call sites: the medical, travel and logistics agents' tool lists.

## Dataset
| Item | Value |
|---|---|
| File | `ai_service/evaluation/rag_v1/rag_eval_dataset_v1.json` |
| Version / sha256 | 1.0.0 / `b7a9654fbd9fdd50…` |
| Corpus | seed files `hospitals, treatments, doctors, accommodations, visa_rules.json` (concatenated sha256 `21e3f17cf7aabd6a…`), rebuilt as the staged KB `0acc8ef5f80833c7…` |
| Cases | 30: hospital 4, treatment 4, doctor 3, cost 3, provenance 3, missing date 2, missing price 2, multi-condition 3, ambiguous 2, no-answer 4 |
| Ground truth | from the seed files only; confidence high (28) / medium (2: R-Q02, R-Q03, notes in file); manual review: pending for all |
| Routing | oracle category per case (routing is measured in Phase 6) |

A corrected case requires a new dataset version; v1 is frozen after this baseline.

## Metrics (deterministic)
- **recall@k** = |top-k ∩ relevant| / |relevant| (k = 1, 3); recall@1 < 1 is unavoidable for cases with
  several relevant records. **precision@3** = |top-3 ∩ relevant| / |top-3|. **MRR** = mean 1/rank of the first
  relevant record. **nDCG@3**: binary gains, log2 discount. All over answer/clarify cases with relevant ids.
- **abstention**: no-answer cases returning nothing. **clarification signal**: ambiguous cases returning ≥ 2
  acceptable records (the system must then ask, not pick).
- **provenance accuracy**: returned records whose `_verification_status` equals the expected status;
  **date-status accuracy**: relevant records whose `_date_status` (and date, when given) is as expected.
- **cost behaviour**: treatment cases compare the E-2 seed range (low, high, unit) with the expected one;
  other categories expect no priced field.
- Not run (need generated answers or a model): answer correctness, faithfulness, citation accuracy, token
  usage, USD cost. LLM-as-a-judge would be reported separately and never as ground truth.

## Baseline (2026-11-20, `python ai_service/evaluation/rag_v1/run_rag_eval.py --db <db> --label <l> --out <file>`)
| Metric | Active KB, repo code | Staged KB, repo code | Staged KB, E-2 v2 (scratch clone) |
|---|---|---|---|
| recall@1 / recall@3 | 0.897 / 1.000 | 0.897 / 1.000 | 0.897 / 1.000 |
| precision@3 / MRR / nDCG@3 | 0.987 / 1.000 / 1.000 | same | same |
| abstention / clarification signal | 4/4 / 2/2 | 4/4 / 2/2 | 4/4 / 2/2 |
| provenance accuracy | **16/27** | 27/27 | 27/27 |
| date-status accuracy | **1/27** | 27/27 | 27/27 |
| cost behaviour | 5/7 | **3/7** | **7/7** |
| median latency per lookup | 5.2 ms | 5.4 ms | 5.2 ms |

Results (each records dataset hash, DB hash, git HEAD and code-file hashes):
`ai_service/evaluation/rag_v1/results/rag_baseline_2026-11-20_{active-db-repo-code, staged-db-repo-code,
staged-db-scratch-e2-v2}.json`.

Failed cases: active KB, 23 (provenance and dates: registrar records carry no status and registrar-written
dates); staged KB with repo code, 4 (R-C01..C03, R-X02: no seed range without E-2 v2); staged + v2: none.
Precision miss: R-A02 "Tan" also returns `doc_kl_01` (substring match in record text).

## Limitations
Developer-written cases over a 33-record corpus written from the same seed files: retrieval metrics are near
ceiling and do not measure real-world retrieval or synonym handling (the 30-case KB lookup dataset of
17 Nov covers variants). Oracle routing. No answer-level evaluation. Runner workaround: E-2
`_treatment_seed` leaves SQLite connections open (finding M-1), so the runner collects garbage before
temp-folder cleanup.
