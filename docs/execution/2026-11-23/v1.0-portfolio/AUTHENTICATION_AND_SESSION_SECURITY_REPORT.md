# Authentication and session security report — GoWell MY v1.0

2026-11-23. Authoritative implementation record: `../AUTHENTICATION_COMPLETION_REPORT.md` (unchanged). This report reconciles that record with the evidence files and adds the results re-run in this programme. **Offline by configuration (OEB-1); network isolation not proven. Not production security. Not independently reviewed (AUTH-OD-18).**

## 1. What is implemented (Waves 1–3; code read 23 Nov)

| Control | Implementation | Code |
|---|---|---|
| Verified identity on every protected route | Firebase ID token verified with the Admin SDK and anonymous credentials; extra checks on `auth_time`, `iat`, `exp`, audience, issuer; emulator mode refused | `ai_service/src/auth/firebase_verifier.py`, `dependency.py` |
| Fail-closed start-up | Missing/invalid project id, unknown environment name, emulator or credential variables stop start-up; no switch turns auth off | `auth/settings.py`, `main.py` lifespan |
| Session ownership | Server-made session ids, registry keyed by verified uid; foreign, unknown and deleted sessions answer identically | `agentic/session_registry.py` |
| Internal thread ids | Never client-controlled; only the handle's thread id reaches the checkpointer | `session_registry.py`, AT-48 |
| One run per session | Run-owned lock; released only when the run ended and its writes settled; write fence for ended runs; 15-minute limit | `agentic/session_runs.py` |
| Frontend | Token sent only in `Authorization`; one refresh on 401; status-specific messages | `frontend/lib/backendClient.ts` |

Not implemented / open: revocation check (AUTH-OD-03, provisional), deletion (AUTH-OD-12/22), limits (AUTH-OD-16), durable shared registry (the service refuses a durable checkpoint store), hosting/TLS (AUTH-OD-15).

## 2. Historical evidence (reconciled against the stored files)

| Item | Reported | Evidence file | Reconciled |
|---|---|---|---|
| Backend, final tree, 23 Nov 00:21 | 2219: 2202 pass, 2 known failure, 15 skipped | backup `gowellmy-auth-W3-20261123-0030/evidence/ev_auth/authfinal/summary.json` | **Matches**: totals 2219 tests, 2 failures, 15 skipped; batches at 4.21–4.38 GB free |
| Known failures | 2, by test boundary | same, `b1.log`, `b3.log` | **Matches**: `test_test_db_isolation.py::test_a_uri_equal_to_the_opt_in_reaches_the_unchanged_original`, `test_env.py::test_dotenv_values_do_not_override_process_env` |
| Frontend | 313 pass | `…/ev_auth/fe/fe_w3.log` | **Matches**: `# tests 313 … # pass 313 # fail 0` |
| Agent v1.1 re-run on the authenticated code | 146 pass, 2 skipped | backup `gowellmy-auth-complete-20261123-0045/evidence/ev_final/agent_v1_1_rerun.json` | **Matches**: 148 collected, 146 passed, 2 skipped; AE-17 KNOWN_FAIL, AE-16 PASS_PARTIAL |
| Negative controls | 40, all failed as intended | NC logs in the W1, W2, W3 backups | Present; not re-counted line by line in this programme |
| B3 browser | NOT_EXECUTED | — | Still NOT EXECUTED (OD-07 hold) |

Contradiction resolved: `docs/progress/acceptance-register.md` lists B3 as ACCEPTED (17 Nov, before the auth cutover). That acceptance applies to the pre-cutover code only; after the cutover B3 is NOT EXECUTED.

## 3. Re-run in this programme (23 Nov)

| Run (OEB-1) | Result |
|---|---|
| Full backend, pre-change baseline | 2219: 2202 pass, 2 known failures (same two), 15 skipped; 0 refused connections |
| Full backend, post-change | 2245: 2228 pass, same 2 known failures, 15 skipped; 0 changed and 0 missing outcomes vs baseline |
| Auth/isolation/concurrency suites inside SIT (`test_auth_api` 81, `test_thread_isolation` 23, `test_disconnect_integrity` 18, `test_route_inventory` 6) | 128 / 128 pass |
| Frontend (incl. `auth_client` AC-1..21) | 313 / 313 pass |
| Negative control NC-3 (registry ignores uid), re-run | 21 of 54 ownership/isolation tests fail, as intended |
| Negative control NC-6 (lock disabled), re-run | 8 of 18 disconnect/concurrency tests fail, as intended |

Authentication code was not changed in this programme.

## 4. Assessment

| Gate | Status |
|---|---|
| Every protected route needs a verified identity | PASS (offline) |
| Cross-user isolation on every session operation | PASS (offline) |
| Concurrency and cancellation | PASS WITH LIMITATIONS (AT-52 b detection gap) |
| Frontend–backend join over HTTP | **NOT EXECUTED** (B3 on hold) |
| Production security | **NOT CLAIMED** |
