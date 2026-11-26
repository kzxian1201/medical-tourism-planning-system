# ai_service/test/agentic/test_currency_converter_tool.py
import json

import httpx
import pytest

from ai_service.src.agentic.tools import currency_converter_tool as mod
from ai_service.src.agentic.tools.currency_converter_tool import create_currency_converter_tool
from http_mock_support import use_http
from test_tools_common import make_config


def payload(raw):
    return json.loads(raw)


@pytest.mark.asyncio
async def test_same_currency_does_not_call_network(tmp_path, monkeypatch):
    def fail(request):
        raise AssertionError("network should not be called")
    use_http(monkeypatch, fail)
    result = payload(await create_currency_converter_tool(make_config(tmp_path)).ainvoke({
        "amount": 100,
        "base_currency": "usd",
        "target_currency": "USD",
    }))
    assert result["success"] is True
    assert result["rate"] == 1.0
    assert result["converted_amount"] == 100


@pytest.mark.asyncio
@pytest.mark.parametrize("amount", [-1, -0.01])
async def test_negative_amount_is_rejected(tmp_path, amount):
    result = payload(await create_currency_converter_tool(make_config(tmp_path)).ainvoke({
        "amount": amount, "base_currency": "USD", "target_currency": "MYR"
    }))
    assert result["success"] is False
    assert "negative" in result["error"].lower()


@pytest.mark.asyncio
async def test_invalid_currency_is_rejected(tmp_path):
    result = payload(await create_currency_converter_tool(make_config(tmp_path)).ainvoke({
        "amount": 100, "base_currency": "US", "target_currency": "MYR"
    }))
    assert result["success"] is False


@pytest.mark.asyncio
async def test_live_rate_success(tmp_path, monkeypatch):
    use_http(monkeypatch, lambda request: httpx.Response(200, json={"rates": {"MYR": 4.7}}))
    result = payload(await create_currency_converter_tool(make_config(tmp_path)).ainvoke({
        "amount": 100, "base_currency": "USD", "target_currency": "MYR"
    }))
    assert result["success"] is True
    assert result["converted_amount"] == 470.0


@pytest.mark.asyncio
async def test_timeout_is_handled(tmp_path, monkeypatch):
    def timeout(request): raise httpx.ReadTimeout("timeout")
    use_http(monkeypatch, timeout)
    result = payload(await create_currency_converter_tool(make_config(tmp_path)).ainvoke({
        "amount": 100, "base_currency": "USD", "target_currency": "MYR"
    }))
    assert result["success"] is False
    assert "timed out" in result["error"].lower()


@pytest.mark.asyncio
async def test_invalid_json_is_handled(tmp_path, monkeypatch):
    use_http(monkeypatch, lambda request: httpx.Response(200, content=b"not json"))   # .json() raises ValueError
    result = payload(await create_currency_converter_tool(make_config(tmp_path)).ainvoke({
        "amount": 100, "base_currency": "USD", "target_currency": "MYR"
    }))
    assert result["success"] is False
    assert "invalid data" in result["error"].lower()


@pytest.mark.asyncio
async def test_missing_target_rate_is_handled(tmp_path, monkeypatch):
    use_http(monkeypatch, lambda request: httpx.Response(200, json={"rates": {"EUR": 0.9}}))
    result = payload(await create_currency_converter_tool(make_config(tmp_path)).ainvoke({
        "amount": 100, "base_currency": "USD", "target_currency": "MYR"
    }))
    assert result["success"] is False
    assert "MYR" in result["error"]
