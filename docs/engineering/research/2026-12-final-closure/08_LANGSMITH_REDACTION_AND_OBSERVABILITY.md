# 08 — LangSmith redaction and observability: final verification (2026-12-04)

## 1. Configuration (verified)

| Check | Result |
|---|---|
| Installed / pinned | langsmith **0.8.18** installed; `requirements.txt` pins `langsmith==0.8.18`. langchain-core 1.5.3, langgraph 1.2.10. `pip check`: no broken requirements. |
| Default | Tracing off. `tracing_config.force_off` sets every tracing variable to false unless the gate passes. |
| External gate (5 conditions) | `GOCARE_TRACING` opt-in; `GOWELL_EXTERNAL_TRACING_AUTHORIZED=1` (owner authorisation); an API-key variable present; langsmith ≥ 0.8.18; redaction on (`GOWELL_TRACING_REDACTION=off` is refused). Blockers are logged by name, never by value. |
| Key handling | Presence is checked only; the value is never read into logs or reports. Tests use the placeholder `test-placeholder-not-a-key`. |
| Local run reports | Codes, ids, counts and timings only (`callbacks.RunReportHandler`). Unchanged; existing tests pass. |

## 2. Offline end-to-end verification at the HTTP boundary (new)

**Test:** `ai_service/test/agentic/test_tracing_http_boundary_20261204.py`, 21 tests.

**Method:**
- A `requests` transport adapter is mounted on the SDK client's **own session**. It receives every prepared HTTP request (method, URL, headers, raw body), decompresses zstd if present, and answers 200 locally.
- The endpoint is `http://127.0.0.1:9`, and every captured URL is asserted to be that address. **Nothing leaves the process.**
- The SDK runs on its **default path**: auto-batch tracing on a background thread, POST `/runs/multipart`, real `LangChainTracer`.
- This is one level lower than the 2026-12-04 test, which captured at `Client.request_with_retries` with batching off.
- The SDK reported that run compression is not enabled in this install, so the uncompressed multipart path was exercised. The zstd branch is handled but was not triggered.

**Fields seeded with invented sensitive values** (e-mail, phone, passport-style id, medical condition, provider name):
- system-prompt template text, built with an f-string;
- human input and streamed model output;
- nested tool arguments;
- the tool's exception message;
- callback metadata;
- tags and the run name (positional and keyword).

**Finding (defect, fixed):** with the previous redacting client, these fields reached the HTTP body.

| Field | How it leaked | Fix |
|---|---|---|
| `tags` | Passed through unredacted, e.g. `patient:<e-mail>` | Kept only if it matches a code-identifier pattern (no spaces, no `@`, ≤ 128 chars); otherwise `REDACTED_TAG` |
| `name` (run name) | Passed through unredacted, e.g. `plan for <e-mail>`, `lookup <provider>` | Same rule, `REDACTED_NAME`. A positional `create_run(name, ...)` is handled. |
| `serialized` | The SDK keeps the manifest of `prompt` and `llm` runs; a template with baked-in text was sent verbatim | Always dropped |

**Implementation:** `tracing_config._redact_run_fields`, applied in `RedactingClient.create_run` and `update_run`, the two entry points the tracer and `RunTree` use in langsmith 0.8.18. It sits alongside the existing error-class reduction.

**Scope of the finding:**
- The leak was demonstrated with a deliberately constructed chain.
- In the current code base, run names and tags are set from code: all 12 graph node and tool names pass the new rule unchanged.
- Prompts that carry user data go in as messages (redacted inputs), not template text.
- So no current production path was shown to leak. The fix removes the residual risk documented in the previous package and protects future changes.

**After the fix:**
- No sensitive fragment appears in any captured body or URL.
- The trace structure is kept: redacted shapes, the `ValueError` error class, allow-listed metadata (`medical_planner`) and code tags (`gowell-node`).

**Negative control:** the same chain through an unredacting `langsmith.Client` puts the e-mail and passport id on the wire. This proves the capture sees real payloads.

**Regression run:** HTTP boundary 21, redaction boundary 9 and observability 16 tests all pass.

## 3. Coverage map

| Item | Covered by |
|---|---|
| Input / output redaction | HTTP boundary and redaction boundary tests (shape only) |
| Metadata redaction | Allow-list; HTTP boundary test |
| Exception and traceback | Class name only; HTTP boundary test plus the earlier negative control |
| Streaming events | SDK drops `new_token` events; streamed chain in both tests |
| Tool arguments and results | Failing nested-argument tool in both tests |
| Run names and tags | **New:** redacted unless they are code identifiers |
| Batched upload path | **New:** default auto-batch multipart path captured at the transport |
| Local run reports | Existing observability tests |

## 4. External service verification

**NOT RUN.** No LangSmith upload was made, and none is authorised. The offline capture is **not** a LangSmith trace and is not described as one. Smoke test L-C from the previous package (demo mode, 0 LLM calls) remains the owner-authorised next step.

## 5. Remaining supply-chain and maintenance risks

| Risk | Note |
|---|---|
| Private SDK behaviour | Redaction relies on `create_run` / `update_run` keyword names and on `hide_*` hooks in 0.8.18. An SDK upgrade must re-run the HTTP boundary tests, which detect drift by capturing at the transport. |
| Other ingestion entry points | `batch_ingest_runs` and `multipart_ingest` are public SDK methods not wrapped by `RedactingClient`. The project never calls them directly; the tracer path goes through `create_run` / `update_run`. |
| Compressed path | zstd multipart is not enabled in this install; not exercised. |
| Identifier-like secrets | A tag or name that is itself a bare identifier (e.g. a passport number with no spaces) passes the code-name pattern. Only code sets names and tags today. |
| Dependency | A new langsmith release needs the gate's version floor and these tests reviewed (`official-docs-research` skill). |
