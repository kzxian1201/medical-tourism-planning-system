# 02 — Data governance and live-data readiness (2026-12-04)

**Status:** PASS (governance mechanism) · BLOCKED (live data: no approved record)

**Evidence classes:**
- STATIC: register and policy.
- UNIT and INTEGRATION: real SQLite KB and graph.

## Preserved, not rebuilt

These are the previous sprint's work, unchanged in this one:
- the five dispositions;
- the eight-check promotion gate;
- register v1.1.

Source:
- `ai_service/src/agentic/policies/data_governance.py`, policy 2.1;
- `policies/runtime_record_register.json`.

## Figures re-verified (STATIC)

| Item | Count |
|---|---|
| Records | 6,667 |
| LIVE_APPROVED | 0 |
| QUARANTINED_PENDING_RIGHTS | 6,659 |
| EXCLUDED_PROHIBITED | 1 (KPJ) |
| WITHHELD_PERSONAL_DATA | 7 (doctors) |

The KB sha256 `0784932f…` is unchanged. Hashes of the previous evidence package verify 119/119.

**No record was promoted.** None has human approval evidence. The live KB stays empty by design.

## Acceptance tests

| Requirement | Evidence | Result |
|---|---|---|
| Unapproved, quarantined, staged, prohibited and withheld records never reach runtime retrieval, under all 4 strategies | `test_staged_live_lifecycle_20261204.py`, `test_record_level_governance_20261204.py` | PASS |
| Rebuild or reload cannot bypass the gate | Eligibility is computed per record on every read, from the record's own provenance and the register, not from a cache. KB rebuild tests are in the record-level module. | PASS |
| Seed-data readers (catalogue, budget, IC-2) use the same lifecycle | Record-level module | PASS |
| Frontend pick-lists cannot reintroduce seed records | `frontend/test/f1_profile_vocabulary.test.mjs` | PASS |
| Historical fixtures available only through designated mechanics tests | Audited set of 15 modules | PASS |
| **Live planner with an empty live KB** | `test_empty_kb_abstention_20261204.py`: governance withholds every synthetic record and the run is diagnosed as abstention | PASS (new) |
| **Record names with spelling variants** | `test_output_safety_boundary_20261204.py::test_kb_record_name_variant_is_excluded_like_the_exact_name`: "K.P.J. …" is prohibited, "Glen Eagles …" restricted | PASS (new) |

## Freshness policy: an owner decision

The promotion gate requires `last_verified_on` to be within 365 days.
- **Hospital-level facts** (name, address, specialities) change slowly, so a year is plausible.
- **Prices, package costs and accreditation status** can change within months. If prices are ever promoted, one year is probably too long.

This sprint **did not change** the window. It is recorded as owner decision **OD-PR-02**: a per-field or per-category freshness window.

## What blocks live data

Promotion needs the following for each record:
- source identity;
- per-field evidence;
- a rights basis that permits redistribution;
- freshness within the window;
- human approval: owner or independent reviewer, never an LLM.

None of these exist for any current record. The block is external (rights and owner approval), not engineering.
