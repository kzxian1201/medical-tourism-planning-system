# RAG evaluation limitations (v1.1)

1. **Retrieval-only.** No generated answer is evaluated; nothing here supports claims of answer accuracy,
   faithfulness, citation accuracy or clinical correctness.
2. **Small curated corpus** (33 records) and developer-authored labels with owner review pending.
3. **Near-ceiling difficulty.** 23 of 49 cases are exact names; recall@3 0.974 mostly reflects that.
4. **Oracle category.** The runner passes the case's category to the tool (the planner chooses it in
   production); routing errors are not measured here (they are in the agent harness).
5. **Strict precision@3 is structurally low** (single-relevant cases cap it at 0.33); it is reported for
   correctness of definition, not as a quality target. R-precision and hit rate are the informative figures.
6. **Active vs staged** measures conformance to the seed-faithful expectations (DATA-02), not equal-footing quality.
7. **Cost**: repo code lacks the E-2 v2 min/max change, so staged-KB cost cases fail (3/7, unit_match 0/4);
   the 7/7 v1 result needs the proposal patch applied in a scratch clone.
8. **Imported cases** carry no provenance/date/cost expectations (source file had none); evidence metrics
   on them are presence/consistency checks only.
9. **Latency** is local tool time on a laptop, including logging; not a production figure.
10. **No graded relevance**: nDCG is binary.
