# Ground-truth review (final_eval_v1, 41 questions), 2026-12-01

**Status.** AI review only. **Human review: PENDING**. No row is HUMAN_CONFIRMED, and the dataset was **not changed**: the `ground_truth.json` sha256 is still `f51ccc35…c488`, equal to the freeze record.

**Files.**
- `ground_truth/ground_truth_review_recommendations.csv`: one row per question. It holds the original answer, the labels, the sources, the automated findings, the AI verdict, the proposed correction and the confidence, plus blank human columns: reviewer, date, HUMAN_CONFIRMED / HUMAN_REJECTED, and comments.
- `ground_truth/ground_truth_review_summary.json`
- Builder: `ground_truth/build_review.py` (read-only on the dataset).

The user-provided review sheet mentioned in the directive was not found in the repository. The only copy available is `final_eval_v1/dataset/ground_truth_review_sheet.csv`, and its reviewer fields are empty.

## Automated validation (all 41)

| Check | Result |
|---|---|
| Question count / duplicate ids / empty query or answer | 41 / 0 / 0 |
| Unknown chunk ids | 0 |
| Every evidence quote occurs verbatim in its chunk | 41/41 |
| Every relevant chunk is backed by a quote | 41/41 |
| Unanswerable questions (UNA-01..05) have no relevant chunks, and their answer strings occur nowhere in the corpus | 5/5 |
| A5: evidence quote found in an *unlabelled* chunk | 0 |
| A5: expected-answer figure found in an unlabelled chunk | 4 hits (SVC-08, TRV-01, TRN-06, FRS-04). All 4 were reviewed and are coincidental number matches (for example "1,000" from "per 1,000 people"), not missing labels |

## AI review findings and proposed corrections

The original labels are kept unchanged; each proposal below needs a reviewer's decision.

| Query | Verdict | Issue | Proposed correction | Confidence |
|---|---|---|---|---|
| SVC-05 | SUPPORTED, labels possibly incomplete | All 17 labelled chunks support "public sector only". The two national chunks also say "public sector" but are unlabelled (they support it only by implication). The 17-chunk set limits plain Recall@3 to at most 3/17 | Keep the 17 explicit chunks, **or** reduce to the 2 defining chunks. Reviewer decision | MEDIUM |
| SVC-07 | SUPPORTED, labels possibly incomplete | `DGM-STAFF-NATIONAL#c2` shows 2022 as the last year (implicitly) | Optionally add it as relevant | MEDIUM |
| FRS-01 | NEEDS_SOURCE_CLARIFICATION | HKL's 2,300 beds vs 1,706 MOH-hospital beds in the territory may be a difference of definition rather than a true conflict (HKL beds may be counted as special institutions) | Keep as CONFLICTING_EVIDENCE, and accept answers that call it a possible definitional difference | MEDIUM |
| FAC-03 | SUPPORTED | "Kuala Lumpur" is read as W.P. Kuala Lumpur | Optionally reword the question | HIGH |

The other 37 are **SUPPORTED** at HIGH confidence. Notes are recorded where relevant:
- FAC-09: the difference is derived arithmetic.
- TRV-01: the data is from 2008–2011.
- TRN-02: the fare may be volatile.
- TRN-04: the relevant chunk is mixed with accident text.

**Special groups.**
- **UNA-01..05:** genuinely unanswerable from the corpus. UNA-05 is clinical and out of scope; it is now declined by the AG-11 gate.
- **FRS group:** FRS-02, -03 and -04 are genuine inconsistencies in the corpus. FRS-05 is correctly ANSWERABLE.

## Reviewer decisions required

1. Confirm or reject each of the 41 rows: fill `human_decision`, `reviewer` and `review_date`.
2. Decide SVC-05 (17 vs 2 labels), SVC-07 (add a label?) and FRS-01 (conflict vs definitional difference).
3. Until then, every metric that depends on these labels stays "author labels, machine-checked, human review pending".
