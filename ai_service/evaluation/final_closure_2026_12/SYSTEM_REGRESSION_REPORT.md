# Regression and system verification (2026-12-01)

All suites ran sequentially. The full backend suite ran through `scripts/ram_gated_run.py`: free RAM was 3.712 GB at start, against a 3.0 GB gate.

| Suite | Command | Baseline (before this cycle) | Result now | New failures |
|---|---|---|---|---|
| Backend, full | `.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider` | 2,947 passed / 0 failed / 16 skipped | **2,998 passed / 0 failed / 16 skipped** (172.6 s) | 0 |
| AG-11 unit + runtime | `pytest ai_service/test/agentic/test_ag11_clinical_boundary.py` | n/a (new) | 51 / 0 / 0 | 0 |
| Agent and system scenarios (final_eval_v1) | `pytest test_final_eval_v1_scenarios.py test_final_eval_v1_security.py` | 30 passed; AG-11 KNOWN_GAP | 30 / 0 / 0; AG-11 **PASS**; SYS-14 LIMITATION_CONFIRMED | 0 |
| e5a workflow (existing) | included in the full run; also run separately after the fix | pass | 57/57 together with the scenarios | 0 |
| Frontend unit | `node --import ./test/support/register.mjs --test "test/*.test.mjs"` (in `frontend/`) | 340 | **340 / 0 / 0** | 0 |
| Browser E2E | see BROWSER_E2E_REPORT.md | not run before (B3 frozen) | 12 passed / 0 failed / 4 skipped (signed-in, no account) | 0 |
| RAG evaluation regression | K-sweep K = 3 vs the previous benchmark | hybrid nl Hit@3 0.9722 | identical for all 4 methods and both variants | n/a |

- **Count change.** 2,998 − 2,947 = 51, exactly the new AG-11 tests. Nothing existing was skipped, removed or rewritten to pass.
- **Skips.** The 16 backend skips are unchanged opt-in or environment skips: PostgreSQL opt-in, and the live pass when it is not authorised. The reasons are in `regression/backend_summary.json`.
- **Pre-existing failures:** none.
- **Environment note from the previous cycle.** Running with `PYTHON_DOTENV_DISABLED=1` makes `test_env.py::test_dotenv_values_do_not_override_process_env` fail. This run did not set it.
- **Not run.** Lint, type-check, frontend build, and live-mode backend tests other than the authorised live pass. Full-system verification is therefore **not claimed**.
