# ai_service/src/agentic/tools/external_contract.py
"""Normalised result contract for external tools (final architecture sprint, 2026-12-04).

The agents keep their existing LangChain tools (`search_flights_tool`, `web_research_tool`, `currency_converter`);
each tool already hides its provider behind a stable input schema. This module adds the provider-agnostic *result*
contract the sprint asked for, with adapters from each tool's current output and from an MCP `fetch` result:

    LangGraph agent -> tool interface -> provider adapter (direct REST today; MCP client possible) -> provider

Every result carries provider, transport, source URL, retrieval time, data time (None when the provider gives none),
query parameters, status, normalised items, error category, latency, cost basis, freshness and verification status.
External data is never SYSTEM_VERIFIED: an HTTP 200 or an MCP success only means the provider answered, so the
verification status is EXTERNAL_CANDIDATE_UNVERIFIED (deterministic local results: DETERMINISTIC). Unknown stays
None; nothing is invented. Deterministic, no network, no dependency beyond pydantic.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Mapping, Optional

from pydantic import BaseModel, Field

EXTERNAL_CANDIDATE_UNVERIFIED = "EXTERNAL_CANDIDATE_UNVERIFIED"
DETERMINISTIC = "DETERMINISTIC"

# Result status (mirrors OperationStatus wording without importing the agent models).
SUCCESS, NO_RESULT, FAILED, BLOCKED = "SUCCESS", "NO_RESULT", "FAILED", "BLOCKED"

# Error categories, provider-independent.
TIMEOUT, CONNECTION, RATE_LIMITED, AUTH, HTTP_4XX, HTTP_5XX = (
    "TIMEOUT", "CONNECTION", "RATE_LIMITED", "AUTH", "HTTP_4XX", "HTTP_5XX")
INVALID_INPUT, PARSE, POLICY_BLOCKED, PROVIDER_ERROR, CONFIGURATION = (
    "INVALID_INPUT", "PARSE", "POLICY_BLOCKED", "PROVIDER_ERROR", "CONFIGURATION")
ERROR_CATEGORIES = (TIMEOUT, CONNECTION, RATE_LIMITED, AUTH, HTTP_4XX, HTTP_5XX, INVALID_INPUT, PARSE,
                    POLICY_BLOCKED, PROVIDER_ERROR, CONFIGURATION)


class ExternalToolResult(BaseModel):
    tool: str
    provider: Optional[str] = None
    transport: str = "direct_rest"                # direct_rest | mcp_stdio | local
    source_url: Optional[str] = None
    retrieved_at_utc: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    data_timestamp_utc: Optional[str] = None
    query_parameters: Dict[str, Any] = Field(default_factory=dict)
    status: str = SUCCESS
    items: List[Dict[str, Any]] = Field(default_factory=list)
    evidence: List[Dict[str, Any]] = Field(default_factory=list)   # citation metadata per item (url, title)
    error_category: Optional[str] = None
    latency_ms: Optional[float] = None
    cost_basis: Optional[str] = None
    freshness: Optional[str] = None                # e.g. "stale", "current", "unknown"
    verification_status: str = EXTERNAL_CANDIDATE_UNVERIFIED
    side_effects: str = "none (read-only search/retrieval; no booking or payment)"
    # Search only (2026-12-04): a provider returning results is not semantic success. RELEVANT when at least one
    # result shares a meaningful query term; LOW_RELEVANCE otherwise; NOT_ASSESSED for other tools.
    relevance_status: str = "NOT_ASSESSED"
    trace_correlation: Optional[str] = None        # set by the caller (run reference), never a user identifier


def error_category(message: Any = None, http_status: Optional[int] = None, exception: Any = None) -> str:
    """A provider-independent category from an HTTP status, an exception type name or an error message."""
    name = type(exception).__name__ if exception is not None and not isinstance(exception, str) else str(exception or "")
    text = f"{name} {message or ''}".casefold()
    if http_status is not None:
        if http_status == 429:
            return RATE_LIMITED
        if http_status in (401, 403):
            return AUTH
        if http_status >= 500:
            return HTTP_5XX
        if http_status >= 400:
            return HTTP_4XX
    if "authentication failed" in text or "unauthori" in text:       # 2026-12-06: a refused key, not a provider fault
        return AUTH
    if "timeout" in text or "timed out" in text:
        return TIMEOUT
    if "connect" in text or "dns" in text or "resolve" in text or "unreachable" in text:
        return CONNECTION
    if "refused" in text and ("allow" in text or "public address" in text or "robots" in text):
        return POLICY_BLOCKED
    if "blocked" in text or "not allowed" in text or "stub" in text:
        return POLICY_BLOCKED
    if "missing" in text and "key" in text or "configuration" in text:
        return CONFIGURATION
    if "json" in text or "pars" in text or "invalid data" in text or "rate table" in text:
        return PARSE
    if "invalid" in text or "validation" in text or "not supported" in text:
        return INVALID_INPUT
    return PROVIDER_ERROR


def _status_value(status: Any) -> str:
    return str(getattr(status, "value", status) or "").upper()


def from_flight_output(output: Any, query: Mapping[str, Any], latency_ms: Optional[float] = None) -> ExternalToolResult:
    """Adapter for SearchFlightsOutput. Fares, baggage and availability are only what the provider returned."""
    status = _status_value(getattr(output, "status", None))
    items = []
    for option in getattr(output, "flight_options", None) or []:
        money = getattr(option, "total_cost", None)
        segs = getattr(option, "segments", None) or []
        items.append({
            "id": option.id, "airline": option.airline_names,
            "flight_numbers": [f"{s.carrier_code}{s.number}" for s in segs if s.number] or None,
            "departure_time": segs[0].departure_time if segs else None,
            "arrival_time": segs[-1].arrival_time if segs else None,
            "stops": max(len(segs) - 1, 0) if segs else None,
            "fare": {"amount": money.amount, "currency": money.currency} if money is not None else None,
            "baggage": None,                         # the provider adapter does not return baggage: unknown
            "availability_timestamp": None,          # not provided by the provider: unknown
        })
    prov = next((o.provenance for o in getattr(output, "flight_options", None) or [] if o.provenance), None)
    mapped = {"SUCCESS": SUCCESS, "PARTIAL": NO_RESULT if not items else SUCCESS, "BLOCKED": BLOCKED}.get(status, FAILED)
    error = getattr(output, "error", None)
    return ExternalToolResult(
        tool="search_flights", provider=getattr(prov, "source", None) or "Skyscanner via RapidAPI (third-party)",
        source_url=getattr(prov, "source_url", None), query_parameters=dict(query), status=mapped, items=items,
        error_category=None if mapped in (SUCCESS, NO_RESULT) else
        (POLICY_BLOCKED if mapped == BLOCKED else error_category(error or getattr(output, "message", None))),
        latency_ms=latency_ms, cost_basis="provider plan (RapidAPI); per-call cost not known to the tool",
        freshness="live search result; fare not guaranteed")


_STOP = frozenset("a an and are as at be by for from how in is it of on or the to what when where which who why "
                  "with site inurl intitle".split())
_TERM = __import__("re").compile(r"[0-9a-z]+")
REDIRECT_HOSTS = ("google.com/goto", "google.com/url", "www.google.com/goto", "www.google.com/url")


def query_terms(query: Any) -> List[str]:
    """Meaningful query terms: lower-case words, no stop words, no search operators (site:x, -site:x)."""
    words = [w for w in str(query or "").split() if ":" not in w and not w.startswith("-")]
    return [t for t in _TERM.findall(" ".join(words).casefold()) if t not in _STOP and len(t) > 1]


def assess_relevance(query: Any, items: List[Dict[str, Any]]) -> tuple:
    """(items with relevance_score / redirect_link / untrusted flags, duplicates removed; overall status).

    Deterministic term overlap between the query and each result's title, snippet and URL. A heuristic for
    "did the search answer anything at all", not a judgement of truth: every result stays an unverified candidate
    and its text is untrusted (never instructions, never a medical fact)."""
    terms = set(query_terms(query))
    seen, out = set(), []
    for item in items:
        url = (item.get("url") or "").strip()
        key = url.split("#")[0].rstrip("/").casefold()
        if key and key in seen:
            continue
        seen.add(key)
        text = " ".join(str(item.get(k) or "") for k in ("title", "snippet", "url")).casefold()
        hit = terms & set(_TERM.findall(text))
        out.append({**item, "relevance_score": round(len(hit) / len(terms), 3) if terms else None,
                    "redirect_link": any(h in url.casefold() for h in REDIRECT_HOSTS),
                    "untrusted_content": True})
    if not terms or not out:
        return out, "NOT_ASSESSED"
    return out, ("RELEVANT" if any((i["relevance_score"] or 0) > 0 for i in out) else "LOW_RELEVANCE")


def from_web_output(output: Any, query: Mapping[str, Any], latency_ms: Optional[float] = None) -> ExternalToolResult:
    """Adapter for WebSearchRawResults: each result is a candidate source, never a verified fact."""
    status = _status_value(getattr(output, "status", None))
    raw = list(getattr(output, "organic_results", None) or []) + list(getattr(output, "news_results", None) or [])
    items = [{"title": r.get("title"), "url": r.get("link"), "snippet": r.get("snippet"), "date": r.get("date"),
              "position": r.get("position"), "source": r.get("source")} for r in raw if isinstance(r, Mapping)]
    items, relevance = assess_relevance(query.get("query") if isinstance(query, Mapping) else None, items)
    fetched = getattr(output, "fetched_at", None)
    ok = status == "SUCCESS"
    return ExternalToolResult(
        tool="search_web", provider="Serper (Google SERP API)", source_url="https://google.serper.dev",
        retrieved_at_utc=fetched.isoformat() if fetched else datetime.now(timezone.utc).isoformat(),
        query_parameters=dict(query), status=(SUCCESS if items else NO_RESULT) if ok else FAILED, items=items,
        evidence=[{"url": i["url"], "title": i["title"], "kind": "search_snippet (not the full source)"}
                  for i in items if i["url"]],
        error_category=None if ok else error_category(getattr(output, "error", None)), latency_ms=latency_ms,
        cost_basis="1 Serper credit per query (prepaid credits)", freshness="search index at retrieval time",
        relevance_status=relevance if ok and items else "NOT_ASSESSED")


def from_currency_output(raw: Any, query: Mapping[str, Any], latency_ms: Optional[float] = None) -> ExternalToolResult:
    """Adapter for the currency tool's JSON string."""
    data = json.loads(raw) if isinstance(raw, str) else dict(raw or {})
    ok = data.get("success") is True
    deterministic = data.get("verification_status") == "deterministic"
    stale = data.get("stale")
    return ExternalToolResult(
        tool="convert_currency", provider=data.get("provider"), transport="local" if deterministic else "direct_rest",
        source_url=data.get("source_url"), retrieved_at_utc=data.get("retrieved_at_utc") or
        datetime.now(timezone.utc).isoformat(), data_timestamp_utc=data.get("rate_timestamp_utc"),
        query_parameters=dict(query), status=SUCCESS if ok else FAILED,
        items=[{k: data[k] for k in ("base_currency", "target_currency", "amount", "rate", "converted_amount")
                if k in data}] if ok else [],
        evidence=[{"attribution": data["attribution"]}] if data.get("attribution") else [],
        error_category=None if ok else error_category(data.get("error")), latency_ms=latency_ms,
        cost_basis="free open-access endpoint (attribution required)" if not deterministic else "none",
        freshness=None if not ok else ("unknown" if stale is None else "stale" if stale else "current"),
        verification_status=DETERMINISTIC if deterministic else EXTERNAL_CANDIDATE_UNVERIFIED)


def from_mcp_fetch(url: str, text: str, is_error: bool, latency_ms: Optional[float] = None,
                   provider: str = "mcp-server-fetch (local stdio)") -> ExternalToolResult:
    """Adapter for an MCP `fetch` result (markdown text). Title and publication date are not provided by the server."""
    truncated = "start_index" in text[-400:] if not is_error else False
    return ExternalToolResult(
        tool="fetch_webpage", provider=provider, transport="mcp_stdio", source_url=url, query_parameters={"url": url},
        status=FAILED if is_error else SUCCESS,
        items=[] if is_error else [{"url": url, "chars": len(text), "extraction_complete": not truncated,
                                    "title": None, "published_or_updated": None}],
        evidence=[] if is_error else [{"url": url, "kind": "retrieved page text"}],
        error_category=error_category(text) if is_error else None, latency_ms=latency_ms,
        cost_basis="none (local server; public page)", freshness="page at retrieval time")
