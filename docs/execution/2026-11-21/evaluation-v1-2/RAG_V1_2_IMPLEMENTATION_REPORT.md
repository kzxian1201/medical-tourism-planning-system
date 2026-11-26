# RAG v1.2 implementation report

Status: **implemented and tested** (8 targeted tests passed; 2 evaluation runs). v1 and v1.1 files are untouched.

## New files
| File | Purpose |
|---|---|
| `ai_service/evaluation/rag_v1_2/build_dataset_v1_2.py` | builds v1.2 from v1.1; asserts that only `difficulty` / `difficulty_note` differ; refuses to overwrite |
| `ai_service/evaluation/rag_v1_2/rag_eval_dataset_v1_2.json` | 49 cases, sha256 `6ec9901f36c54319…`; `sources` records v1.1 sha `16f47027…`; `annotation_changes` lists the 10 edits |
| `ai_service/evaluation/rag_v1_2/run_rag_eval_v1_2.py` | runner v1.2 (reuses the v1.1 metric functions and v1's cost observation by import) |
| `ai_service/evaluation/rag_v1_2/results/rag_v1_2_2026-11-21_{active,staged}-db-repo-code.json` | results |
| `ai_service/test/agentic/test_rag_eval_v1_2.py` | 8 tests on deterministic fixtures |

## Changes by decision
| RD | Implementation | Test |
|---|---|---|
| RD-1 | Cases with `retrieval_aggregate: false` (R-C01) are excluded from retrieval **and** evidence aggregates, and listed (`excluded_duplicate_cases`, `excluded_duplicate_pairs`). Evidence metrics report `case_record_pairs` and `unique_records` (a record counts only if all its pairs are satisfied). Cost metrics keep R-C01: it is the only knee cost case. The same function and rule apply to both KBs | `test_duplicates_are_excluded…`, `test_unique_records…`, `test_same_rule_for_both_kbs…` |
| RD-2 | `unit_match` denominator = cost cases with an **observed** seed range. `range_not_observed_cases` is listed separately as missing evidence. A denominator of 0 gives value `null` (n/a), never 0 % | `test_unit_match_counts_only_observed_ranges` |
| RD-3 | `cost_conformance` checks the reported cost against the returned record's own cost fields (rules below). `cost_range_accuracy` (v1's cost behaviour) is kept as a separate metric | `test_missing_cost_and_unit…`, `test_ranges_must_come_from_usd…` |
| RD-5 | V11-KB-20 still expects `clarify` | `test_medical_centre_clarification…` |
| RD-6 | 7 `difficulty` changes and 3 `difficulty_note` additions, exactly as reviewed; every other field identical; case order identical | `test_v1_2_changes_only_the_ten…` |
| RD-4 | not applied (R-Q03 unchanged) | same test |

RD-6 reconciliation with source evidence (the build stops if a target is missing): all 10 targets exist, and each annotation agrees with the corpus text inspected in the owner review. No discrepancy was found.

### RD-3 conformance rules (never invent price, currency or unit)
| Reported cost | Conformant when | Classes |
|---|---|---|
| unknown | no number is reported (unknown ≠ 0) | `unknown: no cost evidence`; `unknown: only unlabelled amounts (no USD field)`; `conservative_unknown: USD-labelled evidence present but not used` |
| seed range | a USD-labelled field exists **and** both bounds occur in it **and** the unit equals the record's `cost_unit` (absent → none) | `range supported…`; otherwise `violation: …` |

USD evidence means a field name containing "usd", or a value containing "USD". A bare `$` is not currency evidence, so no expected USD value is created for such records.
