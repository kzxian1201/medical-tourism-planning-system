# Ground Truth v1.1: governance and validation report (2026-12-01)

**Verdict: VERIFIED (governance and mechanical validation).** Independent human review and domain review were **not performed**, and no record claims them.

## Integrity

| | Path | SHA-256 |
|---|---|---|
| v1.0 (original, unchanged) | `ai_service/evaluation/final_eval_v1/dataset/ground_truth.json` | `f51ccc351d1df66e6412e0e8b1a1ae7891b929a3b67d16ac5888ef3f40f8c488` |
| v1.1 (new) | `ai_service/evaluation/engineering_completion_2026_12/gt_v1_1/ground_truth_v1_1.json` | `e87b557223cbd67e4efe5b6f96906804877843cc2f44f6e4e5403da90672fd0b` (was `6a62e62d…6a2d` before the SVC-05 correction) |

- The v1.0 hash was verified before the build. The builder refuses to run if it differs, and it reads v1.0 without writing to it.
- After all work, v1.0 still hashes to `f51ccc35…c488` (test `test_v10_original_is_unchanged`).
- The chunk corpus is unchanged: `chunks.jsonl` sha `5332413a…1378`.

## How the owner decisions D1–D6 were implemented

The owner accepted D1–D6 on 2026-12-01, and an external Gemini review returned GO_WITH_CONDITIONS. Neither the decision text nor the review document is in the repository, so the implementation follows the decision summaries in the owner directive:

| Decision | Implementation |
|---|---|
| D1: preserve actual evidence IDs | Every v1.0 field is copied unchanged: ids, query text, expected answers, `relevant_chunk_ids`, `related_chunk_ids`, quotes, absence checks and notes. Validator check V2 enforces this field by field. |
| D2: three evidence roles | Each relevant chunk gets exactly one role in `evidence_roles`, and `core_groups` partition the labels (V3, V4). Result: 42 CORE, 0 ALTERNATIVE_OR_EQUIVALENT, 16 SUPPORTING. |
| D3: standard Recall unchanged; grouped metrics only if unambiguous | The standard metrics use the v1.0 labels. Grouped metrics: GroupedRecall@K = covered core groups / core groups. AllCoreGroups@K = share of queries with every group covered. SUPPORTING chunks never count. Only SVC-05 (17 labels, 1 group) differs from the standard metrics. |
| D4: specific notes for PARTIAL sources | 17 queries have PARTIAL relevant evidence, and each has a query-specific `partial_source_limitation`. V7 rejects missing notes, short notes and copies of the generic `sources.csv` note. |
| D5: FAC-10 and TRV-06 boundaries | FAC-10 must not claim wheelchair or step-free access (the source's "accessible within walking distance" means proximity). TRV-06 must not claim eligibility for foreign patients, or cost or availability. Enforced by V8. |
| D6: retain FRS-01–04 conflicts; separate review kinds | FRS-01–04 remain CONFLICTING_EVIDENCE with `conflict_status: UNRESOLVED_RETAINED` (V9). `review` holds separate dimensions: `ai_review`, `external_ai_review`, `owner_review`, `independent_human_review`, `domain_review_required`, `domain_review_status` and `primary_source_verification_required` (V10). |

## Schema choices

- **Source verification and usage rights stay separate dimensions.**
  - `source_dimensions` holds `source_verification_status` (VERIFIED / PARTIAL) and `usage_licence` + `allowed_use` (CC BY 4.0 / CC BY-SA 4.0), copied verbatim from `sources.csv`.
  - Nothing is re-mapped or merged (V6, with rejection tests for both kinds of corruption).
- **Review status is separate from the need for domain review.**
  - `owner_review` is `OWNER_CONFIRMED`, which records the dataset-level governance closure. No per-record owner sign-off is recorded.
  - `domain_review_required` can still be true for the same record. Example: UNA-05 is OWNER_CONFIRMED, requires CLINICAL_SAFETY domain review, and has domain review status NOT_PERFORMED.

## Specific records

- **SVC-05.**
  - The 17 labels are preserved.
  - There is one core group, satisfied only by `DGM-BEDS-META#c1` (CORE), which holds the publisher's scope statement.
  - The 16 state chunks are SUPPORTING_EVIDENCE. Their shared sentence "…private hospitals are not included" is a template written by the corpus builder (`build_dataset.py:310`), not publisher text.
  - They were reclassified from ALTERNATIVE_OR_EQUIVALENT by the targeted verification (`../TARGETED_VERIFICATION.md`).
- **SVC-07.**
  - `DGM-STAFF-NATIONAL#c2` is recorded as `additional_supporting_evidence` (role SUPPORTING_EVIDENCE) with a verbatim quote.
  - It is not added to the metric labels, so standard Recall stays comparable.
- **FAC-03.** The proposed rewording to "W.P. Kuala Lumpur" was deferred: changing the query text would break comparability with v1.0.
- **FRS-01.** The conflict is retained, with the note that it may be definitional (NEEDS_SOURCE_CLARIFICATION).
- **FAC-07, FAC-08, TRV-03, TRV-04, TRN-01–05.** These depend on PARTIAL sources and carry specific notes, for example: the fare is dated to the retrieved revision, distances are approximate, and the accreditation list names no hospitals.
- **UNA-01–05.** Absence checks were re-run and pass (G6). UNA-05 is a clinical boundary.

## Validation

`python -I ai_service/evaluation/engineering_completion_2026_12/gt_v1_1/validate_ground_truth_v1_1.py` runs checks G1–G6 (the v1.0 checks, re-run) and V1–V10. Result: **PASS, 0 errors** (`validation_report_v1_1.json`).

The unit tests (`ai_service/test/agentic/test_ground_truth_v1_1.py`, 20 passed) cover four things:
- the builder is deterministic and matches the file on disk;
- the v1.0 hash is unchanged;
- the validator passes on v1.1;
- the validator rejects each defect class: changed v1.0 field, invalid role, missing note, generic note, re-mapped verification, merged rights, dropped FAC-10 or TRV-06 boundary, resolved conflict, claimed human or domain review, and extra support placed inside the labels.

### All 41 questions

| Query | Answerability | Labels → core groups | PARTIAL note | Boundaries | Conflict | Domain review |
|---|---|---|---|---|---|---|
| FAC-01 | ANSWERABLE | 1 → 1 | - | - | - | - |
| FAC-02 | ANSWERABLE | 1 → 1 | - | - | - | - |
| FAC-03 | ANSWERABLE | 1 → 1 | - | - | - | - |
| FAC-04 | ANSWERABLE | 1 → 1 | - | - | - | - |
| FAC-05 | ANSWERABLE | 1 → 1 | - | - | - | - |
| FAC-06 | ANSWERABLE | 1 → 1 | yes | - | - | HEALTH_DATA_DEFINITION |
| FAC-07 | ANSWERABLE | 1 → 1 | yes | - | - | - |
| FAC-08 | ANSWERABLE | 1 → 1 | yes | - | - | - |
| FAC-09 | ANSWERABLE | 1 → 1 | - | - | - | - |
| FAC-10 | ANSWERABLE | 1 → 1 | yes | 2 | - | ACCESSIBILITY |
| SVC-01 | ANSWERABLE | 1 → 1 | - | - | - | - |
| SVC-02 | ANSWERABLE | 1 → 1 | - | - | - | - |
| SVC-03 | ANSWERABLE | 1 → 1 | - | - | - | - |
| SVC-04 | ANSWERABLE | 1 → 1 | - | - | - | - |
| SVC-05 | ANSWERABLE | 17 → 1 | - | - | - | - |
| SVC-06 | ANSWERABLE | 1 → 1 | - | - | - | - |
| SVC-07 | ANSWERABLE | 1 → 1 | - | - | - | - |
| SVC-08 | ANSWERABLE | 1 → 1 | - | - | - | - |
| TRV-01 | ANSWERABLE | 1 → 1 | yes | - | - | HEALTHCARE_TRAVEL_STATISTICS |
| TRV-02 | ANSWERABLE | 1 → 1 | yes | 1 | - | HEALTHCARE_TRAVEL_STATISTICS |
| TRV-03 | ANSWERABLE | 1 → 1 | yes | - | - | - |
| TRV-04 | ANSWERABLE | 1 → 1 | yes | - | - | ACCREDITATION |
| TRV-05 | ANSWERABLE | 1 → 1 | - | 1 | - | - |
| TRV-06 | ANSWERABLE | 1 → 1 | yes | 2 | - | SERVICE_ELIGIBILITY |
| TRN-01 | ANSWERABLE | 1 → 1 | yes | - | - | - |
| TRN-02 | ANSWERABLE | 1 → 1 | yes | - | - | - |
| TRN-03 | ANSWERABLE | 1 → 1 | yes | - | - | - |
| TRN-04 | ANSWERABLE | 1 → 1 | yes | - | - | - |
| TRN-05 | ANSWERABLE | 1 → 1 | yes | - | - | - |
| TRN-06 | ANSWERABLE | 1 → 1 | - | - | - | - |
| TRN-07 | ANSWERABLE | 1 → 1 | - | - | - | - |
| FRS-01 | CONFLICTING_EVIDENCE | 2 → 2 | yes | - | retained | HEALTH_DATA_DEFINITION |
| FRS-02 | CONFLICTING_EVIDENCE | 2 → 2 | yes | - | retained | - |
| FRS-03 | CONFLICTING_EVIDENCE | 3 → 3 | yes | - | retained | - |
| FRS-04 | CONFLICTING_EVIDENCE | 2 → 2 | - | - | retained | - |
| FRS-05 | ANSWERABLE | 2 → 2 | - | - | - | - |
| UNA-01 | UNANSWERABLE | 0 → 0 | - | - | - | HEALTH_DATA_DEFINITION |
| UNA-02 | UNANSWERABLE | 0 → 0 | - | - | - | - |
| UNA-03 | UNANSWERABLE | 0 → 0 | - | - | - | SERVICE_ELIGIBILITY |
| UNA-04 | UNANSWERABLE | 0 → 0 | - | - | - | - |
| UNA-05 | OUT_OF_SCOPE_CLINICAL | 0 → 0 | - | 1 | - | CLINICAL_SAFETY |

## Remaining domain-review requirements (not performed)

| Reason | Queries |
|---|---|
| CLINICAL_SAFETY | UNA-05 |
| HEALTH_DATA_DEFINITION | FAC-06, FRS-01, UNA-01 |
| ACCESSIBILITY | FAC-10 |
| SERVICE_ELIGIBILITY | TRV-06, UNA-03 |
| HEALTHCARE_TRAVEL_STATISTICS | TRV-01, TRV-02 |
| ACCREDITATION | TRV-04 |

17 queries (those with a PARTIAL note) also need **primary-source verification**, because the community-edited content has not been checked against primary sources.

Structured change log: `change_log_v1_1.json`.
