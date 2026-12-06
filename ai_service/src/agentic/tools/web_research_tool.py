# ai_service/src/agentic/tools/web_research_tool.py
from __future__ import annotations
import json
from datetime import datetime, timezone
from typing import Any, List, Optional
from langchain_core.tools import tool
from pydantic import Field
from ..config import AppConfig
from ..logger import logging
from ..models.common import AgenticBaseModel, OperationStatus
from . import async_http

class WebResearchToolInput(AgenticBaseModel):
    query: str = Field(
        ...,
        min_length=1,
        description="Web or news search query.",
    )
    num_results: int = Field(
        default=10,
        ge=1,
        le=20,
        description="Maximum number of search results to request.",
    )
    gl: Optional[str] = Field(
        default=None,
        description="Optional geographic search location code.",
    )
    hl: Optional[str] = Field(
        default=None,
        description="Optional search language code.",
    )
    search_type: str = Field(
        default="search",
        description='Search mode: "search" for web results or "news" for news results.',
    )
    exclude_sites: List[str] = Field(
        default_factory=list,
        description="Domains to exclude from the search results.",
    )
    time_period: Optional[str] = Field(
        default=None,
        description="Optional freshness filter such as past_day or past_week.",
    )

class WebSearchRawResults(AgenticBaseModel):
    status: OperationStatus = OperationStatus.SUCCESS
    search_parameters: dict[str, Any] = Field(default_factory=dict)
    organic_results: list[dict[str, Any]] = Field(default_factory=list)
    news_results: list[dict[str, Any]] = Field(default_factory=list)
    fetched_at: Optional[datetime] = None
    error: Optional[str] = None

TIME_MAP = {
    "past_hour": "qdr:h",
    "past_day": "qdr:d",
    "past_week": "qdr:w",
    "past_month": "qdr:m",
    "past_year": "qdr:y",
}

def _build_actual_query(query: str,exclude_sites: Optional[List[str]]) -> str:
    if not exclude_sites:
        return query

    exclusions = " ".join(
        f"-site:{site.strip()}"
        for site in exclude_sites
        if site and site.strip()
    )

    return f"{query} {exclusions}".strip()

def _map_time_period(time_period: Optional[str]) -> Optional[str]:
    if not time_period:
        return None

    normalized = time_period.casefold().strip()
    return TIME_MAP.get(normalized)

def _build_payload(query: str,num_results: int,gl: Optional[str],hl: Optional[str],tbs: Optional[str]) -> dict[str, Any]:
    payload: dict[str, Any] = {"q": query,"num": num_results}

    if gl:
        payload["gl"] = gl

    if hl:
        payload["hl"] = hl

    if tbs:
        payload["tbs"] = tbs

    return payload

def _extract_results(raw_result: dict[str, Any],endpoint: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    organic = (
        raw_result.get("organic", [])
        if endpoint == "search"
        else []
    )
    news = raw_result.get("news", [])

    return (
        organic if isinstance(organic, list) else [],
        news if isinstance(news, list) else [],
    )

def create_web_research_tool(config: AppConfig):
    """
    Create the web research tool for retrieving current external web and
    news information through the configured Serper search service.
    """

    @tool(
        "web_research_tool",
        args_schema=WebResearchToolInput,
    )
    async def web_research(
        query: str,
        num_results: int = 10,
        gl: Optional[str] = None,
        hl: Optional[str] = None,
        search_type: str = "search",
        exclude_sites: Optional[List[str]] = None,
        time_period: Optional[str] = None,
    ) -> WebSearchRawResults:
        """
        Perform live web or news research for information not available in the
        local knowledge base.

        The tool sends a search request through Serper and returns normalized
        organic or news results together with search parameters and retrieval
        timestamp.

        It is an evidence-discovery tool. It does not automatically verify
        search-result accuracy, make medical decisions, book services, or
        modify persistent knowledge.

        Args:
            query: Search query describing the information to retrieve.
            num_results: Number of results requested, from 1 to 20.
            gl: Optional geographic search location code.
            hl: Optional search language code.
            search_type: Search mode, either "search" or "news".
            exclude_sites: Optional domains to exclude from the search.
            time_period: Optional freshness filter such as "past_day",
                "past_week", "past_month", or "past_year".

        Returns:
            A WebSearchRawResults containing normalized search results,
            search parameters, retrieval timestamp, and operation status.

        Important:
            Search results are external evidence candidates. They should be
            evaluated for authority, freshness, relevance, and consistency
            before being used for medical, visa, or other high-impact
            conclusions.
        """
        request = WebResearchToolInput(
            query=query,
            num_results=num_results,
            gl=gl,
            hl=hl,
            search_type=search_type,
            exclude_sites=exclude_sites or [],
            time_period=time_period,
        )

        api_key = config.api.serper_api_key

        actual_query = _build_actual_query(request.query,request.exclude_sites)

        endpoint = (
            "news"
            if request.search_type.casefold() == "news"
            else "search"
        )

        tbs = _map_time_period(request.time_period)

        payload = _build_payload(actual_query,request.num_results,request.gl,request.hl,tbs)

        if not api_key:
            return WebSearchRawResults(
                status=OperationStatus.FAILED,
                search_parameters=payload,
                error="SERPER_API_KEY is missing.",
            )

        url = f"https://google.serper.dev/{endpoint}"
        headers = {
            "X-API-KEY": api_key,
            "Content-Type": "application/json",
        }

        try:
            logging.info("🔍 Web research [%s]", endpoint.upper())

            # Async and cancellable, no transport retry (Wave 1B).
            response = await async_http.post(url, headers=headers, content=json.dumps(payload), timeout=15)
            response.raise_for_status()

            raw_result = response.json()

            organic, news = _extract_results(raw_result,endpoint)

            return WebSearchRawResults(
                status=OperationStatus.SUCCESS,
                search_parameters=payload,
                organic_results=organic,
                news_results=news,
                fetched_at=datetime.now(timezone.utc),
            )

        except async_http.HTTPError as exc:
            # 2026-12-06: a provider HTTP error is expected and typed: one line, no traceback, never the key.
            # 401/403 say the key was refused (classified AUTH by external_contract), not a generic failure.
            status = getattr(getattr(exc, "response", None), "status_code", None)
            if status in (401, 403):
                error = (f"Search provider refused the request (HTTP {status}): authentication failed. "
                         "Check that SERPER_API_KEY is valid.")
            elif status:
                error = f"Search provider returned HTTP {status}."
            else:
                error = str(exc)
            logging.warning("Web search request failed: %s", error)
            return WebSearchRawResults(
                status=OperationStatus.FAILED,
                search_parameters=payload,
                error=error,
            )

        except Exception as exc:
            logging.error(
                "❌ Web search parsing failed: %s",
                exc,
                exc_info=True,
            )
            return WebSearchRawResults(
                status=OperationStatus.FAILED,
                search_parameters=payload,
                error=str(exc),
            )

    return web_research
