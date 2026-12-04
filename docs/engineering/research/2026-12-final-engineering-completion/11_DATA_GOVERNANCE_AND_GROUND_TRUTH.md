# 11 — Data governance, ground truth and evidence boundaries (2026-12-04)

**Evidence class:**
- STATIC_INSPECTION: a read-only scan of the runtime knowledge base `ai_service/src/db/medical_knowledge.db`.
- UNIT_TEST and INTEGRATION_TEST: `test_data_governance_exclusion.py`, run in the full suite today.

Nothing was relabelled, rewritten, scraped or added.

## 1. Runtime boundaries (re-verified today)

| Boundary | Check | Result |
|---|---|---|
| Prohibited sources not used | Scan: records naming KPJ: `hosp_my_joh_02` (the hospital), `doc_joh_02` (a doctor), `acc_my_joh_02` (a hotel listing "KPJ Puteri Specialist" as a nearby landmark) | The hospital record is excluded by id and by provider word. The doctor is excluded (whole category). The hotel record is returned, but the landmark string is **redacted** by `data_governance.redact` before it leaves the tool. Tests: `test_real_kb_kpj_record_never_returned` (all strategies), `test_prohibited_name_query_is_unresolved_not_substituted` |
| Personal data of unknown origin | `doctor` category (7 records) | Withheld under every strategy (`test_real_kb_doctor_names_never_returned`) |
| Restricted sources | Three seed hospital records name Gleneagles (Medini Johor, Kuala Lumpur, Penang) | **Not excluded; not approved either.** Their origin is the project seed. The provenance matrix records the original publisher as UNKNOWN and rights as **RIGHTS_NOT_ESTABLISHED**. Gleneagles *websites* are classed **RESTRICTED** for collection. The records are returned as **unverified planning context** (`verification_status = unknown`), never as verified facts. **This is an open governance item for the owner.** Withholding them, as was done for KPJ, would be a policy decision, not made by this sprint |
| Evaluation-only data not mixed into runtime | Runtime KB scan for `eval_corpus` category and `DGM-*` / `WIKI-*` ids | **0 records.** The evaluation corpus lives only under `ai_service/evaluation/final_eval_v1/dataset/` |
| Source metadata intact | Each returned record carries provenance (source, URL, timestamp, confidence, `is_mock_data`) | Present on every record. Stored source labels: "Local Static Cache" 6,634 (airports and others), "System Seed Data" 23, "GoCare Curated Seed Data" 10. All are project-internal labels, none is a primary publisher |
| AI-generated text not labelled verified | Hospital records were LLM-rewritten by the curator (provenance matrix) | No record has a stored verification status. The tool reports `unknown` (`test_real_kb_no_record_presented_as_verified`) |
| Unknown facts stay unknown | Unknown date → `None`; unpriced → unpriced | Tests: AG-03, invariant `unknown_cost_not_zero` |
| Unknown prices not zero | Pricing registry ignores zero and invalid prices; CostGuard and the budget gate treat unpriced as unknown | `test_14_*`, budget-gate suites |
| Provider availability never fabricated | No availability field is invented; planner text that disagrees with the knowledge base is a conflict | `test_kb_record_beats_the_planner_text_and_a_disagreement_is_a_conflict` |
| Missing recovery evidence → incomplete | | AG-06, `test_E2E_02_*` |

**Known seed-data weakness (unchanged):** every record has `is_mock_data: false`, although the source is seed data of unknown origin. The tool's `unknown` label is therefore the correct reading. `is_mock_data` must not be read as "real and verified".

## 2. Datasets

| Dataset | Origin | Licence / permission | Intended use | Runtime or evaluation | Annotation provenance | Known limitations |
|---|---|---|---|---|---|---|
| Runtime KB (`medical_knowledge.db`, 6,667 records: 6,632 airports, 8 hospitals, 8 accommodation, 7 doctors (withheld), 5 visa, 5 treatment, 2 metadata) | Project seed files; hospitals LLM-rewritten by the curator | **RIGHTS_NOT_ESTABLISHED**; KPJ **PROHIBITED** (excluded); Gleneagles **RESTRICTED** websites (records kept as unverified) | Planning context | **Runtime** | None (no field independently evidenced) | Cannot support any claim about a real provider's services, prices or availability |
| `final_eval_v1` corpus (101 chunks, 43 documents) | data.gov.my (MOH datasets), Wikipedia, World Bank | 32 CC BY 4.0, 11 CC BY-SA 4.0; attribution recorded in `sources.csv` | Retrieval-method evaluation | **Evaluation only** | — | No clinical or private-provider content |
| `final_eval_v1` ground truth (41 queries) | Author-written on 2026-12-01, frozen (sha recorded) | Project-owned | Retrieval labels | Evaluation only | **Author, not independently reviewed** (review sheet prepared: `ground_truth_review_sheet.csv`) | Binary labels; 36 answerable; one 17-chunk set |
| `judge_validation_v2.json` (14 cases) | Author-written, **synthetic** (SYN-* ids) | Project-owned | Judge validation | Evaluation only | Same author as the reference judge | Agreement is a consistency check |
| `independent_eval_v1` (6 cases) | Author-written, synthetic | Project-owned | Independent scorer | Evaluation only | Same author | Same |
| `rag_dataset_v3` (45 queries, 30 source rows) | Provider and government pages, automated read-only GET 2026-11-25 | Mixed: KPJ **PROHIBITED** (INC-01), Gleneagles **RESTRICTED**, others not established | Historical evaluation (gate NOT_READY) | Evaluation only; **not usable as rights-cleared evidence** | AI-run fetch and matching | Origin of the INC-01 classification |
| Agent and system scenarios | Code fixtures (demo scenario, synthetic sessions) | Project-owned | Workflow tests | Evaluation only | Author | Scripted model behaviour |

**Historical source tally** (provenance work of 2026-11-25/26; not re-audited today):
- 30 sources: 9 verified, 16 partial, 5 unverified.
- No rights-approved publisher.
- 135 claims, many not checked.
- No independent reviewer.

None of this was changed by this sprint, and no technical step in it is a rights clearance.
