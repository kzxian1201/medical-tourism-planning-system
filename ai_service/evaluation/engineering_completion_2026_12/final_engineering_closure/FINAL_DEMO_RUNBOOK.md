# Final demo runbook

| Field | Value |
|---|---|
| Date | 2026-12-02 |
| Code baseline | `overhaul/2026-11` HEAD `c20b21c` + uncommitted working tree (see `BASELINE_STATE.md`) |
| Evidence class | Instructions |


1. **Environment:** free RAM >= 3 GB; no `FIREBASE_AUTH_EMULATOR_HOST` / emulator variables (startup refuses them);
   `GOWELL_KB_RETRIEVAL` unset (keyword default) unless the owner approved BM25.
2. **Backend (demo mode):** `PYTHON_DOTENV_DISABLED=1 GOCARE_DEMO_MODE=1 POSTGRES_URI= GOCARE_FIREBASE_PROJECT_ID=gowell-my-demo .venv/Scripts/python.exe -m uvicorn ai_service.main:app --host 127.0.0.1 --port 8000`.
3. **Verify demo mode:** `curl http://127.0.0.1:8000/health` -> `demo_mode: true`, `scenario_id: gocare-demo-jakarta-kl-knee-v1`;
   `curl -X POST http://127.0.0.1:8000/sessions` -> 401.
4. **Frontend:** `cd frontend && npx next dev -H 127.0.0.1 -p 3000`; sign in with the synthetic account (owner).
5. **Journey:** request "I need a knee replacement in Kuala Lumpur. I use a wheelchair." (profile: Jakarta -> Kuala Lumpur, 2026-12-01 / 12-03 / 12-22, USD 15,000, wheelchair).
6. **Agent planning:** two medical cards (synthetic clinics in Kuala Lumpur); plan 2 blocked by recovery days.
7. **Retrieval evidence:** cards show catalogue status ("reported by the planning assistant" for synthetic clinics).
8. **Intent validation:** hotel cards carry the accessibility notes ("stated only by the planning assistant ... not
   confirmed"; "No evidence that this hotel offers: Wheelchair access").
9. **User confirmation:** pick the plan, the flight, a hotel (choosing the step-free hotel shows it stands as your choice
   while the note says it is not treated as accessible), approve logistics.
10. **Final plan:** prices with currency, unknowns shown as unknown, "Suggestion only · not booked."
11. **Failure / abstention example:** free text at a pause holds; an unrecognised request is refused; over-budget asks for approval.
12. **Trace:** the decision trace / replay site; **shutdown:** stop both servers; clear the two credential variables.

Without the synthetic account, show the offline replay instead: `final_engineering_closure/demo/site/index.html`
(recorded demo-mode runs of the current code, **not** a live model).
