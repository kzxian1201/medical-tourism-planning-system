# IC-2: intent sovereignty beyond treatment identity

| Field | Value |
|---|---|
| Date | 2026-12-02 |
| Code baseline | `overhaul/2026-11` HEAD `c20b21c` + uncommitted working tree (`CHANGE_MANIFEST.json`) |
| Evidence class | Code inspection + existing tests |


| Dimension | Deterministic enforcement today | Evidence | Gap |
|---|---|---|---|
| Treatment identity | **Yes (IC-1, this closure)** | `test_ic1_treatment_identity.py` | undetermined cases rely on the pause |
| Origin city | Yes: agents cannot set/change/clear it (`UserProfilePatch` omits it; `_PROTECTED_USER_TRIP_FIELDS`) | `test_e5a_workflow` missing-origin; W05 | none found |
| Destination country / medical city (profile fields) | Yes, same mechanism (OD-2/OD-4) | `test_c7_prompt_integrity` C7-8 | - |
| **Clinic location vs the user's medical destination city** | **No.** The planner is told to keep the destination (prompt), but no code compares `clinic_location` with `medical_destination_city`; `DestinationPolicy` exists but is not wired into the runtime | inspection (`policies/destination.py`, no runtime caller) | a plan in another city reaches the pause |
| Budget | Yes (`budget_gate`: over-tolerance stops, invalid budget stops, unknown cost never zero) | AG-04, W04 | - |
| Dates / recovery | Yes (treatment-date contract, recovery check) | S6 tests, AG-05/06 | - |
| Accessibility needs | **No.** Passed to the logistics prompt only ("MUST adhere"); `AccessibilityPolicy` not wired; hotel choice not checked | inspection (`logistics_subgraph._build_logistics_prompt`) | a non-accessible hotel can be proposed |
| User selections at pauses | Yes (free text = HOLD; old sessions re-verified) | HL1-HL6, N4/N4b, S5 | - |

## Decision recommendation

**ACCEPT EXISTING HUMAN APPROVAL AS A DOCUMENTED LIMITATION** for clinic location and accessibility, for the current
scope (portfolio demonstration, demo mode, no pilot). Do **not** implement now.

Justification:
- Both are visible to the user at the approval pause (clinic name and location on the medical card; hotel details
  on the travel card) and the user must approve before anything proceeds; nothing is booked.
- Unlike treatment identity, a mismatch is not hidden by retrieval wording; it is shown as what it is.
- A deterministic city check needs a reviewed city/state reference (PD-1 "country/city reference source" is still
  pending) - otherwise it would itself guess ("Bandar Sunway" vs "Kuala Lumpur").
- Accessibility facts in the KB are mock / unverified, so a deterministic check would validate against unverified data.

Residual risk (accepted, if the owner agrees): a plan in a city other than the selected one, or a hotel without the
requested accessibility feature, can reach the approval pause; the user is the only guard. **Before any pilot**
this becomes IMPLEMENT: IC-2a (clinic city vs `medical_destination_city`, after PD-1) and IC-2b (accessibility needs vs
hotel `accessibility_features`, after the KB facts are verified).

This is a recommendation; it is not an owner decision.
