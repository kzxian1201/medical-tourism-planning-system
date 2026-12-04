# Official docs review: initial (2026-12-03)

> **Correction notice (same day, reliability sprint).** Section 8 originally said langsmith 0.6.6 was not affected by GHSA-3644. That was wrong: the patched version 0.6.0 applies to the npm package, while for pip the fix is 0.8.0. CVE IDs have been added, and each advisory is now split by ecosystem. All advisory data was re-read from the GitHub advisories API (`api.github.com/repos/langchain-ai/langsmith-sdk/security-advisories`). The latest langsmith version was re-read from PyPI JSON: 0.16.6, uploaded 2026-12-02T18:32:39Z. The installed 0.6.6 comes from `.venv` (`pip list`) and the `requirements.txt` pin. The repository has no lockfile. CW-01 and CW-02 were fixed in the uncommitted working tree; see the decision report §19.

This is the first run of `.claude/skills/official-docs-research`. The registry is `REGISTRY.md` in this folder.

## 1. Research date and trigger

- **Date:** 2026-12-03.
- **Trigger:** initial review, run when the skill was established.
- **Scope:** LangChain, LangGraph, LangSmith, Langfuse, LiteLLM, OpenRouter, Gemini API, OpenAI API, Anthropic API, and Groq (the current auditor provider). MCP is included as a reference only.

## 2. Repository baseline

- **Branch and HEAD:** `overhaul/2026-11` @ `1aea18b`, equal to `origin/main` and `origin/overhaul/2026-11` (checked with `ls-remote`).
- **Working tree:** the tracked tree is clean.
- **Free RAM:** 3.31 GB.
- **Actions taken:** none. No package installs or upgrades, no code edits, no model API calls.

## 3. Official sources consulted

Every source below returned HTTP 200 unless noted.

- **LangChain / LangGraph:**
  - docs.langchain.com/oss/python/releases, `/release-policy`, `/versioning`, `/releases/langchain-v1`, `/langchain/middleware`, `/langchain/middleware/built-in`. The last was read about 40% verbatim; the rest is SUMMARY-SOURCED.
  - github.com/langchain-ai/langchain/releases, read partly.
  - github.com/langchain-ai/langgraph/releases, page 1 only.
- **LangSmith:**
  - docs.langchain.com/langsmith/home, `/observability`, `/evaluation`, `/deployment`, `/usage-and-billing`, `/platform-setup`, `/observability-quickstart`.
  - docs.langchain.com/langsmith/mask-inputs-outputs, `/trace-with-opentelemetry`, `/cost-tracking`, `/trace-with-langgraph`, `/sample-traces`.
  - www.langchain.com/pricing.
- **Langfuse:**
  - langfuse.com/docs, `/docs/observability` (data-model, sdk/overview, token-and-cost-tracking, masking), `/docs/integrations/frameworks/langchain`, `/docs/administration/data-retention`.
  - langfuse.com/pricing, `/self-hosting` (plus license-key and containers), `/security/data-regions`, `/integrations/native/opentelemetry`.
  - The licence file on GitHub.
- **LiteLLM:**
  - docs.litellm.ai/docs/routing and `/proxy/reliability`, both truncated, with the tail SUMMARY-SOURCED.
  - `/proxy/deploy`, `/proxy/docker_quick_start`, `/proxy/prod`, `/proxy/budgets`, `/completion/json_mode`, `/completion/function_call`, `/observability/*`, `/release_notes`.
  - Failed: `/docs/integrations/langchain` (404) and `/proxy/users` (empty).
- **OpenRouter:**
  - openrouter.ai/docs, `/docs/guides/routing/provider-selection`, `/model-fallbacks`, `/docs/guides/features/structured-outputs`, `/zdr`, `/docs/api_reference/limits`, `/docs/use-cases/byok` (tail SUMMARY-SOURCED), `/privacy`, `/pricing`.
  - Not fetched: the provider-logging table.
- **Gemini:**
  - aistudio.google.com/docs/models, `/changelog`, `/pricing` (truncated), `/structured-output`. These are the redirect targets of ai.google.dev/gemini-api/docs.
- **OpenAI:**
  - developers.openai.com/api/docs/models, `/pricing`, `/changelog`, `/deprecations`, `/guides/structured-outputs`.
  - openai.com/api/pricing served ChatGPT Business pricing, so it was not used.
- **Anthropic:**
  - platform.claude.com/docs/en/about-claude/models/overview, `/pricing`, `/release-notes/api` (truncated), `/build-with-claude/structured-outputs`.
- **Groq:**
  - console.groq.com/docs/models and `/deprecations`.
- **Versions and advisories:**
  - pypi.org/pypi/&lt;pkg&gt;/json for 17 packages.
  - api.github.com/repos/&lt;repo&gt;/security-advisories for langchain, langgraph, langsmith-sdk, langfuse, litellm and python-genai.

## 4–5. Installed and latest versions

See `REGISTRY.md` → `Version_Pins` for the full table. The versions that matter most:

| Package | Repo | Latest | Gap |
|---|---|---|---|
| langchain / -core | 1.3.14 / 1.5.3 | 1.5.2 / 1.8.5 | minor |
| langgraph | 1.2.10 | 1.2.25 | patch |
| langsmith | 0.6.6 | 0.16.6 | large minor gap; advisories |
| google-genai | 1.59.0 | 3.7.0 | 2 majors |
| langchain-google-genai | 4.2.0 | 4.5.4 | minor |

## 6. Breaking changes (in range between pin and latest)

| Change | Source | GoWell impact |
|---|---|---|
| langchain-core 1.7.0: tool-call args now stream as `tool-call-delta` events. Iterating `message.tool_calls` during streaming yields only the new fragment. | docs.langchain.com/oss/python/releases | MEDIUM on upgrade. Check `ai_service/main.py` L192–212 (`on_chat_model_stream` forwards `content` only) and any streamed tool-call consumers. No consumer of streamed `tool_calls` was found by grep. |
| langchain 1.5 / langchain-core 1.8 require Python ≥3.11. | release-policy | NOT_RELEVANT: the repo already uses 3.11. |
| langchain 1.5.0: `ModelRouterMiddleware` and `AutoModeMiddleware` require `classifier=`. | releases | NOT_RELEVANT (not used). |
| langchain releases appear to require langgraph ≥1.2.16. | releases, SUMMARY-SOURCED | MEDIUM: a langchain upgrade forces a langgraph upgrade. |
| LangGraph `DeltaChannel` (beta): checkpoints cannot be rolled back to older versions. | langgraph/deepagents notes | LOW: only matters if adopted. |
| No breaking changes listed for `create_agent`, `ProviderStrategy` / `ToolStrategy`, the checkpointers, or `astream_events` v2. `version="v3"` was added as an option. | releases | — |

**Policy:** semver. Deprecations keep working for all of 1.x. LangChain and LangGraph 1.0 are LTS (release-policy).

## 7. Deprecations

| Item | Source | Repo location | Impact |
|---|---|---|---|
| `gemini-3.7-flash` deprecated 2026-10-08, auto-routed to `gemini-3.8-flash` | aistudio.google.com/docs/changelog | `ai_service/src/agentic/config.py` L218 (planner primary default) | **HIGH**: run reports record the *requested* ID, not the *served* model. Evidence attribution and reproducibility are compromised. |
| `gemini-3.5-flash` deprecated 2026-10-08, auto-routed to `gemini-3.6-flash` | same | `config.py` L219 (planner fallback) | MEDIUM |
| `gemini-2.5-flash-lite` restricted since 2026-09-18 to earlier 2.5 users; served "until further notice" | same | `config.py` L221, L223 (last fallback) | LOW |
| `gemini-2.5-flash` auto-routes to `gemini-3.5-flash-lite` from 2026-12-01 | same | not referenced | NOT_RELEVANT |
| Gemini sampling params (temperature, top_p, top_k) deprecated 2026-07-21 | same | `models_factory.py` already omits them for Gemini (L34–35) | LOW |
| Groq `qwen/qwen3.6-27b` deprecated; shutdown date 2026-09-14 has passed | console.groq.com/docs/deprecations | `config.py` L227 (auditor fallback) | MEDIUM: the auditor fallback is likely non-functional (shutdown not explicitly confirmed) |
| `SummarizationMiddleware` params `max_tokens_before_summary` / `messages_to_keep` deprecated in favour of `trigger=` / `keep=` | middleware/built-in | `ai_service/src/agentic/agents/summarization.py` L22–26 already uses `trigger=` / `keep=` | NOT_RELEVANT (already compliant) |
| OpenAI Assistants API shut down 2026-08-26 | OpenAI changelog | not used | NOT_RELEVANT |
| Anthropic `output_format` is deprecated; use `output_config.format` | Anthropic structured-outputs | not used | NOT_RELEVANT now |

**Verified current model status:**

- Gemini: `gemini-3.6-flash`, `gemini-3.5-flash-lite` and `gemini-3.1-flash-lite` are Stable. `gemini-3.8-flash` is the current Flash.
- Groq: `openai/gpt-oss-120b` is in Production.

## 8. Security advisories and compatibility

All advisories were checked against actual usage (grep of `ai_service/src` and `main.py`).

| Advisory | Affected range | Repo version | Affected API used? | Impact |
|---|---|---|---|---|
| GHSA-f4xh-w4cj-qxq8 / CVE-2026-59152 (critical): LangSmith `TracingMiddleware` arbitrary server-side file read | pip langsmith <0.8.18 (fixed 0.8.18) | 0.6.6 | No (`TracingMiddleware` not found) | LOW now; must be fixed before LangSmith tracing middleware is ever used |
| GHSA-rr7j-v2q5-chgv / CVE-2026-41182 (medium, CVSS 5.3): streaming `new_token` events bypass output redaction | pip langsmith ≤0.7.30 (fixed **0.7.31**); npm ≤0.5.18 (fixed 0.5.19) | 0.6.6 | Tracing is disabled (`env.py` L51–54, `main.py` L78–86) | **MEDIUM**, BLOCKER_BEFORE enabling LangSmith with redaction |
| GHSA-3644-q5cj-c5c7 / CVE-2026-45134 (high): public prompt pull deserialises untrusted manifests | **pip langsmith <0.8.0 (fixed 0.8.0)**; npm <0.6.0; langchain-classic <1.0.7 | langsmith 0.6.6: **in range**; langchain-classic 1.0.8: fixed | No. Prompts are local files (`evaluators/plan_evaluator.py` `load_prompt_content`); no `pull_prompt` or `hub.pull` call was found | LOW now; covered by the ≥0.8.18 gate |
| GHSA-v34v-rq6j-cj6p / CVE-2026-25528 (medium): SSRF via tracing header injection | pip ≥0.4.10,<0.6.3 | 0.6.6 | — | not affected |
| GHSA-fw9q-39r9-c252 / CVE-2026-40190 | npm only | — | — | NOT_RELEVANT |
| GHSA-3fx2-cqw9-xr3c (medium): RemoteGraph v3 streaming path redirection | langgraph ≥1.2.3,<1.2.14 with langgraph-sdk 0.4.0–0.4.5 | langgraph 1.2.10, sdk 0.4.11 | No `RemoteGraph`; SDK patched | LOW |
| GHSA-47pj-3jcm-6whg (medium): PostgresStore namespace prefix match | checkpoint-postgres <3.1.1 | 3.0.4 | Store not used; only the checkpointer | LOW |
| GHSA-pjwx / qh6h / 926x (langchain-core) | fixed ≤1.3.3 | 1.5.3 | — | not affected |
| GHSA-gr75 (langchain file-search middleware) | ≤1.3.8 | 1.3.14 | — | not affected |
| LiteLLM: GHSA-7hp6 and GHSA-w4c7 (critical), GHSA-2rwg (high), plus three medium, Sep–Nov 2026 | various proxy versions | not installed | — | NOT_CURRENTLY_USED; evidence of proxy security maintenance burden |
| Langfuse server advisories (≤2026-04) | self-hosted versions | not installed | — | NOT_CURRENTLY_USED |

**Compatibility notes:**

- **google-genai 1.59 → 3.7 (two majors).** The repo pins `aiohttp==3.13.2` to match 1.59's range, and `test_gemini_transport_bound.py` depends on it. Any Gemini SDK upgrade needs its own migration review.
- **ProviderStrategy.** `create_agent(response_format=ProviderStrategy(...))` relies on provider-native structured output. All four department agents use it: `medical_planning_agent.py` L75, `travel_arrangement_agent.py` L79, `travel_logistics_agent.py` L70, `verification_agent.py` L102. This is the main capability constraint for any non-Gemini fallback model.
- **Middleware available in the pinned langchain 1.3.14:** `ModelFallbackMiddleware`, `ModelRetryMiddleware`, `ToolRetryMiddleware` and `ToolErrorMiddleware` exist. `ModelRefusalMiddleware` needs 1.4.9. **Note:** `ModelRetryMiddleware` would conflict with owner decision OD-4, which puts the retry budget in the graph (`graph/retry_budget.py`).

## 9. Affected GoWell MY modules

| Module | Items |
|---|---|
| `ai_service/src/agentic/config.py` L218–227 | CW-01, CW-02 |
| `ai_service/src/agentic/utils/models_factory.py` L192–195 | docstring claims runtime fallback middleware, which does not exist (found during the repository audit) |
| `requirements.txt` (langsmith, google-genai, aiohttp) | CW-03, CW-09 |
| `ai_service/main.py` L192–212 | CW-04 |
| `ai_service/src/agentic/cost_guard.py` (`GOWELL_PRICING_JSON`) | CW-05 |
| `ai_service/src/agentic/evaluators/plan_evaluator.py` | CW-02 (auditor fallback), CW-03 (LangSmith `Client`) |

## 10. Recommended actions

All of these need an owner decision; none were performed.

1. **PLAN (HIGH), CW-01.** Replace the deprecated planner IDs with current Stable IDs, or set `PLANNER_MODEL` explicitly. Then record the **served** model: `response_metadata` / `model_version` if the SDK exposes it (unverified) in the run report. Prerequisite for any new live-evaluation evidence.
2. **PLAN (MEDIUM), CW-02.** Replace the auditor fallback `qwen/qwen3.6-27b`, or remove it.
3. **BLOCKER_BEFORE LangSmith tracing, CW-03.** Upgrade langsmith to ≥0.8.18 (latest 0.16.6, verified on PyPI) in a dedicated, tested upgrade. 0.8.18 is the smallest version that clears all three pip advisories in range: CVE-2026-41182 (fixed 0.7.31), CVE-2026-45134 (fixed 0.8.0) and CVE-2026-59152 (fixed 0.8.18). Not done in the sprint: no compatibility plan exists, and tracing stays disabled.
4. **PLAN (MEDIUM), CW-05.** If live runs are planned after 2027-01-01, update the owner-confirmed `GOWELL_PRICING_JSON` to the new Gemini prices.
5. **MONITOR.** CW-04, CW-06 to CW-12.

## 11. Deferred actions

- Any langchain-core ≥1.7, langchain 1.5 or google-genai 3.x upgrade: one combined, test-gated upgrade window. Not urgent: none of the advisories affects the APIs this repository uses.
- Langfuse, LiteLLM and OpenRouter evaluation only if the decision report's recommendation is accepted.

## 12. Unknowns and evidence gaps

- The `.env` model overrides were not inspected (secrets file). If `PLANNER_MODEL` is already set to a current ID, CW-01 reduces to the code default and the fallback list.
- Whether the Gemini SDK reports the served model when a request is auto-routed: UNVERIFIED.
- Groq `qwen/qwen3.6-27b`: re-verified verbatim. The deprecations table lists shutdown 09/14/26 with replacement `qwen/qwen3.8-27b`. The deprecation applies to free and developer tiers; enterprise committed-spend contracts are not affected. The successor is listed under Preview Models.
- Gemini auto-routing: re-verified verbatim in the changelog entry of October 8, 2026. The API reference documents `modelVersion` ("The model version used to generate the response") and `responseId`. That `modelVersion` reports the routed-to model is an inference from the field description; no page states it.
- The langchain-google-genai 4.2 → 4.5 changelog was not read (discussion #1422 not fetched).
- LiteLLM's internal capability-map mechanism was not documented on the pages read.
- LangSmith per-trace overage price was not stated on the pricing page.
- CI status was not re-checked (no `gh`).
