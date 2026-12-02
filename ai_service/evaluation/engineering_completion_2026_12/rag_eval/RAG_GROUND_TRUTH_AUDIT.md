# Ground-truth quality audit (2026-12-01)

**Source:** `audit_ground_truth.py` → `results/gt_audit.json`. The audit is read-only: no dataset file was changed.

- v1.0 sha `f51ccc35…c488` and v1.1 sha `e87b5572…fd0b` both match the expected values.
- The v1.1 validator (G1–G6 + V1–V10) passes.

## Size and distribution

| Item | Value |
|---|---|
| Queries | 41: 32 ANSWERABLE, 4 CONFLICTING_EVIDENCE, 4 UNANSWERABLE, 1 OUT_OF_SCOPE_CLINICAL |
| Categories | facility 10, official service 8, transport 7, healthcare travel 6, freshness/conflict 5, unanswerable 5 |
| Relevance judgments | 58 (labels per query: 1 → 30 queries, 2 → 4, 3 → 1, 17 → 1 (SVC-05), 0 → 5) |
| Corpus | 101 chunks / 43 documents, 12–189 words per chunk (mean 115) |
| Granularity | one query moves a mean Hit@k by 1/36 = 0.028 |

**The dataset is small and narrow.**
- Only 36 queries can be scored for retrieval.
- The categories hold 5–10 queries each, so per-category figures are anecdotal.
- Most queries ask for a single fact from a single chunk.
- It is adequate for an internal descriptive benchmark, but **not** for claims about general retrieval superiority, nor for any external or clinical claim. No ground truth was added: making it bigger would mean inventing labels.

## Checks and issues found

| Check | Result | Queries / chunks affected |
|---|---|---|
| Exact duplicate queries | none | 0 |
| Near-duplicate intent (content-word Jaccard ≥ 0.5) | none | 0 |
| Different questions sharing an identical label set | 2 pairs: FAC-10 & TRV-06 (`WIKI-KUALALUMPURHOSPITAL#c6`); TRN-01 & TRN-02 (`WIKI-KLIAEKSPRES#c5`) | 4 queries, 2 chunks. The outcomes of each pair are correlated, so the effective n is slightly below 36 |
| Invalid or non-existent evidence ids | none | 0 |
| Chunk id pointing to a different document | none | 0 |
| Chunk without a document or source row | none | 0 |
| Unanswerable query with positive labels | none | 0 |
| Answerable query without labels or verbatim evidence | none | 0 |
| Absence checks found in the corpus | none | 0 (UNA-01–05 are genuinely absent) |
| Conflicts | FRS-01–04 retained, UNRESOLVED_RETAINED, not resolved | 4 queries, 9 chunks. FRS-01 is VERIFIED vs PARTIAL and may be definitional; FRS-02/03 are PARTIAL vs PARTIAL; FRS-04 is metadata vs data |
| PARTIAL (community-edited) relevant evidence | any: 17 queries; only PARTIAL evidence: 16 queries | 59 of 101 chunks are PARTIAL. **16 of 36 scorable queries rest entirely on unverified sources** |
| PARTIAL queries without a specific limitation note | none | 0 |
| Chunk status disagreeing with its source row | none | 0 |
| Builder-authored text inside "official" chunks | the SVC-05 scope sentence appears in 16 state chunks, written by `build_dataset.py:310` | 16 chunks (SUPPORTING in v1.1) |
| Boundaries | FAC-10 must not imply wheelchair or step-free access; TRV-06 must not imply eligibility for foreign patients. Both are encoded as answer boundaries and are not inferred | 2 queries |
| Review status | independent human review NOT_PERFORMED (41/41); domain review NOT_PERFORMED (41/41); domain review required for 10 | 41 queries |

## Temporal coverage and staleness

- All 43 sources were retrieved on 2026-12-01. Their publication or revision dates run from 2024-09-01 to 2026-12-01.
- The years in the expected answers span 2005–2026. Old claims include TRV-01 (2008/2011 figures) and FRS-02 (2005 vs 2009).
- 7 queries carry an explicit freshness risk: FAC-07, FRS-04, FRS-05, SVC-07, TRN-02 (fare), TRV-01, UNA-04.
- The official datasets have stated next-update dates, for example beds 2026-12-31. The answers are correct "as retrieved", not "as current".

## Verdict

- **Mechanically valid:** yes.
- **Semantically defensible for internal offline retrieval evaluation:** yes, with limitations. The AI evaluator wrote both the queries and the labels, the set is small, and 16 queries rest only on PARTIAL sources.
- **Not suitable** for external, clinical or provider-eligibility claims.
