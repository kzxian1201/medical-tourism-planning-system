# E-3 — Medical recovery disclosure: acceptance record

Part of the E phase (branch `overhaul/2026-11`). Base: `045948d`. Not committed (owner decision D-6).

**Status: ACCEPTED** by the project owner on 2026-11-16, in conversation, including the legacy-plan
correction ("E-3 Owner Acceptance … proceed to E-4"). This repository record was written on 2026-11-17
from that decision; it adds no new acceptance. Concept Demo milestone, not production readiness.

## What E-3 does
The deterministic medical recovery check from S6-B1 (strict rules "Strict A"; accepted 2026-11-12, see
`s6-b1-medical-recovery.md`) is carried into the final proposal and shown on the final page:
- `FinalProposal.medical_recovery` (additive, optional) holds the check for the selected plan
  (`graph/graph.py` `_recovery_for_proposal`, also used for failed proposals).
- The final page always shows a recovery section: PASS ("Trip dates fit the recovery period"), BLOCK
  ("Trip dates do not fit…"), INCOMPLETE (missing information listed) or "Recovery not checked"
  (`frontend/lib/planView.ts` `toRecoveryView`, `FinalizedPlanDisplay.tsx`).
- Legacy correction: plans saved in older formats, or checks made for another plan, show "Recovery not
  checked", never a pass.

Unchanged and authoritative: PASS needs an actual `treatment_date` and planner-attested
`required_recovery_days`; available days = return date − treatment date; any missing evidence is
INCOMPLETE; a treatment date outside the trip or a short window is BLOCK; no trip-length or default
substitute. The section states that it is a scheduling check, not medical clearance.

## Evidence
- `ai_service/test/agentic/test_e3_recovery_disclosure.py`; `frontend/test/e3_recovery_view.test.mjs`
  (with a backend-generated fixture, `frontend/test/fixtures/e3_backend_recovery.json`).
- The S6-B1 suites (`test_s6b1_recovery_check.py`, `test_s6b1_verify_integration.py`,
  `test_s6b1_profile_dates.py`) stayed green.
- Suite totals at acceptance were reported in the conversation of 2026-11-16 and are not restated here.

## Limitations
- Required recovery days come from the planner (an LLM estimate, labelled "not clinically verified").
- Live model output for recovery days has not been evaluated (E-1 not executed).
