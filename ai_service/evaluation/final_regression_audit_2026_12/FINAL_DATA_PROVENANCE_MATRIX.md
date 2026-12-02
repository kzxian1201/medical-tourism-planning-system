# GoWell MY — Final Data Provenance Matrix (2026-12-02)

| Field | Value |
|---|---|
| Baseline | `overhaul/2026-11` HEAD `c20b21c` + uncommitted working tree (nothing committed) |
| Method | Read-only inspection of the files, the runtime KB (opened `mode=ro`), the build scripts and the existing governance records. One offline probe of the KB tool ran on a temporary copy of the KB; no network was used. |
| Not a legal opinion | Licence statuses are screening results. Permission, factual verification and clinical correctness are recorded **separately** throughout. |

Status vocabulary: VERIFIED · PARTIAL · UNVERIFIED · RESTRICTED · PROHIBITED · ATTRIBUTION_REQUIRED · RIGHTS_NOT_ESTABLISHED · SYNTHETIC · CONTEXT_ONLY · EVALUATION_ONLY · EXCLUDED · UNKNOWN (a count or fact not reproducible from evidence).

## 1. Overall summary

| Question | Answer |
|---|---|
| What does the running application retrieve from? | One SQLite file, `ai_service/src/db/medical_knowledge.db` (git-ignored, sha256 `0784932f…`, 6,667 rows in `knowledge_entities`). It was built in 2024–2026 from the project's own seed JSON files by `ai_service/rag_setup.py`. |
| Is any of it verified? | No. 0 of the 33 non-airport records carries `verification_status: verified`. The integrity checker records 0 of 416 fields with supporting evidence (`docs/assessment/FINAL_PROJECT_CLOSURE_EVALUATION.md:237`). |
| Is any of it permission-cleared? | No. Permission is documented for 0 records in every category (`docs/execution/2026-11-23/v1.0-portfolio/DATA_GOVERNANCE_AND_PERMISSION_AUDIT.md` §1). |
| Is it synthetic? | **No, and this matters.** The 33 provider, treatment, doctor, visa and hotel records describe **real-named** Malaysian entities: 8 real private hospitals, real hotels and visa rules, plus 7 doctor entries with personal names whose authenticity is unknown. Their provenance says `is_mock_data: false`, `source_url: internal://seed_file`, and the original sources were not recorded. One earlier report calls the runtime KB "synthetic demo data" (`engineering_completion_2026_12/KNOWN_LIMITATIONS.md:7`). **That statement is inaccurate** and is superseded here; the historical file was left unchanged. |
| What is genuinely public and licensed? | The MOH hospital-beds slice (CC BY 4.0) and the `final_eval_v1` corpus: 43 documents from data.gov.my and World Bank (CC BY 4.0) and English Wikipedia (CC BY-SA 4.0). **Neither is in the runtime.** Both are EVALUATION_ONLY. |
| What is synthetic? | The demo scenario `gocare-demo-jakarta-kl-knee-v1` and the RAG-method v2 corpus (52 fictional records), plus regression fixtures. Every name in them is marked "(synthetic)" or `syn-…`. |
| Who wrote the evaluation labels? | The developer, or the AI evaluator working with the developer. **No independent human or domain review exists** for any dataset (§5). |

## 2. Data Provenance Matrix

Abbreviations: KB = runtime knowledge base; AI = AI-assisted processing; GA = `DATA_GOVERNANCE_AND_PERMISSION_AUDIT.md` (2026-11-23).

### 2.1 Runtime knowledge base and runtime seed data

| Data ID | Dataset / source | Publisher / owner | Original location | Source date | Retrieval date | License / rights | Raw records | Processed records | Transformation | AI involvement | Human review | Active KB | Runtime use | Intended purpose | Verification status | Limitations | Evidence |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| KB-HOSP | Hospitals | Project seed. Original publishers not recorded; the entities are real private hospitals (Sunway, Gleneagles ×3, Prince Court, Island, Mahkota, KPJ Puteri) | `ai_service/src/data/hospitals.json` (sha `8e1f862e…`) → KB `category='hospital'` | `last_updated` 2024-05-24 … 2025-05-23 (seed-written dates) | UNKNOWN | **RIGHTS_NOT_ESTABLISHED**. KPJ provider websites are **PROHIBITED** for automated collection (site terms forbid bots; INC-01). Gleneagles websites **RESTRICTED**. | 8 | 8 | Seed JSON → `rag_setup.py` "slow lane": LLM curator extraction, merge, validate, store (`rag_setup.py:86-139, 234`) | **Yes**: the active copy was LLM-rewritten (GA; the closure evaluation records this); exact prompts and run date UNKNOWN | None recorded | Yes | Yes: retrieved by `medical_knowledge_base` (BM25 default). The probe "KPJ Puteri Specialist Hospital" returns the KPJ record as SUCCESS. | Planning context (facility options) | UNVERIFIED (0 fields evidenced) | Cannot support any claim about a real hospital's services, accreditation, prices, availability or international-patient acceptance. Cost fields include "Contact facility…" text and unsourced figures (44 unsourced prices, GA). | DB query 2026-12-02; GA §1; `rag_dataset_v3/SOURCE_REGISTRY.csv` (later page checks) |
| KB-DOC | Doctors | UNKNOWN | `doctors.json` (sha `5f14174d…`) → `doctor` | 2024 seed dates | UNKNOWN | **RIGHTS_NOT_ESTABLISHED; RESTRICTED** (personal names of possibly real people; GA "restricted from real-evidence use"; OD-14 unresolved) | 7 | 7 | As KB-HOSP | Yes (curator step) | None | Yes | Retrievable (`doctor` category) | Context | UNVERIFIED | Possible personal data of real persons with unknown origin: a privacy and rights risk for any pilot. Names deliberately not reproduced here. | GA §1; DB query |
| KB-TRT | Treatments | UNKNOWN ("System Seed Data", confidence 0.65) | `treatments.json` (sha `15239708…`) | 2024-05-22 … 2024-07-24 | UNKNOWN | RIGHTS_NOT_ESTABLISHED | 5 | 5 | As KB-HOSP | Yes | None | Yes | Retrieved; also the IC-1 treatment-identity basis | Context and planning | UNVERIFIED | Not clinical guidance; recovery durations restricted (GA) | DB query; GA |
| KB-VISA | Visa rules | UNKNOWN; 3 records name government portal homepages | `visa_rules.json` (sha `87850c7b…`) | 2024-05-23 … 2026-02-24 | UNKNOWN | RIGHTS_NOT_ESTABLISHED | 5 | 5 | As KB-HOSP | Yes | None | Yes | Retrievable | Context | UNVERIFIED; 3 rules reversed between versions (GA) | Not current immigration advice | GA |
| KB-ACC | Accommodation | UNKNOWN (booking links only) | `accommodations.json` (sha `858e818e…`, 6 top-level entries, nested) | 2023-10-27 … 2024-07-25 | UNKNOWN | RIGHTS_NOT_ESTABLISHED | 6 top-level (nested) | 8 | Nested flattening + curator step | Yes | None | Yes | Retrievable | Context | UNVERIFIED | No verified accessibility facts. IC-2 therefore grades KB accessibility at most `provider_claimed`. | DB query; `rag_setup.py:162-178` |
| KB-META | Country metadata | UNKNOWN | `country_metadata.json` | written 2026-08-02 | n/a | RIGHTS_NOT_ESTABLISHED (trivial facts) | 2 | 2 | "fast lane": copied, labelled "Local Static Cache" | No | None | Yes | In the KB (`metadata` category); runtime reads not traced in this review | Context | UNVERIFIED | — | DB query |
| KB-AIR | Airports | `jbrooksuk/JSON-Airports` (GitHub) | `https://raw.githubusercontent.com/jbrooksuk/JSON-Airports/master/airports.json` (`tools/city_to_iata_code_tool.py:16`) → `airports_offline_cache.json` (sha `87d3c9d0…`) | UNKNOWN | UNKNOWN | **RIGHTS_NOT_ESTABLISHED** (repository licence not recorded) | 6,726 | 6,632 (rows without a usable key dropped; exact rule UNKNOWN) | Fast lane, no AI | No | None | Yes | In the KB; the IATA tool's origin URL names this dataset. Which copy it reads at runtime was not traced in this review | Travel context | UNVERIFIED | No `city` field (0/6,726), so the city lookup cannot match it (GA) | GA; DB count |
| RT-TRANS | Local transport options | UNKNOWN | `local_transport_options.json` (sha `8beee9d4…`) | UNKNOWN | UNKNOWN | RIGHTS_NOT_ESTABLISHED | 5 groups (GA counts 8 records) | not in KB | none | UNKNOWN | None | No | JSON read by tools (not KB) | Context | UNVERIFIED; RESTRICTED (GA) | — | GA |
| RT-REC | Recovery-evidence registry | Project (system-owned) | `ai_service/src/data/recovery_evidence.json` | — | — | n/a | **0 entries** | 0 | — | No | Entries require owner or clinician review (P7-OD-02) | No | Read by the recovery check, so every live recovery check is INCOMPLETE | Safety gate | n/a (empty) | No recovery check can pass outside demo mode | file read 2026-12-02 |
| RT-UI | Profile-form pick lists | Project seed | `frontend/pages/profile/index.tsx:14-15` imports `ai_service/src/data/treatments.json` and `accommodations.json` | as KB-TRT, KB-ACC | — | RIGHTS_NOT_ESTABLISHED | 5 / 6 | — | none | No | None | No (bundled into the UI) | Yes: shown in the profile UI | Input options | UNVERIFIED | Treatment names shown to users are seed data | source line |
| RT-PUB | `frontend/public` seeds and images | UNKNOWN (Oct 2025 seeds) | `frontend/public/accommodations.json` (4), `treatments.json` (15), `wallpapers/` (6 files) | Oct 2025 | UNKNOWN | RIGHTS_NOT_ESTABLISHED; stock-image terms unrecorded (24 image references, GA) | 23 records (GA) | — | none | UNKNOWN | None | No | Static assets | UI | UNVERIFIED | Image licences unknown | GA §1 |

### 2.2 Public source data (not in the runtime)

| Data ID | Dataset / source | Publisher / owner | Original location | Source date | Retrieval date | License / rights | Raw records | Processed records | Transformation | AI involvement | Human review | Active KB | Runtime use | Intended purpose | Verification status | Limitations | Evidence |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| PUB-MOH-BEDS | Hospital Beds by State and Hospital Type | Ministry of Health Malaysia, via data.gov.my | `https://storage.data.gov.my/healthcare/hospital_beds.csv` | page updated 2026-10-11; data as of 2024 | 2026-11-23 02:23 UTC (automated GET in an AI-assisted session) | **ATTRIBUTION_REQUIRED** (CC BY 4.0; licence sentence captured verbatim) | 6,828 rows (raw sha `97cb4cd9…`, re-verified) | 68 (sha `f1967771…`, re-verified) | Filter to 2024 national and state "All" rows; internal sum check passes for 17 states; no values altered | Collection run by an AI coding session; no AI content generation | Not independently checked | **No** | None | Evaluation and governance demonstration | retrieval_verified (hashes + licence text); counts are the publisher's | Aggregate public-sector beds only; no names, services, prices or private hospitals; portal terms page 404 | `data_provenance_v1/PROVENANCE_MANIFEST.json` |
| PUB-FE1-OPEN | `final_eval_v1` open-licence corpus (data.gov.my ×28 docs: MOH, Imigresen, Prasarana/MOT; World Bank WDI ×4) | the named public agencies; World Bank | `final_eval_v1/dataset/sources.csv` (per-document URL and content hash) | per source (e.g. 2026-10-11) | 2026-12-01 | **ATTRIBUTION_REQUIRED** (CC BY 4.0), per-document attribution text in `sources.csv` | raw files kept outside the repo; hashes in `slices/raw_hashes.json` | 32 documents (CC BY) | Slice → deterministic render to text → chunk (target 170 words) | Collection and rendering in an AI-assisted session; no AI rewriting of values ("no values altered") | Not independently reviewed | **No** | None | EVALUATION_ONLY | VERIFIED (licence screening) | Aggregates only: no facility-level fact, availability, price or clinical claim | `final_eval_v1/dataset/README.md`, `manifest.json` |
| PUB-FE1-WIKI | English Wikipedia, 11 articles (pinned revisions) | Wikipedia contributors | `sources.csv` | pinned revisions | 2026-12-01 | **ATTRIBUTION_REQUIRED + share-alike** (CC BY-SA 4.0) | 11 articles | 11 documents / 59 chunks (sections such as references and route tables dropped) | Truncate to 900 words, chunk | As above | None | **No** | None | EVALUATION_ONLY | PARTIAL (community-edited) | Descriptive only; redistribution must keep CC BY-SA | as above |
| PUB-V3-PAGES | RAG_DATASET_V3 provider and government pages (30 source rows, 14 entities, 9 KB entities referenced) | provider websites (Gleneagles, KPJ, others) and government portals | `rag_dataset_v3/SOURCE_REGISTRY.csv` | per page | 2026-11-25 12:54–12:57 UTC (automated read-only GET) | **Mixed**: KPJ **PROHIBITED** (bots forbidden; INC-01), Gleneagles **RESTRICTED**, others RIGHTS_NOT_ESTABLISHED | 30 source rows | 45 queries (21 dev / 10 validation / 14 test) | Verbatim excerpt matching against seed claims | AI-run fetch and matching | None | **No** | None | EVALUATION_ONLY (gate NOT_READY) | PARTIAL / UNVERIFIED per row | Not usable as rights-cleared evidence; it is the origin of the INC-01 classification. **The in-repo primary record of INC-01 was not found; the only trace is EX-05 citing project memory** | `rag_dataset_v3/`; `final_eval_v1/dataset/exclusions.csv` EX-05/06 |
| EXCL | Rejected candidates (IAED, AEDR, MPDS, KPJ, Gleneagles, MOH site pages, MHTC, Malaysia Airports, …) | various | `final_eval_v1/dataset/exclusions.csv` | — | checked 2026-12-01 | EXCLUDED / REFERENCE_ONLY | 14 | 0 | — | — | — | No | None | — | EXCLUDED | Official healthcare-travel guidance (MHTC) and airport accessibility have **no open source** in any corpus | exclusions.csv |

### 2.3 Synthetic and demo data

| Data ID | Dataset | Owner | Location | Records | AI involvement | Runtime use | Status | Limitation | Evidence |
|---|---|---|---|---|---|---|---|---|---|
| SYN-DEMO | Demo scenario `gocare-demo-jakarta-kl-knee-v1` | Project-authored | `ai_service/src/agentic/demo/scenario.py` (timestamp 2026-11-16) | 2 clinics ("Demo Orthopaedic Centre", "Demo Joint Care Clinic"), 2 flights ("Demo Air", "Demo Connect"), 2 hotels ("Demo Accessible Residence", "Demo Garden Suites"), 1 transfer, 1 rental service, 1 food option, 1 traveller profile ("Demo Traveller"), USD prices (e.g. 9,000–11,000; 220; 70 per night), synthetic recovery record, planner-stated accessibility | Authored with AI coding assistance; fictional by design | Demo mode only (`GOCARE_DEMO_MODE`); scripted agents call no tool | **SYNTHETIC** | Nothing in it is a real provider, price, flight, hotel, accessibility fact or availability; every name carries "(synthetic)" | scenario.py; `lib/planView.ts` "Synthetic demo data" labels |
| SYN-RAGv2 | RAG-method corpus v2 | Project-authored | `rag_method_v2/corpus_v2.json`, `queries_v2.json` | 52 records / 98 queries | single author, labels written before methods ran | None | **SYNTHETIC, EVALUATION_ONLY** (review `pending_owner_review`) | Fictional; cannot support provider claims | file headers |
| SYN-FIX | Regression fixtures (`frontend/test/fixtures/e5a_demo_workflow.json`, `e4_backend_catalogue.json`, `syn-hosp-*` test records, scripted model outputs in tests) | Project | test folders | UNKNOWN in total (many files) | generated from code runs | Tests only | SYNTHETIC | — | test sources |

### 2.4 Evaluation datasets

| Data ID | Dataset | Corpus it judges | Created | Size | Labels written by | Independent review | Status | What it can establish | Evidence |
|---|---|---|---|---|---|---|---|---|---|
| EV-KBL | KB lookup cases `gowell-kb-lookup-v1` | Runtime KB | 2026-11-17 | 30 cases (11 exact, 4 partial, 2 abbreviation, 4 variant, 6 not-in-KB, 3 ambiguous) | Developer, AI-assisted | None; owner acceptance on 2026-11-18 is recorded only in project memory, not in a repository sign-off | EVALUATION_ONLY | Lookup behaviour on known names; abstention | `kb_lookup_cases.json` (sha `26179563…`) |
| EV-RAG1 | RAG eval v1 / v1.1 / v1.2 | Runtime KB | 2026-11-20/21 | 30 / 49 / 49 cases | Developer, AI-assisted; errata ER-1..8 | None | EVALUATION_ONLY; **frozen (OD-09)** | Historical keyword metrics (Recall@3 1.000, P@3 0.421) | `rag_v1*/` |
| EV-RKBPQ | RKB-PQ v1.0 (planner-style queries) | Runtime KB | 2026-12-02 | 68 queries (21 dev / 47 held-out) | **AI_AUTHORED**; not human- or domain-reviewed | None | EVALUATION_ONLY | Basis of the BM25 admission (held-out nDCG@3 keyword 0.668 vs bm25 0.943) | `rkb_pq_v1_0.json` (sha `c3a5f398…`) |
| EV-FE1 | `final_eval_v1` questions (v1.0 frozen; v1.1 governance layer) | PUB-FE1 corpus (not the runtime KB) | 2026-12-01 / 02 | 41 questions (32 answerable, 4 conflict, 4 unanswerable, 1 clinical) | **AI evaluator**; mechanical checks G1–G6 PASS | **Human review PENDING** (blank reviewer columns) | EVALUATION_ONLY | Retrieval method comparison on open data (hybrid best, nDCG@3 0.918; runtime keyword 0.000) | `final_eval_v1/dataset/README.md`; `gt_v1_1/GROUND_TRUTH_V1_1_REPORT.md:3` |
| EV-AGENT | Agent scenarios v1 → v2.0.1 | scripted graph runs | 2026-11-20 … 23 | 19 / 20 / 40 / 40 scenarios | Developer, AI-assisted | None | EVALUATION_ONLY | Workflow behaviour with scripted models | `agent_eval/` |
| EV-FE1-SYS | `final_eval_v1` agent and system scenarios (AG-01..12, SYS-01..14) | scripted graph runs | 2026-12-01 | 33 graded completions + failure injection (6/6) | AI-assisted | None | EVALUATION_ONLY | Offline workflow behaviour (AG-11 later fixed) | `final_eval_v1/tables.md`; `test_final_eval_v1_*.py` |
| EV-LIVE | Live bounded scenarios L01–L10 | live model (free tier) | scenario set sha `dc7d099e…` | 10 scenarios | Developer, AI-assisted | None | EVALUATION_ONLY | 2026-12-01 run: 3 PASS / 6 FAIL / 3 UNCERTAIN; no journey completed | `final_closure_2026_12/LIVE_LLM_EVALUATION_REPORT.md` |
| EV-LIVE-OUT | Raw model outputs of the 2026-12-01 live run | Gemini (Google) outputs | 2026-12-01 | 120 requests | — | — | EVALUATION_ONLY | Evidence of that run only | `final_closure_2026_12/live/results/` |

## 3. Active KB vs. other data: five claims checked separately

| Claim | KB-HOSP/TRT/DOC/VISA/ACC | KB-AIR | MOH beds | final_eval_v1 corpus | V3 pages | Demo scenario |
|---|---|---|---|---|---|---|
| Listed in documentation | yes | yes | yes | yes | yes | yes |
| Stored in a database | yes (runtime KB) | yes | no (JSON) | no (JSONL) | no (JSON) | no (Python) |
| Included in a seed script | yes (`rag_setup.py` tasks) | yes | no | no | no | no |
| In the Active KB | **yes** | yes | **no** | **no** | **no** | **no** |
| Actually retrieved at runtime | **yes**, live mode only (BM25 default; probed) | not traced | no | no | no | **no**: demo mode calls no tool; cards come from `scenario.py` |

Can retrieval return records lacking adequate provenance? **Yes.** Every KB record lacks adequate provenance. The
safeguards are labelling, not exclusion:
- source labels are code-owned and never "verified";
- IC-2 grades KB location as `catalogue_recorded`, never `system_verified`, because no record is verified;
- a ranked lookup without a full query-word match is PARTIAL;
- there is **no rights filter**, so the KPJ record (provider classed PROHIBITED for collection) is returned.

## 4. Rights and permission gaps

| Gap | Severity (pilot) | Note |
|---|---|---|
| R-1 Real-named provider records with unrecorded origin, LLM-rewritten, retrievable in live mode | P1 | Replace with permissioned or provider-supplied data, or mark the KB synthetic and rename entities |
| R-2 KPJ record retained although KPJ sites are PROHIBITED for automated collection; INC-01 primary record missing from the repository | P1 | Owner decision: remove or quarantine the record; locate and file the INC-01 record |
| R-3 Doctor names of unknown origin (possible personal data) | P1 | Remove or anonymise before any pilot |
| R-4 Airport dataset licence not recorded | P2 | Record the repository licence or replace the source |
| R-5 Stock images and `frontend/public` seeds with unrecorded terms | P2 | Record licences or replace |
| R-6 No healthcare-travel guidance (MHTC) or official accessibility source with open terms | P1 for accessibility claims | Requires a permission request (external) |
| R-7 `LICENSE` is MIT © 2024 a third party; the FYP report says some data "is not publicly available or cannot be used directly" (OD-13) | P1 (owner) | Owner to confirm authorship and licence |
| R-8 All evaluation labels are developer- or AI-written | P2 (pilot evaluation) | Independent reviewer sign-off on EV-FE1 and EV-RKBPQ |

## 5. Data governance recommendations for a controlled pilot

1. **Separate data by purpose.** Runtime KB = only records with a recorded source, licence or permission, and a retrieval date. Everything else stays EVALUATION_ONLY or SYNTHETIC.
2. **Add per-record rights and verification fields** (`rights_status`, `source_url`, `retrieved_at`, `verified_by`, `verified_on`), and a fail-closed retrieval filter on `rights_status`. This is the deterministic rebuild direction already staged (`ai_service/kb_rebuild.py`, not activated).
3. **Remove or quarantine** KB-DOC and the KPJ record (R-2, R-3) before any user sees live output.
4. **Provider-supplied data under agreement** for any facility a pilot names; record the agreement reference.
5. **Clinician-reviewed recovery entries** (RT-REC) as the only way a recovery check can pass.
6. **Independent label review** for the evaluation sets used to justify retrieval choices.
7. **Change log per source**, with a re-check date (e.g. data.gov.my "next update" 2026-12-31) and revocation handling: remove, re-index, re-run the evaluation.
