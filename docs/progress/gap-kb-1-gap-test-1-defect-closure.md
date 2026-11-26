# Post-execution defect closure: GAP-KB-1 and GAP-TEST-1

Branch `overhaul/2026-11`, base `045948d`, uncommitted (D-6). Owner brief "Post-Execution Defect
Closure (GAP-KB-1 + GAP-TEST-1)", 2026-11-18. Preservation backup
`backup/gowellmy-preserve-20261117-2120` used read-only (cloned into a scratch folder, never modified).

**Status update 2026-11-18: GAP-KB-1 and GAP-TEST-1 ACCEPTED — CLOSED by the project owner.** GAP-KB-3 remains
open (addressed by the staged DATA-02 rebuild, `data-02-deterministic-kb-rebuild.md`). The original status
line below is kept as written.

Status: **implemented and tested, not owner-accepted.** Sections 1 and 2 were written before any code
was changed.

## 1. GAP-KB-1: knowledge-base record dates

### 1.1 Investigation (read-only; the database was copied to a temporary folder for every query)

| Step | Finding |
|---|---|
| SQLite schema | `knowledge_entities(entity_id, category, name, full_json, last_updated TEXT)`. One date column; `full_json` repeats it as `last_updated` and has `provenance.timestamp`. No separate created, effective or source-publication date exists. |
| Seed records | Column and `full_json.last_updated` agree for every row. Hospitals (8), treatments (5), doctors (7), accommodation (8): 2023-10-27 to 2025-05-23. Visa (5): four `2026-02-24`, one `2024-05-23`. Airports (6,632) and metadata (2): 2026-08-02 20:50, the moment the database was built. |
| Write semantics | `rag_setup.process_item`: airports and metadata take a "fast lane" that stores `datetime.now()`, the **load time**. Every other category goes through the LLM registrar (`KnowledgeRegistrarAgent`), whose prompt says "Ensure the `last_updated` field reflects today's date". |
| Source evidence | The seed files for hospitals, doctors, treatments and accommodation contain **no date at all**; their stored dates were written by the registrar at curation time and cannot be traced to a source. `visa_rules.json` gives `last_updated: 2026-02-24` for all five records; four stored rows agree, `indonesian_malaysia_medical` is stored as `2024-05-23`. |
| Lookup query | `medical_knowledge_base_tool.py` selects `last_updated` from the row (line 117) but never uses it. |
| Serialisation | The `KnowledgeEntity` payload (line 155) omits `last_updated`, so the model default `utc_now()` fills it; `_last_updated` (line 193) is then the time of the lookup. The comment above the payload ("Preserve DB timestamp if it is valid") describes code that is not there. |
| What the planner sees | LangChain turns the returned `KnowledgeBaseOutput` into text with `str()`, so both `results[*]._last_updated` and `matched_entities[*].last_updated` reach the medical, travel and logistics planners as today's date and time. |
| Presentation | Neither the frontend nor the API reads `_last_updated`. The E-4 catalogue matcher (accepted) reads the column correctly and the UI labels it "seed record dated X, not a verification date" (`frontend/lib/planView.ts`). |
| History | Commit `66c46b4` (2026-04-27) returned the stored `last_updated`. Commit `8c39020` (pre-overhaul snapshot, 2026-11-01) rewrote the tool around `KnowledgeEntity` and dropped the field. Stage 0 DB-1 later changed only the `conflict_warning` column handling. The defect predates the overhaul. |

**Why the baseline reported 0/29:** the runner compares each returned `_last_updated[:10]` with the
record's own column date; the tool returned the lookup day (`2026-11-17`) for all 29 returned results.

**What the date field means:** a date stored with the record when it was curated. It is not a
created date, an effective date or a source publication date, and it has not been verified. For
airports and metadata it is only the database load time. Old dates are not themselves the defect;
reporting the lookup time as the record date is.

### 1.2 Proposed change (bounded)

1. `models/common.py`: `KnowledgeEntity.last_updated` becomes `Optional[datetime] = None`, so a missing
   date stays unknown instead of becoming "now". The only other user is the offline ingestion path
   (`rag_setup.py` through the registrar), which is not run here; a registrar output without a date would
   now be stored as NULL (shown as unknown) instead of the ingestion time.
2. `medical_knowledge_base_tool.py`: take the stored date (column first, then `full_json.last_updated`)
   as a calendar date (`YYYY-MM-DD`, same as the E-4 catalogue). Unparseable or missing gives unknown.
   For `airport` and `metadata` the stored value is the load time, so the date is unknown. Each result
   carries `_last_updated` (the date or `null`), `_date_status` (`recorded_unverified` or `unknown`) and
   a `_date_note` that says the date is a seed record date, not a verification date, and does not show
   that the information is current.
3. Unchanged: query matching, ranking, the top-3 limit, provenance, conflict handling, the E-4 catalogue,
   the E-2 budget tool, the database file, the seed files, the prompts and the 30-case dataset.

Not fixed (data, needs the owner): the registrar-written dates with no source and the visa row that
contradicts its seed file. Recorded as GAP-KB-3.

## 2. GAP-TEST-1: collection-config tests and the B1 isolation guard

### 2.1 Reproduction

The 3 failing tests are the F5 checks in `test_pytest_collection_config.py`:
`test_duplicate_test_file_names_are_reported_with_both_paths[two-plain-dirs]`,
`[package-and-plain-dir]` and `test_unique_test_file_names_are_not_reported`.

| Tree | A: plain `python -m pytest` | B: repository root on `PYTHONPATH` |
|---|---|---|
| Working tree (2026-11-18) | 3 failed, 5 passed | 8 passed |
| C: restored preservation backup (B1 present, **no W2-3 code**) | 3 failed, 5 passed | 8 passed |
| Pristine HEAD `045948d` (before B1's conftest change) | 8 passed | 8 passed |

Failed assertions: `assert code != 0` is not reached as intended; the subprocess exits with an internal
error, so the duplicate-name tests fail on `"duplicate test file name" in out`, and the unique-name test
fails on `assert code == 0` (`assert 1 == 0`). The subprocess output ends in
`conftest.py, line 78, in pytest_unconfigure: from ai_service.src.agentic.graph.server import GraphServer
ModuleNotFoundError: No module named 'ai_service'` (the same import in `pytest_configure`, line 49, fails
first).

### 2.2 Root cause

- The F5 tests build a throwaway tree in the system temp folder, copy the real
  `ai_service/test/conftest.py` into it, and run pytest there as a subprocess with the throwaway root as
  the working directory. They were written at `045948d`, when the conftest had collection rules only.
- B1 (DB-INC-2, accepted 2026-11-17) added `pytest_configure` / `pytest_unconfigure`, which import
  `ai_service.src.agentic.graph.server` to install the database guard.
- `ai_service` is not an installed package; it is importable only because the working directory or
  `PYTHONPATH` contains the repository root. In the throwaway tree neither does, so the copied conftest
  cannot import the package and pytest stops.
- Under B the subprocess inherits `PYTHONPATH`, so it passes.

Classification: caused by the **test harness** (the F5 subprocess environment), exposed by the accepted
B1 guard; environment-specific; **predates W2-3** (it fails in the restored backup, which has no W2-3
code). The guard itself is correct.

### 2.3 Proposed change (bounded, test harness only)

- `test_pytest_collection_config.py`: the F5 subprocesses get the repository root prepended to
  `PYTHONPATH`, so the copied conftest imports the same package it imports in the repository. This makes
  the throwaway tree behave like the real one; it does not skip, catch or soften anything.
- Add one F5 check that runs a test inside a throwaway tree and confirms the copied guard is installed
  and refuses an unapproved PostgreSQL URI (a `.invalid` placeholder, never contacted), so the
  harness fix is shown not to bypass B1.
- `ai_service/test/conftest.py` (the B1 guard) is **not** changed. Rejected alternative: catching
  `ImportError` in the conftest hooks, which would silently disable the guard when the package cannot be
  imported.

### 1.3 Addendum found during implementation

The first new regression test (`test_old_seed_data_is_not_presented_as_recently_verified`) showed a second
leak of the same defect: the tool also built `provenance` without the stored `provenance.timestamp`, so
that field defaulted to the lookup time too. A first attempt made `DataProvenance.timestamp` nullable;
`test_frontend_contract_schema.py` failed because `DataProvenance` is part of the generated frontend
contract. That attempt was reverted (the field and its description are back to the original; the
generated contract files are byte-identical to the preservation backup). Instead:

- `RecordProvenance(DataProvenance)` in `models/common.py`: same fields, but `timestamp` is the stored one
  or `None`. Only `KnowledgeEntity` uses it; a plain `DataProvenance` is still accepted there with its own
  values. The existing `normalize_timestamp` validator now lets `None` through (only reachable through
  `RecordProvenance`).
- The tool passes the stored `provenance.timestamp` (unknown for airports and metadata, which store the
  load time).

## 3. Results (2026-11-18, all offline)

| Check | Command | Result |
|---|---|---|
| GAP-KB-1 focused | `pytest ai_service/test/agentic/test_gap_kb1_record_dates.py` | 26 passed |
| Negative control | same file (constants inlined) against the pre-fix code in the restored backup | 23 failed, 3 passed (the 3 are invariants: dataset hash, matching, other callers' default) |
| Knowledge base, models, E-4, contract | `test_medical_knowledge_base_tool.py`, `test_kb_schema_compat.py`, `test_models_common.py`, `test_e4_medical_catalogue.py`, `test_frontend_contract_schema.py` (+ KB-1 file) | 89 passed |
| 30-case lookup evaluation | `python ai_service/evaluation/run_kb_lookup_eval.py --out ai_service/evaluation/kb_lookup_results_2026-11-18.json` | tool top-1 20/21, Recall@3 0.952, MRR 0.952, abstention 6/6, ambiguity-safe 3/3, date 29/29 (was 0/29); catalogue unchanged; all 58 returned id lists identical to the baseline |
| GAP-TEST-1 | `test_pytest_collection_config.py`, plain and with `PYTHONPATH` | 9 passed / 9 passed |
| Guard negative control | the new guard check in the pristine-HEAD clone (conftest without the guard) | fails as intended |
| B1 isolation | `test_test_db_isolation.py`, `test_e5b_b1_demo_disclosure.py` | 24 passed |
| W2-3 focused | `test_w2_3_budget_validation.py`, `test_w2_known_gaps.py` | 61 passed |
| E-2 business | `test_e20_currency_evidence_boundary.py`, `test_e21_currency_evidence.py`, `test_e22_budget_lite.py`, `test_calculate_budget_tool.py`, `test_graph_flow.py` | 142 passed |
| Registry consistency | `test_evaluation_registry.py` | 51 passed |
| Full backend, documented command | `GOCARE_RUN_REPORTS=0 python -m pytest -q` (no `PYTHONPATH`) | **1,752 passed, 9 skipped, 0 failed** |
| Full backend, `PYTHONPATH` = repository root | same | 1,752 passed, 9 skipped, 0 failed |
| Frontend | `node --import ./test/support/register.mjs --test "test/*.test.mjs"` | 281/281 (no frontend file changed; TypeScript and build not rerun) |

Unchanged: knowledge base sha256 `0784932f…`, dataset `26179563…`, the 2026-11-17 baseline file,
`ai_service/test/conftest.py`, the generated contract, E-2 budget code, and the preservation backup
(manifest re-verified).
