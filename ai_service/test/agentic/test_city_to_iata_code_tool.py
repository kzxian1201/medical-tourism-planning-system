import json

import pytest

from ai_service.src.agentic.models.common import OperationStatus
from ai_service.src.agentic.tools import city_to_iata_code_tool as mod
from ai_service.src.agentic.tools.city_to_iata_code_tool import create_city_to_iata_code_tool
from test_tools_common import make_config


def test_normalize_and_cache_search_are_deterministic(tmp_path):
    cache = tmp_path / "airports.json"
    cache.write_text(json.dumps([
        {"city": "Kuala Lumpur", "iata": "KUL", "country": "MY", "name": "KLIA"},
        {"city": "Kuala Lumpur", "iata": "KUL", "country": "MY", "name": "Duplicate"},
        {"city": "Kuala Lumpur International", "iata": "KUL2", "country": "MY", "name": "Other"},
    ]), encoding="utf-8")
    results = mod._search_airport_cache("  KUALA   LUMPUR ", cache)
    assert [item.iata_code for item in results] == ["KUL", "KUL2"]


@pytest.mark.asyncio
async def test_iata_tool_success_uses_existing_cache(tmp_path):
    config = make_config(tmp_path)
    config.storage.data_dir.mkdir(parents=True)
    cache = config.storage.data_dir / "airports_offline_cache.json"
    cache.write_text(json.dumps([
        {"city": "Singapore", "iata": "SIN", "country": "SG", "name": "Changi"}
    ]), encoding="utf-8")
    tool = create_city_to_iata_code_tool(config)
    result = await tool.ainvoke({"city_name": "Singapore"})
    assert result.status == OperationStatus.SUCCESS
    assert result.airports[0].iata_code == "SIN"


@pytest.mark.asyncio
async def test_iata_tool_returns_partial_when_not_found(tmp_path):
    config = make_config(tmp_path)
    config.storage.data_dir.mkdir(parents=True)
    (config.storage.data_dir / "airports_offline_cache.json").write_text("[]", encoding="utf-8")
    result = await create_city_to_iata_code_tool(config).ainvoke({"city_name": "Nowhere"})
    assert result.status == OperationStatus.PARTIAL
    assert result.airports == []


@pytest.mark.asyncio
async def test_iata_tool_returns_failed_on_cache_error(tmp_path, monkeypatch):
    config = make_config(tmp_path)
    def fail(*args, **kwargs):
        raise OSError("cache failure")
    monkeypatch.setattr(mod, "_ensure_airport_cache_sync", fail)
    result = await create_city_to_iata_code_tool(config).ainvoke({"city_name": "Kuala Lumpur"})
    assert result.status == OperationStatus.FAILED
    assert "cache failure" in result.error
