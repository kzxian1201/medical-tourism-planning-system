# ai_service/src/agentic/agents/medical_planning_agent.py
from __future__ import annotations
from langchain.agents import create_agent
from langchain.agents.middleware import (ModelCallLimitMiddleware,SummarizationMiddleware,)
from langchain.agents.structured_output import ProviderStrategy
from ..config import AppConfig
from ..models import MedicalPlanningOutput
from ..tools.medical_knowledge_base_tool import create_medical_knowledge_base_tool
from ..tools.update_profile_tool import create_update_profile_tool
from ..utils.models_factory import get_model

class PromptNotFoundError(FileNotFoundError):
    """Raised when a required Agent prompt is missing."""

def load_prompt_content(config: AppConfig,agent_name: str) -> str:
    """Load a required Agent system prompt."""

    path = config.prompts.get_prompt_path(agent_name)

    if not path.exists():
        raise PromptNotFoundError(f"Required prompt not found: {path}")

    return path.read_text(encoding="utf-8")


def create_medical_agent(config: AppConfig):
    """
    Create the Medical Planning Agent.

    The agent is responsible for medical destination,
    hospital, treatment, and medical-service planning.
    """

    llm = get_model("planner", config)

    tools = [
        create_medical_knowledge_base_tool(config),
        create_update_profile_tool(config),
    ]

    system_prompt = load_prompt_content(config,"medical_planning")

    system_prompt = (
        f"{system_prompt}\n\n"
        "Operational requirements:\n"
        "1. Convert medical knowledge-base results into the "
        "`full_hospital_details` field whenever hospital "
        "information is available.\n"
        "2. Preserve `medical_professionalism` and "
        "`international_patient_services` when those fields "
        "are returned by the medical knowledge-base tool.\n"
        "3. Do not fabricate missing hospital information.\n"
        "4. If the user explicitly provides dietary or "
        "accessibility requirements, use "
        "`update_user_preferences`.\n"
        "5. Never replace unavailable evidence with invented facts.\n"
    )

    return create_agent(
        model=llm,
        tools=tools,
        system_prompt=system_prompt,
        response_format=ProviderStrategy(schema=MedicalPlanningOutput),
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