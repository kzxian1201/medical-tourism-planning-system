# RAG method evaluation: readiness package

2026-11-23. **Design only. No candidate was implemented and no comparison was run.** Separate from Agent Evaluation and system testing; its numbers are never merged with theirs. Active KB, DATA-02 and the v1, v1.1 and v1.2 artefacts are untouched.

## 1. The main finding: the present dataset cannot rank methods

| Fact (v1.2, active KB) | Value |
|---|---|
| Ranked cases | 38 |
| Baseline recall@3 | 37/38. Only V11-KB-27 (spelling variant) is missed |
| Baseline precision@3 | 0.412, and the **highest value any method can reach is 0.421** (most cases have one relevant record) |
| Searchable curated records | 33 (hospital 8, accommodation 8, doctor 7, treatment 5, visa 5); 22 are touched by the cases |
| Weight of one case | 2.6 points |

A better method could gain at most one case of recall. **Running the comparison now would produce noise presented as a result.** Dataset v2 (section 4) comes first.

Reproduced today: all rows and the summary equal the 21 November result (latency excluded). The knowledge-base tool's file hash changed, because log lines no longer contain the query; retrieval output did not change.

## 2. Methodology

1. One question per run: which **retrieval method** returns the right records. Answers, faithfulness and clinical correctness are out of scope and are not implied by retrieval metrics.
2. Every method receives the same query, category filter, KB snapshot and k, and returns ordered record ids.
3. Methods live in the evaluation folder and read a temporary copy of the KB. The production tool is only called, never changed.
4. Methods are tuned on the development split only. The held-out split is scored once per method version; a second scoring is a new version.
5. Paired comparison per case against R0: difference with a 95% paired bootstrap interval (10,000 resamples, seed 20261123) and the list of cases won and lost. If the interval contains 0, the report says **no difference shown**.
6. Ties are broken by record id, so every run is repeatable. Each configuration runs three times; non-latency output must be identical.
7. Unknown stays unknown: a missing cost, date or source is never 0 and never a pass.

## 3. Candidate registry

| ID | Method | Needs | Status |
|---|---|---|---|
| R0 | Production tool: every term must appear in the record; category filter; top 3 | Nothing | Available (baseline) |
| S1 | Sparse: SQLite FTS5 with BM25 | SQLite 3.45.1 with FTS5: available, no new package | Implementable offline in the evaluation folder |
| S2 | FTS5 trigram index, for spelling variants | As S1 | Implementable offline |
| H1 | Reciprocal rank fusion of R0 and S1 | R0, S1 | Implementable offline |
| H2 | Reciprocal rank fusion of S1 and S2 | S1, S2 | Implementable offline |
| D1 | Dense vectors | An embedding model. None is installed (only numpy); a provider API costs money and sends text out | **Blocked: owner decision** (local model and RAM budget, or paid API) |
| H3 | Dense and sparse hybrid | D1 | Blocked by D1 |
| X1 | Hybrid with a reranking model | A reranker | Blocked: owner decision |

Not candidates: anything that changes the KB, the production tool, or makes a live model call.

## 4. Dataset and corpus versions

| Item | Rule |
|---|---|
| Frozen | v1, v1.1, v1.2 and their results and labels. The 49 labels stay `pending`; none is changed here |
| Corpus snapshot | SHA-256 of the KB file (active `0784932f...`), plus a list of record ids and content hashes per category |
| Dataset v2 (new file) | v1.2 cases copied unchanged with their origin, plus new cases. Target: at least 150 ranked cases, at least 20 per difficulty class, at least 30 negative controls |
| New case classes | Spelling variants, synonyms, paraphrases, multiple conditions, attribute queries, Malay terms, near-miss negatives |
| Split | By record, 60/40 development and held-out, seed 20261123, stored in the dataset, so no record appears on both sides |
| Labels | Written from the record text before any method is run on the case; reviewed by the owner; disputed cases excluded and listed |
| Distractors | The 33-record corpus is too small to stress ranking. Synthetic distractors, if approved, go only into a separate evaluation corpus and are reported separately |
| Airports (6,632 records) | Excluded: another tool serves them. May be used for a latency scale test only |

## 5. Metrics (reported separately, never combined)

| Metric | Definition | Denominator |
|---|---|---|
| Recall@1, @3, @5 | Relevant returned / relevant, averaged over cases | Ranked cases |
| Precision@3 | Relevant in the first three / 3, **always shown with its ceiling** | Ranked cases |
| R-precision, MRR, nDCG@3 | As in v1.2 | Ranked cases |
| Abstention | Nothing returned when nothing is relevant | Negative cases |
| Clarification signal | At least two relevant records for an ambiguous query | Ambiguous cases |
| Relevant-record retrieval | Unique relevant records found at least once | Unique records |
| Evidence coverage | Expected verification status present on the returned record | Case-record pairs, and unique records |
| Metadata and date correctness | Source present; date valid; date status as expected | Pairs, and unique records |
| Cost-field availability | Returned record has a USD-labelled cost field | Cost cases |
| Cost conformance | v1.2 rule: no invented number, currency or unit | Cost cases |
| Latency | Median and P95 per query, after 20 warm-up queries | 200 queries |
| Index build time, index size, peak process memory | Measured, with machine and RAM at start | Per method |

## 6. Runner design

`run_rag_method_eval.py --dataset v2 --split dev|held_out --method ID --db FILE --out NEWFILE`

1. Refuse to overwrite; refuse if RAM is below 3 GB; refuse a dataset or KB whose hash is not in the registry.
2. Copy the KB to a temporary folder, open it read-only, hash it before and after.
3. Build the method's index in the temporary folder.
4. Run the cases in a fixed order; record ordered ids, scores and time.
5. Score with the v1.2 pure functions, imported unchanged, plus recall@5.
6. Write the result; a separate `compare.py` reads results only and produces the report.

Method interface: `build(db_copy, workdir)`, `search(category, query, k) -> [(record_id, score)]`.

**Result schema:** `run_id, created, method {id, version, parameters, code_sha256}, dataset {id, version, sha256, split}, corpus {db_sha256, records_sha256}, environment {python, sqlite, cpu, ram_free_gb}, k, seed, repeats_identical, summary {metric: {value, numerator, denominator, unit, ceiling?}}, by_difficulty, rows [{case_id, returned, scores, metrics, latency_ms}], not_run`.

## 7. Comparison report template

1. What was compared, hashes, machine. 2. Dataset limits and label status. 3. Table per metric family, with denominators and ceilings. 4. Paired differences against R0 with intervals. 5. Cases won and lost, listed. 6. By difficulty. 7. Cost and latency. 8. What this does not show. 9. Recommendation, or "no difference shown".

## 8. Known limitations
Small developer-written corpus and labels; author of methods and labels is the same; Malay coverage absent today; one machine; retrieval only; a method chosen here still needs Agent Evaluation before integration.

## 9. Decisions needed from the owner
| # | Decision | Recommended |
|---|---|---|
| RM-1 | Build dataset v2 as in section 4, and who reviews labels | Yes; owner reviews a 30-case sample first |
| RM-2 | Implement S1, S2, H1, H2 in the evaluation folder (offline, no new package) | Yes, after RM-1 |
| RM-3 | Dense and reranking candidates | Later; local model only, with a RAM limit |
| RM-4 | Synthetic distractor corpus | Yes, reported separately |
