# ai_service/src/agentic/agents/travel_arrangement_agent.py
from __future__ import annotations
from datetime import datetime
from langchain.agents import create_agent
from langchain.agents.middleware import (ModelCallLimitMiddleware,ToolCallLimitMiddleware,)
from .summarization import summarization_middleware
from langchain.agents.structured_output import ProviderStrategy
from ..config import AppConfig
from ..demo.scripted_agents import scripted_agent
from ..models import TravelArrangementOutput
from ..tools.city_to_iata_code_tool import (create_city_to_iata_code_tool,)
from ..tools.currency_converter_tool import (create_currency_converter_tool,)
from ..tools.get_weather_data_tool import (create_get_weather_data_tool,)
from ..tools.medical_knowledge_base_tool import create_medical_knowledge_base_tool
from ..tools.search_flights_tool import create_search_flights_tool
from ..tools.update_visa_knowledge_tool import (create_update_visa_knowledge_tool,)
from ..tools.mcp_fetch_tool import create_mcp_fetch_tool, mcp_fetch_enabled
from ..tools.web_research_tool import create_web_research_tool
from ..utils.models_factory import get_model

class PromptNotFoundError(FileNotFoundError):
    """Raised when a required Agent prompt is missing."""

def load_prompt_content(config: AppConfig,agent_name: str,) -> str:
    """Load a required Agent system prompt."""

    path = config.prompts.get_prompt_path(agent_name)

    if not path.exists():
        raise PromptNotFoundError(f"Required prompt not found: {path}")

    return path.read_text(encoding="utf-8")

# Tool calls per agent run, i.e. per attempt (owner decision C7, Wave 1B). Counted
# when the model requests them, so failed calls count too. "error" raises
# ToolCallLimitExceededError, which ends the attempt as a terminal failure;
# "end" is not used because it raises NotImplementedError on parallel tool calls.
TOOL_CALL_LIMIT = 6


def create_travel_agent(config: AppConfig):
    """Create the Travel Arrangement Agent."""
    if config.demo_mode:
        # E-5.0: scripted synthetic agent; never a model, never a fallback to one.
        return scripted_agent("travel")

    llm = get_model("planner", config)

    tools = [
        create_search_flights_tool(config),
        create_city_to_iata_code_tool(config),
        create_get_weather_data_tool(config),
        create_medical_knowledge_base_tool(config),
        create_web_research_tool(config),
        create_update_visa_knowledge_tool(config),
        create_currency_converter_tool(config),
    ]

    # 2026-12-06: the MCP fetch tool joins only when external tools are live and an MCP server is configured.
    if mcp_fetch_enabled():
        tools.append(create_mcp_fetch_tool(config))

    prompt = load_prompt_content(config,"travel_arrangement")

    today = datetime.now().date().isoformat()

    system_prompt = (
        f"Current date: {today}\n\n"
        f"{prompt}\n\n"
        "Operational requirements:\n"
        "1. Never invent flight availability.\n"
        "2. Use city-to-IATA conversion before flight search "
        "when required.\n"
        "3. Use medical knowledge-base evidence when medical "
        "destination context is required.\n"
        "4. Preserve uncertainty when external information "
        "cannot be verified.\n"
    )

    return create_agent(
        model=llm,
        tools=tools,
        system_prompt=system_prompt,
        response_format=ProviderStrategy(schema=TravelArrangementOutput),
        middleware=[
            ToolCallLimitMiddleware(run_limit=TOOL_CALL_LIMIT, exit_behavior="error"),
            ModelCallLimitMiddleware(
                run_limit=config.models.planner_run_limit,
                thread_limit=config.models.planner_thread_limit,
                exit_behavior="end",
            ),
            *summarization_middleware(config, llm),        # D-1: only when enabled
        ],
    )