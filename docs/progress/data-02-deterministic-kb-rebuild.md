# DATA-02 / GAP-KB-3 / DATA-05 / DATA-06: deterministic knowledge-base rebuild

Owner decision 2026-11-18: DATA-02 / GAP-KB-3 **IMPLEMENT**. Branch `overhaul/2026-11`, base `045948d`,
uncommitted (D-6). Preservation backup before this work: `backup/gowellmy-preserve-20261118-1358`
(includes the knowledge base, sha256 `0784932f…`; restore-tested).

**Status: IMPLEMENTED AND TESTED OFFLINE; REBUILT DATABASE STAGED, NOT ACTIVATED.** The active
`ai_service/src/db/medical_knowledge.db` is unchanged (`0784932f…`). Activation is blocked on two owner
decisions (§6). Not owner-accepted.

## 1. Root cause (confirmed in source)
`ai_service/rag_setup.py` `process_item` sends every curated seed record (hospital, doctor, treatment,
accommodation, visa) as text through the LLM curator, registrar and validator (`ingest_document`), with
`source_url` hard-coded to `internal://seed_file`, and stores the registrar's rewrite. The registrar
prompt says "Ensure the `last_updated` field reflects today's date". Result (audit 2026-11-18): fields
renamed or dropped (hospital `source_url` 8/8, `medical_professionalism` 8/8), 16/33 records with
model-written "appears current" claims, dates with no source, one visa date contradicting its seed.
Airport and metadata rows take a separate, model-free path and are not part of this rebuild.

## 2. Ingestion contract (`ai_service/kb_rebuild.py`, standard library only, no model)
1. `data` = the seed record exactly as written; accommodations add the `country`/`city` of their seed
   group. Ids, names and nested structures kept. Nothing invented, renamed or defaulted.
2. `last_updated` (column and JSON) = the seed's own `last_updated` (visa rules only), else `NULL`. No
   build or ingestion time is ever stored as a date.
3. Provenance: `source` = the seed file; `source_url` = a real `http(s)` URL from the seed
   (`source_url`, or a visa `official_source`), else `null`; `source_title`, `source_published_date`,
   `retrieved_date`, `timestamp`, `verified_date` = `null` (no source states them);
   `verification_status` = `recorded_unverified` with a source URL, `unknown` without; never `verified`;
   `is_mock_data` = false (no evidence these are synthetic); `ingestion` = method, seed file, seed sha256.
   No confidence or authority score is written (the lookup now reports them as unknown, §5).
4. DATA-05: `claims.unsupported_fields` lists unsourced real-world claims present in the record:
   doctors (name, specialty, education, experience, bio, rating, review count, affiliations, languages),
   treatment prices, stay and recovery, accommodation prices, accessibility, contact and booking claims.
5. Duplicate ids within the seeds, or a curated id that clashes with a copied row, stop the rebuild
   before anything is written. The output path must not exist (never overwrites).
6. Visa date contradiction: the seed file wins (`visa_rules.json` gives 2026-02-24 for all five). The
   previous database's `2024-05-23` for `indonesian_malaysia_medical` was registrar output with no
   source; it is recorded in the fidelity report (`last_updated.previous_db`) and not carried over.
7. Airport (6,632) and metadata (2) rows are copied unchanged from the source database.

Smallest compatible schema change: none to the table. The JSON gains `provenance.verification_status`,
`provenance.ingestion`, the `null` provenance fields above, and `claims.unsupported_fields`; readers
ignore unknown keys (`extra="ignore"`).

## 3. Staged rebuild (2026-11-18)
Command (from a copy of the active database; output outside the repository):
```
python -m ai_service.kb_rebuild --source-db "<staging>/source-copy-medical_knowledge.db" \
  --out "<staging>/medical_knowledge.deterministic.db" --report "<staging>/fidelity-report.json"
```
Staging folder: `E:/Utar/Degree/Y3/FYP/FYP 2/kb-staging/deterministic-20261118/`. Exit 0.

| Check | Result |
|---|---|
| Curated records / copied rows | 33 / 6,634; rows by category identical to the active database (accommodation 8, airport 6,632, doctor 7, hospital 8, metadata 2, treatment 5, visa 5) |
| Field-level fidelity (373 seed fields across 33 records) | 0 mismatches, 0 unexpected fields, 33/33 names equal, no id missing or added |
| Hospital `source_url` | 8/8 restored (real hospital sites); `medical_professionalism` 8/8 restored |
| Verification status | hospitals 8 `recorded_unverified`; visa 4 `recorded_unverified`, 1 `unknown` (`official_source` "N/A"); doctors 7, treatments 5, accommodations 8 `unknown` |
| Dates | 28 hospital/doctor/treatment/accommodation records: `NULL` (registrar dates dropped); visa 5: 2026-02-24 |
| Model freshness text | none in any curated record |
| Rebuilt database sha256 | `0acc8ef5f80833c7…` (two rebuilds from the same inputs give identical rows and file hash: test) |

## 4. Lookup evaluation (same 30-case dataset, same runner; tool and catalogue never pooled)
Runner change: `--db` option (evaluates a copy of any database), `db_sha256` in the output, a new
`provenance_date_faithful` metric (reported date equals the stored date, where unknown reported as
unknown also counts), and an explicit connection close (a Windows file-lock bug found by the new test).
The original metrics are unchanged.

| Metric | Tool: accepted 18 Nov | Tool: rebuilt | Catalogue: accepted | Catalogue: rebuilt |
|---|---|---|---|---|
| Top-1 | 20/21 | 20/21 | 16/19 | 16/19 |
| Recall@3 / MRR | 0.952 / 0.952 | 0.952 / 0.952 | 0.842 / 0.842 | 0.842 / 0.842 |
| Abstention | 6/6 | 6/6 | 6/6 | 6/6 |
| Ambiguity-safe | 3/3 | 3/3 | 3/3 | 3/3 |
| Source named | 29/29 | 29/29 | 16/16 | 16/16 |
| Date equals stored date (known dates only) | 29/29 | **1/29** | 16/16 | **0/16** |
| Date faithful (new) | 29/29 (active) | 29/29 | 16/16 (active) | 16/16 |

All 58 returned id lists are identical. The only drop is the original date metric, and it is expected:
the rebuilt records honestly have no date except the visa rule in the dataset, so the metric (which only
counts known dates) falls; the faithfulness metric stays at 100%. No case was removed or changed
(dataset sha256 `26179563…`). Results: `kb-staging/deterministic-20261118/eval-active.json`,
`eval-deterministic.json`.

## 5. DATA-06: status survives from retrieval to the final plan
Trace: tool result → tool message (stringified) → planner → `MedicalPlanOption` → `stamp_catalogue_match`
(code) → state → interrupt card → `FinalProposal.medical_plan` → frontend `medicalSources` label.
Lost before: the tool exposed only the date status; unknown scores were reported as 1.0; the
system-owned `catalogue_match` had no status.

Changes (KB types only; generated frontend contract unchanged because `catalogue_match` is excluded from
it):
- `models/common.py` `RecordProvenance`: `confidence_score` / `authority_score` default `None` (stored
  value kept as stored), `verification_status` default `unknown`.
- `tools/medical_knowledge_base_tool.py`: `verification_status()` reads the stored status (vocabulary
  verified / recorded_unverified / unknown / synthetic; anything else → unknown; mock data with no
  status → synthetic; never upgraded); each result gains `_verification_status`,
  `_verification_note`, `_unsupported_fields`; scores are no longer defaulted to 1.0.
- `models/medical.py` `CatalogueRef.verification_status` (default `unknown`, so plans saved before load
  as unknown); `tools/medical_catalogue.py` stamps it from the record.

Not changed (would alter the planner contract; for owner review): the planner's own `provenance` on each
option is model output and is kept (demo labels depend on its `is_mock_data`); free planner text
(descriptions, hospital details) is not checked claim by claim. The frontend already labels catalogue
matches "seed data, not a live record; other details are not from this record" and does not display the
new status.

## 6. Activation is blocked: owner decisions needed
Running the full backend suite with the rebuilt database as the active one (in a scratch restore of the
backup, not this repository): 1,751 passed, 9 skipped, **1 failed**:
`test_gap_kb1_record_dates.py::test_every_dataset_result_carries_its_own_stored_date`. That accepted
GAP-KB-1 test assumes every dataset result has a recorded date (29 `recorded_unverified`), which is true
of the registrar database and false of the seed-faithful one.

A second, silent consequence: the E-2 budget tool's seed range (`calculate_budget_tool._treatment_seed`,
`_SEED_FIELDS = ("cost_estimate_usd", "estimated_market_cost_range_usd")`) reads field names that only the
registrar wrote. Today it finds a range for 3 of 5 treatments (dates from the registrar column); with the
rebuilt database it finds none, because the seed names the fields
`estimated_market_cost_range_usd_min` / `_max`. No E-2 test fails (they use fixture databases), but the
runtime behaviour of accepted E-2 would change.

Decisions:
1. GAP-KB-1 test: amend the data-coupled assertion to "date faithful" (stored or unknown), keeping every
   other assertion; or keep the registrar database active.
2. E-2 seed ranges: (a) read the seed's `_min`/`_max` fields in `_treatment_seed` (E-2 code change; all
   5 treatments get a USD range with an unknown date), or (b) accept that no seed range is shown, or
   (c) keep the registrar database.

## 7. Activation and rollback (not executed)
Activation, after the decisions: (1) confirm the active hash `0784932f…` and the backup copy in
`backup/gowellmy-preserve-20261118-1358/ignored-data/`; (2) copy the staged database over
`ai_service/src/db/medical_knowledge.db`; (3) check its hash `0acc8ef5…`; (4) rerun the KB evaluation
and the full suite. Rollback: copy the backup database back and check `0784932f…`.

## 8. Tests
- `test_data02_deterministic_kb.py` (18): fidelity, nested hospital fields and URLs, no placeholder URL
  and no invented provenance, no model freshness text, unknown dates, the visa contradiction, no build
  time stored, DATA-05 classification, identical repeated rebuilds, never overwrite, duplicate id and
  clash stop the rebuild, copied rows unchanged, no entity lost against the real database (copy), no
  model or network import, the lookup tool and catalogue on rebuilt data, the 30-case dataset returns
  the same ids.
- `test_data06_provenance_status.py` (14, scripted agents): status reported, never upgraded, old
  records unknown, synthetic never verified, planner provenance cannot change the stamp, status
  reaches the final plan, old saved plans load as unknown.
