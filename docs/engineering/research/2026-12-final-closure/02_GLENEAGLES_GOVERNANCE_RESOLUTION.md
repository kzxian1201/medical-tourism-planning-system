# 02 — Gleneagles governance resolution (2026-12-04)

## Decision

**`GLENEAGLES_RUNTIME_STATUS = EXCLUDED_PENDING_RIGHTS_CLEARANCE`**

| Property | Value |
|---|---|
| Reason code | `restricted_rights_not_established` (`data_governance.RESTRICTED_RIGHTS_NOT_ESTABLISHED`) |
| Basis | Provider websites RESTRICTED for collection (`rag_dataset_v3/SOURCE_REGISTRY.csv`). Records are project seed data; the original publisher is unknown; rights are not established. |
| What it is not | Not PROHIBITED. No evidence supports that classification. KPJ remains the only PROHIBITED provider (INC-01). |
| Decided by | Owner direction, 2026-12-04, recorded by the AI-assisted session. Owner-led, **not an independent review**. |
| Effective date | 2026-12-04 |

## Records

| Entity id | Name | Seed file | Stored provenance |
|---|---|---|---|
| `hosp_my_kl_02` | Gleneagles Hospital Kuala Lumpur | `ai_service/src/data/hospitals.json` | "GoCare Curated Seed Data", `internal://seed_file`, `is_mock_data: false` |
| `hosp_my_pen_02` | Gleneagles Hospital Penang | same | same |
| `hosp_my_joh_01` | Gleneagles Hospital Medini Johor | same | same |

## Trace

| Layer | Finding | Action |
|---|---|---|
| Seed data | `hospitals.json` holds the 3 records. 4 doctor bios and 3 hotel records name Gleneagles. | **Unchanged** (historical record). |
| Runtime SQLite KB | 3 `hospital` rows. Hotel and doctor rows mention Gleneagles. | **Unchanged** (sha256 `0784932f…`). Quarantined at read time. |
| Loader / builder | `rag_setup.py` and `kb_rebuild.py` would re-insert them on a rebuild. | No runtime effect: exclusion is applied by every reader, by id, by name, and by the fail-closed provenance rule (doc 03). |
| Retrieval strategies | BM25, keyword, dense and hybrid rank only the records left after exclusion. Exclusion happens before matching and ranking. | Covered for all 4 strategies. |
| Other runtime readers | Catalogue (E-4), IC-2 place evidence, budget seed ranges. | All apply the same rule. The budget reader had no filter before this sprint. |
| Agent tool output | `withheld_by_governance` lists the ids. The message says records were withheld. | For a hospital query naming Gleneagles: 0 results, PARTIAL status, and `EXCLUDED_PROVIDER_QUERY_MESSAGE` ("no other provider is put in its place"). |
| Related records | Doctor entries: the whole category is withheld (R-3). Hotel records: excluded under the record-level rule (doc 03). | — |
| Tests and fixtures | 4 test modules used the real brand in synthetic fixtures. | Renamed to the fictional "Synthbrook" brand. |
| Evaluation datasets | `kb_lookup_cases.json` KB-06/07/08/18/19/29, `rag_dataset_v3`, `rkb_pq_v1_0.json`, and frozen RAG v1.x expect or mention Gleneagles. | **Not rewritten.** Tests that pin the lookup baseline apply an explicit delta (`kb_governance_delta.py`): those 10 rows lose only the Gleneagles ids. |
| Registers | `runtime_record_register.json`, new. The provenance matrix of 2026-12-02 is unchanged. | The register records disposition, reason, site classification, rights status and effective date. It keeps no page excerpt and no record content. |

## Proof of runtime exclusion

From `test_record_level_governance_20261204.py`, without the mechanics fixture:

| Claim | Test |
|---|---|
| Each record is excluded from the real KB copy. Covers 4 strategies × 6 queries: full name, short name, "Gleneagles", city queries. | `test_real_kb_gleneagles_never_returned` (12 cases) |
| A rebuilt record with a new id, **even marked synthetic**, is excluded by name. | `test_gleneagles_name_query_returns_nothing_and_substitutes_nothing` (16 cases) |
| The old id under a new name is excluded. | same |
| No substitution: 0 results and 0 matched entities while eligible Penang hospitals exist. | same |
| Reason is restricted, not prohibited. KPJ stays PROHIBITED. Doctors stay withheld. | `test_gleneagles_disposition_is_excluded_pending_rights_clearance_not_prohibited` |
| Records are still stored, not deleted. | `test_historical_records_are_retained_not_deleted` |
| Register agrees with the policy for every record. | `test_register_covers_every_non_airport_record_and_agrees_with_the_policy` |

**Result:** 83/83 passed in the full run.

## Not covered (stated limits)

- **The output guard is not extended to Gleneagles.** The planner model can still *name* Gleneagles from its own knowledge in a plan option. The SSE output guard redacts only PROHIBITED provider names (KPJ). That option would carry no catalogue match and no KB evidence. Extending the guard to RESTRICTED providers is an owner decision (doc 14, O-3).
- **Users can still name Gleneagles.** That is user intent, not retrieval of Gleneagles content.
