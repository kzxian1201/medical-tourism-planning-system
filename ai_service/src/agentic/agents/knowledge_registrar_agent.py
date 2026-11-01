# ai_service/src/agentic/agents/knowledge_registrar_agent.py
from __future__ import annotations
import json
from langchain_core.prompts import ChatPromptTemplate
from pydantic import ValidationError
from ..config import AppConfig
from ..logger import logging
from ..models import KnowledgeEntity
from ..utils.models_factory import get_model

class KnowledgeRegistrarAgent:
    """
    Entity-Centric RAG Registration Layer.

    Merges existing knowledge with newly curated knowledge and
    produces a canonical KnowledgeEntity.

    Responsibilities:
    - combine existing and newly curated knowledge
    - preserve existing factual information
    - produce canonical structured entities

    This agent does not:
    - write directly to the database
    - perform external research
    - independently invent missing facts
    """
    def __init__(self, config: AppConfig):
        self.config = config
        self.llm = get_model("curator", config)

        prompt_path = self.config.prompts.get_prompt_path("knowledge_registrar")

        if not prompt_path.exists():
            raise FileNotFoundError(
                f"Required knowledge registrar prompt not found: "
                f"{prompt_path}"
            )

        prompt_text = prompt_path.read_text(encoding="utf-8")

        self.prompt = ChatPromptTemplate.from_template(prompt_text)

        self.structured_llm = self.llm.with_structured_output(KnowledgeEntity)

        self.chain = self.prompt | self.structured_llm

    async def merge_knowledge(self,existing_data: dict,new_data: dict) -> KnowledgeEntity:
        """
        Merge existing and newly curated knowledge into one
        canonical KnowledgeEntity.

        Args:
            existing_data: Current entity representation.
            new_data: Newly extracted factual knowledge.

        Returns:
            Validated KnowledgeEntity.

        Raises:
            TypeError: If either input is not a dictionary.
            ValidationError: If structured output violates the schema.
        """

        if not isinstance(existing_data, dict):
            raise TypeError("existing_data must be a dictionary")

        if not isinstance(new_data, dict):
            raise TypeError("new_data must be a dictionary")

        try:
            result = await self.chain.ainvoke(
                {
                    "existing_data": json.dumps(existing_data,default=str,ensure_ascii=False),
                    "new_data": json.dumps(new_data,default=str,ensure_ascii=False),
                }
            )

            if not isinstance(result, KnowledgeEntity):
                raise TypeError(
                    "Knowledge registrar did not return "
                    "KnowledgeEntity"
                )

            return result

        except ValidationError:
            logging.exception(
                "[KnowledgeRegistrar] Structured output "
                "validation failed"
            )
            raise

        except Exception:
            logging.exception("[KnowledgeRegistrar] Knowledge merge failed")
            raise