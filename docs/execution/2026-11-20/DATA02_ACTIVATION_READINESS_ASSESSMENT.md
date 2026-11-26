# Knowledge base: GAP-KB-1, E-2 seed prices and DATA-02 readiness (Phase 3, D-03 / D-04)

Status: GAP-KB-1 amendment **PROPOSED**; E-2 patch v2 **PROPOSED**; DATA-02 **READY FOR OWNER REVIEW**
(activation remains **GATED**). Active KB not modified; no database written. All experimental changes were
made only in the scratch clone (`scratchpad/p0/restore`, a byte-for-byte copy of the repository plus the
proposals).

## 1. GAP-KB-1 NULL-date amendment
- Defect is in the **test helper**, not in the retrieval: `_stored_dates` (`ai_service/test/agentic/
  test_gap_kb1_record_dates.py:186-189`) builds `str(lu)[:10]`, which turns NULL into the string `'None'`;
  the tool correctly returns `None`. Failure on the staged KB: `assert None == 'None'` (KB-01, `hosp_my_kl_01`).
- Retrieval preserves `None`; `_date_status` is `unknown` when no date exists; `recorded_unverified` stays
  distinct from `verified` (the tool's vocabulary never upgrades; DATA-06 tests).
- Amendment (2 lines; `kb-staging/proposals-20261120/gap-kb1-test-amendment.patch`): keep NULL as `None`;
  require `recorded_unverified` when a date exists and `unknown` otherwise. On the active KB every result has a
  date, so the amended assertions reduce exactly to the original ones: the accepted guarantee ("stored date or
  unknown, never the lookup time") is unchanged. Results (scratch): 26/26 on the staged KB, 26/26 on the
  active KB copy.

## 2. E-2 seed price compatibility
| Treatment | Seed min / max (USD by name) | Seed `cost_unit` | Registrar text price | Registrar `cost_unit` | Registrar date | Staged status / date |
|---|---|---|---|---|---|---|
| treatment_cardiac_01 | 15000 / 25000 | per procedure | — | per procedure | 2024-05-23 | unknown / none |
| treatment_ortho_01 | 10000 / 16000 | per knee | "$10,000 - $16,000" | per knee | 2024-05-22 | unknown / none |
| treatment_fertility_01 | 4000 / 8000 | per cycle | "$4,000 - $8,000" | per cycle | 2024-05-22 | unknown / none |
| treatment_plastic_01 | 3000 / 6000 | per procedure | — | (none) | 2024-07-24 | unknown / none |
| treatment_checkup_01 | 300 / 1000 | per package | "$300 - $1,000" | per package | 2024-05-23 | unknown / none |

Source: `ai_service/src/data/treatments.json` (no source URL, no date). Provenance in the staged KB:
`verification_status` unknown, `claims.unsupported_fields` includes the price and stay fields (DATA-05).

Findings:
- The three registrar price strings are exactly the seed pairs reformatted, with the **same `cost_unit`**, so
  the registrar was a lossless re-encoding for these. All five units are single-purchase units; no
  time-based unit (per night/day/session) occurs.
- Known semantic limit, unchanged by the patch: E-2 counts the range as one unit ("per knee", "per cycle");
  bilateral or multi-cycle treatment is not modelled. This is accepted E-2 behaviour.

Patch **v2** (`kb-staging/proposals-20261120/e2-seed-minmax-v2-calculate_budget_tool.patch`; supersedes
19 Nov v1): the existing registrar text fields are read first, unchanged; the seed pair counts only when both
bounds are finite, non-negative, non-Boolean numbers with min ≤ max **and** `cost_unit` is one of the four
units verified above. Anything else gives no seed range (unknown stays unknown; nothing becomes zero).

Isolated tests (`test_e2_seed_minmax_compat.py`, 24): supported pair; no date shown as no date; registrar
precedence; registrar path unchanged without a unit; 10 malformed pairs (missing, one bound, text, Boolean,
negative, reversed, None, no USD, other currency); 7 missing or unrecognised units (None, "", per night, per
day, per session, "USD", 5); NaN and infinity; reference-only when the model stated a price.
Negative control on unpatched code: 5 failed, 19 passed (the positive cases fail, as they must).

## 3. DATA-02 activation readiness
| Check | Evidence | Result |
|---|---|---|
| Staged identity | file sha `0acc8ef5f80833c7…` = fidelity report `out_db_sha256` = evaluation `db_sha256` | consistent |
| Active KB | `0784932f63534f09…`, unchanged; copy in `backup/gowellmy-preserve-20261118-1358/ignored-data/` | rollback copy exists |
| Fidelity | 33 records, 373 fields, 0 mismatches | pass |
| Retrieval ids | 58/58 returned id lists identical to the accepted 18 Nov results | pass |
| Provenance | 12 `recorded_unverified`, 21 `unknown`, 0 `verified`; 5 dated records (visa, from the seed) | as designed |
| Full suite, activation scenario (scratch: staged KB + E-2 v2 + GAP-KB-1 amendment) | `python -m pytest -q` | **1,814 passed, 15 skipped (PostgreSQL opt-in), 0 failed** |
| Full suite, inertness (scratch: active KB + E-2 v2, accepted test unchanged) | same | **1,814 passed, 15 skipped, 0 failed** |
| E-2 on real data | active KB: identical 3 ranges before/after v2; staged KB: 5/5 USD ranges, unknown date | pass |

**Status: READY FOR OWNER REVIEW.** Remaining gates: owner approval to apply the two proposals to the
repository (they touch accepted GAP-KB-1 and E-2 code/tests), the same full-suite result in the main
repository after applying them, then a separate activation decision. Activation procedure and rollback:
`docs/progress/data-02-deterministic-kb-rebuild.md` §7.
