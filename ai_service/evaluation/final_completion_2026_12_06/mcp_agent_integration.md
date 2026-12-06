# MCP-to-Agent integration (2026-12-06, pass 3)

**Answer: Yes.** MCP is connected to the actual agent execution path, behind a fail-closed switch, off by default.

- The real travel-logistics agent (LangChain `create_agent`, with its tool node and call-limit middleware) invoked the official `mcp-server-fetch` server and received a typed, untrusted result: **REAL_EXTERNAL**, test `test_REAL_MCP_logistics_agent_fetches_a_public_page_through_the_official_server`.
- **The model in that test is scripted.** It emits the tool call; the agent runtime, tool, MCP client, server process and network fetch are all real.
- With the local LLM (`llama3.2:1b`) driving the agent, the model made **no tool call** in 2 of 2 prompts: `external/ollama_mcp_agent_probe_2026-12-06.json`.
- **Local-model-initiated MCP invocation is therefore NOT_MEASURED as a success.** It was attempted and did not happen; the cause is model capability, not the integration.

## Architecture

```
LangGraph travel / logistics node
  -> create_agent(tools=[..., fetch_webpage])        (registered only when mcp_fetch_enabled())
     -> fetch_webpage (LangChain tool, pydantic args schema: url 8..2048 chars, max_length 500..20000)
        -> url_refusal(): http(s) only, host name (no IP literal), host in EXTERNAL_TOOLS_ALLOW, switch live
        -> run_fetch(): asyncio.to_thread (the app runs the Windows selector loop, which has no asyncio subprocess)
           -> _StdioSession: JSON-RPC 2.0 over stdio, one server process per call, minimal environment
              initialize -> notifications/initialized -> tools/list (discovery + schema check) -> tools/call fetch
           -> mcp-server-fetch (isolated venv; --allowed-hosts = app allow-list; private IPs refused by default)
        -> ExternalToolResult (transport mcp_stdio, verification EXTERNAL_CANDIDATE_UNVERIFIED) + fenced text
```

| Requirement | Implementation | Test |
|---|---|---|
| Connected to the agent path | conditional entry in the `travel_arrangement_agent` and `travel_logistics_agent` tool lists | M02, M04, REAL_MCP |
| Discovery | `tools/list` every call; the call fails typed (`PARSE`) if `fetch` with a required `url` is absent | M03, M09 (no_fetch) |
| Schema and argument validation | pydantic args schema; URL checks before any process starts | M05, M06 |
| Untrusted output | `untrusted_content: true`, fixed `content_notice`, text fenced `<<EXTERNAL_PAGE_TEXT>>`, instruction-like text flagged, never verified | M03, M12 |
| Cannot override policy, intent or evidence | tool results reach state only through the profile and visa collectors (`tool_outputs.py`); fetch output is never evidence, never a KB record, never a selection | M12; the boundary tests in `test_source_claim_boundary_20261206.py` |
| Attribution | `source_url`, `retrieved_at_utc`, provider, transport on every result | M03 |
| Trace | one log line per call: host, outcome, category, source, attempts, ms; never the path, query or text; the run-report callback also records the tool span | M13 |
| Bounded timeout and retry | 20 s start-up, 25 s call; one retry only for TIMEOUT or CONNECTION (read-only GET); none for PARSE, protocol or policy errors | M07, M08, M09, M11 |
| No silent fallback | unavailable server → typed FAILED, no content field; nothing substituted | M07 |
| Blocked requests never execute | refusals return before `Popen` (asserted by patching `Popen` to fail) | M05, M06 |
| MCP vs agent reasoning errors | `failure_source` ∈ `mcp_transport` / `mcp_tool` / `policy` / `input` | M07–M10 |
| No secret leakage | the child gets only the PATH, TEMP and system variables; test M14 sets fake keys and inspects the child's environment | M14 |

**No new dependency:** the application does not import the MCP SDK; the client is about 100 lines in `mcp_fetch_tool.py`. The server runs in its own environment, named by `GOWELL_MCP_FETCH_PYTHON`.

**Test double:** `ai_service/test/agentic/fake_mcp_fetch_server.py` speaks the same protocol for the failure modes the real server cannot be made to produce on demand (hang, malformed output, early exit, missing tool, protocol error, flaky start). It is a test fixture, not an integration.

## Results

| Run | Class | Result |
|---|---|---|
| Offline integration suite (M01–M15) | NEWLY_EXECUTED | 22 passed |
| Real official server through the real agent (REAL_MCP ×2: example.com fetch, real 404) | NEWLY_EXECUTED, REAL_EXTERNAL | 2 passed |
| Local LLM deciding to call the tool (`pass3/mcp/ollama_mcp_agent_probe_2026-12-06.json`) | NEWLY_EXECUTED | 0 of 2 prompts produced a tool call (both completed, ≈ 33 s each); NOT_MEASURED as success |
| Final full backend suite with `GOWELL_MCP_FETCH_PYTHON` set (REAL_MCP tests included, not skipped) | NEWLY_EXECUTED, REAL_EXTERNAL | passed (part of 3947/0/2) |

**How to enable:** set `EXTERNAL_TOOLS=live`, `EXTERNAL_TOOLS_ALLOW=<exact hosts>` and `GOWELL_MCP_FETCH_PYTHON=<python of a venv with mcp-server-fetch>`. Without live mode or `GOWELL_MCP_FETCH_PYTHON`, the tool is not registered, and if called directly it refuses. With both set but an empty allowlist, the tool is registered but refuses every host. (Corrected at release, 2026-12-06: an earlier version said the allowlist also controlled registration.)
