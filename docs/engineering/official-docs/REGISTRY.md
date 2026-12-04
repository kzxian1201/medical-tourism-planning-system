# Official Docs Registry

The maintenance registry used by the `official-docs-research` skill (`.claude/skills/official-docs-research/SKILL.md`).

**Update rule:** add a row to `Review_Log` each run, and update version and status cells only from primary sources.

## Official_Sources

| Product | Official docs | Changelog / releases | Advisories |
|---|---|---|---|
| LangChain (Python) | https://docs.langchain.com/oss/python/langchain/overview | https://docs.langchain.com/oss/python/releases · https://github.com/langchain-ai/langchain/releases | https://github.com/langchain-ai/langchain/security/advisories |
| LangGraph | https://docs.langchain.com/oss/python/langgraph/overview | https://github.com/langchain-ai/langgraph/releases | https://github.com/langchain-ai/langgraph/security/advisories |
| Release policy | https://docs.langchain.com/oss/python/release-policy | https://docs.langchain.com/oss/python/versioning | — |
| LangSmith | https://docs.langchain.com/langsmith/home | https://github.com/langchain-ai/langsmith-sdk/releases · pricing https://www.langchain.com/pricing | https://github.com/langchain-ai/langsmith-sdk/security/advisories |
| Langfuse | https://langfuse.com/docs | https://langfuse.com/changelog · https://github.com/langfuse/langfuse/releases · pricing https://langfuse.com/pricing | https://github.com/langfuse/langfuse/security/advisories |
| LiteLLM | https://docs.litellm.ai/ | https://docs.litellm.ai/release_notes | https://github.com/BerriAI/litellm/security/advisories |
| OpenRouter | https://openrouter.ai/docs | https://openrouter.ai/announcements · pricing https://openrouter.ai/pricing · privacy https://openrouter.ai/privacy | — |
| Gemini API | https://aistudio.google.com/docs/models (redirect target of ai.google.dev/gemini-api/docs) | https://aistudio.google.com/docs/changelog · pricing https://aistudio.google.com/docs/pricing | https://github.com/googleapis/python-genai/security/advisories |
| OpenAI API | https://developers.openai.com/api/docs/models | https://developers.openai.com/api/docs/changelog · deprecations https://developers.openai.com/api/docs/deprecations · pricing https://developers.openai.com/api/docs/pricing | — |
| Anthropic API | https://platform.claude.com/docs/en/about-claude/models/overview | https://platform.claude.com/docs/en/release-notes/api · pricing https://platform.claude.com/docs/en/about-claude/pricing | — |
| Groq | https://console.groq.com/docs/models | https://console.groq.com/docs/deprecations | — |
| OpenTelemetry (Python) | https://opentelemetry.io/docs/languages/python/ | https://github.com/open-telemetry/opentelemetry-python/releases | — |
| MCP (future reference only) | https://modelcontextprotocol.io/ | https://github.com/modelcontextprotocol/python-sdk/releases | — |

## Version_Pins

Versions as of 2026-12-03. "Pinned" is from `requirements.txt`, "Installed" from `.venv`, and "Latest" is the PyPI `info.version`.

| Package | Pinned | Installed | Latest stable | Used in code? | Status |
|---|---|---|---|---|---|
| langchain | 1.3.14 | 1.3.14 | 1.5.2 | yes | behind 2 minor |
| langchain-core | 1.5.3 | 1.5.3 | 1.8.5 | yes | behind 3 minor (1.7 has a tool-call streaming change) |
| langgraph | 1.2.10 | 1.2.10 | 1.2.25 | yes | behind patch |
| langgraph-checkpoint | 4.1.1 | 4.1.1 | 4.3.2 | yes | behind minor |
| langgraph-checkpoint-postgres | 3.0.4 | 3.0.4 | 3.2.1 | yes (optional path) | behind minor |
| langchain-google-genai | 4.2.0 | 4.2.0 | 4.5.4 | yes | behind minor |
| langchain-groq | 1.1.1 | 1.1.1 | 1.2.1 | yes (auditor) | behind minor |
| google-genai | 1.59.0 | 1.59.0 | 3.7.0 | yes (transport) | **2 majors behind** |
| langsmith | 0.6.6 | 0.6.6 | 0.16.6 (PyPI, uploaded 2026-12-02) | yes (feedback client; tracing disabled) | **10 minor behind; 3 pip advisories in range (none via used APIs)** |
| langfuse | — | — | 5.3.0 | no | NOT_CURRENTLY_USED |
| litellm | — | — | 1.112.1 | no | NOT_CURRENTLY_USED |
| openai | — | 2.54.0 (unpinned) | 3.63.0 | no | installed, not used |
| langchain-openai | — | 1.1.7 (unpinned) | 1.8.5 | no | installed, not used |
| anthropic / langchain-anthropic | — | — | 2.16.0 / 1.7.13 | no | NOT_CURRENTLY_USED |
| opentelemetry-sdk | — | — | 1.45.3 | no | NOT_CURRENTLY_USED |
| mcp | — | — | 2.3.0 | no | NOT_CURRENTLY_USED |

## Change_Watch

Open items to re-check on every run.

| ID | Item | Impact | Gate / trigger | Status |
|---|---|---|---|---|
| CW-01 | Gemini `gemini-3.7-flash` and `gemini-3.5-flash` deprecated 2026-10-08 and auto-routed to 3.8/3.6 (`config.py` L218–219) | HIGH | before any live eval or evidence claim | RESOLVED in working tree 2026-12-03 (default now `gemini-3.8-flash`; fallback `gemini-3.5-flash` removed; uncommitted) |
| CW-02 | Groq `qwen/qwen3.6-27b` deprecated, shutdown date 2026-09-14 passed (`config.py` L227) | MEDIUM | before the auditor is used | RESOLVED in working tree 2026-12-03 (auditor fallbacks empty; `qwen/qwen3.8-27b` registered UNVERIFIED, not configured) |
| CW-03 | langsmith 0.6.6 is in the range of GHSA-rr7j / CVE-2026-41182 (streaming tokens bypass redaction; pip fixed 0.7.31), GHSA-3644 / CVE-2026-45134 (public prompt pull; pip fixed 0.8.0; not used) and GHSA-f4xh / CVE-2026-59152 (`TracingMiddleware` file read; fixed 0.8.18; not used) | MEDIUM | BLOCKER_BEFORE enabling any LangSmith tracing: upgrade to ≥0.8.18 | OPEN |
| CW-04 | langchain-core 1.7.0 tool-call streaming change (`tool-call-delta`) | MEDIUM | before upgrading langchain-core past 1.6.x; check `main.py` L192–212 | OPEN |
| CW-05 | Gemini 3.6/3.8 Flash paid price rises from $0.75/$3.75 to $1.50/$7.50 per 1M on 2027-01-01 | MEDIUM | before setting `GOWELL_PRICING_JSON` for live runs | OPEN |
| CW-06 | Gemini sampling params (temperature/top_p/top_k) deprecated 2026-07-21; the code already omits temperature for Gemini (`models_factory.py` L34–35) | LOW | — | MONITOR |
| CW-07 | langgraph 1.2.10 in the range of GHSA-3fx2 (RemoteGraph v3 streaming); RemoteGraph is not used and langgraph-sdk 0.4.11 is patched | LOW | if RemoteGraph is ever adopted | MONITOR |
| CW-08 | checkpoint-postgres 3.0.4 in the range of GHSA-47pj (PostgresStore namespace prefix); Store is not used | LOW | if PostgresStore is adopted | MONITOR |
| CW-09 | google-genai 1.59 → 3.x is a major gap; the repo pins aiohttp to the 1.59 range | MEDIUM | before any Gemini SDK upgrade | OPEN |
| CW-10 | Langfuse Cloud legacy `/api/public/ingestion` accepts only scores from 2026-11-16; use the v5 OTel SDK if adopted | LOW | before adopting Langfuse | MONITOR |
| CW-11 | LiteLLM: multiple critical/high proxy advisories Sep–Nov 2026; very frequent releases | MEDIUM | before adopting the LiteLLM proxy | MONITOR |
| CW-12 | OpenAI: "Tool calling requires the Responses API" for GPT-6 (changelog 2026-11-17) | LOW | before adding an OpenAI adapter | MONITOR |

## Quality_Gate

A review is valid only if it passes the self-check list in the SKILL.md quality gate, and:

- every version figure came from PyPI or official releases on the review date;
- every advisory was checked against actual usage, not only the version range;
- no package was installed or upgraded during the review.

## Review_Log

| Date | Trigger | Scope | HEAD | Report | Result |
|---|---|---|---|---|---|
| 2026-12-03 | Initial review (skill established) | LangChain, LangGraph, LangSmith, Langfuse, LiteLLM, OpenRouter, Gemini, OpenAI, Anthropic, Groq (+MCP ref) | 1aea18b | `2026-12-03-initial-review.md` | 0 CRITICAL, 1 HIGH (CW-01), 6 MEDIUM, 5 LOW |
| 2026-12-03 (sprint) | Correction + reliability sprint | langsmith advisories (by ecosystem), Groq qwen deprecation, Gemini routing, `modelVersion` | 1aea18b + uncommitted | initial review (correction notice) | GHSA-3644 reclassified: in range for pip 0.6.6, LOW (API unused). CW-01 and CW-02 resolved in the working tree |
