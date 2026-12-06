# Provider evaluation matrix (2026-12-06)

**Execution:** every row was exercised through the project's own tool objects (`create_*_tool(AppConfig)`) and `async_http`, using `EXTERNAL_TOOLS=live` plus an exact host allow-list.
- **Inputs:** synthetic only.
- **Raw results:** `external/real_tool_probe_2026-12-06.json` (probe source `external/real_tool_probe_20261206.py`) and `external/mcp_fetch_probe_2026-12-06.json`.
- **Not an agent journey:** a hosted planner was not authorised. Tool-level calls are the level at which the agents invoke these tools; no LLM chose the calls. Evidence class **REAL_EXTERNAL**. Nothing here is LIVE_DATA or PRODUCTION_DEPLOYED.

| Provider | Integration | Credential | Permission / pricing | Data sent | Test status |
|---|---|---|---|---|---|
| Serper (Google SERP API), `google.serper.dev` `/search` and `/news` | `web_research_tool` → `external_contract.from_web_output` | `SERPER_API_KEY` (in `.env`; never printed) | Owner-authorised; public pricing: 2,500 free queries, then USD 0.30–1.00 per 1k credits. The account's plan and balance were not viewed. | 8 synthetic queries | **REAL_EXTERNAL: PASS** (details below) |
| ExchangeRate-API open endpoint, `open.er-api.com` | `currency_converter_tool` | none | free open endpoint | currency codes | **REAL_EXTERNAL: PASS** |
| Open-Meteo, `geocoding-api.open-meteo.com` and `api.open-meteo.com` | `get_weather_data_tool` | none | free for non-commercial use (this is a portfolio project) | a city name and a date | **REAL_EXTERNAL: PASS** |
| RapidAPI "sky-scanner3" (third-party Skyscanner wrapper) | `search_flights_tool` | `RAPID_API_KEY` present | **Pricing could not be established:** the listing's pricing page needs JavaScript and returned no plan data; the account's subscription is unknown | none | **BLOCKED_BY_PERMISSION_OR_UPGRADE: 0 calls** (budget rule: no estimate of exposure, so the provider stops) |
| Airport list, `raw.githubusercontent.com/jbrooksuk/…` | `city_to_iata_code_tool` | none | free download; **data has no licence** (quarantined) | — | **NOT_APPLICABLE: not called** (no permission to use the data) |
| MCP `fetch` server (official `mcp-server-fetch` 2026.12.5, `mcp` 2.3.0), stdio | not wired into the agent; adapter `external_contract.from_mcp_fetch` exists | none | free; public pages | 3 public URLs plus 5 negative cases | **REAL_EXTERNAL at the MCP protocol level: 8/8 expected outcomes**; agent-flow invocation NOT_APPLICABLE (not wired, by an earlier owner decision) |
| Insurance | internal estimate (`ESTIMATE_ONLY`) | — | — | — | NOT_APPLICABLE (no provider) |
| Hosted LLMs (Gemini, Groq) | factory loaders | keys present | **not authorised this execution** | — | **BLOCKED (owner instruction)**; no call made |

## Serper (`web_research_tool`)

| Case | Result | Latency | Notes |
|---|---|---|---|
| S1 visa requirements | SUCCESS, 5 results, RELEVANT | 2.55 s | all https |
| S2 MHTC | SUCCESS, 5, RELEVANT | 2.42 s | |
| S3 KLIA Ekspres | SUCCESS, 5, RELEVANT | 2.23 s | |
| S4 news, past month | SUCCESS, 10, RELEVANT | 2.04 s | `/news` endpoint |
| S5 `site:data.gov.my` | SUCCESS, 5, 0 off-domain | 1.98 s | operator respected |
| S6 `exclude_sites=[wikipedia.org]` | SUCCESS, 5, 0 Wikipedia | 1.83 s | filter respected (S1 and S2 did include Wikipedia) |
| S7 gibberish | SUCCESS, 5 results, **LOW_RELEVANCE** | 4.29 s | the provider never returns empty; the relevance heuristic flags it |
| S8 repeat of S2 | SUCCESS, 5 | 2.10 s | 4 of 5 URLs identical to S2; one changed. Duplicate URLs are removed inside a result set (`assess_relevance`). |
| F2 invalid key | typed FAILED, `PROVIDER_ERROR` (HTTP 403) | 1.08 s | an authentication failure is classified as a generic provider error (finding **S-05**, P3) |
| F3 host removed from allow-list | typed FAILED, `POLICY_BLOCKED` | 4 ms | refused before any socket |

- Every result is `verification_status: EXTERNAL_CANDIDATE_UNVERIFIED` with `freshness: "search index at retrieval time"` and `retrieved_at_utc`. Every item carries `untrusted_content: true`.
- Retrieved content is never treated as verified knowledge.
- Google `gsessionid` redirect tokens in two result URLs were redacted before the file was committed.

## Currency (`currency_converter_tool`)

| Case | Result | Latency |
|---|---|---|
| C1 USD→MYR 1000 | SUCCESS, rate 4.184585, freshness `current` | 1.10 s |
| C2 IDR→MYR 15,000,000 | SUCCESS, rate 0.000227 | 1.10 s |
| C3 USD→XYZ | typed failure "Currency XYZ is not supported." | 1.10 s |
| C4 MYR→MYR | SUCCESS, no network | 1 ms |
| F1 **real 1 ms timeout** | typed "Currency exchange service timed out." | 560 ms |
| F4 switch unset (stub mode) | typed "Currency exchange service is unavailable." with no socket | 3 ms |

## Weather (`get_weather_data_tool`)

| Case | Result | Latency |
|---|---|---|
| W1 Kuala Lumpur, 2026-12-10 | SUCCESS: geocoded (3.1412, 101.68653), forecast 23.9–32.2 °C, 97 % precipitation probability | 2.73 s |
| W2 unknown place | typed FAILED (geocoder returned nothing; no forecast call) | 1.27 s |
| W3 2027-06-01 (beyond the forecast window) | typed FAILED. The provider returned HTTP 400; the tool logged a traceback and returned a typed result. | 2.21 s |

## MCP `fetch` (`external/mcp_fetch_probe_2026-12-06.json`)

**Setup:**
- The isolated venv was created in the session scratchpad. Nothing was installed into the project `.venv` or `requirements*.txt`.
- The server was started by the existing probe `final_architecture_closure_2026_12/external_tools/mcp_fetch_probe.py`, with a minimal environment, no secrets, and a host allow-list.
- The tool list and input schema were validated (`fetch`: `url` uri, `max_length`, `start_index`, `raw`).

| Case | Expected | Outcome | MCP latency |
|---|---|---|---|
| Wikipedia KLIA page | ok | ok | 7.54 s (first call) |
| Wikipedia medical tourism page | ok | ok | 2.93 s |
| example.com | ok | ok | 1.69 s |
| 404 page | error | error | 1.71 s |
| DNS failure | error | error | 0.59 s |
| private address 127.0.0.1 | error | refused ("not a public address") | 0.59 s |
| host outside allow-list | error | refused | 0.66 s |
| malformed URL | error | arguments rejected | 3 ms |

Server start-up: 6.1 s. **Conclusion unchanged:** keep direct REST for the 5 fixed tools. MCP adds a process, start-up time and per-page latency, with no gain for this product.

## Rate-limit behaviour
- Not induced against any real provider, deliberately: it would spend budget and stress third-party services.
- The 429 classification paths are covered offline (`test_retry_classification.py`, Groq and now OpenAI-SDK rows).
- data.gov.my publishes 4 requests/minute for its open API. It was not called by the app.

## Pass 3 (2026-12-06)

### Error paths after the S-05/S-08 fix (real calls)
See `agent_safety_closure.md` §3: weather in-window PASS, real HTTP 400 gives a plain message with no traceback, Serper real HTTP 403 is typed `AUTH` and the key never appears.

### Flight alternative assessment
| Option | Status | Detail |
|---|---|---|
| RapidAPI sky-scanner3 (the only provider the flight tool supports; `RAPID_API_KEY`) | **BLOCKED_BY_PERMISSION_OR_UPGRADE** | pricing and permission not establishable; not called |
| `SKYSCANNER_API_KEY` found in the local `.env` (security cleanup re-check: no revision of the code ever read it; settings use `extra="ignore"`; not in shell env; value never in any commit; origin not determinable from the repository) | **NOT USED** | distinct value; **no code reads it**; its issuing provider, plan and permissions are unknown. Calling an unknown provider with an unknown key could incur cost or breach terms, so it was not called. Owner to confirm its provenance |
| Amadeus, Duffel, Kiwi | not available | no credentials present; obtaining access would need sign-up or an upgrade, which is not authorised |

**Decision:** flights remain BLOCKED. No upgrade or access request was made.

### Security cleanup addendum (2026-12-06): `SKYSCANNER_COOKIE`
The local `.env` also holds `SKYSCANNER_COOKIE` (about 4.9 KB). Unlike the API key, it **is** used: `search_flights_tool` adds it as a `cookie` query parameter to the RapidAPI request on every flight search. No flight call has been made (flights BLOCKED). Its value was never committed. Owner decision: remove it before flights are ever enabled. Using a browser cookie as a credential is fragile and may breach provider terms, and a query parameter can end up in provider or proxy logs.
