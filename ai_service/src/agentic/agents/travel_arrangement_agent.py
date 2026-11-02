# ai_service/src/agentic/agents/travel_arrangement_agent.py
from __future__ import annotations
from datetime import datetime
from langchain.agents import create_agent
from langchain.agents.middleware import (ModelCallLimitMiddleware,SummarizationMiddleware,)
from langchain.agents.structured_output import ProviderStrategy
from ..config import AppConfig
from ..models import TravelArrangementOutput
from ..tools.city_to_iata_code_tool import (create_city_to_iata_code_tool,)
from ..tools.currency_converter_tool import (create_currency_converter_tool,)
from ..tools.get_weather_data_tool import (create_get_weather_data_tool,)
from ..tools.medical_knowledge_base_tool import create_medical_knowledge_base_tool
from ..tools.search_flights_tool import create_search_flights_tool
from ..tools.update_visa_knowledge_tool import (create_update_visa_knowledge_tool,)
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

def create_travel_agent(config: AppConfig):
    """Create the Travel Arrangement Agent."""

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
            ModelCallLimitMiddleware(
                run_limit=config.models.planner_run_limit,
                thread_limit=config.models.planner_thread_limit,
                exit_behavior="end",
            ),
            SummarizationMiddleware(
                model=llm,
                trigger=(
                    "tokens",
                    config.models.planner_summary_trigger_tokens,
                ),
                keep=(
                    "messages",
                    config.models.planner_summary_keep_messages,
                ),
            ),
        ],
    )