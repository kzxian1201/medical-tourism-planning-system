# ai_service/src/agentic/agents/travel_logistics_agent.py
from __future__ import annotations
from langchain.agents import create_agent
from langchain.agents.middleware import (ModelCallLimitMiddleware,SummarizationMiddleware)
from langchain.agents.structured_output import ProviderStrategy
from ..config import AppConfig
from ..models import TravelLogisticsOutput
from ..tools.insurance_quote_tool import create_insurance_quote_tool
from ..tools.medical_knowledge_base_tool import create_medical_knowledge_base_tool
from ..tools.update_profile_tool import create_update_profile_tool
from ..tools.web_research_tool import create_web_research_tool
from ..utils.models_factory import get_model

class PromptNotFoundError(FileNotFoundError):
    """Raised when a required Agent prompt is missing."""

def load_prompt_content(config: AppConfig,agent_name: str) -> str:
    """Load a required Agent system prompt."""

    path = config.prompts.get_prompt_path(agent_name)

    if not path.exists():
        raise PromptNotFoundError(f"Required prompt not found: {path}")

    return path.read_text(encoding="utf-8")

def create_logistics_agent(config: AppConfig):
    """Create the Travel Logistics Agent."""

    llm = get_model("planner", config)

    tools = [
        create_web_research_tool(config),
        create_medical_knowledge_base_tool(config),
        create_insurance_quote_tool(config),
        create_update_profile_tool(config),
    ]

    prompt = load_prompt_content(config,"travel_logistics")

    system_prompt = (
        f"{prompt}\n\n"
        "Operational requirements:\n"
        "1. Use evidence from tools instead of inventing "
        "logistics details.\n"
        "2. Respect dietary and accessibility requirements.\n"
        "3. If new dietary or accessibility requirements are "
        "explicitly provided by the user, use "
        "`update_user_preferences`.\n"
        "4. Do not claim availability or prices that were not "
        "returned by the available tools.\n"
    )

    return create_agent(
        model=llm,
        tools=tools,
        system_prompt=system_prompt,
        response_format=ProviderStrategy(schema=TravelLogisticsOutput),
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