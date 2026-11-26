# ai_service/src/agentic/agents/summarization.py
"""The planners' conversation summariser, controlled by ENABLE_MODEL_SUMMARIZATION (D-1).

Before 2026-11-25 the flag was read into config but never used, so every
planner always carried the summariser. Now it is added only when the flag is
on. When it is on, it calls the planner's own chat model, so every summary
request goes through the same callbacks as any other model call (call caps,
cost guard, run report).
"""
from __future__ import annotations

from typing import Any, List

from langchain.agents.middleware import SummarizationMiddleware


def summarization_middleware(config: Any, llm: Any) -> List[Any]:
    """[SummarizationMiddleware] when summarisation is enabled, else []."""
    models = config.models
    if not getattr(models, "enable_summarization", True):
        return []
    return [SummarizationMiddleware(
        model=llm,
        trigger=("tokens", models.planner_summary_trigger_tokens),
        keep=("messages", models.planner_summary_keep_messages),
    )]
