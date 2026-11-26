# ai_service/test/agentic/test_whole_system_offline.py
"""Whole-system offline checks (final internal execution closure, 2026-11-26).

Real application code under default runtime configuration, network blocked at the socket layer:
- W1: every real external tool, built as the agents build it, with EXTERNAL_TOOLS unset and NO evaluation
  stubs installed, returns its typed failed/unavailable result and opens no socket (C1 default);
- W2: recorded in the evidence package (name-only count of .env keys), not in this test;
- W3: the real FastAPI app (demo mode: scripted agents) runs a full journey with tools unstubbed, and no
  socket, real model path or external HTTP is attempted;
- W4: two sessions on the memory-only registry do not see each other's state (single process,
  AUTH-OD-06); nothing here claims persistence, multi-instance or restart recovery.
No model is called. Scripted agents are not model behaviour.
"""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ai_service.src.agentic.models.common import OperationStatus
from ai_service.src.agentic.tools import async_http
from ai_service.src.agentic.tools.city_to_iata_code_tool import create_city_to_iata_code_tool
from ai_service.src.agentic.tools.currency_converter_tool import create_currency_converter_tool
from ai_service.src.agentic.tools.get_weather_data_tool import create_get_weather_data_tool
from ai_service.src.agentic.tools.search_flights_tool import create_search_flights_tool
from ai_service.src.agentic.tools.web_research_tool import create_web_research_tool
from ai_service.src.agentic.demo import scenario as demo
from test_e5a_workflow import (  # noqa: F401  (fixtures)
    api, demo_env, guards, new_session, no_network, real_model_paths, send, choose, assert_isolated,
)
from test_search_flights_tool import future_date
from test_tools_common import make_config

REPO = Path(__file__).resolve().parents[3]


@pytest.fixture
def default_switch(monkeypatch):
    monkeypatch.delenv("EXTERNAL_TOOLS", raising=False)
    monkeypatch.delenv("EXTERNAL_TOOLS_ALLOW", raising=False)
    monkeypatch.setattr(async_http, "transport_factory", None)            # the production transport path


def _failed(result):
    if isinstance(result, str):
        return json.loads(result)["success"] is False
    return getattr(result, "status", None) is OperationStatus.FAILED


@pytest.mark.asyncio
@pytest.mark.parametrize("build,args", [
    (lambda c: create_web_research_tool(make_config(c, serper_api_key="dummy")), {"query": "medical tourism"}),
    (lambda c: create_currency_converter_tool(make_config(c)), {"amount": 10, "base_currency": "USD",
                                                               "target_currency": "MYR"}),
    (lambda c: create_get_weather_data_tool(make_config(c)), {"destination": "Kuala Lumpur", "date": "2026-12-20"}),
    (lambda c: create_search_flights_tool(make_config(c, rapid_api_key="dummy")),
     {"origin": "KUL", "destination": "SIN", "departure_date": None}),
    (lambda c: create_city_to_iata_code_tool(make_config(c)), {"city_name": "Kuala Lumpur"}),
], ids=["web_research", "currency", "weather", "flights", "iata"])
async def test_W1_real_tools_fail_safe_with_no_socket_under_default_config(tmp_path, no_network, default_switch,
                                                                           build, args):
    if "departure_date" in args:
        args = {**args, "departure_date": future_date()}
    tool = build(tmp_path)
    result = await tool.ainvoke(args)
    assert _failed(result)
    assert no_network == [], f"socket attempted: {no_network}"
    assert async_http.external_tools_mode() == "stub"


# W2 (the .env has no EXTERNAL_TOOLS key) is recorded once in the evidence package from a name-only count;
# tests do not open .env.


def test_W3_full_demo_journey_with_unstubbed_tools_makes_no_outbound_attempt(api, guards, default_switch):
    with TestClient(api) as client:
        session = new_session()
        events = send(client, session, demo.DEMO_REQUEST)
        last = events[-1]
        output = (last.get("data") or {}).get("output") or []
        assert output, last
        card = output[0]["id"]
        after = choose(client, session, card)
    assert after and after[-1]["type"]
    assert_isolated(guards)


def test_W4_sessions_are_isolated_in_the_memory_only_registry(api, guards, default_switch):
    with TestClient(api) as client:
        a, b = new_session(), new_session()
        ev_a = send(client, a, demo.DEMO_REQUEST)
        card = ((ev_a[-1].get("data") or {}).get("output") or [{}])[0].get("id")
        assert card
        # Session B never started: a choice in B (even with A's valid card id) must not resume A's run.
        ev_b = choose(client, b, card)
        types_b = [e.get("type") for e in ev_b]
        assert "error" in types_b and "plan_finalized" not in types_b, types_b
        # A is unaffected and can still continue with its own card.
        ev_a2 = choose(client, a, card)
        assert ev_a2 and ev_a2[-1]["type"] != "error", ev_a2[-1]
    assert_isolated(guards)
