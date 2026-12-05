# ai_service/src/agentic/tools/medical_knowledge_base_tool.py
from __future__ import annotations
import json
import time
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
import aiosqlite
from langchain_core.tools import tool
from pydantic import Field
from ..config import AppConfig
from ..logger import logging
from ..models.common import AgenticBaseModel, KnowledgeEntity, OperationStatus, RecordProvenance
from . import kb_retrieval
from ..policies import data_governance, treatment_identity

# The categories advertised to the planners (evidence closure, 2026-12-01). One constant feeds the
# argument schema, the unknown-category feedback and (checked by a test) the tool description.
# 'metadata' is stored in the KB but is internal (medical hubs, currency) and is not advertised.
SUPPORTED_CATEGORIES = ("hospital", "treatment", "doctor", "accommodation", "visa", "airport")


class KnowledgeBaseInput(AgenticBaseModel):
    category: str = Field(
        ...,
        min_length=1,
        description=(f"Knowledge category to search. One of: {', '.join(SUPPORTED_CATEGORIES)}. "
                     "Specialties, places and needs (for example 'orthopedics', 'Kuala Lumpur', "
                     "'wheelchair') belong in the query, not in the category."),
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
    # Engineering completion (2026-12-01): which category and strategy were used.
    requested_category: Optional[str] = None
    category: Optional[str] = None
    available_categories: List[str] = Field(default_factory=list)
    retrieval_strategy: str = kb_retrieval.DEFAULT_STRATEGY
    retrieval_note: Optional[str] = None
    # IC-1 (2026-12-02): treatment records removed because their procedure identity differs from the query's.
    rejected_incompatible: List[str] = Field(default_factory=list)
    # Data governance (2026-12-02): record ids withheld before ranking (prohibited source); a withheld category.
    withheld_by_governance: List[str] = Field(default_factory=list)
    withheld_category: Optional[str] = None
    # Aggregate statistics (2026-12-05): how many aggregate records were removed because this lookup is not an
    # explicit macro-statistics use (a count only: their ids never reach a planner); the purpose the lookup ran under.
    excluded_aggregate: int = 0
    purpose: str = data_governance.PROVIDER_EVIDENCE


# Default retrieval method unchanged (Q7: no method change without approval); only made
# explicit and observable. GOWELL_KB_RETRIEVAL selects a measured alternative (kb_retrieval.py).
TOP_K = 3

# Category normalisation (engineering completion, 2026-12-01). Live runs showed the planner
# asking for 'hospitals' / 'treatments' while the KB stores 'hospital' / 'treatment': the exact
# category filter then matched no rows, whatever the query. Only these deterministic forms are
# accepted: the stored name, its plural with a trailing 's', and the reviewed synonyms below.
# Anything else is reported as an unknown category with the valid list; it is never guessed.
CATEGORY_SYNONYMS: Dict[str, str] = {
    "hotel": "accommodation",
    "hotels": "accommodation",
}


def normalize_category(requested: str, available: List[str]) -> Optional[str]:
    """The stored category the request names, or None when it names none of them."""
    value = " ".join(str(requested or "").split()).casefold()
    if value in available:
        return value
    if value.endswith("s") and value[:-1] in available:
        return value[:-1]
    synonym = CATEGORY_SYNONYMS.get(value)
    return synonym if synonym in available else None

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

AGGREGATE_NOT_ENABLED_MESSAGE = (
    "Aggregate statistics are not available to this component: they are historical jurisdiction-level counts, not "
    "hospital, treatment, price, appointment or availability evidence. No record was searched.")
AGGREGATE_QUERY_REFUSED_MESSAGE = (
    "This query asks about {use}, which aggregate statistics cannot answer (they are historical 2024 public-sector "
    "counts per state, not hospitals, treatments, prices, appointments or current availability). No record was "
    "searched.")
AGGREGATE_RESULTS_NOTE = (
    "These are historical aggregate public-sector statistics (jurisdiction level, as at the stated reporting date). "
    "Do not present them as a hospital, a treatment capability, a price, an appointment or current bed "
    "availability; keep each record's attribution. ")


def create_medical_knowledge_base_tool(config: AppConfig, *, allow_aggregate_statistics: bool = False):
    """
    Create the deterministic medical knowledge retrieval tool.

    ``allow_aggregate_statistics`` (2026-12-05) is False for every runtime component: aggregate records are then never
    returned, in any category. A component that explicitly supports historical jurisdiction-level statistics passes
    True; it may then search AGGREGATE_CATEGORY, and only with a query that passes
    ``data_governance.macro_statistics_query``.

    The factory binds application database configuration to a LangChain
    structured tool responsible for retrieving persisted medical-tourism
    knowledge. It performs deterministic database matching and provenance
    normalization without LLM reasoning, state mutation, or knowledge
    publication.
    """

    db_file = _build_db_path(config)
    # One source of truth for the default (kb_retrieval.DEFAULT_STRATEGY, BM25 since 2026-12-02).
    strategy_setting = getattr(config, "kb_retrieval", kb_retrieval.DEFAULT_STRATEGY)
    if strategy_setting not in kb_retrieval.STRATEGIES:
        logging.warning("[Medical KB] unknown retrieval strategy %r; using %s", strategy_setting,
                        kb_retrieval.DEFAULT_STRATEGY)
        strategy_setting = kb_retrieval.DEFAULT_STRATEGY

    trace_mode = kb_retrieval.trace_mode_from(getattr(config, "kb_trace", kb_retrieval.TRACE_OFF))

    async def _lookup(category: str, query: str) -> KnowledgeBaseOutput:
        """The retrieval itself (the tool below adds opt-in tracing around it)."""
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
                retrieval_strategy=strategy_setting,  # the configured method, even when it failed
            )

        terms = _normalize_terms(query)
        strategy = strategy_setting
        requested_category = category

        try:
            async with aiosqlite.connect(str(db_file)) as db:
                # The table rag_setup.py creates has no conflict_warning column
                # (the value lives in full_json); some older or extended
                # databases add one. Use the column only when it exists, as the
                # fallback after full_json, so both schemas work (Stage 0 DB-1).
                columns = await (await db.execute("PRAGMA table_info(knowledge_entities)")).fetchall()
                conflict_column = ("conflict_warning" if any(col[1] == "conflict_warning" for col in columns)
                                   else "NULL AS conflict_warning")
                available = sorted(str(r[0]) for r in await (await db.execute(
                    "SELECT DISTINCT category FROM knowledge_entities")).fetchall() if r[0] is not None)
                # An empty KB has no categories to compare with: that is "no match", not "unknown".
                resolved = normalize_category(requested_category, available) if available else requested_category
                if resolved is None:
                    logging.warning("⚠️ [Medical KB] Unknown category %r", requested_category)
                    # Advertise the supported categories this KB holds (schema order); a KB with
                    # none of them (e.g. an evaluation corpus) lists what it has.
                    advertised = [c for c in SUPPORTED_CATEGORIES if c in available] or available
                    return KnowledgeBaseOutput(
                        status=OperationStatus.PARTIAL,
                        results=[],
                        message=(f"Unknown category {requested_category!r}: no records were searched. "
                                 f"Use one of: {', '.join(advertised)}. Put specialties, places and needs "
                                 "in the query instead."),
                        total_matches=0,
                        query_terms=terms,
                        requested_category=requested_category,
                        available_categories=advertised,
                        retrieval_strategy=strategy,
                    )
                category = resolved
                purpose = data_governance.PROVIDER_EVIDENCE
                if category == data_governance.AGGREGATE_CATEGORY:
                    allowed, use = data_governance.macro_statistics_query(query)
                    if not (allow_aggregate_statistics and allowed):
                        logging.info("[Medical KB] aggregate statistics refused (enabled=%s, use=%s)",
                                     allow_aggregate_statistics, use)
                        return KnowledgeBaseOutput(
                            status=OperationStatus.PARTIAL,
                            results=[],
                            message=(AGGREGATE_NOT_ENABLED_MESSAGE if not allow_aggregate_statistics else
                                     AGGREGATE_QUERY_REFUSED_MESSAGE.format(use=str(use).replace("_", " "))),
                            total_matches=0,
                            query_terms=terms,
                            requested_category=requested_category,
                            category=category,
                            retrieval_strategy=strategy,
                        )
                    purpose = data_governance.MACRO_STATISTICS
                if data_governance.withheld_category(category):
                    # Data governance (R-3): the whole category is withheld; no record is read or returned.
                    logging.info("[Medical KB] category=%r withheld by data governance", category)
                    return KnowledgeBaseOutput(
                        status=OperationStatus.PARTIAL,
                        results=[],
                        message=data_governance.WITHHELD_CATEGORY_MESSAGE,
                        total_matches=0,
                        query_terms=terms,
                        requested_category=requested_category,
                        category=category,
                        retrieval_strategy=strategy,
                        withheld_category=data_governance.withheld_category(category),
                    )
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
            pool: List[tuple[KnowledgeEntity, Dict[str, Any]]] = []
            unsupported_by_id: Dict[str, List[str]] = {}
            aggregate_by_id: Dict[str, tuple] = {}
            withheld: List[str] = []
            excluded_aggregate: List[str] = []

            for (entity_id,row_category,name,full_json,last_updated,conflict_warning) in rows:
                try:
                    payload = json.loads(full_json)
                except (TypeError, json.JSONDecodeError):
                    logging.warning(
                        "⚠️ [Medical KB] Invalid JSON for entity=%s",
                        entity_id,
                    )
                    continue

                record_id = str(payload.get("entity_id", entity_id))
                reason = data_governance.exclusion_reason(row_category, record_id, payload.get("name", name),
                                                          data_governance.provenance_of(payload), purpose)
                if reason == data_governance.AGGREGATE_NOT_PROVIDER_EVIDENCE:
                    # Aggregate statistics (2026-12-05): never a hospital, treatment, price, appointment or
                    # availability candidate, whatever its approval; removed before matching or ranking.
                    excluded_aggregate.append(record_id)
                    continue
                if reason:
                    # Data governance (R-2; record-level eligibility 2026-12-04): removed before matching or ranking;
                    # never a candidate in any strategy.
                    withheld.append(record_id)
                    continue
                aggregate_ctx = (data_governance.aggregate_context(data_governance.provenance_of(payload))
                                 if purpose == data_governance.MACRO_STATISTICS else None)

                entity_data = payload.get("data", {})
                if not isinstance(entity_data, dict):
                    entity_data = {"value": entity_data}
                # Data governance: text in an allowed record that names a prohibited provider (e.g. a hotel's
                # "nearby landmark") is replaced before matching, ranking and output; the stored record is unchanged.
                entity_data, redacted = data_governance.redact(entity_data)
                if redacted:
                    logging.info("[Medical KB] data governance redacted %d value(s) in %s", redacted, record_id)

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
                if aggregate_ctx is not None:
                    aggregate_by_id[record_id] = (aggregate_ctx, data_governance.aggregate_statistic_summary(
                        entity_data, data_governance.provenance_of(payload)))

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
                    "conflict_warning": data_governance.redact(payload.get("conflict_warning") or conflict_warning)[0],
                    "provenance": provenance,
                }

                entity = KnowledgeEntity(**entity_payload)

                if strategy != kb_retrieval.KEYWORD:
                    pool.append((entity, entity_data))
                elif not terms or matched == len(terms):
                    candidates.append((matched, _name_relevance(terms, entity.name), entity, entity_data))

            note = None
            if strategy == kb_retrieval.KEYWORD:
                # Deterministic relevance ordering, strongest match first. H-2: ties
                # by name relevance, then name ascending (was reverse-alphabetical).
                candidates.sort(key=_rank_key)
                total = len(candidates)
            else:
                # Ranked strategies index the same records (name + data values) and
                # return only record ids from this category.
                by_id = {e.entity_id: (e, d) for e, d in pool}
                docs = [(e.entity_id, f"{e.name} {kb_retrieval.flatten(d)}") for e, d in pool]
                ranking, strategy, note = kb_retrieval.rank(strategy, docs, " ".join(terms) or query,
                                                            depth=max(TOP_K, kb_retrieval.DEPTH))
                if note:
                    logging.warning("⚠️ [Medical KB] %s", note)
                candidates = [(0, 0, by_id[eid][0], by_id[eid][1]) for eid, _ in ranking if eid in by_id]
                total = len(candidates)
            # IC-1 (2026-12-02): a treatment record whose procedure identity differs from the one asked for
            # (e.g. a knee record for a hip query, which ranked strategies return on a shared word) is removed
            # before the top-K cut and is never reported as a match. Undetermined records are kept.
            rejected: List[str] = []
            if category == "treatment":
                kept = []
                for cand in candidates:
                    if treatment_identity.compare(query, cand[2].name).outcome == treatment_identity.INCOMPATIBLE:
                        rejected.append(cand[2].entity_id)
                    else:
                        kept.append(cand)
                if rejected:
                    logging.info("[Medical KB] IC-1 removed %d incompatible treatment record(s): %s",
                                 len(rejected), rejected)
                candidates = kept
                total = len(candidates)
            # Data governance (2026-12-04): a hospital query that names an excluded provider gets no records, so no
            # other provider is substituted for it.
            provider_excluded = category == "hospital" and data_governance.names_excluded_provider(query)
            if provider_excluded:
                candidates, total = [], 0
            candidates = candidates[:TOP_K]
            logging.info("[Medical KB] category=%r strategy=%s: %d match(es), returning top %d",
                         category, strategy, total, len(candidates))

            if withheld:
                logging.info("[Medical KB] data governance withheld %d record(s): %s", len(withheld), withheld)
            if excluded_aggregate:
                logging.info("[Medical KB] %d aggregate statistics record(s) not used as provider evidence",
                             len(excluded_aggregate))
            withheld_note = (" " + data_governance.EXCLUDED_PROVIDER_QUERY_MESSAGE if provider_excluded else "") + (
                (" " + data_governance.EXCLUDED_RECORDS_NOTE.format(n=len(withheld))) if withheld else "")
            rejected_note = withheld_note + (
                f" {len(rejected)} treatment record(s) were left out because they are a different procedure "
                f"from {query!r} ({', '.join(rejected)}); do not offer them as that treatment."
                if rejected else "")
            if not candidates:
                logging.warning("⚠️ [Medical KB] No exact entity match")
                return KnowledgeBaseOutput(
                    status=OperationStatus.PARTIAL,
                    results=[],
                    message=(
                        f"No matching knowledge entities found for: {query}. "
                        "Do not invent the missing details; say they were not found."
                        + rejected_note
                    ),
                    total_matches=0,
                    rejected_incompatible=rejected,
                    withheld_by_governance=withheld,
                    excluded_aggregate=len(excluded_aggregate),
                    purpose=purpose,
                    query_terms=terms,
                    requested_category=requested_category,
                    category=category,
                    retrieval_strategy=strategy,
                    retrieval_note=note,
                )

            result_dicts: List[Dict[str, Any]] = []
            # BM25 default (2026-12-02): a ranked lookup is resolved only when at least one returned record contains
            # every query word. Otherwise the requested name, place or need may not be in the KB (e.g. a hospital the
            # KB does not hold): the status is PARTIAL (unresolved), never SUCCESS, and the message says so.
            full_match = strategy == kb_retrieval.KEYWORD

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
                if entity.entity_id in aggregate_by_id:
                    # Permitted aggregate use: source, licence attribution, year and reporting basis travel with it.
                    ctx, summary = aggregate_by_id[entity.entity_id]
                    result["_aggregate_context"] = ctx
                    result["_summary"] = summary
                if strategy != kb_retrieval.KEYWORD:
                    # IC-1: a ranked result is a candidate; say how much of the query it actually contains.
                    text = f"{entity.name} {kb_retrieval.flatten(entity_data)}".casefold()
                    found = sum(1 for t in terms if t in text)
                    result["_query_terms_found"] = f"{found} of {len(terms)}"
                    full_match = full_match or (bool(terms) and found == len(terms))

                result_dicts.append(result)

            unresolved_note = ("" if full_match else
                               f"No record contains every query word ({', '.join(terms)}): the requested name, place "
                               "or need may not be in the knowledge base. These are only related records; do not "
                               "present any of them as the requested one. ")
            return KnowledgeBaseOutput(
                status=OperationStatus.SUCCESS if full_match else OperationStatus.PARTIAL,
                results=result_dicts,
                matched_entities=[entity for _, _, entity, _ in candidates],
                message=(AGGREGATE_RESULTS_NOTE if purpose == data_governance.MACRO_STATISTICS else "")
                + unresolved_note + (
                    (f"Retrieved {len(candidates)} matching "
                     "knowledge entities."
                     if strategy == kb_retrieval.KEYWORD else
                     # IC-1: ranked strategies return candidates, not confirmed matches.
                     f"Retrieved {len(candidates)} ranked candidate(s) ({strategy}); none is a confirmed match. "
                     "Each shares words with, or resembles, the query. Use a record only if it is the treatment, "
                     "place or need that was asked for; _query_terms_found shows how much of the query it contains.")
                    + (f" {total - len(candidates)} more matched but are not shown (top {TOP_K} only); "
                       "do not treat this list as complete." if total > len(candidates) else "")
                    + rejected_note
                ),
                rejected_incompatible=rejected,
                withheld_by_governance=withheld,
                excluded_aggregate=len(excluded_aggregate),
                purpose=purpose,
                total_matches=total,
                top_k=TOP_K,
                truncated=total > len(candidates),
                query_terms=terms,
                requested_category=requested_category,
                category=category,
                retrieval_strategy=strategy,
                retrieval_note=note,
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
                retrieval_strategy=strategy_setting,  # the configured method, even when it failed
            )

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
            category: Knowledge category to search. One of: hospital, treatment, doctor, accommodation, visa, airport.
                Specialties, places and needs belong in the query. Unknown categories are rejected.
            query: Search terms used to identify relevant knowledge entities.

        Returns:
            A KnowledgeBaseOutput containing matching knowledge entities,
            normalized result data, provenance metadata, and conflict warnings.

        Important:
            An empty result means that no matching persisted evidence was found.
            It must not be interpreted as proof that the requested entity does
            not exist in the real world.
        """
        started = time.perf_counter()
        out = await _lookup(category, query)
        if trace_mode != kb_retrieval.TRACE_OFF:
            kb_retrieval.emit_trace(trace_mode, requested_category=category, configured_strategy=strategy_setting,
                                    query_terms=_normalize_terms(query), output=out,
                                    latency_ms=(time.perf_counter() - started) * 1000)
        return out

    return medical_knowledge_base
