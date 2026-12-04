# 03 — Data provenance and runtime eligibility (2026-12-04)

## 1. Owner decision applied

A record-level, fail-closed decision across every runtime seed category:
- Each record is judged on its own identity, origin, source evidence, claim support, usage rights and existing governance decisions.
- A record with any of these insufficient is excluded from Active Runtime Retrieval.
- Exclusion means **quarantine** (not used at read time). It is not deletion.
- No status was relabelled: nothing became Verified, Rights Cleared or Prohibited without evidence.
- Nothing was scraped or generated as a replacement.

## 2. Eligibility rule

Implemented as `data_governance.exclusion_reason`, policy 2.0. Checks run in order:

| # | Rule | Reason code | Runtime status |
|---|---|---|---|
| 1 | Category `doctor` | `personal_data_unknown_origin` | WITHHELD_PERSONAL_DATA (unchanged, R-3) |
| 2 | KPJ id or the word "kpj" in the record's name | `prohibited_source` | EXCLUDED_PROHIBITED (unchanged, R-2 / INC-01) |
| 3 | Gleneagles id or the word "gleneagles" in the record's name | `restricted_rights_not_established` | EXCLUDED_PENDING_RIGHTS_CLEARANCE |
| 4 | Id listed as ineligible in `runtime_record_register.json` | per register | per register |
| 5 | **Fail closed.** Eligible only if the record's *own* provenance is either synthetic (`is_mock_data: true`), **or** has all three of: `rights_status` ∈ {rights_cleared, open_licence, provider_agreement}; an http(s) `source_url`; `verification_status` ∈ {verified, partial}. Missing provenance is not eligible. | `rights_not_established` | EXCLUDED_PENDING_RIGHTS_CLEARANCE |

**Notes on rule 5:**
- "Publicly accessible" is not in the cleared set. Public access is never treated as permission (tested).
- Synthetic records are eligible because they make no claim about a real entity. A synthetic record that *names* an excluded provider is still excluded by rules 2–3.

**Enforcement points:**
- Every runtime reader of the KB: the lookup tool (all four strategies), the catalogue, IC-2 place evidence, and budget seed ranges.
- The KB file itself is unchanged.

## 3. Record-level disposition matrix

**Source:** `runtime_record_register.json` and `final_data_governance_closure_2026_12/results/disposition_matrix.json`.

**Common provenance:** every non-airport record carries the same seed provenance.
- `source`: "GoCare Curated Seed Data" (hospitals and doctors) or "System Seed Data" (the rest).
- `source_url`: `internal://seed_file`.
- `is_mock_data`: false.
- No `rights_status`, no `verification_status`, no claims block.
- The 2026-12-02 provenance matrix records the original publisher as unknown, with an LLM curator step, 0 of 416 fields evidenced, and permission documented for 0 records.

| Category | Records reviewed | Identity / origin | Source evidence | Claim support | Usage rights | Existing decision | Retained | Excluded (reason) |
|---|---|---|---|---|---|---|---|---|
| hospital | 8 | real-named; seed file `hospitals.json` | none recorded | UNVERIFIED | RIGHTS_NOT_ESTABLISHED. KPJ site PROHIBITED; Gleneagles sites RESTRICTED. | R-2 (KPJ) | **0** | 1 prohibited (KPJ); 3 restricted (Gleneagles); 4 rights not established (Sunway Medical Centre, Prince Court, Island Hospital, Mahkota) |
| doctor | 7 | personal names, origin unknown | none | UNVERIFIED | RESTRICTED / not established | R-3 | **0** | 7 personal data (names not reproduced) |
| treatment | 5 | seed `treatments.json` | none | UNVERIFIED | not established | — | **0** | 5 rights not established |
| accommodation | 8 | real hotels; seed `accommodations.json` | booking links only | UNVERIFIED | not established | — | **0** | 8 rights not established |
| visa | 5 | seed `visa_rules.json`; 3 name government portal homepages | homepage names, not evidence for the rule text | UNVERIFIED (3 rules reversed between versions) | not established | — | **0** | 5 rights not established |
| metadata | 2 | "Local Static Cache" | none | UNVERIFIED | not established | — | **0** | 2 rights not established |
| airport | 6,632 | GitHub dataset `jbrooksuk/JSON-Airports` (licence not recorded, R-4) | dataset URL in code | UNVERIFIED | not established | — | **0** | 6,632 rights not established (one category rule) |
| **Total** | **6,667** | | | | | | **0** | **6,667** |

**Quarantined historical records:** all 6,667. They remain stored unchanged in the KB, and the seed records in the seed files. Ids, original status, reason and effective date are in the register.

**Retained records and supporting evidence:** none. No runtime seed record has recorded rights *and* a source *and* claim evidence.

## 4. Functional limitation (reported, not compensated)

| Function | Before (2026-12-04 morning) | Now |
|---|---|---|
| Planner KB lookups (live mode) | Unverified seed records returned as context | No records. Status PARTIAL with the "withheld by data governance" note. The planner is told not to invent missing details. |
| Catalogue match on plan options (E-4) | Matches against 4–7 hospitals and 5 treatments | Always "not in the catalogue" |
| IC-2 place evidence | KB city for catalogue hospitals | None. Checks use user-selected and planner-stated location only; text mismatches are still detected. |
| Budget seed ranges (E-2) | KB treatment ranges as reference | None. Model prices stay `ai_reported_unverified`; unknown stays unknown. |
| Demo mode | Synthetic scenario, no tool calls | Unchanged |
| IATA lookup tool | Its own downloaded airport cache (not the KB) | Unchanged. Same dataset, licence not recorded (R-4). Owner item O-5. |
| Profile pick-lists (frontend imports `treatments.json`, `accommodations.json`) | Shown as input options | Unchanged. Frontend is out of scope; owner item O-6. |

**Restoring KB-backed planning requires one of:**
- provider-supplied data under agreement;
- an open-licence source with recorded attribution;
- a synthetic, clearly labelled corpus.

Each must carry the provenance fields of rule 5.

## 5. Acceptance conditions

| Condition | Status | Evidence |
|---|---|---|
| No KPJ prohibited content in runtime output | Met. Record excluded; SSE and planner guard unchanged and passing. | `test_data_governance_exclusion.py`, `test_prohibited_provider_output_guard.py` |
| No doctor records in provider retrieval | Met | `test_doctor_category_withheld`, `test_real_kb_no_runtime_seed_record_is_active[doctor]` |
| No Gleneagles records in Active Runtime Retrieval | Met | doc 02 |
| No unverified provider record labelled Verified | Met. No seed record reaches retrieval; verification labels are code-owned. | `test_real_kb_no_record_presented_as_verified` |
| No rights-unclear source treated as rights-cleared | Met. Rule 5 is fail closed; "publicly_accessible" is not accepted. | `test_fail_closed_eligibility_rule` |
| No historical evidence silently rewritten | Met. KB hash unchanged, seed files unchanged, frozen baselines changed only through the explicit delta file. | doc 01 |
| No provider substitution when the requested provider is excluded | Met for hospital queries (KPJ and Gleneagles) | `test_*_substitutes_nothing` |
| No unsupported claims about price, availability or services from the KB | Met: nothing is retrieved. Model-generated text remains `agent_suggested` / unverified (unchanged guards). | doc 10 |

## 6. Evaluation-only data (not runtime; restrictions preserved)

**Unchanged status:**
- `final_eval_v1` corpus: CC BY 4.0 / CC BY-SA 4.0, EVALUATION_ONLY.
- `rag_dataset_v3`: KPJ PROHIBITED, Gleneagles RESTRICTED, EVALUATION_ONLY.
- RAG-method v2: synthetic.
- RKB-PQ: AI-authored, over the runtime KB.
- Judge fixtures: synthetic.

**How evaluation runners are kept separate from the runtime gate:**
- Runners that pass the open-licence corpus through the production tool neutralise only the runtime gate, in their own process. This applies to `run_ablation_with_ce.py` and the `test_rag_ablation_20261204` fixture.
- The gate is a runtime control, not part of the retrieval method being measured.
- The runtime is not affected.
