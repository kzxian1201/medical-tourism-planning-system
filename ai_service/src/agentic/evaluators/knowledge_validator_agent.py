# ai_service/src/agentic/evaluators/knowledge_validator_agent.py
from __future__ import annotations
import json
from langchain_core.prompts import ChatPromptTemplate
from ..config import AppConfig
from ..logger import logging
from ..models import ValidationVerdict
from ..utils.models_factory import get_model

class KnowledgeValidatorAgent:
    """
    Ingestion QA Layer.

    Validates newly merged knowledge before it is committed
    to the knowledge base.

    This validator performs runtime knowledge-quality checks.
    It is distinct from the offline plan auditor.
    """
    def __init__(self, config: AppConfig):
        self.config = config
        self.llm = get_model("verifier", config)

        prompt_path = self.config.prompts.get_prompt_path("knowledge_validator")

        if not prompt_path.exists():
            raise FileNotFoundError(
                f"Required knowledge validator prompt not found: "
                f"{prompt_path}"
            )

        prompt_text = prompt_path.read_text(encoding="utf-8")

        self.prompt = ChatPromptTemplate.from_template(prompt_text)

        self.chain = (self.prompt | self.llm.with_structured_output(ValidationVerdict))

    async def validate(self,old_data: dict,new_data: dict) -> ValidationVerdict:
        """
        Validate new knowledge against existing knowledge.

        Empty existing knowledge is treated as a valid initial
        insertion.
        """

        if not isinstance(old_data, dict):
            raise TypeError("old_data must be a dictionary")

        if not isinstance(new_data, dict):
            raise TypeError("new_data must be a dictionary")

        if not old_data:
            return ValidationVerdict(
                is_valid=True,
                requires_human_review=False,
                error_log=[],
            )

        try:
            result = await self.chain.ainvoke(
                {
                    "old_data": json.dumps(old_data,default=str,ensure_ascii=False,),
                    "new_data": json.dumps(new_data,default=str,ensure_ascii=False,),
                }
            )

            if not isinstance(result, ValidationVerdict):
                raise TypeError(
                    "Knowledge validator did not return "
                    "ValidationVerdict"
                )

            return result

        except Exception:
            logging.exception("[KnowledgeValidator] Knowledge validation failed")
            raise