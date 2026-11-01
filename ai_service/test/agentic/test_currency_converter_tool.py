import json

import pytest
import requests

from ai_service.src.agentic.tools import currency_converter_tool as mod
from ai_service.src.agentic.tools.currency_converter_tool import create_currency_converter_tool
from test_tools_common import make_config


def payload(raw):
    return json.loads(raw)


@pytest.mark.asyncio
async def test_same_currency_does_not_call_network(tmp_path, monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("network should not be called")
    monkeypatch.setattr(mod.requests, "get", fail)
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
    class Response:
        def raise_for_status(self): pass
        def json(self): return {"rates": {"MYR": 4.7}}
    monkeypatch.setattr(mod.requests, "get", lambda *a, **k: Response())
    result = payload(await create_currency_converter_tool(make_config(tmp_path)).ainvoke({
        "amount": 100, "base_currency": "USD", "target_currency": "MYR"
    }))
    assert result["success"] is True
    assert result["converted_amount"] == 470.0


@pytest.mark.asyncio
async def test_timeout_is_handled(tmp_path, monkeypatch):
    def timeout(*a, **k): raise requests.Timeout("timeout")
    monkeypatch.setattr(mod.requests, "get", timeout)
    result = payload(await create_currency_converter_tool(make_config(tmp_path)).ainvoke({
        "amount": 100, "base_currency": "USD", "target_currency": "MYR"
    }))
    assert result["success"] is False
    assert "timed out" in result["error"].lower()


@pytest.mark.asyncio
async def test_invalid_json_is_handled(tmp_path, monkeypatch):
    class Response:
        def raise_for_status(self): pass
        def json(self): raise ValueError("bad json")
    monkeypatch.setattr(mod.requests, "get", lambda *a, **k: Response())
    result = payload(await create_currency_converter_tool(make_config(tmp_path)).ainvoke({
        "amount": 100, "base_currency": "USD", "target_currency": "MYR"
    }))
    assert result["success"] is False
    assert "invalid data" in result["error"].lower()


@pytest.mark.asyncio
async def test_missing_target_rate_is_handled(tmp_path, monkeypatch):
    class Response:
        def raise_for_status(self): pass
        def json(self): return {"rates": {"EUR": 0.9}}
    monkeypatch.setattr(mod.requests, "get", lambda *a, **k: Response())
    result = payload(await create_currency_converter_tool(make_config(tmp_path)).ainvoke({
        "amount": 100, "base_currency": "USD", "target_currency": "MYR"
    }))
    assert result["success"] is False
    assert "MYR" in result["error"]
