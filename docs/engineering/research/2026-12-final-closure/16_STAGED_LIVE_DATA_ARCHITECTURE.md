# 16 — Staged / Live data architecture, frontend gate and output safety (2026-12-04, second sprint)

**Evidence class:** offline (deterministic code and tests) plus the read-only runtime KB copy.

**Builds on:**
- doc 03, the record-level fail-closed decision, which is preserved unchanged;
- the `data_governance` policy, which is extended (2.0 → 2.1) rather than replaced.

## 1. Dispositions

Runtime disposition is one dimension. It is stored separately from three other dimensions, which are never collapsed into it:
- the verification status;
- the source classification;
- the rights status.

| Disposition | Meaning | Runtime retrieval | Reached by |
|---|---|---|---|
| `LIVE_APPROVED` | Every promotion check passed | Allowed | `promotion_gate` only |
| `STAGED_EVALUATION_ONLY` | Adequate basis for evaluation use, not for planning | Not allowed | Synthetic records (`is_mock_data`), and listed evaluation corpora |
| `QUARANTINED_PENDING_RIGHTS` | Source, claims or rights insufficient | Not allowed | Fail-closed default; Gleneagles (status string kept: `EXCLUDED_PENDING_RIGHTS_CLEARANCE`) |
| `EXCLUDED_PROHIBITED` | Existing prohibition | Not allowed | KPJ (INC-01), unchanged |
| `WITHHELD_PERSONAL_DATA` | Personal data | Not allowed | Doctor category, unchanged |

**Change of rule:** synthetic records were runtime-eligible until today. They are now `STAGED_EVALUATION_ONLY`, so staged data can never reach live retrieval. Tests that rank synthetic fixtures use the mechanics fixture (§5).

## 2. Promotion gate

The gate is `data_governance.promotion_gate`. It is deterministic and reads only the record's own provenance. The workflow is:

`SOURCE → STAGED → VALIDATION → OWNER APPROVAL → LIVE_APPROVED`

A non-synthetic record must pass all eight checks:

| Check | Requirement |
|---|---|
| `identity_and_origin` | `promotion.entity_id` and `promotion.origin` are set, and the id matches the record |
| `publisher_evidence` | `source` is set, and `source_url` is http(s) |
| `claim_evidence` | A non-empty list of per-field evidence, each item with `field` and `source_url` |
| `usage_and_redistribution_rights` | `rights_status` ∈ {rights_cleared, open_licence, provider_agreement}, a `rights_basis` is recorded, and `redistribution_permitted` is true |
| `verification_status` | verified or partial |
| `freshness` | `last_verified_on` is ≤ 365 days old and not in the future |
| `approval_evidence` | `approved_by`, `approved_on` and `evidence_ref` are set, and `method` ∈ {owner_approval, human_review}. **An LLM or automatic approval is refused.** |
| `audit_history` | Non-empty |

Any failed check yields a non-Live disposition; nothing is auto-promoted. These cases are tested: every single failure, an LLM approver, a future or stale date, a mismatched id, and a synthetic record carrying a full promotion block.

## 3. Record-level disposition (register v1.1)

The register is `policies/runtime_record_register.json`, version 1.1. It was built by `evaluation/final_architecture_closure_2026_12/build_lifecycle_register.py` and checked against v1.0's reasons, with 0 mismatches. The KB sha256 is `0784932f…`, unchanged.

| Category | Records | LIVE_APPROVED | QUARANTINED | EXCLUDED_PROHIBITED | WITHHELD |
|---|---|---|---|---|---|
| hospital | 8 | 0 | 7 (3 Gleneagles) | 1 (KPJ) | 0 |
| doctor | 7 | 0 | 0 | 0 | 7 |
| treatment | 5 | 0 | 5 | 0 | 0 |
| accommodation | 8 | 0 | 8 | 0 | 0 |
| visa | 5 | 0 | 5 | 0 | 0 |
| metadata | 2 | 0 | 2 | 0 | 0 |
| airport | 6,632 | 0 | 6,632 | 0 | 0 |
| **Total** | **6,667** | **0** | **6,659** | **1** | **7** |

**Datasets** (`staged_datasets` section of the register):

| Dataset | Disposition | Basis / restriction |
|---|---|---|
| `final_eval_v1` corpus (43 docs, 101 chunks) | STAGED_EVALUATION_ONLY | CC BY 4.0 (32) / CC BY-SA 4.0 (11); attribution; retrieval evaluation only; **not promoted** |
| `rag_method_v2` corpus | STAGED_EVALUATION_ONLY | synthetic |
| `independent_eval_v2` fixtures | STAGED_EVALUATION_ONLY | synthetic; author-written labels |
| `rag_dataset_v3` (30 sources, 47 evidence records) | **QUARANTINED_PENDING_RIGHTS** | Provider-site excerpts with no per-source rights record. Includes RESTRICTED and PROHIBITED sites. Historical results are kept and were not re-run. |

**Storage layout:** the smallest separation, no files moved.

| Store | Location |
|---|---|
| Original seed archive | `ai_service/src/data/*.json` and the KB file, both unchanged |
| Quarantine register | the register file |
| Staged corpora | their existing evaluation folders |
| Live-approved dataset | empty, because no record passes the gate |

**Proof that staged data stays out of live retrieval:** the open-licence corpus is loaded into a KB using its own recorded metadata (`open_licence`, real URLs, VERIFIED/PARTIAL). Live retrieval returns **nothing**, under all four strategies, because no record has promotion approval. Test: `test_staged_open_licence_corpus_is_not_reachable_through_live_retrieval`.

## 4. Data entry routes checked

| Route | Gate applied | Evidence |
|---|---|---|
| KB lookup tool, all 4 strategies | `exclusion_reason` per record | lifecycle and record-level tests |
| Catalogue (E-4) | same | `test_catalogue_ic2_and_budget_use_only_eligible_records` |
| Budget seed ranges | same | same |
| IC-2 place evidence | same | same |
| Agent tool output / API | Withheld ids and notes only | existing SSE and governance tests |
| **Frontend profile pick-lists** | **Fixed:** they no longer import the seed files (§6) | `frontend/test/f1_profile_vocabulary.test.mjs` |
| Demo mode | Synthetic scenario; no KB call | unchanged |
| IATA tool airport cache | Outside the KB; unchanged | owner item O-5 |

## 5. Gate-neutralising fixture (`kb_rights_gate_neutral`): audit

Audited by `test_gate_neutralising_fixture_is_test_only_and_used_only_by_designated_modules`. It is:
- **Absent from production code:** never referenced under `ai_service/src`, and `runtime_eligibility_reason` is never reassigned there.
- **Used only by designated modules:** exactly 15 retrieval-mechanics modules use it (set equality is asserted). Three were added today: `test_ic1_treatment_identity` and `test_kb_retrieval_integration` (whole module), and `test_rag_method_eval_v2` (one test). All three rank synthetic fixtures, which are now staged.
- **Neutralised inline in only two other places:**
  - `test_agent_arch_harness`, a negative-control harness;
  - `test_rag_ablation_20261204`, an evaluation over the open-licence corpus.
- **Never used by the real-governance modules:** `test_record_level_governance_20261204`, `test_data_governance_exclusion` and `test_staged_live_lifecycle_20261204` run without it.

The fixture removes only the rights and staged rule. The KPJ, Gleneagles and doctor rules stay active inside it.

## 6. Frontend data gate

**Before:**
- `pages/profile/index.tsx` built its pick-lists by importing `ai_service/src/data/treatments.json` and `accommodations.json`, which are quarantined records.
- One derived accessibility option named an excluded provider: **"Shuttle to Gleneagles"**.

**After:**
- Pick-lists come from `frontend/lib/profileVocabulary.ts`. It is a project-authored vocabulary of user needs and intents: specialties, generic procedure names and accessibility needs. It makes no claim about any provider.
- The values and order are identical to before, so saved profiles still match.
- Two options were removed: the provider-naming one, and "Direct hospital link bridge", which describes one property's facility.

**Tests (4):**
- no frontend source imports `ai_service/src/data/`;
- the profile page uses the vocabulary;
- no vocabulary value names any hospital or accommodation in the register, nor KPJ or Gleneagles;
- the register has no LIVE_APPROVED record.

**Negative control:** the pre-change page matches the import pattern.

## 7. Output safety review

| Path | Prohibited (KPJ) | Restricted (Gleneagles) | Model-named provider without evidence |
|---|---|---|---|
| KB tool output | Excluded; text redacted | Excluded; name query returns nothing; no substitution | n/a |
| Planner plan options | Option removed; mentions replaced by marker | **New:** option kept and **labelled** (`RESTRICTED_PROVIDER_NOTE`, prepended once; code `restricted_provider_labelled`). It is not removed, because the provider is not prohibited. | Shown as agent-suggested, "not in the catalogue" (unchanged) |
| SSE final output | Redacted (`redact`) | Label travels with the option | unchanged |
| Department token streaming | Tokens never reach SSE (existing test) | same | same |
| Tool outputs (external search) | Not filtered | Not filtered | Results are candidates (`EXTERNAL_CANDIDATE_UNVERIFIED`), never KB records |
| Frontend rendering | Renders the backend output | Renders the label text | unchanged |

**Remaining output-safety limitations:**
- **Exact whole-word names only.** No alias or misspelling list was invented. "Glen Eagles" is not matched; this is tested and documented.
- **Restricted providers are labelled, not withheld.** Withholding them is still owner decision O-3.
- **Not covered:** the label covers `clinic_name` and `clinic_location` of medical options. It does not cover free text in travel or logistics output, or external search snippets.
- **Model-named providers:** a provider the model names with no KB evidence is not blocked. It is shown as unverified, not in the catalogue.

## 8. Acceptance criteria (Phase B)

| Criterion | Status |
|---|---|
| No excluded or quarantined record enters live retrieval | Met: 0 LIVE_APPROVED; tested on 4 strategies and every reader |
| Frontend pick-lists cannot bypass the live data gate | Met: no seed import; provider names tested |
| Staged and live datasets clearly separated | Met: dispositions, register sections, staged-corpus test |
| KPJ and doctor controls intact; Gleneagles excluded pending rights | Met: unchanged rules and tests |
| No source or rights status upgraded without evidence | Met: nothing promoted; the gate requires human approval evidence |
| Historical evidence preserved | Met: KB and seed hashes unchanged; v1.0 register reasons reproduced |
| Automated tests prove the boundaries | Met: `test_staged_live_lifecycle_20261204.py` plus `f1_profile_vocabulary.test.mjs` |
