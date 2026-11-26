# ai_service/test/agentic/test_agent_tool_permissions.py
"""Runtime agents must not be able to write to the knowledge base.

Agents only read data or return patches/events that go through state
reducers and human review. db_write is for curated admin scripts. Adding a
tool to an agent means adding it to ALLOWED here, deliberately.
"""
import pytest

from ai_service.src.agentic.agents import medical_planning_agent, travel_arrangement_agent, travel_logistics_agent
from ai_service.src.agentic.config import AppConfig

ALLOWED = {
    # read-only lookups
    "medical_knowledge_base", "search_flights_tool", "city_to_iata_code",
    "currency_converter", "get_weather_data", "web_research_tool",
    "get_travel_medical_insurance",
    # return a patch/event; state reducers and reviewers decide what is applied
    "update_user_preferences", "update_visa_knowledge_tool",
}

AGENTS = [
    (medical_planning_agent, "create_medical_agent"),
    (travel_arrangement_agent, "create_travel_agent"),
    (travel_logistics_agent, "create_logistics_agent"),
]


@pytest.mark.parametrize("module, factory", AGENTS, ids=[f for _, f in AGENTS])
def test_agents_only_get_allowed_tools(monkeypatch, module, factory):
    captured = {}
    monkeypatch.setattr(module, "create_agent", lambda **kwargs: captured.update(kwargs))

    getattr(module, factory)(AppConfig.from_env())

    names = {tool.name for tool in captured["tools"]}
    assert "db_write" not in names
    assert names <= ALLOWED, f"unexpected tools: {names - ALLOWED}"
