# ai_service/src/agentic/agents/medical_planning_agent.py
from __future__ import annotations
from langchain.agents import create_agent
from langchain.agents.middleware import (ModelCallLimitMiddleware,ToolCallLimitMiddleware,)
from .summarization import summarization_middleware
from langchain.agents.structured_output import ProviderStrategy
from ..config import AppConfig
from ..demo.scripted_agents import scripted_agent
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


# Tool calls per agent run, i.e. per attempt (owner decision C7, Wave 1B). Counted
# when the model requests them, so failed calls count too. "error" raises
# ToolCallLimitExceededError, which ends the attempt as a terminal failure;
# "end" is not used because it raises NotImplementedError on parallel tool calls.
TOOL_CALL_LIMIT = 6


def create_medical_agent(config: AppConfig, llm=None):
    """
    Create the Medical Planning Agent.

    The agent is responsible for medical destination,
    hospital, treatment, and medical-service planning.
    """
    if config.demo_mode:
        # E-5.0: scripted synthetic agent; never a model, never a fallback to one.
        return scripted_agent("medical")

    # llm: a specific planner model (call-time fallback, graph/runtime_fallback.py); default: the factory's choice.
    llm = llm if llm is not None else get_model("planner", config)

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
            ToolCallLimitMiddleware(run_limit=TOOL_CALL_LIMIT, exit_behavior="error"),
            ModelCallLimitMiddleware(
                run_limit=config.models.planner_run_limit,
                thread_limit=config.models.planner_thread_limit,
                exit_behavior="end",
            ),
            *summarization_middleware(config, llm),        # D-1: only when enabled
        ],
    )