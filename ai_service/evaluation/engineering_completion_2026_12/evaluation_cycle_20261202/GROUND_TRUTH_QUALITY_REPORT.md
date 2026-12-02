# Ground Truth quality

| Field | Value |
|---|---|
| Evaluation date | 2026-12-02 |
| Code baseline | branch `overhaul/2026-11`, HEAD `c20b21c` plus the uncommitted working tree recorded in `CHANGE_MANIFEST.json` |
| Evidence class | Dataset audit (no model call) |
| Datasets | GT v1.0 sha `f51ccc351d1d`, GT v1.1 sha `e87b557223cb` (both unchanged), RKB-PQ v1.0 sha `c3a5f398001b` (new) |


## GT v1.0 / v1.1 (benchmark corpus) - verified, unchanged

- Hashes re-computed this cycle: v1.0 `f51ccc351d1df66e6412e0e8b1a1ae7891b929a3b67d16ac5888ef3f40f8c488`, v1.1 `e87b557223cbd67e4efe5b6f96906804877843cc2f44f6e4e5403da90672fd0b` - identical to the 1 Dec record.
- 41 queries; by category: facility_institutional 10, freshness_conflict 5, healthcare_travel_guidance 6, official_service_information 8, transport_logistics 7, unanswerable 5.
- 17 queries carry a `partial_source_limitation` flag (rest on PARTIAL-status Wikipedia sources).
- Every query has an NL and a keyword form, so query style is controlled; there is no planner-style or ambiguous form.
- Conflicting evidence: 5 `freshness_conflict` queries (4 usable as conflict cases). Out-of-scope clinical: 1 (UNA-05).
- Authorship: AI-authored from reading the chunks. Owner confirmed at dataset level; **no independent human or
  domain review**. Lexical overlap with chunk text may favour lexical methods (disclosed in 1 Dec reports).
- Leakage: no parameter was tuned on it; v1.1 roles were written after results were known (affects only the grouped
  metric). There is **no dev / held-out separation** in v1.0/v1.1.

The full audit (`../rag_eval/RAG_GROUND_TRUTH_AUDIT.md`, `gt_audit.json`) stands; nothing new contradicts it.

## Why an extension was justified

GT v1.0/v1.1 judge a corpus the planner never searches. The runtime tool searches 33 non-airport KB records by
`(category, query)`. No dataset measured retrieval there, and none had planner-style, ambiguous or held-out queries.

## RKB-PQ v1.0 (new, separately versioned: `rkb/rkb_pq_v1_0.json`)

| Property | Value |
|---|---|
| Queries | 68 |
| Kind | ANSWERABLE 59, UNANSWERABLE 7, OUT_OF_SCOPE_CLINICAL 2 |
| Style | kw 35, structured 11, nl 12, planner 8, ambiguous 2 |
| Category | hospital 26, treatment 19, doctor 9, accommodation 9, visa 5 |
| Split | dev 21, held_out 47 (rule: sha256(query_id)[0] < '5' -> dev) |
| Relevance | binary, judged against the text the tool indexes (name + flattened data values) |
| Authorship | **AI-authored** by the evaluator on 2026-12-02; NOT human-reviewed; NOT domain-reviewed |

Limitations: the KB records are largely mock / extracted data, so the set measures retrieval over them and validates
nothing about real hospitals. Query text is modelled on the tool schema, not taken from live planner logs (never
logged). Conflicting-evidence queries are absent because the runtime KB holds no conflict records (none carry
`conflict_warning`); conflict handling stays measured only on the benchmark corpus and in the live L-B sample.
Small cells: ambiguous n=2, planner n=8.

Separation: the split is fixed before any result. No parameter was tuned in this cycle, so dev and held-out are
reported side by side; the primary endpoint uses held-out only. A later tuning step must use dev only.

**Verdict: PASS WITH LIMITATIONS** (fit for internal offline comparison; not for external claims).
