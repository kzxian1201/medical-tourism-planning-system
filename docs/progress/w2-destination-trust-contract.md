# Destination Trust Contract

Branch `overhaul/2026-11`, base `045948d`. Not committed.

Status:
- **Agent lock: IMPLEMENTED — OWNER REVIEW REQUIRED** (2026-11-14; v2 report §7.2, re-confirmed in
  this run).
- **Trust gate, confirmation flow and fixture migration: BLOCKED** (below).

Owner decisions: OD-1 (User Intent Sovereignty) and OD-2 (destination ownership), 2026-11-14.

## 1. Current implementation (audited 2026-11-14)
| Path | Behaviour |
|---|---|
| Frontend profile page (`pages/profile/index.tsx`) | **No destination input.** `SessionContext.medicalDetails.destinationCountry` exists but is never sent (`useMedicalAgent.ts` sends `profileData`) |
| New-plan request (`main._profile_from_request`) | `UserProfile.from_legacy` maps stored legacy keys `destinationCountry` / `medicalDestinationCity` if present, as plain `Optional[str]` with no validator and no provenance |
| Agent patches (`TripPatch`, structured dict, profile-tool output) | **Cannot set, change or clear either field** (lock, `models/profile.py`) |
| Legacy dict merged onto an existing profile | Cannot change, clear or fill them (`_PROTECTED_USER_TRIP_FIELDS`, `graph/state.py`) |
| Checkpoint restore | Restores the stored profile as is; a restored patch loses the fields |
| Verifier input | Excludes both fields (`_VERIFIER_TRIP_FIELDS`); its prompt treats a missing destination as an evidence gap. **Not enforced in code**: `accept_verdict` does not see the destination |
| Medical prompt (C7) | The destination is the user's choice and must never be replaced; if missing, the agent does not choose one |

Evidence:
- `test_w2_destination_intent_lock.py`: 11 passed in the full run of 2026-11-14.
- Mutants from v2: removing the legacy lock fails 7 tests; restoring the TripPatch fields fails 9.

## 2. Lifecycle (design)
There are four states: USER_SELECTED (entered by the user), AGENT_SUGGESTED (in an agent's answer
only), SYSTEM_VERIFIED (facts checked against a reference) and USER_CONFIRMED (the user authorised
this exact value for this plan). Only USER_CONFIRMED is trusted evidence.

| Event | Rule |
|---|---|
| New plan | The request carries `destination = {country, city}` from a user input field. The system validates it against the reference (D-1) and stamps `destination_provenance = {state: USER_CONFIRMED, value, confirmed_at, source: "new_plan_request"}`. The stamp is system-owned and hidden from LLM and frontend schemas (as `recovery_days_attested`) |
| Editing an existing plan | Only through a new-plan request or an explicit change event (below); never by a patch |
| Agent suggestion | Text plus an optional structured `suggested_destination` in the proposal. It never touches the profile (implemented) |
| User accepts an exact alternative | A dedicated decision type in the API, carrying the exact suggested value, is validated against the pending suggestion. It records the new value, the previous value (history), the new stamp, and clears `travel_verification`, the selected flight and hotel, `logistics_plan` and approvals; the gates then run again |
| User rejects or ignores | Nothing changes (implemented: agents cannot write it) |
| Profile update | A Firestore profile change takes effect only on the next new-plan request |
| Legacy checkpoint or session restore without a stamp | Untrusted → INCOMPLETE, never finalize (as S6-B1 D7 for dates) |
| Destination changes after verification | The verifier PASS is bound to the destination it checked (like the `is_pass_for` pair); any other destination → not PASS |

## 3. Reference source (D-1)
| Option | Evidence | Trade-off |
|---|---|---|
| **A. `ai_service/src/data/country_metadata.json`** (committed `90ad8a8`) | `Malaysia` and `Thailand`, each with `medical_hubs` and a `default_hub` | Already in the project and matches the supported market. Its hubs mix cities and states ("Selangor", "Johor") and do not match `hospitals.json` city names ("George Town" vs "Penang") |
| B. ISO 3166-1 as a reviewed static list | none in the project; no package installed (`pycountry` and `babel` absent) | Complete countries, no cities; adds a data file |
| C. External airport JSON (`city_to_iata_code_tool` downloads `jbrooksuk/JSON-Airports` at runtime) | unvetted, network | Not acceptable as a trust source |

**Recommended: A** for countries. The owner should normalise its city list, for example to the
`hospitals.json` cities, with explicit aliases (Penang → George Town). That is a data decision, not
code. Until it is approved, city validation stays BLOCKED.

## 4. Hotel and flight matching (D-3; S6-B2-A rules as the baseline)
- **Flight origin:** match `origin_city` (user-entered, locked), as today.
- **Flight destination:** must match the confirmed destination **country**. Flights carry only
  `arrival_iata`/`departure_iata`, and nothing in the project resolves IATA to a country with a
  trusted source. So the match is an **evidence gap**, and is never inferred from the code or from
  model text, until an approved IATA→country table exists.
- **Hotel:** its structured city (or country) must equal the confirmed city, after the approved
  aliases. A missing city is an evidence gap.
- **Different country:** never accepted, whatever the price.

## 5. Gate: BLOCKED
1. **What is missing:**
   - a user input and confirmation path (no UI field, API field or confirmation event);
   - an approved city reference (D-1);
   - an IATA→country source (D-3).
2. **Why it matters:** the gate ("no USER_CONFIRMED destination → INCOMPLETE, verifier not called")
   is correct, but with no path to USER_CONFIRMED it would stop **every** real plan.
3. **Evidence checked:**
   - frontend profile page and session context; API request model;
   - `country_metadata.json`, `hospitals.json`, `accommodations.json`;
   - installed packages;
   - the v1 scratch gate experiment (281 failing tests in 17 files).
4. **Options:**
   - (a) approve the UI, API and stamp design, then implement gate and migration together;
   - (b) gate now, with all plans stopping;
   - (c) keep prompt-only enforcement.
5. **Recommended:** (a).
6. **Owner decision needed:**
   - approve the profile "Treatment country / city" fields and the new-plan stamp;
   - approve source A and its city normalisation;
   - choose the flight-country rule (evidence gap until an IATA table is approved).

**Fixture migration plan, once unblocked.** Of the 281 affected tests:
- Those whose fixtures represent a user's own request (graph-flow, P01, R2-b, R3 and S6 flows) get a
  stamped `confirmed_destination()` fixture.
- Tests about missing, legacy or untrusted data keep no stamp and must expect INCOMPLETE.
- No generic fixture gets a fabricated confirmation.

## 6. Tests required before the gate lands
- Missing destination → INCOMPLETE, verifier not called.
- Agent-suggested or system-verified but unconfirmed → INCOMPLETE.
- Confirmed → verifier called with both fields.
- An accepted alternative updates the value and invalidates the downstream evidence.
- A rejected alternative leaves it unchanged (covered today by DI2–DI5).
- A stale PASS from another destination → not PASS.
- A legacy checkpoint without a stamp → INCOMPLETE.
- Hotel in another city and flight to another country → not PASS.
