# RAG unanswerable-query and error-type analysis

| Field | Value |
|---|---|
| Date | 2026-12-02 |
| Code baseline | `overhaul/2026-11` HEAD `c20b21c` + uncommitted working tree (see `BASELINE_STATE.md`) |
| Evidence class | OFFLINE_BENCHMARK (real tool code path; dense = precomputed vectors) |


| Method | Unanswerable queries returning records | Records returned for them | Irrelevant records (answerable) | Wrong-city records (place-named queries) | Wrong-specialist records (doctor queries) | Wrong-treatment records (treatment queries) |
|---|---|---|---|---|---|---|
| keyword | 0/9 | 0 | 6/64 | 1/20 (22 queries) | 0/6 (9 queries) | 0/10 (19 queries) |
| bm25 | 4/9 | 12 | 44/123 | 18/54 (22 queries) | 10/19 (9 queries) | 0/21 (19 queries) |
| dense | 7/9 | 20 | 80/159 | 34/66 (22 queries) | 18/27 (9 queries) | 0/32 (19 queries) |
| hybrid | 7/9 | 20 | 76/159 | 29/66 (22 queries) | 18/27 (9 queries) | 0/32 (19 queries) |

Definitions: irrelevant = returned for an answerable query and not in its relevant set; wrong-city = the record's KB
place resolves to a place that does not match the place named in the query (reviewed place table); wrong-specialist =
doctor-category record not relevant to the query; wrong-treatment = treatment record the IC-1 rule classifies as a
different procedure. Abstention = returning nothing for an unanswerable query.

Reading:
- Keyword abstains on all 9 unanswerable queries but misses most natural phrasings (held-out nDCG@3 0.668).
- BM25 returns records for 4/9 unanswerable queries (H17, H26, T16, A07); every ranked
  method fills the top 3, so it also returns more off-target records (44/123) and
  wrong-city records (18/54).
- Wrong-treatment records: 0 for every method (IC-1).
- Wrong-city records reach the planner as "ranked candidates, none confirmed"; since IC-2 they cannot become a plan
  for a user who chose a city (deterministic clinic/hotel city checks). Without a chosen city nothing is filtered.
- Dense / hybrid leak most: 7/9 unanswerable queries return records.
