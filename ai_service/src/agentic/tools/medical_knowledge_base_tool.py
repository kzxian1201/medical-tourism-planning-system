# ai_service/src/agentic/tools/medical_knowledge_base_tool.py
from __future__ import annotations
import json
from pathlib import Path
from typing import Any, Dict, List, Optional
import aiosqlite
from langchain_core.tools import tool
from pydantic import Field
from ..config import AppConfig
from ..logger import logging
from ..models.common import AgenticBaseModel, DataProvenance, KnowledgeEntity, OperationStatus

class KnowledgeBaseInput(AgenticBaseModel):
    category: str = Field(
        ...,
        min_length=1,
        description="Medical knowledge category to search.",
    )
    query: str = Field(
        ...,
        min_length=1,
        description="Terms used to find matching knowledge entities.",
    )

class KnowledgeBaseOutput(AgenticBaseModel):
    status: OperationStatus = OperationStatus.SUCCESS
    results: List[Dict[str, Any]] = Field(default_factory=list)
    message: str = "Knowledge retrieval completed."
    error: Optional[str] = None
    matched_entities: List[KnowledgeEntity] = Field(default_factory=list)

def _build_db_path(config: AppConfig) -> Path:
    return config.storage.db_dir / "medical_knowledge.db"

def _normalize_terms(query: str) -> List[str]:
    return [
        token.strip().casefold()
        for token in query.split()
        if token.strip()
    ]

def create_medical_knowledge_base_tool(config: AppConfig):
    """
    Create the deterministic medical knowledge retrieval tool.

    The factory binds application database configuration to a LangChain
    structured tool responsible for retrieving persisted medical-tourism
    knowledge. It performs deterministic database matching and provenance
    normalization without LLM reasoning, state mutation, or knowledge
    publication.
    """

    db_file = _build_db_path(config)

    @tool(
        "medical_knowledge_base",
        args_schema=KnowledgeBaseInput,
    )
    async def medical_knowledge_base(category: str,query: str) -> KnowledgeBaseOutput:
        """
        Retrieve persisted medical tourism knowledge using deterministic
        database matching.

        The tool searches the local medical knowledge database by category and
        query terms and returns matching knowledge entities together with
        provenance and conflict information.

        It is a retrieval-only tool. It does not perform LLM reasoning,
        diagnose patients, invent missing information, mutate AgentState, or
        modify the knowledge database.

        Args:
            category: Medical knowledge category to search.
            query: Search terms used to identify relevant knowledge entities.

        Returns:
            A KnowledgeBaseOutput containing matching knowledge entities,
            normalized result data, provenance metadata, and conflict warnings.

        Important:
            An empty result means that no matching persisted evidence was found.
            It must not be interpreted as proof that the requested entity does
            not exist in the real world.
        """
        logging.info(
            "🔍 [Medical KB] category=%r query=%r db=%s",
            category,
            query,
            db_file,
        )

        if not db_file.exists():
            message = f"Knowledge database not found: {db_file}"
            logging.error("❌ %s", message)
            return KnowledgeBaseOutput(
                status=OperationStatus.FAILED,
                results=[],
                message="Knowledge retrieval failed.",
                error=message,
            )

        terms = _normalize_terms(query)

        try:
            async with aiosqlite.connect(str(db_file)) as db:
                # Read only the fields needed for deterministic retrieval
                cursor = await db.execute(
                    """
                    SELECT entity_id, category, name, full_json,
                        last_updated, conflict_warning
                    FROM knowledge_entities
                    WHERE category = ?
                    """,
                    (category,),
                )
                rows = await cursor.fetchall()

            candidates: List[tuple[int, KnowledgeEntity, Dict[str, Any]]] = []

            for (entity_id,row_category,name,full_json,last_updated,conflict_warning) in rows:
                try:
                    payload = json.loads(full_json)
                except (TypeError, json.JSONDecodeError):
                    logging.warning(
                        "⚠️ [Medical KB] Invalid JSON for entity=%s",
                        entity_id,
                    )
                    continue

                entity_data = payload.get("data", {})
                if not isinstance(entity_data, dict):
                    entity_data = {"value": entity_data}

                searchable = " ".join([str(name or ""),str(entity_data),str(payload.get("entity_id", "")),]).casefold()

                matched = sum(1 for term in terms if term in searchable)

                provenance_data = payload.get("provenance") or {}
                provenance = DataProvenance(
                    source=provenance_data.get("source","Medical Knowledge Base"),
                    source_url=provenance_data.get("source_url"),
                    confidence_score=float(provenance_data.get("confidence_score", 1.0)),
                    is_mock_data=bool(provenance_data.get("is_mock_data", False)),
                    authority_score=float(provenance_data.get("authority_score", 1.0)),
                )

                # Preserve DB timestamp if it is valid; otherwise use model default
                entity_payload = {
                    "entity_id": str(payload.get("entity_id", entity_id)),
                    "category": str(payload.get("category", row_category)),
                    "name": str(payload.get("name", name or "Unknown")),
                    "data": entity_data,
                    "conflict_warning": (payload.get("conflict_warning") or conflict_warning),
                    "provenance": provenance,
                }

                entity = KnowledgeEntity(**entity_payload)

                if not terms or matched == len(terms):
                    candidates.append((matched, entity, entity_data))

            # Deterministic relevance ordering: strongest match first
            candidates.sort(key=lambda item: (item[0], item[1].name.casefold()),reverse=True)
            candidates = candidates[:3]

            if not candidates:
                logging.warning(
                    "⚠️ [Medical KB] No exact entity match for %r",
                    query,
                )
                return KnowledgeBaseOutput(
                    status=OperationStatus.PARTIAL,
                    results=[],
                    message=(
                        f"No matching knowledge entities found for: {query}"
                    ),
                )

            result_dicts: List[Dict[str, Any]] = []

            for _, entity, entity_data in candidates:
                result = dict(entity_data)
                result["_entity_id"] = entity.entity_id
                result["_entity_name"] = entity.name
                result["_category"] = entity.category
                result["_last_updated"] = entity.last_updated.isoformat()
                result["provenance"] = entity.provenance.model_dump(mode="json")

                if entity.conflict_warning:
                    result["_ATTENTION_CONFLICT"] = entity.conflict_warning

                result_dicts.append(result)

            return KnowledgeBaseOutput(
                status=OperationStatus.SUCCESS,
                results=result_dicts,
                matched_entities=[entity for _, entity, _ in candidates],
                message=(
                    f"Retrieved {len(candidates)} matching "
                    "knowledge entities."
                ),
            )

        except Exception as exc:
            logging.error(
                "❌ [Medical KB] Retrieval error: %s",
                exc,
                exc_info=True,
            )
            return KnowledgeBaseOutput(
                status=OperationStatus.FAILED,
                results=[],
                message="Knowledge retrieval failed.",
                error=str(exc),
            )

    return medical_knowledge_base
