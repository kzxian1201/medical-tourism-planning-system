# 17 — External tools and MCP evaluation (2026-12-04, second sprint)

**Evidence folder:** `ai_service/evaluation/final_architecture_closure_2026_12/external_tools/results/`

**Evidence classes:**
- **LIVE**, read-only and synthetic, for web search, currency and page retrieval.
- **Research**, official pages read today, for providers and MCP servers.
- No flight call was made.

## 1. Current system (inspected before building anything)

| Function | Existing implementation | Gap found |
|---|---|---|
| Flight search | `search_flights_tool`: RapidAPI `sky-scanner3` (third party), async, no retry, 15 s timeout, horizon guard; never invents a price | Provider is third party; plan and overage terms unknown; no baggage or availability fields |
| Web search | `web_research_tool`: Serper (`/search`, `/news`), `exclude_sites`, `time_period` | No include-domain parameter (works via `site:` in the query); news dates are relative ("3 days ago") |
| Page retrieval | **None** | Missing capability |
| Currency | `currency_converter`: ExchangeRate-API | Used the undocumented legacy v4 path; dropped source, rate timestamp and attribution → **fixed** (§5) |
| Route / maps | **None** in the workflow | Not part of the current planners; not added (no justification) |
| Shared controls | `async_http`: stub by default; live only for allow-listed hosts; redirect and credential guards; explicit timeouts; no hidden retry | — |
| MCP | No dependency | — |

## 2. MCP candidates (research 2026-12-04, official pages)

| Category | Candidate | Publisher / licence | Transport / auth | Decision |
|---|---|---|---|---|
| Page retrieval | `mcp-server-fetch` 2026.11.27 | modelcontextprotocol/servers (Anthropic, PBC), MIT | stdio, local; no auth; robots.txt honoured; private IPs refused; `--allowed-hosts` | **Tested** (§4) |
| Flight | Kiwi.com MCP (`mcp.kiwi.com`) | The install-instructions repository is owned by a third party (alpic-ai). The endpoint returned HTTP 405 to a read. Terms, data handling and licence are not stated. | Remote HTTP | **Not connected:** publisher and terms could not be verified (sprint rule) |
| Web search | `mcp-server-serper` (marcopesani) | Individual maintainer, MIT, Node ≥ 18 | stdio; needs `SERPER_API_KEY` | **Not connected:** would hand the project's search key to unvetted third-party code, for the same provider the direct adapter already calls |
| Client SDK | `mcp` 2.3.0 (PyPI) | LF Projects, MIT | stdio / Streamable HTTP | Used in the isolated venv only |
| LangChain bridge | `langchain-mcp-adapters` | **Archived 2026-09-17**; superseded by `langchain[mcp]` | — | Not adopted |

**Currency and route:** no MCP server is needed. The direct open endpoint is sufficient.

## 3. Flight search

| Item | Result |
|---|---|
| Status | **BLOCKED.** No live call made. |
| Why | `sky-scanner3` is a third-party RapidAPI listing, not Skyscanner's official Travel API, which is partner-approval only. The subscribed plan, its quota and whether overage is billed could not be read: the pricing page did not render. So no enforceable budget exists, and the data rights of resold fares are not established. Duffel test mode needs an account and token that do not exist. Kiwi MCP is not verified (§2). |
| Offline evidence | Normalised contract adapter `from_flight_output` (§6): unknown fare, baggage and availability stay `None`; status and error mapping; no booking field. The existing tool's timeout and no-retry tests still pass. |
| Owner action | Confirm the RapidAPI plan (free hard limit vs. overage), or provide an official or test-mode provider account (e.g. Duffel test token) and its terms |

## 4. Page retrieval: MCP `fetch` vs direct HTTP (LIVE, public pages)

`mcp_fetch_probe.py` was run in the isolated `mcp-venv` (outside the repository). The server was given a minimal environment with no secrets, no Node and no repository access.

| Case | MCP fetch | Direct `httpx` |
|---|---|---|
| KLIA Wikipedia article | ok, 7.8 s, 20,000 chars, **truncated** (continuation marker detected) | **HTTP 403** (site's user-agent policy) |
| Medical tourism in Malaysia (Wikipedia) | ok, 2.2 s, 13.7k chars | HTTP 403 |
| example.com | ok, 0.7 s | ok, 43 ms; title and `Last-Modified` header available |
| 404 page | error (handled) | 403 |
| DNS failure | error (handled), 0.3 s | ConnectError |
| Private address 127.0.0.1 | **refused by the server's guard** | no guard (not attempted) |
| Host outside allow-list | **refused** | **fetched** (no guard) |
| Malformed URL | rejected by schema, 2 ms | not attempted |

- **Startup and schema:** MCP startup was 1.07 s. Schema check: `url` is required; `max_length`, `start_index`, `raw` and `timeout_ms` are optional; the tool is annotated read-only.
- **Limits:**
  - No title or published/updated metadata is returned; the adapter records them as `None`, never invented.
  - Long pages are truncated, which is detected as `extraction_complete: false`.
  - A search snippet is never treated as the page.

**Decision for page retrieval: `ADOPT_CONDITIONALLY`.** MCP `fetch` is the better retrieval option: it retrieved what direct HTTP was refused, and it has built-in SSRF and allow-list protection. It is **not wired into the planner graph** in this sprint, because:
1. no current planner step needs page retrieval;
2. wiring it adds a new runtime subprocess dependency;
3. retrieved pages must never become KB records.

**Conditions for wiring:**
- an owner-approved domain allow-list;
- a stdio subprocess with a minimal environment;
- outputs labelled `EXTERNAL_CANDIDATE_UNVERIFIED`;
- a per-call timeout and call cap.

## 5. Web search and currency (LIVE, real project tools)

`live_tool_probe.py` used the switch live for exactly `google.serper.dev` and `open.er-api.com`. It made **7 Serper queries** (prepaid credits, ≤ USD 0.007) and **3 currency calls** (free endpoint). No secret is in the evidence (checked).

| Case | Status | Latency | Items | Observations |
|---|---|---|---|---|
| General travel (visa) | SUCCESS | 1.6 s | 5 | Official immigration portals rank first; 0 dates |
| Medical tourism (MHTC) | SUCCESS | 1.6 s | 5 | Official MHTC site first; 1 dated |
| Public airport (KLIA Ekspres) | SUCCESS | 2.2 s | 5 | Operator site first; includes video and review sites |
| Recency (news, past month) | SUCCESS | 1.3 s | 10 | All dated, but **relative** ("3 days ago"); no snippets |
| Domain-restricted (`site:data.gov.my`) | SUCCESS | 1.7 s | 5 | **0 off-domain** |
| Exclusion (`-site:wikipedia.org`) | SUCCESS | 1.7 s | 5 | **0 excluded-domain results** |
| Unanswerable nonsense query | **SUCCESS** | 4.7 s | 5 | **Irrelevant results returned confidently**; 2 are `google.com/goto` redirect links, not source URLs |
| Host not allow-listed | FAILED / POLICY_BLOCKED | <1 ms | 0 | Refused before any socket |

**Findings:**
- **Search success ≠ relevance.** The nonsense query still returned 5 results. Search ranking is not proof of accuracy.
- **Dates need normalising.** News dates are relative strings.
- **Some result URLs are redirectors,** not the source.

**Medical evidence:** results are candidates only. They never become approved KB records (no persistence path exists) and never establish provider verification or rights.

**Currency:**

| Case | Result |
|---|---|
| USD → MYR, MYR → SGD | Rate 4.1679 and 0.3105, with the provider timestamp (2026-12-04 00:02 UTC), retrieval time, `stale: false` and attribution; ~0.8 s |
| Unsupported code | FAILED / INVALID_INPUT; no rate invented |
| Same currency | Deterministic, no network |

**Currency tool fix (narrow):**
- Moved to the documented open v6 endpoint.
- Added `provider`, `source_url`, `attribution`, `rate_timestamp_utc`, `retrieved_at_utc` and `stale` (> 48 h), plus `verification_status: external_unverified`.
- A provider `result: error` is now a failure.
- Additive keys only; all existing tests pass.

**Operator note:** an `EXTERNAL_TOOLS_ALLOW` list must now include `open.er-api.com`.

## 6. Normalised tool contract (implemented)

`ai_service/src/agentic/tools/external_contract.py` defines `ExternalToolResult`. Its fields:
- provider and transport;
- `source_url`;
- `retrieved_at_utc` and `data_timestamp_utc`;
- query parameters and status;
- normalised items and citation evidence;
- error category: `TIMEOUT`, `CONNECTION`, `RATE_LIMITED`, `AUTH`, `HTTP_4XX`, `HTTP_5XX`, `INVALID_INPUT`, `PARSE`, `POLICY_BLOCKED`, `PROVIDER_ERROR` or `CONFIGURATION`;
- latency, cost basis and freshness;
- `verification_status`, which is always `EXTERNAL_CANDIDATE_UNVERIFIED`, or `DETERMINISTIC` for local results;
- `side_effects: none`.

It has adapters for flight, web, currency and MCP fetch. There are 20 tests, including a round-trip of the live evidence and a credential scan.

**Integration with LangGraph (Phase G):**
- The agents already depend on stable tool contracts: LangChain tool names and input schemas, with provider details hidden inside each tool.
- The normalised result layer sits beside them, used by the evaluation and available to tracing.
- The planner prompts and output formats were **not** changed, so intent sovereignty and the `AGENT_SUGGESTED` / `SYSTEM_VERIFIED` distinction are untouched.
- **No new orchestration framework, no provider substitution, no persistence of search results.**

## 7. Comparison and decision

| Dimension | Direct API adapter (current) | MCP adapter | Browser MCP (`fetch`) |
|---|---|---|---|
| Integration effort | Exists | New client and subprocess per server | New client and subprocess |
| Provider flexibility | One adapter per provider | Same (MCP is a protocol, not a provider) | n/a |
| Schema consistency | LangChain schemas plus the new result contract | MCP JSON schema, server-defined | Fixed `fetch` schema |
| Latency | Serper 1.3–2.2 s; currency ~0.8 s | + ~1 s server start (once) | 0.7–7.8 s per page |
| Cost | Same provider cost | **Same provider cost** (MCP does not remove it) | None (public pages) |
| Freshness | Live | Live | Page at retrieval time |
| Reliability | Tested timeouts, no hidden retry | Depends on server code | Robots and SSRF guards; truncation |
| Error handling | Normalised (§6) | `is_error` text, mapped by the adapter | same |
| Privacy | Key stays in the process | Key handed to third-party code (search MCP) | No key; minimal environment |
| Maintenance | Project-owned | Third-party release cadence | Official, active (released 2026-11-27) |
| Testability | Offline mocks exist | Needs the server process | Isolated venv probe |

| Tool | Decision |
|---|---|
| Web search via MCP | **REJECT** (for now): same provider and cost, a third-party server and credential exposure, no capability gain |
| Flight via MCP | **DEFER**: no verifiable server; provider access BLOCKED |
| Page retrieval via MCP `fetch` | **ADOPT_CONDITIONALLY** (§4) |
| **MCP overall** | **CONDITIONAL**: adopt per tool only where it adds a capability with verifiable publisher, terms and isolation |
