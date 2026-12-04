# 05 — External tools and MCP (2026-12-04)

**Starting point:** `docs/engineering/research/2026-12-final-closure/17_EXTERNAL_TOOLS_AND_MCP.md`, kept unchanged.

| Tool | Decision (re-verified) | Status | Evidence class |
|---|---|---|---|
| Serper web search | Direct integration | Function PASS (LIVE, previous sprint). **Relevance assessment added** in this sprint. | LIVE + UNIT |
| MCP `fetch` | Conditional candidate; **not wired** (no owner approval of a domain allow-list) | PARTIAL | LIVE (isolated venv) |
| Currency (`open.er-api.com/v6`) | Direct | PASS | LIVE + UNIT |
| Flight search | **BLOCKED** | No authorised provider | — |
| Third-party search MCP | Rejected | — | STATIC |
| Flight MCP | Deferred | — | STATIC |

## Web search: semantic success is now separate from provider success (new)

`external_contract.assess_relevance` reports, per result:
- the query-term overlap;
- whether the URL is a redirect link (`google.com/goto` and `/url`);
- that the content is untrusted.

It also removes duplicate URLs and sets an overall `relevance_status`: `RELEVANT`, `LOW_RELEVANCE` or `NOT_ASSESSED`.

**Validation against the real live evidence:**
- all 6 real queries assess as `RELEVANT`;
- the nonsense query, which the provider returned as SUCCESS with 5 results, assesses as `LOW_RELEVANCE`, and its redirect links are flagged.

Tests: `test_external_contract_20261204.py`, 24 tests (20 previous, 4 new).

**Limits:**
- Term overlap is a heuristic for "answered anything", not a truth check.
- The normalised contract sits beside the tools and is **not yet on the planner's runtime path**: the planner still receives the tool's own output. Wiring it in changes planner prompts and output, which is out of this sprint's scope and is **PARTIAL**.
- Medical claims in search results are never promoted. No persistence path from search to the KB exists.

## Currency

Live evidence from the previous sprint:
- rate, provider timestamp, staleness over 48 h, attribution;
- unknown currency → FAILED and INVALID_INPUT;
- no invented rate, and an unknown rate never becomes 0.

**Operator action:** any existing `EXTERNAL_TOOLS_ALLOW` must include `open.er-api.com`. The stub default needs nothing.

## MCP `fetch` security review

| Requirement | Status |
|---|---|
| Identity / licence / maintenance | modelcontextprotocol/servers (Anthropic, PBC), MIT, released 2026-11-27 |
| Runtime dependency | stdio subprocess; isolated venv outside the repo (Python 3.11, mcp 2.3.0) |
| Allow-list, private-IP / localhost protection | Built in; tested live (off-allowlist and 127.0.0.1 refused) |
| Redirects / DNS rebinding | Not independently tested. The server's private-address guard is said to resolve before the fetch; rebinding resistance is **NOT verified**. |
| Size, truncation | `max_length` with a continuation marker; detected as `extraction_complete: false` |
| Title / date | Not returned; recorded as None |
| Untrusted content | Adapter marks results as unverified candidates |

**Decision unchanged:** ADOPT_CONDITIONALLY. It needs:
- an owner-approved domain allow-list;
- a DNS-rebinding test;
- the subprocess dependency in deployment.

## Flight search: BLOCKED

Re-verified. The provider is a third-party RapidAPI listing whose plan and overage terms are unknown. There is no official or test-mode credential, and data rights are unknown. The existing tool never invents a price; this is covered by tests. Nothing was purchased.

**Owner action OA-05:** choose an authorised provider and supply test-mode credentials and terms.
