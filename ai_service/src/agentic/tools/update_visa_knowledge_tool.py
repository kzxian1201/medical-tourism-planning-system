# ai_service/src/agentic/tools/update_visa_knowledge_tool.py
from __future__ import annotations
from datetime import datetime, timezone
from langchain_core.tools import tool
from pydantic import Field
from ..config import AppConfig
from ..logger import logging
from ..models.common import (AgenticBaseModel,KnowledgeUpdateEvent,OperationStatus,)

class VisaKnowledgeUpdateInput(AgenticBaseModel):
    nationality: str = Field(
        ...,
        min_length=1,
        description="Traveler nationality to which the visa rules apply.",
    )
    destination: str = Field(
        ...,
        min_length=1,
        description="Destination country or region covered by the visa rules.",
    )
    latest_rules: str = Field(
        ...,
        min_length=1,
        description="Latest researched visa or entry requirements.",
    )
    source_id: str = Field(
        default="web_research",
        min_length=1,
        description="Identifier of the research source or process.",
    )

class VisaKnowledgeUpdateOutput(AgenticBaseModel):
    status: OperationStatus = OperationStatus.SUCCESS
    event: KnowledgeUpdateEvent
    message: str = "Visa knowledge update queued."

def create_update_visa_knowledge_tool(config: AppConfig):
    """
    Create a structured knowledge-update event.

    Persistent knowledge is NOT modified here. The curation/review layer
    decides whether the event is accepted.
    """
    @tool(
        "update_visa_knowledge_tool",
        args_schema=VisaKnowledgeUpdateInput,
    )
    async def update_visa_knowledge(
        nationality: str,
        destination: str,
        latest_rules: str,
        source_id: str = "web_research",
    ) -> VisaKnowledgeUpdateOutput:
        """
        Create a structured visa-knowledge update event for curator review.

        The tool packages newly researched visa or entry information into a
        KnowledgeUpdateEvent. It does not directly modify the persistent visa
        knowledge database.

        Args:
            nationality: Traveler nationality for which the visa rule applies.
            destination: Destination country or region covered by the rule.
            latest_rules: Newly researched visa or entry requirements.
            source_id: Identifier of the source or research process that produced
                the information.

        Returns:
            A VisaKnowledgeUpdateOutput containing the knowledge update event
            and operation status.

        Important:
            The generated event is not automatically trusted or published.
            Persistent knowledge updates require an external review or curation
            process.
        """
        entity_id = (
            f"{nationality.strip().casefold()}_"
            f"{destination.strip().casefold()}_medical"
        )

        event = KnowledgeUpdateEvent(
            entity_type="visa",
            entity_id=entity_id,
            operation="update",
            payload={
                "nationality": nationality.strip(),
                "destination": destination.strip(),
                "latest_rules": latest_rules.strip(),
                "queued_at": datetime.now(timezone.utc).isoformat(),
            },
            source_id=source_id,
        )

        logging.info(
            "📥 Visa knowledge update event created: %s",
            entity_id,
        )

        # config is intentionally used for logging only. Persistence remains
        # outside the tool so agents cannot directly mutate the knowledge DB.
        logging.debug(
            "Visa review queue configured at %s",
            config.storage.pending_review_file,
        )

        return VisaKnowledgeUpdateOutput(
            status=OperationStatus.SUCCESS,
            event=event,
            message=(
                "Visa knowledge update created for human/data "
                "curation review."
            ),
        )

    return update_visa_knowledge
