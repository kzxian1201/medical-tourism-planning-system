# Full regression report

| Field | Value |
|---|---|
| Date | 2026-12-02 |
| Code baseline | `overhaul/2026-11` HEAD `c20b21c` + uncommitted working tree (see `BASELINE_STATE.md`) |
| Evidence class | DETERMINISTIC_TEST (local) |


| Run | Command | Result | Notes |
|---|---|---|---|
| Backend full (first, after IC-2) | `pytest -q -p no:cacheprovider` via ram_watch_run | 3139 passed / 2 failed / 16 skipped (307.7 s) | failures: ai_service.test.agentic.test_e21_currency_evidence::test_the_graph_records_evidence_at_each_department; ai_service.test.agentic.test_s6b2b_verifier_input::test_D6_the_real_verifier_payload_carries_no_destination - IC-2 consequences, fixed by disclosed test updates |
| Backend full (final) | same | 3141 passed / 0 failed / 16 skipped (225.8 s) | final code |
| IC-1 targeted | `pytest test_ic1_treatment_identity.py` | 33 passed / 0 failed / 0 skipped (2.3 s) |  |
| IC-2 targeted | `pytest test_ic2_intent_sovereignty.py` | 32 passed / 0 failed / 0 skipped (1.7 s) |  |
| Auth / isolation / security | `pytest test_auth_api.py test_thread_isolation.py test_final_eval_v1_security.py` | 107 passed / 0 failed / 0 skipped (41.9 s) |  |
| Demo replay capture | `pytest test_ws_f_demo_replay_capture.py` (GOWELL_DEMO_REPLAY_OUT) | 3 passed / 0 failed / 0 skipped (2.2 s) |  |
| Frontend unit | `node --import ./test/support/register.mjs --test test/*.test.mjs` | 340 passed / 0 failed / 0 skipped of 340 (exit 0) | fixture regenerated |
| TypeScript | `npx tsc --noEmit -p .` | exit 0 |  |
| Lint | `npx next lint` | exit 0 |  |
| Build | `npx next build` | exit 0 |  |

Start / end (final backend): 2026-12-02T04:43:48Z -> 2026-12-02T04:47:39Z.
RAM gate 3.0 GB: every heavy run started above it; readings logged in `regression/ram_gate.jsonl`; minimum observed
free RAM 3.944 GB. No suite ran concurrently with another.
Skipped backend tests (16) are the pre-existing environment-dependent skips (unchanged count).
