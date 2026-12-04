# 04 — RAG runtime recommendation (2026-12-04)

**Evidence class:**
- STATIC_INSPECTION of the runtime code.
- UNIT_TEST and INTEGRATION_TEST of the existing knowledge-base suites, plus `test_final_completion_20261204.py`.
- One local timing measurement on the real knowledge base.

**Runtime changed in this sprint:** **no.**

## 1. What the runtime actually does

Source: `tools/medical_knowledge_base_tool.py`, `tools/kb_retrieval.py`.

| Component | Runtime behaviour |
|---|---|
| Retriever | The `medical_knowledge_base(category, query)` tool. The planner agents call it with a category and a short query they write themselves |
| Lexical method | **BM25 by default** (`GOWELL_KB_RETRIEVAL` unset ⇒ `bm25`; owner decision 2026-12-02). Uses `kb_retrieval.bm25_rank`: FTS5 bm25, k1 = 1.2, b = 0.75. A new in-memory index of the requested category's records is built on every call. `keyword` (strict AND) remains as the explicit override and rollback |
| Chunking | **None.** One knowledge-base record = one document. Indexed text = name + the record's data *values* (`kb_retrieval.flatten`) |
| Dense / embedding model | **None ships.** `dense` and `hybrid` need a registered encoder (`register_dense_encoder`), and the runtime registers none. If selected, the tool uses BM25 and says so in `retrieval_strategy` / `retrieval_note`; it never switches silently |
| Fusion | RRF, k = 60, depth 10, defined but inactive (no encoder) |
| Reranker | **None** (`test_runtime_retrieval_stays_bm25_without_reranking`) |
| Filtering before ranking | (1) Category filter. (2) **Data governance**: the KPJ record and the whole `doctor` category are withheld (`policies/data_governance.py`), and strings naming a prohibited provider are redacted from returned data. (3) **IC-1**: treatment records of a different procedure (e.g. knee for a hip query) are removed before the top-K cut |
| Top-K / context selection | `TOP_K = 3` records returned to the agent. The message says how many more matched |
| Evidence metadata | Per record: `entity_id`, `last_updated` (stored date or `None`, never invented), provenance (source, source URL, timestamp, confidence, `is_mock_data`, `verification_status`), `conflict_warning`, unsupported-field list |
| Verification labels | The stored status, or `synthetic` for mock records, or `unknown`. **All 6,667 runtime records are `unknown`; none is labelled verified** (`test_real_kb_no_record_presented_as_verified`) |
| Empty / error handling | A ranked lookup with no resolved match is **PARTIAL (unresolved)**, never SUCCESS. A database error is FAILED, with the configured strategy reported. A withheld name is never substituted with another provider (`test_prohibited_name_query_is_unresolved_not_substituted`) |
| Measured cost | BM25 over the largest category (airport, 6,632 records): **23 ms p50**, 26 ms max per lookup, rebuilding the index each call. Hospital (8 records): 0.3 ms. Local, one machine |

**Evaluation versus runtime:**
- The evaluation's BM25, DENSE and HYBRID call the same runtime functions, with 41/41 identical lists.
- The evaluation **corpus** is not the runtime knowledge base. It is an open-licence, evaluation-only corpus, because the runtime records' rights are not established (doc 11).
- The evaluation's primary queries are natural-language questions. The runtime receives short agent-written queries, closer to the evaluation's *keyword* variant.

## 2. Decision table

| Component | Current runtime | Evaluation winner | Recommended action |
|---|---|---|---|
| Lexical retrieval | BM25 (FTS5 defaults) | BM25 among lexical methods on agent-style queries (nDCG@3 0.831 vs TF-IDF 0.803, KW_OVERLAP 0.826, strict keyword 0.813) | **Keep BM25.** Keep `keyword` as the rollback |
| Dense retrieval | None (no encoder) | DENSE 0.850 on NL queries but **0.750 on agent-style queries**, below every lexical method | **Do not add on its own** |
| Hybrid fusion | Defined (RRF k = 60), inactive | HYBRID best overall: NL 0.918, keyword-style 0.863. vs BM25: NL +0.133 [0.032, 0.241]; keyword-style +0.031 [−0.086, 0.146], within noise | **Defer (adopt conditionally later).** See §3 |
| Reranker | None | No cross-encoder measured. Bi-encoder rescoring hurts HYBRID (doc 03) | **Defer** (doc 03 §4) |
| Context selection | Top 3 records, IC-1 and governance filters before the cut | Top 3 holds R@3 0.82–0.92 on the evaluation corpus. Candidate recall@10 ≥ 0.97 shows a larger N is not needed for recall | **Keep top 3** |

## 3. Why hybrid is not switched on now

1. **Not significant on the queries the runtime receives.** The gain is significant only on natural-language queries. On agent-style keyword queries the interval includes 0.
2. **New production dependencies.** It would need an encoder in the production environment (onnxruntime and tokenizers, about 90 MB of model files), plus embedding the runtime knowledge base and keeping those vectors in step with knowledge-base rebuilds.
3. **Measured on the wrong corpus.** Retrieval quality on the runtime knowledge base itself has not been measured with labels. The 1–8-record categories (hospital, treatment, visa, accommodation) leave little ranking to do.
4. **Rule of this sprint.** Do not change the runtime method because of an offline score alone.

**Conditions to adopt hybrid later:**
- An owner-approved encoder dependency.
- A labelled query set on the runtime knowledge base, written or reviewed by someone other than the implementer, showing HYBRID ≥ BM25 beyond noise.
- The existing regression guards passing under `GOWELL_KB_RETRIEVAL=hybrid`:
  - governance exclusion (all strategies);
  - IC-1 identity filter;
  - PARTIAL on unresolved lookups;
  - no fabricated source;
  - `retrieval_strategy` reporting.

**One performance note** (not a defect, not changed): the airport category rebuilds a 6,632-record FTS5 index on every lookup (about 23 ms). This is acceptable now. A cached per-category index would be the first optimisation if lookup latency ever matters.
