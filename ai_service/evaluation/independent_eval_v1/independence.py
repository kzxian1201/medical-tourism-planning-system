# ai_service/evaluation/independent_eval_v1/independence.py
"""Attribution of the primary model and the evaluator, and whether they are from different model families.

Uses the runtime configuration and the model registry (no model call). A family is the model line, not the
host: openai/gpt-oss-120b served by Groq is the OpenAI gpt-oss family.
"""
from __future__ import annotations

from typing import Any, Dict, Optional

from ai_service.src.agentic.config import ModelConfig
from ai_service.src.agentic.model_registry import lookup

_FAMILIES = (("gemini-", "google/gemini"), ("openai/gpt-oss", "openai/gpt-oss"), ("gpt-", "openai/gpt"),
             ("qwen/", "alibaba/qwen"), ("claude-", "anthropic/claude"), ("meta-llama/", "meta/llama"),
             ("llama-", "meta/llama"))


def family_of(model_id: Optional[str]) -> str:
    for prefix, family in _FAMILIES:
        if (model_id or "").startswith(prefix):
            return family
    return "unknown"


def _describe(provider: str, model_id: str, role: str) -> Dict[str, Any]:
    record = lookup(provider, model_id)
    return {"role": role, "provider": provider, "model_id": model_id, "family": family_of(model_id),
            "registry_status": record.compatibility(role).value if record else "UNREGISTERED"}


def attribution(models: Optional[ModelConfig] = None) -> Dict[str, Any]:
    models = models or ModelConfig.from_env()
    primary = _describe("google", models.planner_primary, "planner")
    evaluator = _describe("groq", models.auditor_primary, "auditor")
    known = "unknown" not in (primary["family"], evaluator["family"])
    independent = known and primary["family"] != evaluator["family"]
    return {"primary": primary, "evaluator": evaluator, "independent_family": independent,
            "different_provider": primary["provider"] != evaluator["provider"],
            "reason": ("different model families" if independent else
                       "family unknown" if not known else "same model family: not independent")}
