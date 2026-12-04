# GoWell MY: Multi-LLM Reliability, Observability and Official-Docs Decision Report

- **Date:** 2026-12-03
- **Baseline:** `1aea18b` (main = overhaul/2026-11 = origin)
- **Type:** research and decision package. **Nothing in this report is implemented** unless it is labelled "existing".

**Companion documents:**

- Repository baseline: `docs/engineering/research/2026-12-03-current-repository-state.md`
- Official docs review: `docs/engineering/official-docs/2026-12-03-initial-review.md`
- Registry: `docs/engineering/official-docs/REGISTRY.md`
- Skill: `.claude/skills/official-docs-research/SKILL.md`

---

## 1. Executive Summary

1. **GoWell MY already has a model seam, but it is used only for Gemini.** Every model is built through `get_model(role)`, which returns a LangChain `BaseChatModel` (`utils/models_factory.py` L188). Three of the four roles are Gemini only. The department agents use `ProviderStrategy`, which relies on the provider's native schema support. So the **limitation is real but narrow**. It does not call for a gateway product. It calls for (a) current model IDs, (b) a capability record, and (c) call-time fallback controlled by the graph.
2. **Configured fallbacks do not act when a call fails.** The planner, curator and verifier fallback lists are used only when a model *cannot be constructed*. The code docstring says LangChain middleware handles runtime fallback (L192–195), but no such middleware exists (confirmed in `graph/retry_budget.py` L10). Today, a 429 or 5xx from Gemini is handled only by retrying the **same** model, at most 3 times.
3. **Two default model IDs are deprecated upstream** (`gemini-3.7-flash` and `gemini-3.5-flash`, both auto-routed since 2026-10-08), and one auditor fallback has passed its shutdown date (`qwen/qwen3.6-27b`). The run reports record the requested model ID, not the model that served the request. **This is the most important evidence-quality finding.**
4. **Gateway recommendation: an internal adapter plus a capability registry**, built on the LangChain abstraction already in use. Do not adopt the LiteLLM Proxy or OpenRouter now.
   - LiteLLM Proxy: needs Postgres and Redis, and has had 3 critical or high advisories in the last 3 months.
   - OpenRouter: adds a third-party processor for medical-adjacent prompts and a 5.5% credit fee.
5. **Observability recommendation: extend the existing metadata-only run report first**, with trace IDs, attempt, fallback and validation fields, using OpenTelemetry GenAI-style attribute names. If a hosted platform is later wanted for *evaluation evidence*:
   - **LangSmith** is the closest fit, scoring 83.8 vs 77.0 on the weighted matrix. It is native to LangGraph and needs only environment variables, with `LANGSMITH_HIDE_INPUTS/OUTPUTS/METADATA` set.
   - It must be preceded by an upgrade to langsmith ≥0.8.18. The pinned 0.6.6 is in range of three pip advisories:
     - CVE-2026-41182 / GHSA-rr7j, redaction bypass, fixed 0.7.31;
     - CVE-2026-45134 / GHSA-3644, prompt pull, fixed 0.8.0;
     - CVE-2026-59152 / GHSA-f4xh, `TracingMiddleware`, fixed 0.8.18.

     None of them is reachable through the APIs in use.
   - **Langfuse** remains the alternative if portability and self-hosting become priorities. Its self-hosted footprint (≥4 GB RAM; Postgres, ClickHouse, Redis and S3) is not compatible with this machine's 3 GB free-RAM gate.
6. **Immediate next step: Scenario A (Minimum Viable Reliability).** Fix the model IDs, record the served model, add the capability registry as data, add a graph-level fallback design, and add structured trace fields. Scenarios B and C are deferred.
7. The `official-docs-research` skill now exists and has run once. Result: 0 CRITICAL, 1 HIGH, 6 MEDIUM and 5 LOW findings. Nothing was upgraded.

## 2. Verified Current Repository State

These facts were verified in this session (details in the baseline report):

- HEAD is `1aea18b` on `overhaul/2026-11`, equal to local `main` and to both remote branches (`git ls-remote`).
- The tracked tree is clean. The untracked user files were left untouched.
- Free RAM was 3.31 GB.

Taken from earlier reports and **not re-verified**: CI #41 and #42 green; BE 3158/0/16 and FE 340; Postgres start refused (P1-N1); live planning completion not demonstrated.

This session added only untracked files: `docs/engineering/**` and `.claude/skills/official-docs-research/`.

## 3. Existing LLM Architecture

| Layer | Existing | Status |
|---|---|---|
| Construction | `get_model(role)` with roles planner, curator, verifier and auditor. `lru_cache` wrappers, and `clear_model_caches()` | IMPLEMENTED |
| Providers | Gemini (Developer API, `ChatGoogleGenerativeAI`); Groq for the auditor (`ChatGroq`) | IMPLEMENTED |
| Model IDs | `config.py` L218–227. Only the primaries can be overridden through the environment | IMPLEMENTED; **IDs partly stale** |
| Structured output | `ProviderStrategy(schema=…)` in 4 department agents; `with_structured_output` in 2 places | IMPLEMENTED |
| Retry | SDK makes 1 attempt. The graph allows 3 attempts, with backoff of 1 s and 2 s and a 180 s timeout. The retry ledger is checkpointed (OD-4) | IMPLEMENTED_AND_VERIFIED [H] |
| Error classes | 17 `FailureReason` values (`retry_classification.py` L28–45) | IMPLEMENTED_AND_VERIFIED [H] |
| Fallback | Applies only when a model fails to construct | **NOT_IMPLEMENTED at call time** |
| Cost guard | Pre-call cost bound using owner-confirmed prices; a zero price is refused | IMPLEMENTED_BUT_NOT_LIVE_VERIFIED |
| Pinning | `GOWELL_PIN_MODELS` uses only the primary | IMPLEMENTED |
| Streaming | `astream_events` v2. Tokens are forwarded only from non-department nodes (`main.py` L205–212) | IMPLEMENTED |

## 4. Existing Evaluation and Observability

**Evaluation** [H]:

- RAG v1 to v3 (BM25 runtime default), GT v1.1, 30 agent scenarios (`final_eval_v1`), and bounded live-evaluation tooling (prepared, not executed).
- Offline auditor (`plan_evaluator.py`, Groq). It posts LangSmith feedback when a `run_id` is available, and it is **not** part of the runtime graph.
- The L1 and L2 deterministic checks exist as policies and verifiers (`policies/`, `verification_agent`, gates recorded in `decision_trace.py`).

**Observability:**

- **Run report (existing):** one JSON file per invocation, containing node spans, model calls (model ID, tokens, timing), tool calls without arguments, the outcome, and decisions. Prompts and outputs are excluded by design.
- **Retry ledger in state (existing).**
- **Model-call budget (existing).**
- **Missing:**
  - a distributed trace ID or OTel spans;
  - fallback records (no fallback exists);
  - the served model ID, as distinct from the requested one;
  - validation-result fields per model call;
  - alerting.
- **Tracing products:** LangSmith tracing is forcibly disabled unless `GOCARE_TRACING` is set. Langfuse and OTel are not installed.

## 5. Unresolved Engineering Gaps

| # | Gap | Severity for GoWell | Evidence |
|---|---|---|---|
| G1 | Deprecated or auto-routed model IDs; served model not recorded | HIGH (evidence attribution) | `config.py` L218–227; Gemini changelog 2026-10-08 |
| G2 | No call-time fallback; the fallback lists are effectively inert | MEDIUM (availability) | `models_factory.py` L188–239; `retry_budget.py` L10 |
| G3 | Inaccurate docstring about fallback middleware | LOW (documentation accuracy) | `models_factory.py` L192–195 |
| G4 | No capability record; ProviderStrategy is assumed | MEDIUM (blocks safe cross-provider fallback) | agents L70–102 |
| G5 | No trace ID or trace propagation; served model and validation result not in spans | MEDIUM (observability) | `callbacks.py` |
| G6 | In-memory sessions and per-process registry | HIGH for production, n/a for the portfolio demo | `session_registry.py`, `server.py` L73–76 |
| G7 | Postgres checkpointer not live-verified | HIGH for production | [H] P1-N1 |
| G8 | langsmith 0.6.6 is in range of three pip advisories (CVE-2026-41182 fixed 0.7.31; CVE-2026-45134 fixed 0.8.0; CVE-2026-59152 fixed 0.8.18); affected APIs are unused | MEDIUM (gate before tracing) | GitHub advisories API, re-read 2026-12-03 |
| G9 | Gemini price rise on 2027-01-01 | MEDIUM (cost evidence) | Gemini pricing |

## 6. Model-Agnostic Architecture Assessment

**Is the Gemini-specific integration a material limitation?**

- **For the portfolio demo:** no. One provider is acceptable and explainable.
- **For reliability claims:** yes, in a specific way. Every planner candidate shares one provider, one key and one quota, and no call-time fallback exists. A Gemini outage or a daily-quota exhaustion therefore ends planning after 3 attempts.
- **For evidence quality:** yes, because of auto-routed IDs (G1).
- **For evaluation independence:** partly addressed already. The auditor runs on a different provider.

**What "model-agnostic" should mean here:**

- *Not* "any model anywhere".
- A role → candidate mapping in which **each candidate has a verified capability record**.
- A **single place** where provider SDK specifics live (this already exists: `models_factory.py`).
- **Fallback decided by the graph**, under the existing OD-4 budget.

LangChain's `BaseChatModel` already is the provider-adapter interface (`invoke`, `with_structured_output`, `bind_tools`, streaming). A second, custom `ModelProvider` interface on top of it would duplicate it. The missing piece is the **capability and status metadata, plus routing policy**, not another invocation API.

## 7. Gateway Comparison

| Criterion | A. Internal adapter (LangChain `BaseChatModel` + registry) | B. LiteLLM (SDK or Proxy) | C. OpenRouter |
|---|---|---|---|
| Fit with current code | Already 80% present (`get_model`) | SDK: a `ChatLiteLLM` wrapper (the LangChain integration page returns 404 on the LiteLLM docs). Proxy: a new HTTP hop | OpenAI-compatible endpoint (via `langchain-openai`, a new dependency in requirements) |
| Structured output | Per provider, native (`ProviderStrategy`) or `ToolStrategy` | `supports_response_schema()` from its cost map; optional client-side validation | "Supported by select models"; endpoint-dependent; `require_parameters: true` needed |
| Tool calling | Native per integration | `supports_function_calling()`; prompt-injection fallback for models without tools | Best-effort routing to tool-capable providers |
| Retry / fallback | Must be written (graph-level). LangChain `ModelFallbackMiddleware` is available but must not conflict with OD-4 | Router `fallbacks`, `context_window_fallbacks`, `content_policy_fallbacks`, cooldowns (`allowed_fails`, `cooldown_time` default 5 s); Redis needed for multi-instance | `models` array; `provider.allow_fallbacks` (default true); billed at the model actually used |
| Budget | Existing `CostGuard` | Proxy budgets **require a database** | Account credits; `max_price` |
| Ops footprint | None new | SDK: one heavy dependency with a very fast release cadence. Proxy: a container plus Postgres, plus Redis beyond one instance; a salt key | A SaaS account; free models limited to 20 rpm and 50/day (1,000/day after a $10 purchase) |
| Security record (recent) | n/a | Sep–Nov 2026: GHSA-7hp6 and GHSA-w4c7 (critical), GHSA-2rwg (high), and 3 medium | No GitHub advisories feed |
| Privacy | Direct to each provider; no extra processor | Self-hosted: no extra processor | **An extra processor.** `data_collection: "deny"` and `zdr: true` are available; self-serve default is "Allow Safety Retention" |
| Cost | Provider list price | Provider list price | List price plus a **5.5%** credit fee (Standard); BYOK is 5% after a $25k/month allowance |
| Interview value | Shows design judgement and validation discipline | Shows tool knowledge | Shows tool knowledge |

**Recommendation: A.**

- B (the LiteLLM SDK, not the Proxy) is the fallback option if more than 3 providers are ever needed.
- C is suitable only for quick, non-sensitive, synthetic model-comparison experiments with `zdr: true`. It is not for the application path.

### 7.1 Model Capability Registry (proposed design)

A versioned data file, for example `ai_service/src/agentic/model_registry.yaml`, with one entry per (provider, model ID):

```yaml
- provider: google
  model_id: gemini-3.6-flash
  snapshot: null                 # provider snapshot if one exists
  status: UNVERIFIED             # VERIFIED | UNVERIFIED | DEPRECATED
  provider_status: stable        # from official models page
  structured_output: {native_json_schema: true, strategy: provider}
  tool_calling: true
  streaming: true
  context_window: null           # fill only from the official page
  max_output_tokens: null
  modalities: {in: [text], out: [text]}
  known_limitations: ["temperature/top_p/top_k deprecated 2026-07-21"]
  verified_at: null              # set by a bounded compatibility test, not by docs
  verified_by: null              # test id / report path
  roles_allowed: []              # filled only after verification
```

**Rules:**

1. Capabilities copied from documentation stay `UNVERIFIED`. Only a recorded compatibility test (schema round-trip, tool call, stream) for the actual role schemas sets `VERIFIED`.
2. `get_model(role)` refuses a candidate whose status is not `VERIFIED` for that role. If its `structured_output.strategy` does not match the agent's `response_format`, it must either refuse, or select `ToolStrategy` explicitly in the registry.
3. A `DEPRECATED` model is never selected. The `official-docs-research` review is the trigger that updates the status.
4. Never invent context windows or limits: leave them `null` until an official source gives them.

## 8. Primary / Fallback / Evaluator Design

**Roles:**

- **Primary:** Gemini Stable Flash for planner work, and Flash-Lite for curator and verifier, as now. IDs must be current.
- **Fallback:** a model with *separate identity*, and preferably a separate provider, that passes the same deterministic validators.
  - **Same-provider fallback** (for example Flash → Flash-Lite) protects against per-model quota, capacity and deprecation. It is cheap, and the capability profile is the same.
  - **Cross-provider fallback** also protects against a provider outage or account problem. It needs registry verification for `ProviderStrategy` compatibility.
  - **Recommendation:** start with same-provider fallback. Treat cross-provider as Scenario B.
- **Independent evaluator:** a different model family from the primary. The current Groq `openai/gpt-oss-120b` (Production) already satisfies this; replace the deprecated `qwen/qwen3.6-27b` fallback. The evaluator is **offline or sampled only**. It never writes business state, never changes the `USER_SELECTED` status, and never authorises actions.

**Do all three need to be different?**

- Primary and evaluator: **yes, different family**, to reduce self-preference bias and correlated failure.
- Primary and fallback: **different model identity required**. A different provider is desirable but optional at first.
- Fallback and evaluator *may* share a provider, provided the evaluator never judges outputs produced by its own model. In that case, route evaluation to another model.

### 8.1 Failure-based routing policy (conservative)

| Class | Examples (existing `FailureReason`) | Auto-retry same model | Fallback | Max attempts | Reuse context | HOLD | User confirmation |
|---|---|---|---|---|---|---|---|
| 1. Infrastructure | CONNECT, HTTP_5XX, HTTP_408, RATE_LIMIT, OWN_TIMEOUT before output | Yes, within OD-4 | **Yes, after the same-model retries are used up, or immediately for DAILY_QUOTA** | 3 total per operation (shared budget, not 3 per model) | Yes: same input state and messages | Yes, if the budget is exhausted | No |
| 1b. Ambiguous | READ_TIMEOUT, DISCONNECT (may have been billed or processed), AMBIGUOUS_429 | At most 1 (as now, C4) | Only if no partial output was exposed | same budget | Yes | Yes | No |
| 2. Structural | INVALID_OUTPUT (bad JSON, schema mismatch, invalid tool arguments) | 1 retry | Optional, 1 attempt, only to a registry-VERIFIED model for that schema | same budget | Yes, plus the validation error message | Yes | No |
| 3. Semantic / evidence | unsupported claim, location mismatch, invented price or availability, intent violation | **No automatic model switching** | **No.** Mark the item INCOMPLETE, or route back to the existing verifier and gate path | 0 additional model attempts by policy | — | Yes, when evidence is insufficient | Yes, if user intent is affected |
| 4. Business / safety | auth failure, policy violation, invalid user-selected state, insufficient recovery-day evidence, conflicting provider evidence | **No** | **Never** | 0 | — | Yes | Yes |
| Terminal | HTTP_TERMINAL, TLS_*, INVALID_REQUEST, TOOL_LIMIT, CANCELLED | No | No (a code or config problem) | 0 | — | Error | No |

**Invariants:**

1. Fallback runs **inside** the graph's reservation step, so it consumes the same checkpointed `retry_ledger`. It is not a second budget, and `ModelRetryMiddleware` stays off (OD-4).
2. A fallback output passes the **same** L1 to L3 validators. A valid JSON response is not evidence of correctness.
3. No model, primary or fallback, can overwrite a `USER_SELECTED` or `USER_RECONFIRMED` field. Fallback outputs are `AGENT_SUGGESTED` until they are `SYSTEM_VERIFIED`.
4. **No switching after partial SSE output.** Department nodes already suppress token streaming, so they are safe. For token-streaming nodes, fall back only before the first forwarded token. Otherwise end the turn as a recoverable error.
5. Tools are read-only today. If a side-effecting tool is ever added, it needs an idempotency key per (thread, attempt), and fallback must not replay a completed tool call.
6. Every attempt records `{attempt_no, model_requested, model_served, failure_reason, fallback_from, validation_status}` in the run report.

### 8.2 Independent LLM evaluation

| Layer | Check | Who decides | May be delegated only to an LLM? |
|---|---|---|---|
| L1 Schema | Pydantic schema, required fields, enums | code | **Never** |
| L2 Business rules | treatment-date and recovery-day rules, "unknown cost is not zero", budget gate, status lattice USER_SELECTED / AGENT_SUGGESTED / SYSTEM_VERIFIED / USER_RECONFIRMED, intent sovereignty (city, procedure, accessibility; IC-1/IC-2) | code | **Never** |
| L3 Evidence | every provider, price or availability claim cites an evidence ID that exists in the KB snapshot with permitted provenance; provider–location consistency; missing evidence → INCOMPLETE | code | **Never** |
| L4 Semantic quality | helpfulness, clarity, coherence, tone, completeness of explanation | independent LLM judge plus human sample | Yes, but advisory only |

**LLM-as-judge risks and mitigations:**

| Risk | Mitigation |
|---|---|
| Position bias | Randomise the order in pairwise comparisons and score both orders |
| Verbosity bias | Rubric with length-neutral criteria; cap the length |
| Self-preference | Use a judge from a different family than the generator |
| Correlated failures | The judge never sees only the model's own claims; pass it the L3 evidence pack |
| Prompt sensitivity | Version the judge prompt and model ID; keep a frozen calibration set |
| Reproducibility | Fixed model snapshot where one is available; record the judge ID, prompt hash and rubric version per score |
| Calibration | Human double-review of about 10–20% of a sample (for example 20 of 100) with adjudication; report judge–human agreement (Cohen's κ) before trusting the judge |

### 8.3 Bounded model-comparison experiment (design only; not authorised)

- **Arms:**
  - A. Primary only.
  - B. Primary plus infrastructure fallback.
  - C. B plus independent evaluator.
  - D. Alternative primary plus evaluator.
- **Controls:** the same 30 frozen scenarios (`final_eval_v1`), GT v1.1, the same prompts (hashes recorded), the same KB snapshot and the same validators. `GOWELL_PIN_MODELS` is used per arm, and each arm's model set is recorded.
- **Infrastructure-failure injection** for B: a deterministic fault-injection wrapper that simulates 429 and 5xx. Do not wait for real outages, because their rate is unknowable within the budget.
- **Metrics:**
  - task completion;
  - provider success **separately** from valid-journey success;
  - schema compliance;
  - intent preservation;
  - evidence grounding;
  - unsupported claims;
  - business-rule violations;
  - recovery success;
  - HOLD correctness;
  - P50 and P95 latency;
  - input and output tokens;
  - cost per attempt;
  - **cost per completed valid journey**;
  - fallback-trigger rate;
  - evaluator–human disagreement.
- **Budget:**
  - Calls are bounded by `ModelCallBudget`, and spend by `CostGuard`, using owner-confirmed prices.
  - Use the free tier or a test key (isolation rules from the earlier credential work).
  - Pre-register the budget: N scenarios × arms × max calls per journey.

## 9. LangSmith vs Langfuse Comparison

### 9.1 Facts (official sources, 2026-12-03)

| Dimension | LangSmith | Langfuse |
|---|---|---|
| LangGraph integration | Native. `LANGSMITH_TRACING=true` plus an API key; nodes, LLM calls and tools traced automatically (trace-with-langgraph) | `from langfuse.langchain import CallbackHandler`, passed via `config={"callbacks":[handler]}`. SDK v5, which needs `langchain-core>=1` |
| SDK basis | LangSmith SDK; OTel optional (`LANGSMITH_OTEL_ENABLED`, `LANGSMITH_OTEL_ONLY`) | **OpenTelemetry-based** (Python v5, JS v6) |
| Data model | runs/traces, projects; agent addressing (`LANGSMITH_AGENT_ID`) | trace → observations (`span`, `generation`, `tool`, `agent`, `retriever`, `guardrail`, `evaluator`, …), sessions, users |
| Tokens / cost | Automatic, from `usage_metadata` plus a price table that includes Gemini; already-logged traces are not re-priced | Ingested or inferred via a model-definition regex; default prices for OpenAI, Anthropic and Google |
| Evaluation | Offline datasets and experiments; online evaluators (LLM-as-judge, sampling); pairwise; annotation queues | Datasets, experiments (UI/SDK/OTel), LLM-as-judge, annotation queues, a CI GitHub Action (`langfuse/experiment-action`) |
| Prompt management | Prompt Hub | Versioning, labels, playground |
| Privacy controls | `LANGSMITH_HIDE_INPUTS`, `LANGSMITH_HIDE_OUTPUTS`, `LANGSMITH_HIDE_METADATA`; `Client(anonymizer=…)`; `process_inputs/outputs` per function; sampling via `LANGSMITH_TRACING_SAMPLING_RATE`. **Advisory GHSA-rr7j / CVE-2026-41182: streamed tokens bypass `hide_outputs` in pip ≤0.7.30 (fixed 0.7.31)** | Client-side `mask_otel_spans`; server-side ingestion masking is **Enterprise Edition** |
| Retention | Cloud: base 14 days, extended 180 days (Enterprise can choose 30–180); datasets kept indefinitely | Per-project retention control (minimum 3 days) on **Pro and Enterprise only**. Data access: Hobby 30 days, Core 90 days |
| Regions | US, EU, APAC (GCP); AWS US; Azure US | US, EU, JP, HIPAA (US) |
| Self-host | **Enterprise plan only** | MIT core (`ee/` excluded). Web and Worker containers, Postgres, Redis/Valkey, ClickHouse, S3; **≥2 CPU and 4 GB RAM** |
| Free tier | Developer: $0, 1 seat, 5k base traces/month | Hobby: $0, 50k units/month (unit = trace, observation or score), 2 users |
| Paid entry | Plus: $39/seat/month, 10k base traces; overage price not stated on the page | Core: $29/month, 100k units, $8 per 100k overage |
| Training on data | Pricing FAQ: no | not checked |

### 9.2 Weighted matrix for GoWell MY

**Weighting method.** The weights follow GoWell's actual constraints, in this order:

1. medical-adjacent data, so privacy and retention carry the most weight;
2. a single developer with a 3 GB RAM machine, so operational effort and self-host feasibility matter;
3. LangGraph is the core, so integration effort matters;
4. evaluation evidence for the portfolio.

Prompt management carries little weight, because prompts live in the repository and are already versioned. Scores run from 1 to 5.

| Dimension | Weight | LangSmith | Langfuse |
|---|---|---|---|
| LangGraph integration | 12 | 5 | 4 |
| Node, model and tool tracing | 10 | 5 | 4 |
| Token / cost tracking | 6 | 4 | 4 |
| Evaluation and datasets | 8 | 5 | 4 |
| Prompt management | 2 | 4 | 4 |
| Human feedback | 3 | 4 | 4 |
| Privacy controls | 15 | 4 | 4 |
| Retention / deletion | 8 | 3 | 3 |
| Self-host feasibility | 5 | 1 | 3 |
| Managed simplicity | 6 | 5 | 4 |
| Pricing at portfolio scale | 7 | 4 | 4 |
| Integration effort | 8 | 5 | 3 |
| Lock-in / portability | 6 | 3 | 5 |
| Operational complexity | 4 | 5 | 4 |
| **Weighted score (/100)** | 100 | **83.8** | **77.0** |

**Sensitivity.** If self-hosting and portability were weighted 15 each (data sovereignty as a hard requirement), Langfuse would lead. The 6.8-point gap is driven mainly by integration effort and native LangGraph visibility, not by features.

**Privacy-score notes:**

- LangSmith scores 4 assuming a **post-advisory SDK version**. On the pinned 0.6.6 it would be 2.
- Langfuse scores 4 because client-side masking works on the free tier. Server-side enforcement needs Enterprise Edition.

### 9.3 Recommendation

- **Now:** neither product enters the application.
  1. Implement the lightweight structured trace layer (§13, observability layer). It keeps all data local and has no new dependency.
  2. Use OpenTelemetry GenAI attribute *names* (`gen_ai.request.model`, `gen_ai.response.model`, `gen_ai.usage.input_tokens`, …) in the JSON, so a later exporter is a mapping, not a redesign. Adopting the OTel SDK itself is not needed yet.
- **When hosted evaluation evidence is wanted** (for example for experiment comparison screenshots for interviews), use **LangSmith Developer**, for evaluation runs only:
  - synthetic scenarios only;
  - `LANGSMITH_HIDE_INPUTS`, `LANGSMITH_HIDE_OUTPUTS` and `LANGSMITH_HIDE_METADATA` all set to true, with metadata replaced by a pseudonymised allow-list;
  - the EU endpoint;
  - langsmith upgraded to ≥0.8.18 first.

  It is chosen because `GOCARE_TRACING` already exists as the opt-in switch, and the existing `plan_evaluator` already uses LangSmith feedback.
  - **Engineering effort:** small (environment, upgrade, an allow-list processor).
  - **Operational overhead:** none beyond the account.
  - **Limitations:** 14-day base retention; US/EU SaaS processor; self-host requires Enterprise.
- **Langfuse** remains the documented alternative if portability or self-hosting becomes a hard requirement, or if the hosted processor is unacceptable. Its OTel basis means the structured-trace field names transfer directly.

## 10. Privacy and Data Governance Implications

Assume any prompt or output may contain health data, travel dates or identity.

**What is sent:**

- With LangSmith or Langfuse, full inputs and outputs are sent by default, plus metadata.
- In LangSmith, streamed token events are sent as well (the advisory).
- Self-hosting Langfuse keeps the data on your own infrastructure, but then security patching becomes your job.

**Privacy-first trace schema** (default; no free text):

`trace_id` (random), `session_pseudonym` (HMAC of the session ID; the registry already uses HMAC), `thread_hash`, `node`, `department`, `attempt_no`, `provider`, `model_requested`, `model_served`, `latency_ms`, `input_tokens`, `output_tokens`, `cost_estimate` (owner-priced), `failure_reason` (enum), `fallback_from`, `validation_status` (L1/L2/L3 enums), `gate_outcome` codes, `evidence_ids[]` (KB IDs only, no text), `error_category`.

**Never by default:** prompts, outputs, tool arguments, user profile fields, treatment names, clinic names, dates, free-text errors.

**Controls:**

- Retention: local run reports should have an owner-set retention period. **This is currently undefined, which is a gap.**
- Delete on request, by session pseudonym.
- Never use real patient data in research or evaluation.

## 11. Official Documentation Version Review

The full report is `docs/engineering/official-docs/2026-12-03-initial-review.md`. Findings that matter now:

| ID | Finding | Impact |
|---|---|---|
| CW-01 | `gemini-3.7-flash` and `gemini-3.5-flash` deprecated and auto-routed (2026-10-08) | HIGH |
| CW-02 | Groq `qwen/qwen3.6-27b` past its shutdown date | MEDIUM |
| CW-03 | langsmith 0.6.6: CVE-2026-41182, CVE-2026-45134 and CVE-2026-59152 are in range; none of the affected APIs is used; this gates any tracing (≥0.8.18) | MEDIUM |
| CW-05 | Gemini Flash paid price doubles on 2027-01-01 | MEDIUM |
| CW-04, CW-09 | Breaking changes in langchain-core 1.7 streaming and the google-genai 3.x major, relevant to a future upgrade | MEDIUM |

- No advisory is exploitable through the code paths in use: **0 CRITICAL**.
- No upgrade is recommended *now*. Plan one test-gated upgrade window instead.

## 12. `official-docs-research` Skill Status

- **Created:** `.claude/skills/official-docs-research/SKILL.md`. No equivalent existed; the existing skills are `gocare-audit`, `gocare-doc-sync`, `gocare-handoff`, `gocare-regression` and `gocare-test-first`, and none overlaps.
- **Validated:**
  - Claude Code discovered and listed it as an available skill in this session.
  - The frontmatter contains `name` and `description`.
  - The hard limits forbid upgrades, installs, code edits, scheduled jobs and Git writes.
  - The source-authority order is primary first.
  - Facts are kept separate from recommendations.
- **Executed once:** see §11 and `REGISTRY.md` → `Review_Log`.
- **Registry:** `docs/engineering/official-docs/REGISTRY.md`, with the sections Official_Sources, Version_Pins, Change_Watch, Quality_Gate and Review_Log.

## 13. Proposed Architecture Diagram

**PROPOSED. This is not current running code.** Elements marked (E) exist today; (P) are proposed; (F) are future production requirements.

```
            FastAPI /SSE (E) ── auth (E) ── session registry (E, in-memory) → (F) durable
                          │
                    LangGraph main graph (E)
       ┌──────────────────┼──────────────────────────┐
   medical subgraph(E) travel subgraph(E)   logistics subgraph(E)   interrupts/HOLD (E)
       │ reserve node: retry_ledger (E, OD-4 budget = 3)
       │   └─ routing policy (P): class 1 → same model → fallback model; class 2 → 1 retry/verified fallback;
       │                           class 3/4 → no switch → INCOMPLETE / HOLD / user confirm
       ▼
   get_model(role) (E) ──► Capability Registry (P, YAML; VERIFIED/UNVERIFIED/DEPRECATED)
       │                      ▲ updated from official-docs-research reviews (E: skill)
       ├─ Gemini primary (E)   ├─ Gemini same-provider fallback (P)   └─ cross-provider fallback (Scenario B)
       ▼
   L1 schema (E) → L2 business rules / gates (E) → L3 evidence-ID check (E/P extend) → output state
                                                              │
   Offline / sampled: L4 independent judge (E: Groq auditor, offline) + human sample (P) + frozen datasets (E)

   Observability: RunReportHandler (E) + decision_trace (E) + trace_id / attempt / fallback / validation /
                  model_served fields with OTel GenAI names (P) → local JSON (E) → optional exporter
                  to LangSmith (evaluation runs only, hidden I/O) or Langfuse (F)
   Ops (F): Postgres checkpointer verified, durable sessions, multi-worker, alerting, retention policy
```

| Layer | Existing | Proposed now (Scenario A) | Future production |
|---|---|---|---|
| Model | `get_model`, Gemini/Groq, pin mode | Current IDs; record the served model; registry file; same-provider call-time fallback | Cross-provider adapters (Anthropic/OpenAI) after registry verification |
| Workflow | OD-4 budget, classification, interrupts, gates | Fallback inside the reservation step; streaming rule; status-lattice invariant tests | Idempotency keys if side-effecting tools appear |
| Evaluation | GT v1.1, 30 scenarios, RAG benchmarks, offline auditor | Versioned judge prompt; human-sample protocol | Online sampled evaluation |
| Observability | Run report, decision trace | Trace and attempt fields; OTel names; retention period | OTel exporter plus a platform |
| Operations | Prod refuses without Postgres | — | Durable sessions, multi-worker, alerting, budget alarms |

## 14. Cost and Complexity Comparison

**Model-call volume.** These are bounds from configuration, not measurements:

- Planner agents allow ≤10 model calls per run and the verifier ≤3, with 3 departments and ≤3 attempts each.
- A **typical successful journey** is therefore roughly 6–15 calls. This is an **assumption** and needs measuring with run reports.
- The **worst case** is about 3×3×10 + 3×3 ≈ 100 calls, before `ModelCallBudget` caps it.

**Illustrative token cost per journey.** The prices are official as of 2026-12-03. The workload is an **assumption**: 8 calls × 6k input and 1.5k output tokens, giving 48k input and 12k output tokens.

| Model | Price per 1M tokens (in / out) | Cost per journey |
|---|---|---|
| gemini-3.6-flash, paid tier, until 2026-12-31 | $0.75 / $3.75 | ≈ $0.08 |
| gemini-3.6-flash from 2027-01-01 | $1.50 / $7.50 | ≈ $0.16 |
| gemini-3.5-flash-lite | $0.30 / $2.50 | ≈ $0.04 |

The free tier is "free of charge", within the free-tier limits.

**One evaluator call** (10k input and 1k output tokens):

| Evaluator model | Price per 1M (in / out) | Cost per call |
|---|---|---|
| Groq `openai/gpt-oss-120b` | $0.33 / $0.71 | ≈ $0.004 |
| `claude-haiku-5-5` | $0.10 / $0.50 | ≈ $0.0015 |
| `gpt-6-luna` | $0.10 / $0.50 | ≈ $0.0015 |

The Anthropic API has no free tier.

| | A. Minimum Viable Reliability | B. Controlled Multi-LLM | C. Production-oriented |
|---|---|---|---|
| Engineering complexity | Low–medium (config, registry, reservation-node fallback, trace fields, tests) | Medium–high (cross-provider schema verification, judge pipeline, platform integration) | High (durable state, multi-worker, alerting, ops runbooks) |
| Operational complexity | None new | One SaaS account (tracing) plus a second provider key | Postgres, Redis or OTel collector, a monitoring stack |
| New dependencies or services | 0 | 1–2 (langchain-anthropic or -openai; an upgraded langsmith) | 4+ |
| Model calls per journey | Unchanged; plus fallback only on infrastructure failure | +1 judge call per evaluated journey (sampled) | As B, plus canaries and health checks |
| Relative API cost | 1.0× | ≈1.05–1.1× with a sampled judge | 1.2×+ |
| Latency impact | None on the happy path; plus the fallback attempt on failure | None online if the judge is offline | Monitoring overhead small |
| Maintenance burden | Low (monthly docs review) | Medium (two providers' deprecations, judge calibration) | High |
| Fit for GoWell MY | **High** | Medium (worth it only after A's evidence exists) | Low for a portfolio |
| Interview evidence | Failure taxonomy → routing table → measured fallback; served-model attribution; capability verification discipline | Cross-family judge with human-agreement κ; hosted experiment comparison | System design breadth, but mostly unproven at portfolio scale |

**Recommendation: Scenario A next.** B is deferred until A has produced measured fallback and trace evidence.

## 15. Recommended Next Actions

All of these need owner approval; none were done.

1. **CW-01:** move the default planner IDs to current Stable models, and record `model_served` in the run report. HIGH.
2. **CW-02:** replace or remove the auditor fallback `qwen/qwen3.6-27b`.
3. **G3:** correct the `get_model` docstring, which claims nonexistent fallback middleware.
4. **G4:** add the capability registry file in UNVERIFIED state, plus a bounded compatibility test design (no live calls until authorised).
5. **G2:** design and test same-provider call-time fallback inside the reservation step, under the OD-4 budget, using fault injection (offline tests).
6. **G5:** add trace and attempt fields with OTel GenAI names to `RunReportHandler`, and define a retention period for `log/runs/`.
7. **Before any hosted tracing:** a dedicated langsmith upgrade (≥0.8.18), with targeted tests.
8. **Before live runs in 2027:** update `GOWELL_PRICING_JSON` for the new Gemini prices.
9. Run `official-docs-research` monthly, and before items 1, 5 and 7.

## 16. Explicitly Deferred Work (do NOT implement now)

- The LiteLLM Proxy, OpenRouter in the application path, and any custom `ModelProvider` interface that duplicates `BaseChatModel`.
- LLM voting or ensembles; autonomous semantic routing; fallback on semantic (class 3) or business/safety (class 4) failures.
- Langfuse self-hosting (exceeds the RAM gate; needs 5 components).
- Online LLM-as-judge in the request path.
- `ModelRetryMiddleware` (conflicts with OD-4); LangChain `ModelFallbackMiddleware` without the ledger integration.
- MCP, CrewAI, A2A, or additional agent frameworks.
- Broad dependency upgrades (langchain 1.5, core 1.8, google-genai 3.x) outside a planned window.
- Durable sessions and multi-worker deployment (Scenario C).

## 17. Risks and Unknowns

- `.env` was not read. If `PLANNER_MODEL` already overrides the default, CW-01 shrinks to the defaults and the fallback list.
- Whether the Gemini SDK exposes the served model for auto-routed requests is UNVERIFIED.
- Real per-journey token volumes have not been measured, so the cost figures are illustrative.
- Cross-provider `ProviderStrategy` compatibility for the GoWell schemas has not been tested for any non-Gemini model.
- Privacy, plan features and prices of both tracing vendors can change. Re-check with the skill before adoption.
- The LangSmith overage price was not stated; the LiteLLM LangChain integration documentation returned 404.
- CI state was not re-checked this session.

## 18. Evidence and Official Source Registry

- **Repository evidence:** file:line citations are in §3–5 and in the baseline report.
- **Official sources:** the URL list is in `docs/engineering/official-docs/REGISTRY.md` → `Official_Sources`. Pages read this session are listed in the initial review §3.
- **Key URLs** (all retrieved 2026-12-03):
  - https://aistudio.google.com/docs/changelog
  - https://aistudio.google.com/docs/pricing
  - https://console.groq.com/docs/deprecations
  - https://docs.langchain.com/oss/python/releases
  - https://docs.langchain.com/oss/python/langchain/middleware/built-in
  - https://docs.langchain.com/langsmith/mask-inputs-outputs
  - https://docs.langchain.com/langsmith/usage-and-billing
  - https://docs.langchain.com/langsmith/trace-with-opentelemetry
  - https://www.langchain.com/pricing
  - https://langfuse.com/docs/integrations/frameworks/langchain
  - https://langfuse.com/docs/observability/features/masking
  - https://langfuse.com/docs/administration/data-retention
  - https://langfuse.com/pricing
  - https://langfuse.com/self-hosting/deployment/infrastructure/containers
  - https://docs.litellm.ai/docs/proxy/reliability
  - https://docs.litellm.ai/docs/proxy/budgets
  - https://docs.litellm.ai/release_notes
  - https://openrouter.ai/docs/guides/routing/provider-selection
  - https://openrouter.ai/docs/guides/features/zdr
  - https://openrouter.ai/pricing
  - https://developers.openai.com/api/docs/pricing
  - https://developers.openai.com/api/docs/changelog
  - https://platform.claude.com/docs/en/about-claude/pricing
  - https://platform.claude.com/docs/en/build-with-claude/structured-outputs
  - GitHub security advisories: langchain-ai/langchain, langchain-ai/langgraph, langchain-ai/langsmith-sdk, langfuse/langfuse, BerriAI/litellm
  - PyPI JSON API for version numbers

---

## 19. Reliability sprint, 2026-12-03 (implemented, uncommitted)

The sprint was bounded in scope:

- no live model calls and no secrets read;
- no new dependencies, no tracing platform, no gateway;
- the README was not touched, and nothing was committed.

The `.env` file was checked only for the keys `PLANNER_MODEL`, `CURATOR_MODEL`, `VERIFIER_MODEL` and `AUDITOR_MODEL`. None is set, so the **code defaults are the effective configuration**.

### 19.1 Previous state → implemented change

| Area | Previous state (HEAD `1aea18b`) | Now (working tree) |
|---|---|---|
| Planner default | `gemini-3.7-flash`: DEPRECATED, auto-routed to 3.8 | `gemini-3.8-flash` (Stable; the model that actually served those requests); still overridable with `PLANNER_MODEL` |
| Planner construction-time fallbacks | `gemini-3.6-flash`, `gemini-3.5-flash` (DEPRECATED), `gemini-3.5-flash-lite` | `gemini-3.6-flash`, `gemini-3.5-flash-lite` |
| Curator / verifier | `gemini-3.5-flash-lite` → `3.1-flash-lite`, `2.5-flash-lite` | unchanged |
| Auditor | `openai/gpt-oss-120b` → `qwen/qwen3.6-27b` (shut down 09/14/26) | `openai/gpt-oss-120b`, no fallback. `qwen/qwen3.8-27b` (Preview) is registered UNVERIFIED and not configured |
| Selection gate | none | `models_factory._registry_gate`: a DEPRECATED or UNSUPPORTED primary raises `DeprecatedModelError` with no substitution. An unregistered primary (environment override) is allowed and logged as UNVERIFIED. Construction-time candidates must be registered and selectable |
| Capability registry | none | `ai_service/src/agentic/model_registry.py`: 10 records with VERIFIED/UNVERIFIED/UNSUPPORTED/DEPRECATED statuses, role requirements, evidence URL or path, and check date |
| Call-time fallback | none (the docstring wrongly claimed middleware did it) | Policy only: `graph/fallback_policy.py` `decide()`. **Not wired into the planners.** Behaviour is unchanged: same-model retry under OD-4. The docstring was corrected |
| Run report | node, model and tool spans; tokens; requested model id in `name` | Adds `trace_id`, `workflow_run_id` and `schema_version: 2`. Per model call: `provider`, `requested_model`, `actual_model` (UNKNOWN unless the provider reports it), `response_id`, `node_run_seq`, `status`, `error_category`, `estimated_cost` and `cost_basis`. `totals.estimated_cost` is filled only when every call is priced |
| Decision trace | `retries`: outcome per operation | `retries` is unchanged, plus `retry_detail`: attempts, failure reasons and categories, and the fallback decision per operation. Codes only |

### 19.2 Effective model selection

1. `ModelConfig.from_env()`: an environment variable for the primary wins over the code default. Fallback lists come only from code.
2. With `GOWELL_PIN_MODELS` set, only the primary is used.
3. Registry gate: a deprecated or unsupported primary is refused. Unregistered or deprecated construction candidates are dropped.
4. The first candidate that constructs is used. Call-time failures are retried on the **same** model, at most 3 attempts (OD-4).

### 19.3 Fallback behaviour and blockers

> **Superseded in part:** blocker 2 (department tokens are user-visible) was fixed later the same day. See `2026-12-03-reliability-closure-report.md` §7.

The policy, tested, but **not active** at runtime:

- **Infrastructure failure:** attempts 1 and 2 use the primary. Attempt 3 may use one VERIFIED fallback.
- **Structural failure:** at most one VERIFIED fallback. Under OD-4 this failure is TERMINAL, so no next attempt exists.
- **Semantic and business failures:** never fall back.
- **Never** when partial output could have been user-visible, when the cost budget is exhausted, or after one fallback has already been used.
- The policy never creates an attempt and never writes state.

Why it is not wired (precise blockers):

1. **No candidate is VERIFIED for any role.** Documentation is not evidence. `gemini-3.5-flash-lite` has VERIFIED tool calling only (from the 1 Dec live record). Structured output combined with tools, which is how the planners call the model, is UNVERIFIED for every model.
2. **Department agent tokens are user-visible.** An offline probe (a fake model with `create_agent` inside a subgraph, run through `astream_events` v2) showed the model node is labelled `langgraph_node="model"`. That label is not in `main.STAGE_MESSAGES`, so `_translate_graph_event` forwards department JSON fragments as `TokenEvent`s, and the frontend appends them to the visible text (`useMedicalAgent.ts`). A failed attempt may therefore already have shown partial output, and nothing records this per attempt.
   - The code comment at `main.py` L209–210 assumes these tokens are suppressed. **They are not. This is a pre-existing SSE finding.**
   - Fixing it changes SSE semantics, so it is an **owner decision**. It was left unchanged.

### 19.4 Capability registry status

| Model | Role(s) | Structured | Tools | Structured + tools | Compatibility |
|---|---|---|---|---|---|
| gemini-3.8-flash | planner (primary) | UNVERIFIED | UNVERIFIED | UNVERIFIED (documented Preview, names this model) | UNVERIFIED |
| gemini-3.6-flash | planner fallback | UNVERIFIED | UNVERIFIED | UNVERIFIED | UNVERIFIED |
| gemini-3.5-flash-lite | planner fallback, curator, verifier | UNVERIFIED | **VERIFIED** (1 Dec live record) | UNVERIFIED | UNVERIFIED |
| gemini-3.1-flash-lite / 2.5-flash-lite | curator and verifier fallbacks | UNVERIFIED | UNVERIFIED | UNVERIFIED | UNVERIFIED |
| gemini-3.7-flash / 3.5-flash | — | — | — | — | DEPRECATED |
| openai/gpt-oss-120b | auditor | UNVERIFIED | UNVERIFIED | UNSUPPORTED (Groq docs) | UNVERIFIED |
| qwen/qwen3.6-27b | — | — | — | — | DEPRECATED |
| qwen/qwen3.8-27b | not configured | UNVERIFIED | UNVERIFIED | UNSUPPORTED | UNVERIFIED |

### 19.5 Actual-model evidence

- **Gemini.** `langchain-google-genai` 4.2.0 fills `response_metadata.model_name` from the server's `model_version` (`chat_models.py` L1176–1178). It is recorded as `actual_model`.
- **Groq.** `langchain-groq` copies the *requested* name there (`chat_models.py` L767), so `actual_model` stays `UNKNOWN`.
- **Response IDs.** Neither integration exposes a provider response ID; the message IDs are LangChain-generated (`lc_run` or `run-`). `response_id` therefore stays `null`.
- **Caveat.** That Gemini's `modelVersion` reports the routed-to model is inferred from the API reference wording. It has not been observed live.

### 19.6 Tests

New file `ai_service/test/agentic/test_reliability_sprint_20261203.py`: **33 passed**. It covers the 15 acceptance items, using mocks and fake models only.

Related regression run: the 56 test files that import the changed modules or the graph-flow fixtures. Result: **1526 passed, 13 skipped, 2 failed**. Free RAM was 4.3 GB throughout, above the 3 GB gate.

The two failures:

- `test_live_bounded_v1_harness.py::test_H3…` **was caused by this change.** It hard-coded the old default `gemini-3.7-flash`. It now reads `ModelConfig().planner_primary`. After the fix, the harness file and the sprint file together gave 37 passed and 1 skipped.
- `test_ws_f_e2e_acceptance.py::test_E2E_01…` **was not caused by this change; it depends on the date.**
  - The fixed demo `scenario.TREATMENT_DATE = "2026-12-03"` equals today's date.
  - Today's date appears in the run report's existing `started_at` field, and the test asserts that the treatment date does not appear anywhere in the report.
  - This is reasoned from the code, not re-run against HEAD.
  - The test was left unchanged. It should pass on any other date. Whether the report timestamp should count as health data is an owner decision.

Not run: the full backend suite (≈3,158 tests), the frontend (340), any live or Firebase test.

### 19.7 Still deferred

- Wiring the call-time fallback, after blockers 1 and 2 are cleared.
- Reclassifying structural failures under OD-4.
- Cross-provider fallback.
- A compatibility test for `gemini-3.8-flash` and `qwen/qwen3.8-27b`, which needs authorised live calls.
- The langsmith upgrade (≥0.8.18).
- LangSmith or Langfuse integration, and OpenTelemetry.
