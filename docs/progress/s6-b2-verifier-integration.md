# S6-B2-B / S6-B2-C — Verifier input integration and regression

Part of the S6-B2 phase (branch `overhaul/2026-11`). Base: `045948d`. Not committed: the changes are in
the working tree on top of `045948d`, with the earlier uncommitted P01, S6-B0, S6-B1 and S6-B2-A work
(S6-B1 and S6-B2-A accepted 2026-11-12, see `s6-b1-medical-recovery.md`, `s6-b2a-verifier-prompt.md`).

**Status: ACCEPTED** by the project owner on 2026-11-13, subject to the documented limitations.

## Objective
Close the two B2 integration defects found by the read-only audit without changing accepted behaviour:
the verifier input could not be JSON-encoded when an option carried a datetime, and the verifier was sent
the whole user profile. Then (owner decision 2026-11-13) close the latent path by which an agent patch
could change the user-entered `origin_city` that the verifier uses as departure evidence.

Source files changed in B2-B/C: `graph/subgraphs/travel_subgraph.py`, `agents/verification_agent.py`
(serialization and allowlist); `models/profile.py`, `graph/state.py` (`origin_city` boundary).

## Final contract
- **Serialization.** `_safe_dump` (`travel_subgraph.py`) dumps models with `model_dump(mode="json")`:
  datetimes become ISO 8601 text, nested models plain dicts. Non-model values are returned unchanged, so
  anything still not JSON-compatible fails explicitly at encoding instead of being converted or dropped. It
  is used only for the verifier input. `VerificationAgent.verify_plan` encodes each input section through
  `_encode`: strict JSON (`allow_nan=False`); any non-JSON value raises a `TypeError` naming the section and
  scope before any model call, and the caller's existing handling turns that into INCOMPLETE
  (`verifier_exception`).
- **Profile allowlist.** `_prepare_verification_data` sends the selected flight and hotel whole (JSON mode)
  and, from the profile, only `_VERIFIER_TRIP_FIELDS = ("origin_city", "departure_date",
  "estimated_budget")` and `_VERIFIER_PREFERENCE_FIELDS = ("accessibility_needs", "preferred_airlines")`, via
  `_verifier_profile`. Missing values are null, never filled in. Model and restored dict profiles give the
  same result.
- **`origin_city` trust boundary** (owner decision 2026-11-13, option B). `origin_city` is user-entered:
  the required "Departure City" field on the profile page, sent as `session_state.user_profile.originCity`
  and read by `UserProfile.from_legacy` into a full `UserProfile` on each new plan. Agents may read it
  but cannot change it: `TripPatch` has no `origin_city` field (`models/profile.py`), so a structured
  patch, a structured dict and profile-tool output all drop it, and a legacy dict merged onto an existing
  profile cannot change, clear or fill it in (`_PROTECTED_USER_TRIP_FIELDS` in `graph/state.py`, applied
  with the unchanged `_PROTECTED_TRIP_DATES`). Only a new-plan request sets it. Restored checkpoints hold
  the stored `UserProfile` and are not re-merged, so restoration adds no overwrite path. It stays in the
  verifier allowlist as the user's departure evidence.
- **Destinations excluded.** `destination_country` and `medical_destination_city` are both excluded and
  neither is supplied to the verifier (owner decision, 2026-11-12). Neither has a validated, user-confirmed
  source: the current profile page has no input for them, nothing validates them, and they enter the
  profile only through legacy stored keys (`UserProfile.from_legacy`, legacy-dict merge) or an agent
  `TripPatch`. The location check therefore remains an evidence gap for every session until a validated,
  user-confirmed destination source is implemented. The B2-A prompt text and semantics are unchanged.
- **System-owned medical data.** No medical-plan field and no recovery data are passed to the LLM. Clinic
  fields (`treatment_name`, `clinic_name`, `clinic_location`) are medical-planner output with the default
  `"Unknown"`, not validated evidence. The medical-recovery check is the system's own and is never delegated
  to the model.

### Fields sent to the verifier
| Field | Source | Why the verifier needs it | If absent or invalid |
|---|---|---|---|
| `flight` (whole option) | `final_selected_flight` (`FlightOptionSummary`) | location, departure, cost checks | evidence gap (prompt) |
| `hotel` (whole option) | `final_selected_accommodation` (`AccommodationOption`) | location, cost, stated-needs checks | evidence gap (prompt) |
| `current_trip.origin_city` | profile request (user-entered; agents cannot change it) | departure check | null → evidence gap |
| `current_trip.departure_date` | profile request, validated at the request and by the recovery check | departure check | the verifier only runs after a recovery PASS, so it is present |
| `current_trip.estimated_budget` | profile request, as stored | budget check | null → budget check skipped |
| `preferences.accessibility_needs`, `preferred_airlines` | profile (user); default `[]` = not stated | stated-needs check | `[]` → nothing to check |

Not sent: `destination_country`, `medical_destination_city`, identity (`user_id`, `session_id`, `name`),
`nationality`, `age`, `medical_history`, `past_trips`, `planner_feedback`, `immediate_context`, dietary
needs, allergies, `num_guests` (not used by any check), `travel_class_preference` and
`preferred_hotel_tier` (non-empty defaults would look like stated needs), the medical plan, and all
medical-recovery data: `treatment_date`, `return_date`, `required_recovery_days`,
`recovery_days_attested`, `medical_recovery`.

## B2-C tests
`ai_service/test/agentic/test_s6b2b_verifier_input.py` (new, 37 tests), through the real
`_prepare_verification_data`, `_run_verify_travel` and `VerificationAgent`; only the model boundary
(`get_model`, `create_agent`) is a deterministic fake, so no Gemini/Groq call can happen.
- Serialization S1–S5: datetime provenance → ISO text; nested models, lists, dicts and nulls preserved;
  JSON round trip back to the same models; non-models unchanged; datetime, NaN, infinity and arbitrary
  objects fail explicitly before any model call.
- S6/S6b: a real model holding nested datetimes goes through the real `_safe_dump` and the real
  `verify_plan` encoding (ISO 8601 text arrives at the fake model boundary); the same model dumped in Python
  mode is refused by that boundary before any model call.
- Input P1–P8: exact allowlist; identity, medical and recovery data absent; missing values stay null (not
  filled from the hotel or the clinic); defaulted preferences not shown; restored dict profiles; costs and
  budget keep their stored values and currencies; every profile field the prompt's checks use is present.
- Integration I1–I6: the real path completes and the model receives the minimal JSON payload; the travel
  agent uses the B2-A prompt and `VerificationOutput`; model errors and unserializable input are
  fail-closed INCOMPLETE with the recovery result kept; a failing recovery check still never calls the
  verifier; model PASS/REVISE still decided by `accept_verdict` and `is_pass_for`.
- Destinations D1–D6 (12 cases): a legacy key for either field, and every patch path (TripPatch, structured
  dict, profile tool output, legacy dict), cannot bring a destination into verifier input; no destination
  is inferred from stored fields, free text, the hotel or the clinic; the trip part holds exactly the three
  fields; a missing trusted destination stays an evidence gap; the real verifier payload carries none.
  (2026-11-14, after acceptance: D2 asserted that the patch paths still *write* the destination. Since the
  User Intent Sovereignty lock they no longer do, so D2 now asserts `(None, None)`; its verifier-input
  assertion is unchanged. See `w2-master-execution-2026-11-14-v2.md`, Wave 2.)
- Scratch-only mutation checks (Python-mode dump, full profile, lenient encoding, destinations restored)
  were run during implementation and each made the suite fail; they were not re-run for this record.

### `origin_city` boundary tests
`ai_service/test/agentic/test_s6b2b_origin_city.py` (new, 25 tests), through the real reducer, tool-output
collector, profile tool and `VerificationAgent` (fake model boundary only).
- O1–O3b: `TripPatch` has no `origin_city`; a validated `UserProfilePatch`, `TripPatch(**kwargs)` and a
  structured dict cannot change or clear it (control: `num_guests` still applies); profile-tool output loses
  it while its preferences apply; the real `update_user_preferences` tool cannot produce a trip patch.
- O4–O5: a legacy dict (camelCase, snake_case, `None`, empty) cannot change, clear or fill in the origin;
  other fields still apply and the stored dates are unchanged; a legacy dict still builds a new profile.
- O6–O7b: a new-plan request still sets the user's new origin; a restored patch drops `origin_city` and a
  restored profile keeps it; preference patches still apply.
- O8–O9b: the allowlist is unchanged; after an agent attempt the verifier input, and the real verifier
  payload, hold the user's origin and not the agent's value.

Updated to the new rule (date assertions unchanged; `medical_purpose` now shows that the rest of a patch
still applies): S6-B1 PP2–PP4 and I17 (`test_s6b1_profile_dates.py`, `test_s6b1_verify_integration.py`),
S6-B0 P2 and P4 (`test_s6b0_treatment_date_contract.py`), `test_state.py::test_merge_legacy_flat_dict`.
These 11 cases were the only failures against the new code before the update; the suite counts are
unchanged.

Scratch-only mutation checks over the new and updated files (194 tests): restoring `origin_city` to
`TripPatch` → 19 failures; removing the legacy-merge protection → 9 failures.

## Test evidence (2026-11-13, after the `origin_city` change)
| Command (from `ai_service/test/agentic` unless noted) | Result | Exit |
|---|---|---|
| `python -m pytest -q test_s6b2b_origin_city.py` | 25 passed | 0 |
| `python -m pytest -q test_s6b2b_verifier_input.py` (B2-B/C) | 37 passed | 0 |
| `python -m pytest -q test_s6b2a_verifier_prompt.py` (B2-A) | 49 passed | 0 |
| S6-B1 (`test_s6b1_recovery_check.py`, `test_s6b1_verify_integration.py`, `test_s6b1_profile_dates.py`) | 205 passed | 0 |
| S6-B0 (`test_s6b0_treatment_date_contract.py`) | 42 passed | 0 |
| P0-1 / S3–S5 (`test_p01_*.py`, 9 files) | 304 passed | 0 |
| Full backend `python -m pytest` (repository root) | 1082 passed, 0 failed, 9 skipped, 8 xfailed, 0 XPASS | 0 |
| `python scripts/gen_frontend_types.py --check` (repository root) | in sync | 0 |
| `git diff --check` (repository root) | clean | 0 |

1082 = the previous 1057 + the 25 new tests. Skips need `GOCARE_TEST_POSTGRES_URI`; the 8 xfails are the
unchanged R5/R7/W2-3 gaps. The frontend suite and `tsc` were not re-run: no frontend, schema or
generated-contract file changed (`TripPatch` is not in the generated contract; the schema check confirms).

## Compatibility
Directly tested: recovery BLOCK/INCOMPLETE gating and the recovery PASS requirement (S6-B1 suites, I5);
S3 acceptance, S4 timeout, S5 finalize guard and re-approval (P01 suites); B2-A prompt (49 tests, unchanged
file); HITL, session and redo (R2b/R3/S1 suites, within the full run). By inspection: `_safe_dump` in
`travel_subgraph` has no other caller; logistics and the budget tool keep their own helpers. `origin_city`
change: no production node merges a legacy dict onto an existing profile (the new-plan request replaces the
profile, redo copies it and changes only `immediate_context`, subgraphs return `UserProfilePatch`), so the
legacy-merge protection changes no production flow; the only profile tool already emitted preferences only.
`TripPatch` is internal (not in the generated frontend contract). The S6-B0/B1 date rules are unchanged.

## P0-1 status (read-only review)
The V1–V9 issue list is not defined in the repository, so no V item is closed here.
| Item | Status | Evidence |
|---|---|---|
| S1–S5 (redo session check, S3 acceptance, S4 timeout, S5 finalize guard and re-approval) | RESOLVED by accepted S1–S5 | P01 suites (304 passed), R3/S1 suites in the full run |
| Treatment date, recovery check, verifier prompt | RESOLVED by accepted S6-B0 / S6-B1 / S6-B2-A | 42 / 205 / 49 passed |
| B2 serialization defect (verifier input) | RESOLVED by this record, accepted 2026-11-13 | S1–S6b, I1, I4 |
| B2 profile over-sharing to the verifier | RESOLVED by this record, accepted 2026-11-13 | P1–P8, D1–D6, I1 |
| `origin_city` agent overwrite (latent) | RESOLVED by this record, accepted 2026-11-13 | O1–O9b, PP2–PP4, I17, mutation checks |
| V8 PolicyRunner integration | OPEN | `graph/policy_routing.py` exists but the graph does not import it; the graph uses only `BUDGET_TOLERANCE` from `policies/` |
| R5, R7, W2-3 | OPEN | the 8 xfails in the full run |
| V1–V7, V9 | NOT VERIFIED | definitions not available in the repository |

## Known limitations and unverified areas
- Real Gemini/Groq behaviour not tested (deterministic fake only).
- Firebase and PostgreSQL integration not exercised (Postgres-only tests skipped).
- The location check is an evidence gap for every session until a validated, user-confirmed destination
  source exists.
- `origin_city` is protected from agents but is free text: the backend does not validate or normalise it
  (the profile page only requires it to be non-empty).
- Airport codes are not resolved to cities or countries; those matches remain evidence gaps.
- Hotel totals and flight prices depend on the travel planner and data sources; `Money.currency` defaults
  to USD, so a defaulted currency looks stated.
- The "Retry the verification" wording for deterministic failures is unchanged (separate scope).

## Next
Owner review and acceptance. No further B2 or Week 2 work is started.
