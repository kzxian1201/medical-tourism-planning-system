# External service budget ledger (2026-12-06)

| Item | Value |
|---|---|
| Shared ceiling | **USD 10.00** (all providers and MCP combined) |
| Estimated spend | **≤ USD 0.01** |
| Remaining | **≥ USD 9.99** |
| Actual cost | Not available from any provider without dashboard access, which was not used. Every figure below is an estimate from public pricing. |

| # | Provider | Service / endpoint | Purpose | Requests | Estimated cost | Actual | Rate limit | Permission | Result | Remaining (est.) |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Serper | `POST /search` (7), `POST /news` (1) | real web search through `web_research_tool` | 8 | ≤ USD 0.008 (≤ 1 credit each at the highest listed USD 1.00 per 1k; USD 0 if the free tier applies) | unknown | plan-dependent; not induced | owner-authorised 2026-12-06 | PASS | ≥ 9.992 |
| 2 | Serper | `POST /search` with a deliberately invalid key | authentication-failure path | 1 | USD 0 expected (rejected, HTTP 403) | unknown | — | same | typed PROVIDER_ERROR | ≥ 9.992 |
| 3 | ExchangeRate-API | `GET /v6/latest/{USD,IDR,USD}` plus one timed-out request | conversion, unsupported code, real timeout | 4 (1 aborted) | USD 0 (open endpoint) | USD 0 | not published on the endpoint; not induced | open access | PASS | ≥ 9.992 |
| 4 | Open-Meteo | geocoding ×3, forecast ×2 | weather success, unknown place, out-of-window date | 5 | USD 0 (non-commercial use) | USD 0 | not induced | open access | PASS | ≥ 9.992 |
| 5 | Wikipedia / example.com (via MCP `fetch` and the probe's direct httpx comparison) | page GETs | MCP protocol evaluation | 6 MCP fetches plus 5 direct GETs (robots.txt included by the server) | USD 0 | USD 0 | — | public pages | 8/8 expected | ≥ 9.992 |
| 6 | data.gov.my, rapidapi.com, serper.dev (web pages via a fetch agent) | dataset page, developer docs, pricing pages | governance and pricing research | about 8 page reads | USD 0 | USD 0 | data.gov.my API: 4/min (not used) | public pages | read | ≥ 9.992 |
| 7 | RapidAPI sky-scanner3 | flight search | — | **0** | — | — | unknown | **BLOCKED_BY_PERMISSION_OR_UPGRADE** (pricing not establishable) | not called | ≥ 9.992 |
| 8 | Hosted LLMs (Gemini, Groq) | — | — | **0** | — | — | — | not authorised | not called | ≥ 9.992 |

**Safety margin:**
- No single planned operation could have exceeded the remaining budget.
- Serper had a hard cap of 9 requests in the probe; the worst case at the listed rate is USD 0.009.
