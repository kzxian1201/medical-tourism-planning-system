# 04 — LangSmith security and observability

## Dependency security

**Upgrade:** `langsmith` 0.6.6 → **0.8.18**, in `requirements.txt` and in the project `.venv`. Labels: IMPLEMENTED, TESTED OFFLINE.

**Advisories.** These were checked on 2026-12-03 against the repository's advisory list (`github.com/langchain-ai/langsmith-sdk/security/advisories`, 5 advisories) and the GitHub Advisory Database.

| Advisory | CVE | pip affected | Patched |
|---|---|---|---|
| GHSA-f4xh-w4cj-qxq8: file read via TracingMiddleware | CVE-2026-59152 | < 0.8.18 | 0.8.18 |
| GHSA-rr7j-v2q5-chgv: streaming token events bypass redaction | CVE-2026-41182 | ≤ 0.7.30 | 0.7.31 |
| GHSA-3644-q5cj-c5c7: prompt pull deserialisation | CVE-2026-45134 | < 0.8.0 | 0.8.0 |
| GHSA-v34v-rq6j-cj6p: SSRF via tracing header | CVE-2026-25528 | ≥ 0.4.10, < 0.6.3 | 0.6.3 |
| GHSA-fw9q-39r9-c252 | CVE-2026-40190 | JS SDK only | — |

No published pip advisory affects versions at or above 0.8.18. The upstream repository was archived on 2026-11-11 (read-only), so future fixes need watching. This is recorded as Change_Watch.

**Why 0.8.18 and not the latest (0.16.6):**
- 0.8.18 is the lowest release patched for all four advisories.
- `pip install --dry-run` shows it adds **no** transitive packages, whereas 0.16.6 would add `httpx2`, `httpcore2` and `truststore`.
- It is inside langchain-core 1.5.3's constraint (`langsmith<1.0.0,>=0.3.45`).

**Compatibility after the upgrade:**
- `pip check` reports no broken requirements.
- `langsmith.configure(enabled=…, client=…)` and `Client(hide_inputs, hide_outputs, hide_metadata)` exist.
- The full backend suite passes (doc 10).

**Rollback:** `pip install langsmith==0.6.6`, and revert the pin.

## Tracing modes (`ai_service/src/agentic/tracing_config.py`)

| Mode | When | What leaves the process |
|---|---|---|
| off (default) | Always, unless the conditions below hold | Nothing |
| local | `GOCARE_RUN_REPORTS=1` | Nothing. Run-report JSON on local disk: codes, IDs, counts, timings |
| external | **All** of the five conditions below | Redacted shapes and allow-listed metadata only |

The five conditions for external tracing:
1. `GOCARE_TRACING` is on;
2. `GOWELL_EXTERNAL_TRACING_AUTHORIZED=1`;
3. an API-key variable is present (presence is checked; the value is not read);
4. langsmith ≥ 0.8.18;
5. redaction is not disabled.

**Behaviour change (stricter):** before this sprint, `GOCARE_TRACING=1` alone turned on the *unredacted* default LangSmith client. Now, startup (`main._keep_tracing_off`) forces tracing off and logs the blocker names unless every condition holds. When they do hold, it installs `tracing_config.redacting_client()`:
- `hide_inputs` and `hide_outputs` become the payload's shape: its keys, its length or its type;
- `hide_metadata` keeps only allow-listed ID and code keys (`ls_provider`, `gowell_role`, …); thread IDs, emails and nested objects are dropped.

**External tracing is BLOCKED PENDING AUTHORIZATION.** No trace was sent.

**Live smoke procedure (prepared, not run):** set the five conditions in an isolated shell, start the server in demo mode, run one demo journey, and confirm in the LangSmith UI that inputs and outputs show only `{"redacted": true, …}`. After that, unset `GOWELL_EXTERNAL_TRACING_AUTHORIZED`.

## Trace schema (run report schema v2, `callbacks.py`)

**Per run:**
- `trace_id` (random), `workflow_run_id` (root run ID), `thread_id` (the API's keyed reference);
- started-at time and duration, status, outcome;
- `decisions.retry_detail` per operation: attempts, failure reasons and categories, the fallback decision, `fallback_applied`.

**Per node:** path, ms, per-path sequence.

**Per model call:**

| Group | Fields |
|---|---|
| Identity | `provider`, `requested_model`, `actual_model` (from Gemini's `model_version` only, else `UNKNOWN`), `response_id` (provider IDs only, else null), `role`, `registry_status` |
| Fallback flags | `construction_fallback`, `runtime_fallback`, `fallback_reason` |
| Outcome | `status`, `error_category` |
| Timing | `ms`, `ttft_ms` (time to first streamed token, new) |
| Tokens | `input_tokens`, `output_tokens`, `usage_reported`, `usage_source` (`provider_reported` / `NOT_AVAILABLE`) |
| Cost | `estimated_cost`, `cost_basis` (`actual_model` / `requested_model_actual_unknown` / `unpriced` / `no_usage_reported` / `estimate_failed`), `cost_kind=ESTIMATED`, `provider_reported_cost=NOT_AVAILABLE` (no provider reports a cost) |
| Price provenance | `cost_currency`, `price_source`, `price_verification`, `price_effective_from` |

**Never recorded:** prompts, outputs, tool arguments, failure text, or secrets (`test_15`).

**Known limitation:** a node that pauses for human input ends in `GraphInterrupt`, so it has no end time and no ms. The performance benchmark therefore reports node latency only for nodes that complete.

## Cost accounting (`ai_service/src/agentic/pricing_registry.py`)

- **No prices are shipped.** Prices are owner-set in `GOWELL_PRICING_JSON`. Two formats are accepted:
  - the legacy `{model: {input_per_1m, output_per_1m}}`, recorded with currency `UNSPECIFIED` and verification `OWNER_SET_UNVERIFIED`;
  - `{"records": [...]}`, with provider, model, both rates, currency, `effective_from`, `effective_to` (exclusive), source and verification. This supports price changes, such as the Gemini change on 2027-01-01.
- **Unknown is never treated as zero:**
  - a zero or non-finite price is not a price;
  - with no usage reported, there is no cost;
  - with no price, the call is `unpriced`;
  - the run total is `null` unless every call is priced.
- **Failure handling:** malformed JSON gives an empty registry, so estimates are `unpriced` and CostGuard refuses every call (fail closed). A lookup failure never breaks a request (tested).
- **CostGuard** reads the records format by taking today's prices; legacy behaviour is unchanged.

## Tests

`test_observability_20261203.py` contains 16 tests covering:
- pricing periods, legacy format, malformed input and zero prices;
- estimate provenance, missing usage and unknown model;
- CostGuard reading the records format;
- the run report with broken pricing;
- TTFT on a streamed call;
- the tracing gate (each condition), the installed version, and redaction of inputs, outputs and metadata;
- startup staying off when tracing is only opted in;
- startup installing the redacting client only when fully authorised.

The closure and sprint tests also cover: unknown model, missing token usage, failed execution category, fallback trace, disabled tracing (`test_env.py`, `test_auth_api.py::test_at54_*`), and a broken handler never breaking a call.
