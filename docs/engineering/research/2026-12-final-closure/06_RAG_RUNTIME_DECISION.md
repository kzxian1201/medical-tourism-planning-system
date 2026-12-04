# 06 — RAG runtime decision (2026-12-04)

## Decision

**Keep the current runtime retrieval: BM25, top 3.**
- Keyword remains the explicit override (`GOWELL_KB_RETRIEVAL`).
- Dense and Hybrid stay available only when an encoder is registered, which is not the case in production.
- No runtime retrieval code changed in this sprint, apart from data-governance filtering (doc 02, doc 03).

## Why not switch

| Option | Evidence | Why not now |
|---|---|---|
| Hybrid | Significant over BM25 on natural language (+0.133, p = 0.039). Not significant on keyword-style queries (+0.031, p = 0.79), which is what the agent actually sends. | It needs a dense encoder in the runtime: model, dependency and memory. The gain on agent-style queries is within noise. |
| BM25 → Cross-Encoder | Highest measured nDCG@3 (0.944 natural language, 0.931 keyword). Significant only over BM25 on natural language. | 0.8–1.4 s per lookup, +146 MB, new runtime dependencies. Not significantly better than Hybrid. Decision DEFER (doc 05). |
| Keyword (strict AND) | 0.000 on natural language; 0.813 on keyword queries | It is already the override, not the default. |
| Any change | The runtime corpus has 0 eligible records today (doc 03). | Retrieval quality cannot be shown on a corpus that does not exist. Any benefit measured on the evaluation corpus is not transferable evidence. |

## Distinctions

| Role | Strategy |
|---|---|
| Current implementation | BM25 (runtime default since 2026-12-02), behind record-level governance |
| Evaluation winner | Single stage: Hybrid. Two stage: BM25 → CE@10, not significantly above Hybrid. |
| Recommended future architecture | First stage BM25, or Hybrid if an encoder is acceptable, at top 10. Optional cross-encoder rerank to top 3. Adopt only after re-evaluation on a rights-cleared runtime corpus with reviewed labels and a latency budget. |
| Implemented and tested runtime behaviour | BM25. The full lookup-tool contract is unchanged. Exclusion and no-substitution are tested on all four strategies (`test_record_level_governance_20261204.py`). |
