import pytest
import requests

from ai_service.src.agentic.models.common import OperationStatus
from ai_service.src.agentic.tools import web_research_tool as mod
from ai_service.src.agentic.tools.web_research_tool import create_web_research_tool
from test_tools_common import make_config


def test_query_helpers():
    assert mod._build_actual_query("malaysia hospitals", ["example.com", ""]) == "malaysia hospitals -site:example.com"
    assert mod._map_time_period("PAST_WEEK") == "qdr:w"
    assert mod._map_time_period("unknown") is None
    assert mod._build_payload("q", 5, "my", "en", "qdr:w") == {
        "q": "q", "num": 5, "gl": "my", "hl": "en", "tbs": "qdr:w"
    }


def test_extract_results_respects_endpoint():
    organic, news = mod._extract_results({"organic": [1], "news": [2]}, "search")
    assert organic == [1] and news == [2]
    organic, news = mod._extract_results({"organic": [1], "news": [2]}, "news")
    assert organic == [] and news == [2]


@pytest.mark.asyncio
async def test_web_research_missing_key(tmp_path):
    result = await create_web_research_tool(make_config(tmp_path)).ainvoke({
        "query": "Malaysia medical tourism"
    })
    assert result.status == OperationStatus.FAILED
    assert "SERPER_API_KEY" in result.error


@pytest.mark.asyncio
async def test_web_research_success(tmp_path, monkeypatch):
    class Response:
        def raise_for_status(self): pass
        def json(self): return {"organic": [{"title": "A"}], "news": [{"title": "N"}]}
    monkeypatch.setattr(mod.requests, "post", lambda *a, **k: Response())
    result = await create_web_research_tool(make_config(tmp_path, serper_api_key="key")).ainvoke({
        "query": "Malaysia medical tourism",
        "num_results": 5,
        "gl": "my",
        "hl": "en",
        "exclude_sites": ["example.com"],
        "time_period": "past_week",
    })
    assert result.status == OperationStatus.SUCCESS
    assert result.organic_results == [{"title": "A"}]
    assert result.search_parameters["tbs"] == "qdr:w"
    assert "-site:example.com" in result.search_parameters["q"]


@pytest.mark.asyncio
async def test_web_research_news_endpoint(tmp_path, monkeypatch):
    calls = []
    class Response:
        def raise_for_status(self): pass
        def json(self): return {"news": [{"title": "N"}]}
    def fake_post(url, **kwargs):
        calls.append(url)
        return Response()
    monkeypatch.setattr(mod.requests, "post", fake_post)
    result = await create_web_research_tool(make_config(tmp_path, serper_api_key="key")).ainvoke({
        "query": "medical tourism", "search_type": "news"
    })
    assert result.status == OperationStatus.SUCCESS
    assert calls[-1].endswith("/news")
    assert result.organic_results == []
    assert result.news_results == [{"title": "N"}]


@pytest.mark.asyncio
async def test_web_research_handles_provider_failure(tmp_path, monkeypatch):
    def fail(*args, **kwargs): raise requests.RequestException("down")
    monkeypatch.setattr(mod.requests, "post", fail)
    result = await create_web_research_tool(make_config(tmp_path, serper_api_key="key")).ainvoke({
        "query": "medical tourism"
    })
    assert result.status == OperationStatus.FAILED
    assert "down" in result.error
