# 06 — LangSmith, observability, security and redaction (2026-12-04)

**Evidence class:**
- STATIC_INSPECTION, including the langsmith 0.8.18 source.
- UNIT_TEST, and INTEGRATION_TEST of a real tracer with a real SDK client, captured at the HTTP boundary offline.
- **EXTERNAL_SERVICE_VALIDATION: none.** No trace has ever been sent.

## 1. SDK status

| Check | Result |
|---|---|
| Installed version | `langsmith 0.8.18` (`pip show`); pinned in `requirements.txt` |
| Dependency compatibility | `pip check`: no broken requirements. langchain-core 1.5.3 requires `langsmith>=0.3.45,<1.0.0` |
| Advisories | Rechecked from the 2026-12-03 record (package `04`): GHSA-f4xh (<0.8.18), GHSA-rr7j / CVE-2026-41182 (≤0.7.30), GHSA-3644 (<0.8.0), GHSA-v34v (0.4.10–0.6.2), GHSA-fw9q (JS only). **None affects 0.8.18.** No new advisory was searched for today (no network research in this sprint) |
| Maintenance | The upstream repository was archived (read-only) on 2026-11-11. Future fixes need watching (Change_Watch). This is a real supply-chain consideration, not resolved by the upgrade |
| APIs used | `langsmith.Client(hide_inputs=, hide_outputs=, hide_metadata=)` and `langsmith.configure(client=, enabled=)`. Both exist in 0.8.18 and are exercised by the tests below |
| Default | **Tracing off.** `main._keep_tracing_off` forces every tracing variable to false and calls `langsmith.configure(enabled=False)` unless the gate allows external tracing (`test_at54_tracing_stays_off`, `test_startup_keeps_tracing_off_when_only_opted_in`) |
| Gate | All five conditions are required, and each blocker is logged by name: opt-in (`GOCARE_TRACING`), owner authorisation (`GOWELL_EXTERNAL_TRACING_AUTHORIZED`), API-key variable present (value never read into logs), langsmith ≥ 0.8.18, redaction not disabled. Tests: `test_observability_20261203.py` |
| Redacting client used | Yes, when the gate passes: `test_startup_uses_redacting_client_when_fully_authorised` |

## 2. Defect found and fixed: redaction bypass through `error`

**Finding:**
- The 2026-12-03 client relied on the SDK's `hide_inputs`, `hide_outputs` and `hide_metadata` hooks.
- In 0.8.18 these hooks cover inputs, outputs and metadata only. The run's **`error`** field is exported verbatim (`Client.create_run` / `update_run` → `_run_transform`).
- LangChain fills `error` with `repr(exception)` plus the traceback. An exception message can quote user text or a provider error body.
- Reproduced offline: a tool raising `ValueError("no record for <e-mail>")` exported the e-mail address. This is now a permanent negative-control test.

**Fix** (`tracing_config.py`):
- `redacting_client()` returns a `RedactingClient` subclass. It reduces `error` to the exception class name (`redact_error`) in both `create_run` and `update_run`, which are the methods the LangChain tracer and `RunTree` call with `error=` as a keyword.
- Payload keys are now listed only when they are plain identifiers. A key such as an e-mail address or a provider name is counted (`unlisted_keys`), never listed.

**Exposure before the fix: nil.** External tracing has never been enabled and was blocked by the gate throughout.

## 3. Redaction coverage

**Tests:**
- `test_redaction_boundary_20261204.py`: a real chain with a streaming fake model and a failing tool, under the real `LangChainTracer` and the real SDK `RedactingClient`. Every request body is captured at `Client.request_with_retries`, so nothing leaves the process.
- `test_observability_20261203.py`.

All values are invented fixtures.

| Data | Where it could appear | Result |
|---|---|---|
| Provider names | Prompt, model output, tool error, payload keys | Not exported ✔ |
| Hospital names | Same | Not exported ✔ |
| Personal identifiers (passport-style id) | Nested tool arguments, output | Not exported ✔ |
| E-mail addresses | Prompt, output, metadata value, nested arguments, exception message, payload key | Not exported ✔ (exception message: **fixed today**) |
| Phone numbers | Prompt, output, nested arguments | Not exported ✔ |
| Free-text sensitive content (medical condition) | Prompt, output, arguments | Not exported ✔ |
| Nested tool arguments | Inputs | Shape only (top-level identifier keys) ✔ |
| Exception messages | `error` | Class name only ✔ (**fixed today**) |
| Structured outputs | Outputs | Shape only ✔ |
| Streaming token boundaries / split identifiers | `new_token` events | The SDK drops token-event kwargs (`_filter_new_token_events`). The test streams an e-mail and a phone number split across tokens; no fragment is exported ✔ |
| Callback payloads | Inputs / outputs of each run | Shape only ✔ |
| Trace metadata | `extra.metadata` | Allow-list of id/code keys only (`SAFE_METADATA_KEYS`) ✔ |

**Residual boundary (not claimed as redacted):**
- Run **names**, run types, **tags**, timings and the SDK's runtime-environment block are exported as-is.
- In this code base they are set by code: node, tool and model names. A future change that put user text into a run name or tag would bypass redaction.
- The batched (multipart) upload path applies the same hooks before queueing, but it was not separately exercised. The test uses `auto_batch_tracing=False`.
- Redaction is **structural** (content is replaced by shape), not pattern-based. It does not try to recognise identifiers inside text, because no text is exported. **Comprehensive redaction is therefore claimed only for the fields listed above.**

**External tracing stays disabled.**

## 4. Run report completeness

Local run reports (`GOCARE_RUN_REPORTS=1`, schema v2) are written to disk only.

| Field | Present | Source / rule |
|---|---|---|
| Trace ID | ✔ `trace_id` | Random per report, no user data |
| Workflow run ID | ✔ `workflow_run_id` | LangChain run id of the outermost run |
| Schema version | ✔ `schema_version: 2` | |
| Node sequence | ✔ `nodes[]` with `node_run_seq` and ms | Paused (`GraphInterrupt`) nodes have no end time (known limitation) |
| Provider, requested model | ✔ | Attribution metadata |
| Actual model | ✔ `actual_model` | Only from provider response metadata. Otherwise `None` (UNKNOWN); never copied from the request |
| Response ID | ✔ `response_id` | `None`: neither integration exposes one |
| Retry count, fallback | ✔ | `decisions.retry_detail`; per call `runtime_fallback`, `fallback_reason` |
| Error category | ✔ `error_category` | Exception class only |
| Latency, TTFT | ✔ `ms`, `ttft_ms` | TTFT only when tokens are streamed |
| Tokens + provenance | ✔ `input_tokens` / `output_tokens`, `usage_reported`, `usage_source` | `NOT_AVAILABLE` when the provider reports nothing, never 0 |
| Estimated cost, basis | ✔ `estimated_cost`, `cost_basis`, `cost_kind=ESTIMATED` | `provider_reported_cost=NOT_AVAILABLE` (no provider reports one) |
| Pricing source / effective date | ✔ `price_source`, `price_verification`, `price_effective_from`, `cost_currency` | From the dated pricing registry |
| Registry status | ✔ `registry_status` | From `model_registry` |

Tests: `test_observability_20261203.py`, `test_ws_f_e2e_acceptance.py` (report written end to end), and `test_14_missing_metadata_is_unknown_and_unpriced`.

## 5. Pricing registry

| Aspect | State |
|---|---|
| Model prices | **None configured.** No price is shipped in code |
| Format | `GOWELL_PRICING_JSON`: `{"records": [{provider, model, input_per_1m, output_per_1m, currency, effective_from, effective_to, source, verification}]}`. Legacy flat format still read |
| Effective dating | `price_for(model, day)`: `effective_to` is exclusive; overlapping periods resolve deterministically |
| Verification | Default `OWNER_SET_UNVERIFIED`; recorded on every priced call |
| Stale / invalid | A zero, negative, non-finite or malformed price is ignored, so the call is unpriced rather than free |

**Cost classes:**
- **Measured:** none. No provider reports a cost.
- **Estimated:** computed only from reported tokens × a configured dated price.
- **Unknown:** everything else.

No illustrative calculation in this package is presented as expenditure.

## 6. External tracing: authorisation checklist (prepared, not executed)

| Item | Content |
|---|---|
| Data fields sent | Run name, type, timings, tags, parent/child ids; inputs and outputs as **shape only**; metadata allow-list only; error as class name; token-event kwargs dropped |
| Redaction verification | Before the smoke test, run `pytest ai_service/test/agentic/test_redaction_boundary_20261204.py test_observability_20261203.py`. After it, open the trace in the LangSmith UI and confirm that the inputs read `{"redacted": true, ...}` |
| Provider account | An owner-controlled LangSmith workspace with a dedicated project, e.g. `gowell-smoke`. The key goes in the shell environment, never in a file |
| Retention | Per the workspace plan's trace retention. Delete the project after verification if retention is unwanted |
| Expected cost | One smoke journey in demo mode (scripted agents, **no LLM call**) ≈ 20–40 runs, within any free tier. No model cost |
| Test scope | One demo journey (`GOCARE_DEMO_MODE=1`), synthetic request, no real patient data |
| Variables | `GOCARE_TRACING=1`, `GOWELL_EXTERNAL_TRACING_AUTHORIZED=1`, `LANGSMITH_API_KEY=<owner key>`, `LANGSMITH_PROJECT=gowell-smoke`. Redaction variable unset |
| Success criteria | The startup log shows external tracing enabled with no blockers; the project shows one trace tree for the journey; every input and output is a redacted shape; no free text, e-mail or name appears in any run |
| Fail criteria | Any unredacted content, or a blocker logged → stop, delete the project, keep tracing off |

**Status:** integration ready, offline-tested. **No external trace has been received. "LangSmith operational" is not claimed.**
