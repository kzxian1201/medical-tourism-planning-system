# Authentication and session ownership audit

| Field | Value |
|---|---|
| Date | 2026-12-02 |
| Code baseline | `overhaul/2026-11` HEAD `c20b21c` + uncommitted working tree (see `BASELINE_STATE.md`) |
| Evidence class | Code inspection + DETERMINISTIC_TEST + DEMO-MODE runtime smoke |
| Auth / isolation / security tests | 107 passed / 0 failed / 0 skipped (41.9 s) |


## Architecture (inspected)

- Backend-enforced: every route on `api = APIRouter(dependencies=[Depends(current_identity)])`; only `/health` is
  public. `current_identity` (`src/auth/dependency.py`) verifies a Firebase ID token (RS256, Google certificates,
  audience/issuer = project, expiry, auth_time) from the `Authorization: Bearer` header only.
- Routes: `POST /sessions` (server-generated session id bound to the verified uid), `POST /chat/stream` (SSE).
  `_authorized_session` resolves the session for that uid; unknown, foreign and deleted sessions get the same 404;
  a body `user_id` differing from the token uid is 403; every identity field in the request is overwritten.
- LangGraph state: keyed by an internal thread id per (uid, session); memory checkpointer only (Postgres refused,
  P1-N1). Frontend data: Firestore rules allow a user only their own `artifacts/<app>/users/<uid>/...`.

## Required cases -> existing tests (no new auth test was needed)

| # | Case | Tests |
|---|---|---|
| 1 | Unauthenticated rejected | `test_auth_api.py::test_at01_missing_header`, `test_at08_*` |
| 2 | Invalid tokens rejected | `test_at02_to_at05_bad_tokens` (garbage, other key, unknown/no kid, unsigned, HS256, ES256, swapped payload, wrong aud/iss, empty sub, ...) |
| 3 | Expired tokens rejected | `test_at02_to_at05_bad_tokens[expired]` |
| 4 | Valid synthetic token accepted | `test_at07_the_whole_journey_works_for_its_owner` (locally signed test key) |
| 5-7 | User A cannot access / modify / retrieve User B's session | `test_thread_isolation.py::test_at12_to_at18_*`, `test_at17_*`, `test_two_users_at_once_never_share_state`; `test_final_eval_v1_security.py::test_SYS13_*` |
| 8 | Streaming enforces authentication | AT-01..05 parametrised over `/chat/stream`; `untouched` asserts no SSE |
| 9 | Session ids cannot bypass ownership | `test_at19_ids_the_client_might_try`, `test_at20_*`, `test_at45_*` |
| 10 | Errors leak nothing | `test_at25_every_refusal_is_json`, `test_at32_at33_*`, `test_an_unauthenticated_caller_learns_nothing_about_sessions` |

## Runtime smoke (real backend, demo mode, local; `demo/backend_demo_smoke.txt`)

```
== GET /health
{"status":"ok","environment":"dev","components":{"graph_engine":"ready"},"demo_mode":true,"scenario_id":"gocare-demo-jakarta-kl-knee-v1"}
== POST /sessions (no token)
{"detail":"Sign in again to continue."} [HTTP 401]
== POST /chat/stream (no token)
{"detail":"Sign in again to continue."} [HTTP 401]
== POST /sessions (invalid bearer)
{"detail":"Sign in again to continue."} [HTTP 401]
== POST /chat/stream (invalid bearer)
{"detail":"Sign in again to continue."} [HTTP 401]
```

## Persistence: what is and is not established

| Property | Status |
|---|---|
| Authentication correctness | tested (deterministic) + runtime smoke |
| Session ownership | tested (deterministic) |
| Session persistence within one process | tested (memory registry) |
| Persistence across restart | **not supported**: old sessions are not found after restart (`test_at26_*`, SYS-14) |
| Multi-worker persistence | **not supported** (memory only) |
| Durable production storage | **not available** (Postgres start refused, P1-N1) |
