# Final demo verification

| Field | Value |
|---|---|
| Date | 2026-12-02 |
| Code baseline | `overhaul/2026-11` HEAD `c20b21c` + uncommitted working tree (see `BASELINE_STATE.md`) |
| Evidence class | DEMO-MODE runtime (scripted agents) + recorded replay - NOT a live model |
| Replay capture | 3 passed / 0 failed / 0 skipped (2.2 s) |


## Checks

| Check | Result | Evidence |
|---|---|---|
| Demo mode enabled; `/health` exposes it | PASS | smoke: `demo_mode: true`, scenario `gocare-demo-jakarta-kl-knee-v1` |
| No emulator accepted as a substitute | PASS (tests) | `test_auth_api.py::test_at22_*` (startup refused with emulator variables) |
| No-token protected endpoints rejected | PASS | smoke: `/sessions` and `/chat/stream` 401 without and with an invalid token |
| Agent trace visible | PASS (replay) | `demo/site/index.html` built from the capture |
| Intent consistent; treatment preserved | PASS | demo journey: knee replacement throughout; IC-1 compatible |
| Clinic city validated | PASS | `location_check` = match (agent_claimed) for both demo clinics (`test_api_default_demo_journey_*`) |
| Accessibility claims evidence-backed / unknowns visible | PASS | replay: "stated only by the planning assistant" x3, "No evidence that this hotel offers" x3 |
| No fabricated booking / availability claim | PASS | replay contains "not booked" x2 and no unnegated booking claim (`unnegated_claims` test in e5a) |
| Signed-in browser journey | **BLOCKED** | synthetic account missing |
| Live model demonstration | **NOT EXECUTED** | no approval; the replay is recorded demo-mode output, not a live LLM |

## Replay contents (recaptured from the current code)

| File | Scenario | Steps |
|---|---|---|
| 01_normal.json | 1 · Normal journey (synthetic demo evidence) | 4 |
| 02_strict.json | 2 · Live-mode rule: no reviewed recovery evidence | 3 |
| 03_failures.json | 3 · Over budget → human approval → resume | 3 |
| 03_failures.json | 4 · Budget in another currency | 2 |
| 03_failures.json | 5 · Unrecognised request | 1 |
| 03_failures.json | 6 · Free text at a pause | 2 |

Total: 6 scenarios, 15 steps.
