# E-5.0 / E-5A — Demo mode and offline workflow validation: acceptance record

Part of the E phase (branch `overhaul/2026-11`). Base: `045948d`. Not committed (owner decision D-6).

**Status: ACCEPTED** by the project owner on 2026-11-16, in conversation ("Owner Final Acceptance —
E-5.0 + E-5A"), for Concept Demo readiness, not production readiness. This repository record was
written on 2026-11-17 from that decision; it adds no new acceptance.

## What was accepted
- **E-5.0 demo mode** (`GOCARE_DEMO_MODE`, strict on/off parsing): all four model call sites (medical,
  travel and logistics agents, verifier) are replaced together by scripted agents
  (`ai_service/src/agentic/demo/`) whose output is parsed by langchain's own structured-output parser;
  no fallback to a live model; production refuses demo mode; startup fails closed on any broken
  scripted agent. One shared synthetic scenario (`demo/scenario.py`, `gocare-demo-jakarta-kl-knee-v1`):
  fictional names, `is_mock_data=True`, explicit treatment date, unknown prices null.
- **E-5A offline workflow integration / contract validation** (`test_e5a_workflow.py`): the scenario
  through the real FastAPI app, graph, pauses, Strict A recovery (PASS / INCOMPLETE / BLOCK), E-2
  budget, E-4 stamps and final proposal, with outbound network blocked and the real model paths trapped;
  plus the frontend rendering check `frontend/test/e5a_demo_workflow_view.test.mjs` on the workflow's
  real output (`frontend/test/fixtures/e5a_demo_workflow.json`).

## Evidence (as stated in the owner's acceptance)
- Backend 1,594 passed / 9 skipped / 4 xfailed; frontend 263/263; TypeScript 0 errors; build 11/11;
  C1 open gaps 54.

## Limitations carried forward (owner-accepted)
1. Demo budget values are labelled "reported by the planning assistant" rather than synthetic (later
   addressed in the frontend by E-5B B1).
2. Flight, hotel and logistics cards had no synthetic label (addressed by B1).
3. The final-page disclaimer was not demo-specific (addressed by B1).
4. `verification_passed` remains a pre-existing, unresolved field.
5. Demo mode then required a placeholder `GOOGLE_API_KEY` (removed by B1).
6. The scripted verifier is a deterministic stub, not an independent verification.
7. PostgreSQL, Firebase, browser interaction, deployment and concurrent users were not validated by E-5A.
