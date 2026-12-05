# OD-DATA-01: MOH Hospital Beds 2024, final governance closure evidence (2026-12-05)

**Engineering status: TECHNICALLY_READY_FOR_OWNER_DECISION**

This is not a live approval and not a production-readiness declaration. The owner's decision is set out separately at the end of this document.

This document supersedes the first version written earlier on 2026-12-05. The first pass built the controls. The closure pass audited them, found four reproducible defects (D1–D4, section 4), corrected them and re-ran every test.

## 1. Baseline and repository revision

**Repository**
- HEAD `e5bc791` on branch `overhaul/2026-11`, with a dirty working tree.
- All work here is uncommitted.
- Before the first pass, `data_governance.py` and `medical_knowledge_base_tool.py` were clean at HEAD, so `git diff` on those two files shows only this work: +364/−10 lines.

**Candidate before this work**
- 68 records: 4 national and 64 state rows; 17 jurisdictions × 4 hospital types (`all`, `hospital_moh`, `hospital_non_moh`, `special_medical_institution`).
- Policy 2.1 status: `QUARANTINED_PENDING_RIGHTS`, failing only `approval_evidence`.

**Gaps found in the first pass**
- There were no explicit aggregate markers.
- An approved record would have become ordinary provider evidence in every KB reader.
- An approver name was not checked.

## 2. Changed files (working tree; final hashes)

| File | sha256 | Change |
|---|---|---|
| `ai_service/src/agentic/policies/data_governance.py` | `4bdd3f0e…6d69` | Policy 2.2: data contract, aggregate gate check, owner-only aggregate approval, automated-approver rejection, purpose restriction (unknown purpose fails closed), allowlist query gate, attribution helpers. `runtime_disposition` reads the lifecycle only. |
| `ai_service/src/agentic/tools/medical_knowledge_base_tool.py` | `01fafcac…4788` | Adds the `allow_aggregate_statistics=False` factory keyword, purpose-aware filtering, the count-only `excluded_aggregate`, `purpose`, and `_aggregate_context` / `_summary` on permitted results. |
| `ai_service/evaluation/moh_beds_restricted_readiness_2026_12_05/build_restricted_candidate.py` (new) | `0bd54393…6537` | Derived package builder. Reads the earlier package after checking its hash and never writes to it. Includes `kb_payload` for tests only. |
| `…/restricted_candidate_moh_beds_2024.json` (new) | `7b48b5a9…e846` | 68 records, contract complete, approval `{}`. Unchanged by the closure pass. |
| `ai_service/test/agentic/test_moh_beds_restricted_readiness_20261205.py` (new) | `cbb3b81d…6309` | 116 tests. |
| `ai_service/test/agentic/test_live_candidate_20261205.py` (pre-existing, uncommitted) | `3ed973bf…ab51` | Two assertions updated in the first pass (section 10). |
| `…/regression/*.log`, `…/regression/ram_gate.jsonl`, this file | n/a | Evidence. |

**Unchanged**

| Item | sha256 |
|---|---|
| Earlier candidate package | `7026fd0c…e498` |
| Its builder | `248c8eef…d668` |
| Raw CSV | `97cb4cd9…4862` |
| `runtime_record_register.json` | `f2190ff2…be6ff` |

Also unchanged: `PROMOTION_CHECKS`, `REASONS`, `DISPOSITIONS`, the KPJ, Gleneagles and doctor rules, every other reader, the frontend, README and docs.

The live KB `ai_service/src/db/medical_knowledge.db` was checked read-only:
- 6,667 records
- 0 `moh-beds-*` records
- 0 in the `aggregate_statistics` category
- 0 carrying a `data_contract`
- 0 classified as aggregate

## 3. Exact implementation behaviour

1. **Lifecycle.** This part is unchanged. A record reaches LIVE_APPROVED only through `promotion_gate`.
2. **Aggregate records** must also meet two conditions:
   - pass `aggregate_data_contract`, meaning all 12 contract fields are valid;
   - carry approval with `method == "owner_approval"`.
3. **Use restriction.** `exclusion_reason` / `is_excluded` take a `purpose` argument:
   - `PROVIDER_EVIDENCE` is the default for every existing caller. It removes every aggregate record, approved or not.
   - `MACRO_STATISTICS` admits only contract-valid aggregate records.
   - Any other value excludes every record (`unknown_purpose`).
4. **KB tool.** The `aggregate_statistics` category is served only when both of these hold:
   - the tool instance was built with `allow_aggregate_statistics=True`. No runtime component does this.
   - `macro_statistics_query` accepts the query (section 7).

   Otherwise the tool returns PARTIAL with no records read.
5. **Ids are not leaked.** Aggregate records excluded from a provider lookup are reported as a count only; their ids never reach a planner.

## 4. Aggregate detection analysis and defects corrected in the closure pass

`is_aggregate_record(category, provenance)` is true when any one of these holds:
- the category is `aggregate_statistics`;
- the contract **explicitly declares** aggregate data: `record_kind == aggregate_capacity`, or `is_provider_level is False`, or a granularity beginning with `aggregate`;
- the provenance cites one of the two hospital_beds source URLs (the catalogue page or the CSV), via `source_url`, claim-evidence URLs or the promotion origin.

| ID | Defect (reproduced before fixing) | Correction | Regression test |
|---|---|---|---|
| **D1** | The condition `is_provider_level is not True` classified **any** contract lacking that field as aggregate. For example, an ordinary record with `{"record_kind": "provider_profile"}` became "aggregate", which blocked its promotion. A non-mapping contract was simply ignored, and the gate passed. | Aggregate classification now needs an explicit marker. A contract that is present but declares neither aggregate data nor `is_provider_level: True`, or is not a mapping, is **not** classified as aggregate. It is **never promoted** either: the gate fails it with `aggregate_data_contract`. MOH records stay aggregate even with the contract deleted, corrupted or replaced by a provider-level contract, because the source-URL rule still applies. | `test_d1_aggregate_detection_is_explicit…` (7 cases), `test_d1_corrupting_moh_metadata_never_yields_provider_evidence` (4 cases) |
| **D2** | An unknown purpose, for example `"bogus"` or `None`, was treated as provider evidence, so ordinary records were served under it. | Any purpose outside `PURPOSES` gives `unknown_purpose` for every record. | `test_d2_unknown_purposes_exclude_every_record` (5 cases) |
| **D3** | The deny-list-only query gate admitted availability paraphrases and named providers: "how full are Selangor's beds", "is there room for me at Selangor beds", "Prince Court beds", "Sunway beds Selangor", "beds shortage Johor", "beds Selangor 2026". | Allowlist gate (section 7). | `test_price_appointment_availability…` (25 cases), `test_historical_national_and_state…` (10 cases) |
| **D4** | The reporting-date text used `strftime('%B')`, which depends on the locale. A non-English locale would have changed "December". | Fixed English month names. | `test_d4_reporting_basis_text_does_not_depend_on_the_locale` |

Verified as unaffected:
- Ordinary records without a contract are not aggregate.
- No live-KB record is affected.
- Non-aggregate records keep `human_review` as a valid approval method.

## 5. Promotion-gate analysis

| Requirement | Enforcement | Evidence |
|---|---|---|
| Valid source URL | `publisher_evidence` (existing) and contract `source_url` | parametrised contract tests |
| Recognised licence | contract `licence ∈ {"CC BY 4.0"}`; `CC BY-NC 4.0` is rejected | same |
| Non-empty attribution | contract `attribution` | same |
| Valid source hash | contract `raw_sha256` must be 64 lowercase hex characters | same |
| Explicit aggregate granularity; `is_provider_level` strictly `False` | contract (missing, `True` or `"false"` are rejected) | same |
| Valid reporting period | `as_at_YYYY-MM-DD`, a real date in the `data_as_of` year | `as_at_2025-12-31` and `as_at_2024-02-30` are rejected |
| Allowed and forbidden claims | non-empty lists, plus `forbidden_uses` ⊇ {provider_identity, treatment_capability, price, appointment, current_availability} | same |
| Owner approval mandatory | `approval_evidence`; aggregate records also need `owner_approval` (not `human_review`) | `test_owner_approval_is_required…` (8 cases) |
| No LLM, bot or CI approver | `approved_by` containing any of: llm, ai, gemini, claude, gpt, chatgpt, openai, anthropic, groq, llama, ollama, model, bot, automated, automatic, auto, pipeline, ci, judge, agent is rejected for every record, whatever the method | same, plus the existing lifecycle tests |

Neither the Gemini review recommendation nor any test or gate result can stand in for approval. A synthetic owner-approval fixture, applied only to deep copies, is the single missing step for all 68 records.

## 6. Reader and planner isolation matrix

All rows were run against temporary SQLite KBs holding **test-approved** copies of all 68 records under `aggregate_statistics`, `hospital`, `treatment` and `accommodation`. These are the worst cases: approved, and mis-ingested under provider categories.

| Reader or consumer | Code path | Result | Test |
|---|---|---|---|
| Planner KB tool, hospital discovery | `medical_knowledge_base_tool._lookup` | 0 MOH results (BM25 and keyword; 4 queries; also with opt-in enabled); the ordinary record is still returned | `test_hospital_discovery…`, `test_ordinary_hospital_and_treatment_retrieval_is_unchanged` |
| Planner KB tool, treatment and price | same | 0 MOH results | `test_treatment_and_price_lookups…` |
| Planner KB tool, `aggregate_statistics` without opt-in | same | refused, no rows read | `test_aggregate_category_is_refused…` |
| Catalogue match and verifier labels | `medical_catalogue.load_catalogue` | only the ordinary records | `test_catalogue_ic2_evidence_and_budget_seed…` |
| City check (IC-2) | `intent_sovereignty.hospital_places` / `_kb_rows` | only the ordinary record | same |
| Accessibility and hotel evidence (travel subgraph) | `intent_sovereignty._kb_rows(…, "accommodation")` | 0 MOH | `test_travel_accommodation_reader…` |
| Budget estimate | `calculate_budget_tool._treatment_seed` | never an MOH record | `test_catalogue_ic2_evidence_and_budget_seed…` |
| **LangGraph planner** | main graph, real medical agent, scripted model; three tool calls (hospital, treatment, aggregate) | no `moh-beds` string in any message the planner received; the plan matches the ordinary hospital only | `test_planner_never_receives_aggregate_records…` |
| Unapproved candidates (today's state) | KB tool, opt-in, macro query | 0 results; all 68 withheld as rights-not-established | `test_unapproved_candidates…` |

The live KB holds no MOH record (read-only check).

## 7. Query restriction test matrix (`macro_statistics_query`)

The gate is a **fixed word test, not natural-language understanding**. It fails closed: an admitted query must pass every step below, in order.
1. It contains no deny-listed word: price, appointment, current-availability, treatment or capability, or provider-identity words, and no excluded provider name.
2. It contains a bed word (`bed` / `beds`) **and** a statistics marker. The markers are: number, total, count, statistic(s), statistical, aggregate, capacity, many, reported, figure(s), breakdown, historical, dataset, or the data year `2024`.
3. Any year it contains is `2024`.
4. **Every** word is in the vocabulary: statistics words, the 17 dataset jurisdictions (with common variants), hospital-type words, and plain function words, including past-tense did/have/has/had.

| Query | Result |
|---|---|
| "number of beds in Selangor"; "total hospital beds Malaysia 2024"; "how many public sector beds in Sabah"; "breakdown of beds by hospital type in W.P. Kuala Lumpur 2024"; "historical bed capacity Pulau Pinang"; "national bed statistics 2024"; "How many public sector hospital beds did Selangor have at the end of 2024?" (RAG evaluation FAC-01) and 3 more | admitted |
| "cost of a hospital bed in Selangor"; "price per bed night…" | refused: price |
| "book a hospital bed appointment Selangor" | refused: appointment |
| "hospital beds available now…"; "current bed availability Penang"; "does Selangor have beds free in 2024" | refused: current availability |
| "beds for knee surgery Selangor" | refused: treatment capability |
| "which hospital has the most beds"; "KPJ beds Johor" | refused: provider identity |
| "how full are Selangor's beds" | refused: no statistics marker |
| "…in 2024" variant of the above; "how busy…"; "is there room for me…"; "are there beds…"; "do you have beds…"; "beds shortage Johor 2024"; "Prince Court Medical Centre number of beds"; "Sunway number of beds Selangor" | refused: unclassified word |
| "Selangor beds"; "number of hospitals in Selangor"; "berapa katil di Selangor 2024"; "?"; "Selangor" | refused: not a statistics query |
| "number of beds Selangor 2026" | refused: unsupported period |

Every refused case also returns no records through the opt-in KB tool. Admission does not depend on any prompt instruction.

## 8. Attribution and provenance verification

**Contract and values**
- All 68 records carry the 12 contract fields, with 0 violations: `record_kind`, `granularity`, `is_provider_level`, `data_as_of`, `reporting_basis`, `licence`, `source_url`, `attribution`, `raw_sha256`, `allowed_claims`, `forbidden_claims`, `forbidden_uses`.
- Ids, bed values and source-row dates are unchanged, including the 17 source-reported zeros.

**Source hash**
- `raw_sha256` = `97cb4cd9…4862` matches the frozen hash, the 2026-12-05 re-check hash and the repository CSV, recomputed in tests.

**Year versus reporting date**
- `data_as_of: "2024"` and `reporting_basis: "as_at_2024-12-31"` are kept apart from `source_row_date: "2024-01-01"`, which is the CSV's row date and is not rewritten.
- The output reads "as at 31 December 2024", and the text no longer depends on the locale.

**Attribution through the permitted path**
- Each opt-in KB result carries `_aggregate_context` (licence, attribution, source URL, raw hash, year, basis, historical note) and a `_summary` sentence, and the tool message begins with the historical-aggregate note.
- A zero is rendered as "reports 0".
- No output path uses provider, service, treatment, price, appointment or current-availability wording. `guard_output` leaves the summaries unchanged.

## 9. Rights evidence and unresolved uncertainty

| Evidence | Status |
|---|---|
| Licence sentence, verbatim: "This data is made open under the Creative Commons Attribution 4.0 International License (CC BY 4.0)." | Recorded in `data_provenance_v1/raw/licence_statement_excerpt.txt` and in `PROVENANCE_MANIFEST.json`. In the closure pass it was found again in the locally kept retrieved page (`…/v1.0-evidence-20261123/phase2/raw/hospital_beds_page.html`, outside the repository, sha256 `834c970b…9bf`, matching the manifest). No network request was made. |
| Claim support | The same local page says "public sector hospital beds at national, state, and district level, with a breakdown by hospital type", and that beds are counted at "31 December each year". It defines non-MoH hospitals as government hospitals, so the "public-sector beds" wording for `hospital_non_moh` is supported. |
| Re-read on 2026-12-05 | The earlier run's package records a re-download (identical hash) and a licence re-read. |
| **Uncertain: portal terms** | data.gov.my terms of use were **not found** (HTTP 404 at `/terms-of-use` and `/terms`, per the manifest). Only the dataset-level licence statement was read. |
| **Uncertain: method of reading** | The licence page was read by an automated fetch. The manifest itself says the owner should confirm the licence on the live page. |
| **Uncertain: no legal opinion** | No legal review was done. CC BY 4.0 is stated by the publisher. The licence fit for this use is plausible but **not legally cleared**. |
| Accuracy of the counts | The publisher's responsibility; not independently checked. |

## 10. Test count reconciliation (72 vs 76)

**This was not a collection difference or an error in the test results; the evidence package was imprecise.**
- The earlier focused command ran **two** files: the new test file, which then held **72** tests, plus the pre-existing `test_live_candidate_20261205.py`, which holds **4**. That makes **76**.
- The first evidence package reported the 72 new tests but quoted the 76 from the combined command without saying it covered both files.
- The full-suite counts confirm this: 3704 → 3776 is +72.

**Closure pass:**
- The new file now holds **116** tests (+44: D1–D4, query cases, the accommodation reader and ordinary retrieval).
- The combined focused command gives 120.
- The full suite gives 3776 → 3820, which is +44.

## 11. Commands, results and exit codes (offline, `.venv`, 3 GB free-RAM gate)

| # | Command | Result | Exit |
|---|---|---|---|
| 1 | `.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider ai_service/test/agentic/test_moh_beds_restricted_readiness_20261205.py ai_service/test/agentic/test_live_candidate_20261205.py`, run 3 times after the final edit | 120 passed, 0 failed, 0 skipped (each run) | 0 |
| 2 | `.venv/Scripts/python.exe -m pytest -p no:cacheprovider --collect-only -q` (same two files) | 4 + 113 collected before the last 3 cases were added (116 at the end) | 0 |
| 3 | `.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider` on the 7 governance suites (`test_data_governance_exclusion`, `test_record_level_governance_20261204`, `test_staged_live_lifecycle_20261204`, `test_output_safety_boundary_20261204`, `test_planner_retrieval_runtime_path`, `test_bm25_runtime_default`, `test_monitoring_health_20261205`); free RAM 3.73 GB | **283 passed**, 0 failed; log `regression/governance_suites_closure.log` | 0 |
| 4 | `.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider -rs ai_service/test`; free RAM 3.59 GB at start, 3.93 GB at end | **3820 passed, 0 failed, 26 skipped** (the existing Postgres and credential skips); log `regression/backend_full_offline_closure.log`, RAM log `regression/ram_gate.jsonl` | 0 |

During the closure pass 3 test-expectation errors of my own were corrected; none were product defects:
- the un-dated "how full" query is refused by an earlier rule than the test expected
- an empty or blank query is rejected by the tool's input schema before the gate

**Not tested:**
- frontend: no frontend file changed, and no frontend consumer exists
- a live LLM: the planner test scripts the model, so it proves the deterministic data path only
- the Postgres-backed suite
- real ingestion: none exists

## 12. Existing governance regression

All of these still hold:
- **KPJ:** prohibited by id and by name, even with an aggregate contract attached and under MACRO_STATISTICS.
- **Gleneagles:** ids and restriction unchanged.
- **Doctors:** withheld for every purpose.
- **Synthetic records:** still STAGED_EVALUATION_ONLY.
- **Vocabularies:** `REASONS`, `PROMOTION_CHECKS` and `DISPOSITIONS` unchanged.
- **Register:** sha unchanged, 0 LIVE_APPROVED.
- **Test suites:** the 283 governance-suite tests pass.

## 13. Product scope (Phase E)

**No implemented consumer exists.** The repository mentions of a possible use are:
- **Proposal only:** an executor assessment ("Scenario A … capacity context for choosing a state", `docs/execution/2026-11-23/v1.0-portfolio/BUSINESS_SCENARIO_FEASIBILITY_COMPARISON.md`). It is explicitly *pending owner review (OD-12 / ND-4)*.
- **Documentation only:** a "real context card" in `REPRODUCIBLE_SETUP_AND_DEMO_GUIDE.md`.
- **Evaluation question:** FAC-01 in the RAG evaluation.

No product requirement makes the feature mandatory. The macro-statistics retrieval capability therefore stays isolated behind the opt-in. **The user-facing feature is not implemented**, and no frontend code was added.

## 14. Known limitations

1. The query gate is a word list. It is deliberately strict, so recall is limited: other phrasings, Malay queries and queries without a statistics marker are refused. Extending the vocabulary needs review.
2. The approver check is a deny-list of identity words. A human name that happens to contain a listed token (for example "Ai") would be rejected, which fails closed. The authenticity of the evidence reference can only be attested by the owner.
3. Source-URL detection covers only the hospital_beds dataset. Any other aggregate dataset must declare the contract explicitly.
4. The status name `QUARANTINED_PENDING_RIGHTS` is misleading for records whose rights are established and which only lack approval. A reporting-only label is proposed and not applied (OD-DATA-01b).
5. The data is as at 2024-12-31. The source page announces a next update on 2026-12-31. The `last_verified_on` date (2026-12-05) is subject to the 365-day freshness rule.
6. There is no ingestion path, no runtime consumer and no frontend attribution component.
7. The planner proof uses a scripted model.

## 15–16. Statements

- **No owner approval was created.** `provenance.promotion.approval` is `{}` on all 68 records in both packages. Synthetic approvals existed only in in-memory deep copies and pytest temporary databases.
- **Zero records were written to the live KB or the runtime register.** Read-only check: 0 `moh-beds-*` records; register sha unchanged.
- **No commit, push, deployment or migration occurred.** No external network request and no credential was used.

## Gemini review materials (still missing; not fabricated)

| Item | Status |
|---|---|
| Full `promotion_gate` | Available: `ai_service/src/agentic/policies/data_governance.py` (policy 2.1 at `e5bc791`; 2.2 working tree, sha256 `4bdd3f0e14ed123f27c1ac8a9acc757472752c30a4dbdbe1e702d406e86d6d69`). |
| Independent governance policy document | **Missing.** Nearest: the module docstring, `docs/engineering/research/2026-12-final-closure/16_STAGED_LIVE_DATA_ARCHITECTURE.md` (`e5bc791`, sha `93f75920…2f19`) and `docs/engineering/production-readiness/02_DATA_GOVERNANCE_AND_LIVE_READINESS.md` (`e5bc791`, sha `baff2af1…c2f5`). |
| Complete claim register | **Missing.** Claims exist only as the packages' `allowed_claims` / `forbidden_claims` and the contract's `forbidden_uses`. |
| Untruncated governance audit sections | `ai_service/evaluation/final_regression_audit_2026_12/FINAL_DATA_PROVENANCE_MATRIX.md` (sha `45e063d7…df86`), `docs/execution/2026-11-23/v1.0-portfolio/DATA_GOVERNANCE_AND_PERMISSION_AUDIT.md` (sha `2feb63af…c2c0`), `ai_service/evaluation/data_provenance_v1/PROVENANCE_MANIFEST.json` (sha `25a48632…1610`). |

---

# OWNER DECISION: OD-DATA-01 (separate from the engineering result)

| Item | Value |
|---|---|
| Dataset | "Hospital Beds by State and Hospital Type", Ministry of Health Malaysia, published on data.gov.my. Catalogue `https://data.gov.my/data-catalogue/hospital_beds`; CSV `https://storage.data.gov.my/healthcare/hospital_beds.csv`. Slice: 2024, national and state rows. |
| Package to decide on | `ai_service/evaluation/moh_beds_restricted_readiness_2026_12_05/restricted_candidate_moh_beds_2024.json` (sha256 `7b48b5a94c7c2bda94b9440ba62b63f09594a5d7104a92ee7af6669ba747e846`) |
| Record count | 68 (17 jurisdictions × 4 hospital types; 17 source-reported zeros) |
| Original source hash | `97cb4cd999b525728c134324732cfc39bfd401b13fa991cde8b6b57d3b784862` |
| Licence evidence | CC BY 4.0, verbatim dataset-level statement, read by automated fetch on 2026-11-23 and re-read on 2026-12-05. |
| Licence uncertainty | Portal terms not found; no legal opinion; the owner should confirm on the live page. |
| Permitted use | Only: "the official dataset reports N public-sector beds of the stated hospital type in the stated state as at 31 December 2024", with attribution, as historical jurisdiction-level context. |
| Prohibited uses | Any named hospital, clinic or doctor; treatment or procedure capability; international-patient acceptance; bed, appointment or surgeon availability; price or cost; accessibility of any facility; private-sector capacity; quality or accreditation. |
| Runtime restrictions (in code) | Never provider evidence in any reader. Served only to a component built with `allow_aggregate_statistics=True`, for a query the allowlist gate admits, with `_aggregate_context` attribution. No such component exists today. |
| Remaining risks | Section 14 above, plus the rights uncertainty in section 9. |
| Current lifecycle status | `QUARANTINED_PENDING_RIGHTS`, failing only `approval_evidence`. **Unchanged by this work.** |

**Approval evidence required (to be supplied by the owner, not by an AI or a test)**

On each record's `provenance.promotion.approval`:
- `approved_by`: the owner's own name, a human identity with no automated-identity word
- `approved_on`: an ISO date
- `evidence_ref`: a reference to the owner's own written decision record
- `method`: `"owner_approval"`

After approval, a reviewed ingestion change and a register entry are still needed before any record exists in the KB. Approval does not remove the runtime restriction.

**Other open owner decisions**

| ID | Decision |
|---|---|
| OD-DATA-01a | Whether a macro-statistics consumer, with frontend attribution, should be built (connected to the pending OD-12 / ND-4). |
| OD-DATA-01b | Whether to adopt a reporting-only label `RIGHTS_QUALIFIED_PENDING_OWNER_APPROVAL`. |
| OD-DATA-01c | Whether to write a standalone claim register and governance policy document, the Gemini review gap. |
| OD-DATA-01d | Whether to confirm the CC BY 4.0 statement and look for portal terms on the live page; this needs network access, which was not authorised here. |
