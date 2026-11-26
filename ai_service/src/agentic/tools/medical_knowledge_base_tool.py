# ai_service/src/agentic/tools/medical_knowledge_base_tool.py
from __future__ import annotations
import json
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
import aiosqlite
from langchain_core.tools import tool
from pydantic import Field
from ..config import AppConfig
from ..logger import logging
from ..models.common import AgenticBaseModel, KnowledgeEntity, OperationStatus, RecordProvenance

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
    # WS-B observability: how many entities matched before the top-K cut, and K.
    # truncated=True means matches exist that the planner did not see.
    total_matches: Optional[int] = None
    top_k: int = 3
    truncated: bool = False
    # H-2: the terms actually searched for, after the reviewed alias step.
    query_terms: List[str] = Field(default_factory=list)


# Unchanged retrieval method (Q7: no method change without approval); only made
# explicit and observable.
TOP_K = 3

def _build_db_path(config: AppConfig) -> Path:
    return config.storage.db_dir / "medical_knowledge.db"

# Record dates (GAP-KB-1). The only date a record has is the one stored with it
# when it was curated: not a verification date and not proof the data is current.
# rag_setup.process_item stores the load time (datetime.now()) for these
# categories, so their stored value says nothing about the record.
LOAD_TIME_CATEGORIES = frozenset({"airport", "metadata"})
DATE_RECORDED = "recorded_unverified"
DATE_UNKNOWN = "unknown"
DATE_NOTE_RECORDED = ("Seed record date, not a verification date: it does not show that "
                      "this information is current.")
DATE_NOTE_UNKNOWN = "No record date is known for this entry; do not treat it as current."


def record_date(category: str, stored: Any) -> Optional[date]:
    """The calendar date stored with a record, or None when it is unknown."""
    if category in LOAD_TIME_CATEGORIES or not isinstance(stored, str) or not stored.strip():
        return None
    try:
        return date.fromisoformat(stored.strip()[:10])
    except ValueError:
        return None


def stored_timestamp(category: str, stored: Any) -> Optional[datetime]:
    """The provenance timestamp stored with a record, or None (never the lookup time)."""
    if category in LOAD_TIME_CATEGORIES or not isinstance(stored, str) or not stored.strip():
        return None
    try:
        return datetime.fromisoformat(stored.strip().replace("Z", "+00:00"))
    except ValueError:
        return None


# Record verification status (DATA-06). Read as stored, never upgraded: a record
# that states none is "unknown"; mock data with no status is "synthetic".
VERIFICATION_STATUSES = frozenset({"verified", "recorded_unverified", "unknown", "synthetic"})
STATUS_NOTES = {
    "verified": "Verified as recorded in the knowledge base.",
    "recorded_unverified": ("Recorded from a named source but not verified; confirm with the provider "
                            "before presenting it as fact."),
    "unknown": "Source not known; do not present this record's details as verified or current.",
    "synthetic": "Synthetic demonstration data; not a real-world provider record.",
}


def verification_status(provenance: Any) -> str:
    """The stored verification status of a record's provenance dict, or 'unknown'."""
    if not isinstance(provenance, dict):
        return "unknown"
    status = provenance.get("verification_status")
    if isinstance(status, str) and status in VERIFICATION_STATUSES:
        return status
    return "synthetic" if provenance.get("is_mock_data") is True else "unknown"


def _score(value: Any) -> Optional[float]:
    """A stored 0-1 score, or None when it is missing or unusable (never a default 1.0)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if 0.0 <= value <= 1.0 else None


def _split_terms(query: str) -> List[str]:
    return [
        token.strip().casefold()
        for token in query.split()
        if token.strip()
    ]


# H-2 (owner-approved 2026-11-25): a small, reviewed, query-side terminology
# alias. The stored KB records are never changed. Each entry maps one clinical
# term to the word the KB records use; matching stays strict AND afterwards, so
# the body part must still match (a hip query never reaches a knee record).
# Add an entry only after review, with a regression case in kb_lookup_cases.json.
QUERY_ALIASES: Dict[str, str] = {
    "arthroplasty": "replacement",     # e.g. "Total Knee Arthroplasty" ~ "Knee Replacement Surgery"
}
# Modifier words dropped only when an alias fired in the same query ("total
# knee arthroplasty"): on their own they never widen a query.
ALIAS_MODIFIERS = frozenset({"total"})


def _normalize_terms(query: str) -> List[str]:
    """The query's terms after the reviewed alias step (H-2).

    Without an alias term the terms are returned unchanged. With one, the alias
    is applied and alias modifiers are dropped; a normalisation that would leave
    no term keeps the original terms (an empty term list would match everything).
    """
    terms = _split_terms(query)
    if not any(term in QUERY_ALIASES for term in terms):
        return terms
    normalized = [QUERY_ALIASES.get(term, term) for term in terms if term not in ALIAS_MODIFIERS]
    return normalized or terms


def _name_relevance(terms: List[str], name: str) -> int:
    """How many query terms appear in the entity's own name (H-2 tie-break)."""
    folded = (name or "").casefold()
    return sum(1 for term in terms if term in folded)


def _rank_key(candidate) -> tuple:
    """Deterministic order (H-2): more matched terms, then more terms in the name,
    then name ascending, then entity id (identical names stay stable)."""
    matched, relevance, entity, _ = candidate
    return (-matched, -relevance, entity.name.casefold(), entity.entity_id)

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
            "🔍 [Medical KB] category=%r db=%s",
            category,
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
                # The table rag_setup.py creates has no conflict_warning column
                # (the value lives in full_json); some older or extended
                # databases add one. Use the column only when it exists, as the
                # fallback after full_json, so both schemas work (Stage 0 DB-1).
                columns = await (await db.execute("PRAGMA table_info(knowledge_entities)")).fetchall()
                conflict_column = ("conflict_warning" if any(col[1] == "conflict_warning" for col in columns)
                                   else "NULL AS conflict_warning")
                # Read only the fields needed for deterministic retrieval
                cursor = await db.execute(
                    f"""
                    SELECT entity_id, category, name, full_json,
                        last_updated, {conflict_column}
                    FROM knowledge_entities
                    WHERE category = ?
                    """,
                    (category,),
                )
                rows = await cursor.fetchall()

            candidates: List[tuple[int, int, KnowledgeEntity, Dict[str, Any]]] = []
            unsupported_by_id: Dict[str, List[str]] = {}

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
                provenance = RecordProvenance(
                    source=provenance_data.get("source","Medical Knowledge Base"),
                    source_url=provenance_data.get("source_url"),
                    timestamp=stored_timestamp(str(row_category or ""), provenance_data.get("timestamp")),
                    confidence_score=_score(provenance_data.get("confidence_score")),
                    is_mock_data=bool(provenance_data.get("is_mock_data", False)),
                    authority_score=_score(provenance_data.get("authority_score")),
                    verification_status=verification_status(provenance_data),
                )
                claims = payload.get("claims") if isinstance(payload.get("claims"), dict) else {}
                unsupported = [f for f in claims.get("unsupported_fields") or [] if isinstance(f, str)]
                unsupported_by_id[str(payload.get("entity_id", entity_id))] = unsupported

                # The stored record date (column, then full_json); unknown stays None.
                stored_date = record_date(str(row_category or ""),
                                          last_updated if last_updated else payload.get("last_updated"))
                entity_payload = {
                    "last_updated": (datetime(stored_date.year, stored_date.month, stored_date.day,
                                              tzinfo=timezone.utc) if stored_date else None),
                    "entity_id": str(payload.get("entity_id", entity_id)),
                    "category": str(payload.get("category", row_category)),
                    "name": str(payload.get("name", name or "Unknown")),
                    "data": entity_data,
                    "conflict_warning": (payload.get("conflict_warning") or conflict_warning),
                    "provenance": provenance,
                }

                entity = KnowledgeEntity(**entity_payload)

                if not terms or matched == len(terms):
                    candidates.append((matched, _name_relevance(terms, entity.name), entity, entity_data))

            # Deterministic relevance ordering, strongest match first. H-2: ties
            # by name relevance, then name ascending (was reverse-alphabetical).
            candidates.sort(key=_rank_key)
            total = len(candidates)
            candidates = candidates[:TOP_K]
            logging.info("[Medical KB] %d match(es), returning top %d", total, len(candidates))

            if not candidates:
                logging.warning("⚠️ [Medical KB] No exact entity match")
                return KnowledgeBaseOutput(
                    status=OperationStatus.PARTIAL,
                    results=[],
                    message=(
                        f"No matching knowledge entities found for: {query}"
                    ),
                    total_matches=0,
                    query_terms=terms,
                )

            result_dicts: List[Dict[str, Any]] = []

            for _, _, entity, entity_data in candidates:
                result = dict(entity_data)
                result["_entity_id"] = entity.entity_id
                result["_entity_name"] = entity.name
                result["_category"] = entity.category
                known = entity.last_updated is not None
                result["_last_updated"] = entity.last_updated.date().isoformat() if known else None
                result["_date_status"] = DATE_RECORDED if known else DATE_UNKNOWN
                result["_date_note"] = DATE_NOTE_RECORDED if known else DATE_NOTE_UNKNOWN
                status = entity.provenance.verification_status
                result["_verification_status"] = status
                result["_verification_note"] = STATUS_NOTES[status]
                result["_unsupported_fields"] = unsupported_by_id.get(entity.entity_id, [])
                result["provenance"] = entity.provenance.model_dump(mode="json")

                if entity.conflict_warning:
                    result["_ATTENTION_CONFLICT"] = entity.conflict_warning

                result_dicts.append(result)

            return KnowledgeBaseOutput(
                status=OperationStatus.SUCCESS,
                results=result_dicts,
                matched_entities=[entity for _, _, entity, _ in candidates],
                message=(
                    f"Retrieved {len(candidates)} matching "
                    "knowledge entities."
                    + (f" {total - len(candidates)} more matched but are not shown (top {TOP_K} only); "
                       "do not treat this list as complete." if total > len(candidates) else "")
                ),
                total_matches=total,
                top_k=TOP_K,
                truncated=total > len(candidates),
                query_terms=terms,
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
