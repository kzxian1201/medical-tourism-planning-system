# 07 — Security, privacy and observability (2026-12-04)

**Status:** PARTIAL. Every testable boundary that exists passes. Rate limiting, a retention policy and independent reviews are missing.

## Authentication and authorisation (existing; re-verified by the full suite)

| Control | Evidence | Status |
|---|---|---|
| Every app route except `/health` and the docs needs a verified Firebase identity | `test_route_inventory.py` (AT-47) | PASS |
| No dependency override or test-identity layer in application code | AT-47 guard; it caught a violation last sprint, and the guard was kept | PASS |
| Session ownership / IDOR: unknown and foreign sessions get one 404 | `test_auth_api.py` and DB-02 (durable, another user → 404) | PASS |
| `user_id` in the body must equal the verified uid (403) | `test_auth_api.py` | PASS |
| Invalid or expired tokens | Firebase verifier tests (offline, `test_auth_*`) | PASS (offline) |
| Real Firebase project | NOT_RUN: no production Firebase operations are authorised | BLOCKED |
| **Rate limiting / abuse control** | **None in the application.** Only one active run per session (409). | **GAP-SEC-1** |
| Roles and permissions | Single role (end user); there is no admin API | NOT_APPLICABLE |

**GAP-SEC-1:** an in-process limiter would not hold across workers. The recommendation is edge or gateway rate limiting per verified uid and per IP; that is a deployment choice (owner).

## Sensitive data path review (STATIC + existing tests)

| Stage | Control | Status |
|---|---|---|
| User input | Clinical-boundary decline before any model call (AG-11); input guard | PASS |
| Session state / checkpoints | Profile and messages are stored in the checkpoint (needed for resume). They are **not** minimised, and the store is now durable. | **Retention decision needed (OD-PR-05)** |
| Session registry | uid and two random UUIDs only (tested column whitelist) | PASS |
| Prompts and tool arguments | Sent to model providers (Gemini, Groq) by design. No redaction before the provider. | Owner/DPA decision (OD-PR-06) |
| SSE events | Provider output guard (doc 03); passport-like numbers masked in the final plan (output_guard node) | PASS |
| Logs | Session reference is an HMAC, not ids; stream failures log the exception type and frames, not the message | PASS (existing tests) |
| Exceptions to the user | Generic messages; details only in the server log | PASS |
| `/health` | Fixed keys; one-word component states; the new `session_store` never returns an address or error text (tested) | PASS |
| LangSmith | See below | PARTIAL |

## LangSmith

**Evidence (previous sprint, LIVE):** the redacting client was verified on **one synthetic demo-mode journey** with 0 LLM calls:
- 0 of 4 markers in the transmitted payload and in server-side storage;
- trace id correlated with the local run report.

**Not covered:** a full live LLM workflow (model spans, tool arguments and outputs in a real run, streaming traces, large batches). The offline redaction tests cover these shapes (`test_tracing_*`), but not against the external service.

**Missing:** an approved trace project, retention period, access list and deletion process. Tracing is **off by default** and needs five explicit conditions. → **OD-PR-07**.

## Data lifecycle

| Item | State |
|---|---|
| Minimisation | Registry: minimal. Checkpoints: full conversation state. |
| Retention / expiry | Mechanism added (TTL, soft delete). No policy value: **OD-PR-05**. |
| Deletion | Registry soft delete only. **Checkpoint purge is not implemented** (**GAP-PRIV-1**; needs the retention decision first). |
| Access logging | Application logs only; no audit trail of operator database access (**GAP-PRIV-2**, infrastructure) |
| Backups | None configured (no deployment); see doc 10 |
| Secrets | `.env`, read via `AppConfig`; isolated test credentials; never written to evidence (scanned) |
| Credential rotation | No procedure (doc 10 runbook proposes one) |

**No legal, privacy or medical compliance is claimed from these tests.** Independent privacy (PDPA) and security review: **NOT PERFORMED** (OA-08).

## Observability and correlation

| Identifier | Where it appears |
|---|---|
| Session reference | HMAC of the thread id; in logs and the run report. Per process, so it changes after a restart with the durable store. |
| Workflow run id | Run report `workflow_run_id`, equal to the LangSmith trace id (verified live last sprint) |
| Trace id | Run report and LangSmith |
| Node / model / tool | Run report `nodes`, `model_calls`, `tool_calls` (latency, tokens, status, error type) |
| Error | Workflow errors with a `details.code` (new: the no-options cause code) |
| Approval events | Checkpoint history; decisions in the run report's decision trace |

**Gaps:**
- There is no request id header. The session reference changes across restarts.
- There is no metrics exporter: run reports are per-run JSON files and nothing aggregates them (**GAP-OBS-1**).
- The `/health` endpoint is not a metrics endpoint.
