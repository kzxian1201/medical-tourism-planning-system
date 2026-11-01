# ai_service/src/agentic/agents/data_curator_agent.py
from __future__ import annotations
from langchain_core.prompts import ChatPromptTemplate
from ..config import AppConfig
from ..logger import logging
from ..utils.models_factory import get_model

class DataCuratorAgent:
    """
    Data Engineering Layer - Agentic RAG.

    Reads unstructured source material and extracts factual,
    structured knowledge for downstream registration.

    Responsibilities:
    - extract factual information from source material
    - preserve source-grounded information
    - produce structured knowledge for registration

    This agent does not:
    - write to the database
    - merge existing entities
    - resolve conflicts
    - invent missing facts
    - perform final validation
    """
    def __init__(self, config: AppConfig):
        self.config = config
        self.llm = get_model("curator", config)

        self.prompt_path = self.config.prompts.get_prompt_path("data_curator")

        if not self.prompt_path.exists():
            raise FileNotFoundError(
                f"Required data curator prompt not found: "
                f"{self.prompt_path}"
            )

        prompt_text = self.prompt_path.read_text(encoding="utf-8")

        self.prompt = ChatPromptTemplate.from_template(prompt_text)
        self.chain = self.prompt | self.llm

    async def curate_data(self,category: str,raw_text: str) -> str:
        """
        Extract factual knowledge from unstructured source text.

        Args:
            category: Target knowledge category.
            raw_text: Complete source text.

        Returns:
            Model-generated structured JSON text.

        Raises:
            ValueError: If required input is empty.
        """

        if not isinstance(category, str) or not category.strip():
            raise ValueError("category must not be empty")

        if not isinstance(raw_text, str) or not raw_text.strip():
            raise ValueError("raw_text must not be empty")

        try:
            result = await self.chain.ainvoke({"category": category.strip(),"web_text": raw_text})

            content = result.content

            if isinstance(content, str):
                return content

            if isinstance(content, list):
                return "".join(
                    item.get("text", "")
                    for item in content
                    if isinstance(item, dict)
                    and isinstance(item.get("text"), str)
                )

            return str(content)

        except Exception:
            logging.exception(
                "[DataCurator] Fact extraction failed"
            )
            raise