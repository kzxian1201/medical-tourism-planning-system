# ai_service/src/agentic/graph/state.py
from __future__ import annotations
from operator import add
from typing import Annotated, Any, Dict, List, Optional
from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages
from typing_extensions import TypedDict
from ..models import EvidenceCollection, FinalProposal, KnowledgeUpdateEvent, PlanningRequirements, UserProfile, UserProfilePatch, WorkflowContext
from ..models.budget import FinancialSummary
from ..models.profile import travellers_from_companions
from ..models.logistics import TravelLogisticsOutput
from ..models.medical import MedicalPlanOption
from ..models.travel import AccommodationOption, FlightOptionSummary, TravelArrangementOutput
from ..models.verification import PolicySeverity, VerificationVerdict
from ..models.retry import RetryRecord

# Evidence Reducer
def merge_evidence(old_evidence: Optional[EvidenceCollection], new_evidence: Optional[EvidenceCollection]) -> EvidenceCollection:
    """
    Deterministically merge evidence collections by evidence_id.

    Rules:
        - None update -> preserve existing evidence
        - No existing evidence -> accept new evidence
        - Same evidence_id -> newest state wins
        - Different evidence_id -> append
    """

    if new_evidence is None:
        return old_evidence or EvidenceCollection()

    if old_evidence is None:
        return new_evidence

    merged = {item.evidence_id: item for item in old_evidence.items}

    for item in new_evidence.items:
        merged[item.evidence_id] = item

    return EvidenceCollection(items=list(merged.values()))

# Policy Result Reducer
class PolicyEvaluation(TypedDict, total=False):
    """
    Structured deterministic policy evaluation stored in AgentState.
    This is NOT an LLM reasoning trace.

    One record represents one policy/rule evaluation:
        policy
          ↓
        rule
          ↓
        status
          ↓
        severity
          ↓
        message

    `phase`, `policy_name`, and `rule` together define the
    deterministic identity of a policy evaluation.
    """
    policy_name: str
    rule: str

    # Canonical phase identity field. This is the single source of
    # truth for phase; it is NOT duplicated inside `metadata`.
    phase: str

    # Human-readable normalized status.
    status: str

    # Whether the individual policy/rule passed.
    passed: bool

    # Original policy severity when a violation exists.
    severity: Optional[str]

    message: str
    field: Optional[str]

    # Canonical workflow-control signals.
    retryable: bool
    human_review_required: bool

    # Additional deterministic metadata.
    metadata: Dict[str, Any]

def merge_policy_results(old_results: Optional[List[PolicyEvaluation]],new_results: Optional[List[PolicyEvaluation]]) -> List[PolicyEvaluation]:
    """
    Deterministically merge policy evaluation results.

    Evaluation identity is:
        (phase, policy_name, rule)

    This prevents repeated evaluation of the same policy/rule
    within the same workflow phase from creating duplicates,
    while allowing the same policy to be evaluated legitimately
    in another phase.

    Newer records replace older records with the same identity.
    """

    if not new_results:
        return old_results or []

    if not old_results:
        return list(new_results)

    merged: Dict[tuple[str, str, str],PolicyEvaluation] = {}

    for result in old_results:
        metadata = result.get("metadata", {}) or {}
        phase = str(result.get("phase", metadata.get("phase", "unknown")))
        policy_name = str(result.get("policy_name",""))
        rule = str(result.get("rule",""))
        merged[(phase, policy_name, rule)] = result

    for result in new_results:
        metadata = result.get("metadata", {}) or {}
        phase = str(result.get("phase", metadata.get("phase", "unknown")))
        policy_name = str(result.get("policy_name",""))
        rule = str(result.get("rule",""))
        merged[(phase, policy_name, rule)] = result

    return list(merged.values())

def merge_policy_evaluations(old_evaluations: Optional[List[PolicyEvaluation]],new_evaluations: Optional[List[PolicyEvaluation]]) -> List[PolicyEvaluation]:
    """
    Explicit alias reducer for policy evaluations.

    Kept separate so the AgentState contract can evolve
    independently later if required.
    """
    return merge_policy_results(old_evaluations, new_evaluations)

# Workflow Error Reducer
class WorkflowError(TypedDict, total=False):
    """
    Compact structured workflow error.
    Raw tracebacks must NOT be placed in AgentState.
    """
    code: str
    source: str
    message: str
    severity: PolicySeverity
    retryable: bool
    attempt: int
    metadata: Dict[str, Any]

def merge_workflow_errors(old_errors: Optional[List[WorkflowError]], new_errors: Optional[List[WorkflowError]]) -> List[WorkflowError]:
    """
    Append workflow errors while preventing accidental loss
    of previously recorded errors.
    """
    existing = old_errors or []

    if not new_errors:
        return list(existing)

    return [*existing,*new_errors]

# Audit Reducer
class AuditEvent(TypedDict, total=False):
    """
    Structured audit observation.

    This is intentionally not a chain-of-thought representation.
    It records observable workflow events only.
    """
    event_type: str
    source: str
    message: str
    metadata: Dict[str, Any]

def merge_audit_events(old_events: Optional[List[AuditEvent]], new_events: Optional[List[AuditEvent]]) -> List[AuditEvent]:
    """
    Append structured audit events.

    Audit events are immutable workflow observations.
    They are not business-state reducers.
    """
    existing = old_events or []

    if not new_events:
        return list(existing)

    return [*existing, *new_events]


def merge_currency_evidence(old: Optional[Dict[str, Any]], new: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Each department replaces only its own part of the record (E-2.1)."""
    merged = dict(old or {})
    merged.update(new or {})
    return merged

# ============================================================
# User Profile Reducer
_LEGACY_PROFILE_KEYS = {
    # Identity
    "user_id",
    "session_id",
    "thread_id",
    "name",
    "nationality",
    "age",
    "is_new_user",

    # Flat preferences
    "dietary_needs",
    "accessibility_needs",
    "medical_allergies",
    "preferred_airlines",
    "preferred_hotel_tier",
    "preferred_language",
    "travel_class_preference",
    "leisure_interests",

    # Legacy trip camelCase
    "originCity",
    "destinationCountry",
    "medicalDestinationCity",
    "medicalPurpose",
    "estimatedBudget",
    "departureDate",
    "returnDate",
    "treatmentDate",
    "travelDateFlexibility",
    "treatmentUrgency",
    "accompanyingGuests",
    "accompanyingGuestsCount",
    "accompanying_guests",
    "numGuests",

    # Legacy trip snake_case
    "origin_city",
    "destination_country",
    "medical_destination_city",
    "medical_purpose",
    "estimated_budget_usd",
    "departure_date",
    "return_date",
    "treatment_date",
    "travel_date_flexibility",
    "treatment_urgency",
    "num_guests",

    # Legacy nested preference aliases
    "dietary",
    "mobility_needs",
    "allergies",
    "airline_alliance",
    "hotel_tier",
    "preferred_medical_language",
    "leisure_activities_interest",

    # Other
    "medical_history",
    "past_trips",
    "planner_feedback",
}

_STRUCTURED_PROFILE_KEYS = {"preferences","current_trip",}

_CAMEL_TO_SNAKE = {
    "originCity": "origin_city",
    "destinationCountry": "destination_country",
    "medicalDestinationCity": "medical_destination_city",
    "medicalPurpose": "medical_purpose",
    "estimatedBudget": "estimated_budget_usd",
    "departureDate": "departure_date",
    "returnDate": "return_date",
    "treatmentDate": "treatment_date",
    "travelDateFlexibility": "travel_date_flexibility",
    "treatmentUrgency": "treatment_urgency",
    "numGuests": "num_guests",
}

# These carry a companion count, not a party size.
_COMPANION_KEYS = {"accompanyingGuests", "accompanying_guests", "accompanyingGuestsCount"}

# The user's recovery evidence (S6-B1). Only the new-plan request sets these;
# a legacy dict merged onto an existing profile cannot change or clear them.
_PROTECTED_TRIP_DATES = ("departure_date", "return_date", "treatment_date")

# User-entered trip fields agents may read but never change (owner decision
# 2026-11-13). TripPatch has no such field, and a legacy dict merged onto an
# existing profile cannot change or clear it. Only the new-plan request (a full
# UserProfile built from the user's profile) sets it.
# The destination fields follow the same rule (owner principle "User Intent
# Sovereignty", 2026-11-14): an agent suggestion never replaces the user's
# destination. This does not make them trusted: they still have no confirmed
# provenance and stay out of the verifier input (_VERIFIER_TRIP_FIELDS).
_PROTECTED_USER_TRIP_FIELDS = ("origin_city", "destination_country", "medical_destination_city")

def _is_legacy_profile_dict(data: dict[str, Any]) -> bool:
    """
    Detect legacy flat profile payloads before validation.
    """
    keys = set(data.keys())
    return bool(keys & _LEGACY_PROFILE_KEYS)

def _normalize_legacy_patch(data: dict[str, Any]) -> dict[str, Any]:
    """
    Normalize legacy flat/camelCase profile data.

    The caller's dictionary is never mutated.
    """
    normalized: dict[str, Any] = {}

    for key, value in data.items():
        if key in _COMPANION_KEYS:
            normalized.setdefault("num_guests", travellers_from_companions(value))
            continue
        normalized_key = _CAMEL_TO_SNAKE.get(key,key)
        normalized[normalized_key] = value

    return normalized

def _apply_structured_patch(old_profile: UserProfile, patch: UserProfilePatch) -> UserProfile:
    """
    Apply a structured UserProfilePatch deterministically.
    """
    profile_data = old_profile.model_dump(mode="python")

    # Preferences
    if patch.preferences is not None:
        current_preferences = (old_profile.preferences.model_dump(mode="python"))
        preference_patch = (patch.preferences.model_dump(mode="python",exclude_unset=True,exclude_none=True,))
        current_preferences.update(preference_patch)
        profile_data["preferences"] = (current_preferences)

    # Current Trip
    if patch.current_trip is not None:
        current_trip = (old_profile.current_trip.model_dump(mode="python") if old_profile.current_trip else {})
        trip_patch = (patch.current_trip.model_dump(mode="python",exclude_unset=True,exclude_none=True))
        current_trip.update(trip_patch)
        profile_data["current_trip"] = (current_trip)

    # Other explicit top-level fields
    patch_data = patch.model_dump(mode="python",exclude_unset=True)

    for key, value in patch_data.items():
        if key in {"preferences","current_trip"}:
            continue

        profile_data[key] = value

    return UserProfile.model_validate(profile_data)

def merge_user_profile(old_profile: Optional[UserProfile],patch: Optional[Any],) -> Optional[UserProfile]:
    """
    Deterministic UserProfile reducer.

    Supported inputs:
        None -> keep existing profile
        UserProfile -> explicit replacement
        UserProfilePatch -> partial structured update
        legacy dict -> compatibility conversion + merge

    This reducer is the ONLY place where legacy profile payloads
    are allowed to enter the new AgentState contract.
    """
    if patch is None:
        return old_profile

    # Full replacement
    if isinstance(patch, UserProfile):
        return patch

    # Dictionary payload
    if isinstance(patch, dict):
        keys = set(patch.keys())
        has_legacy = bool(keys & _LEGACY_PROFILE_KEYS)
        has_structured = bool(keys & _STRUCTURED_PROFILE_KEYS)

        if has_legacy and has_structured:
            raise ValueError(
                "Cannot mix legacy and structured "
                "user profile fields."
            )

        # Legacy dictionary
        if has_legacy:
            normalized = _normalize_legacy_patch(patch)

            if old_profile is None:
                return UserProfile.from_legacy(normalized)

            existing = old_profile.model_dump(mode="python")
            preferences = (existing.pop("preferences",{}) or {})
            current_trip = (existing.pop("current_trip",{}) or {})

            existing.update(preferences)
            existing.update(current_trip)
            existing.update(normalized)
            for key in (*_PROTECTED_TRIP_DATES, *_PROTECTED_USER_TRIP_FIELDS):
                existing[key] = current_trip.get(key)

            return UserProfile.from_legacy(existing)

        # Structured dictionary
        patch = UserProfilePatch.model_validate(patch)

    # Structured patch
    if isinstance(patch, UserProfilePatch):
        if old_profile is None:
            raise ValueError(
                "Cannot apply UserProfilePatch "
                "without an existing UserProfile."
            )

        return _apply_structured_patch(old_profile,patch)

    raise TypeError(
        "Unsupported user profile patch type: "
        f"{type(patch).__name__}"
    )

# Policy Decision State
class PolicyDecisionState(TypedDict, total=False):
    """
    Aggregate deterministic policy decision stored in AgentState.

    This is the ONLY aggregate policy-control contract.

    The Policy layer calculates it.
    The Graph decides how to route execution.
    """
    status: str
    action: str
    violations: List[Dict[str, Any]]
    failed_policies: List[str]
    warning_policies: List[str]
    retryable_policies: List[str]
    human_review_reasons: List[str]
    metadata: Dict[str, Any]

# Agent State
class AgentState(TypedDict, total=False):
    """
    Canonical shared state for the entire agentic workflow.

    Design principles:
        1. State is the single source of truth.
        2. Policies read state and return deterministic results.
        3. Agents consume state and produce structured updates.
        4. Graph nodes own control flow.
        5. Reducers are deterministic.
        6. Raw exceptions and hidden agent memory are not stored here.
        7. Policy results are explicit workflow state.
        8. Policy decisions are the single Graph-facing control signal.
    """

    # Conversation / Request
    messages: Annotated[List[BaseMessage], add_messages]
    user_input: str
    conversation_summary: Optional[str]
    user_id: str
    session_id: str

    # User Profile
    user_profile: Annotated[Optional[UserProfile],merge_user_profile]

    # Planning Requirements
    requirements: Optional[PlanningRequirements]
    requirement_gaps: List[str]

    # Evidence / RAG
    evidence: Annotated[EvidenceCollection, merge_evidence]

    # Medical Planning
    medical_plan_options: List[MedicalPlanOption]
    final_selected_medical_plan: Optional[MedicalPlanOption]

    # Travel Planning
    travel_options: Optional[TravelArrangementOutput]
    final_selected_flight: Optional[FlightOptionSummary]
    final_selected_accommodation: Optional[AccommodationOption]
    # IC-2 (2026-12-02): id of a hotel the USER explicitly chose at the travel pause (main._select_travel).
    # Only this marks a hotel USER_SELECTED; a default the system picked is AGENT_SUGGESTED. Cleared on re-plan.
    user_selected_accommodation_id: Optional[str]

    # Weather / Logistics
    weather_info: Optional[Any]
    logistics_plan: Optional[TravelLogisticsOutput]

    # Financial
    financial_summary: Optional[FinancialSummary]
    # System-owned (E-2.1): which prices had their currency stated in the parsed
    # output, written by each department right after parsing. See
    # models/currency_evidence.py. Never filled in from the options later.
    currency_evidence: Annotated[Dict[str, Any], merge_currency_evidence]

    # Verification
    medical_verification: Optional[VerificationVerdict]
    travel_verification: Optional[VerificationVerdict]
    final_verification: Optional[VerificationVerdict]

    # Retry budget per logical operation ("medical", "logistics"), owner
    # decision OD-4: at most 3 attempts in total. In state so it survives
    # checkpoints and resume; cleared by input_guard for a new message.
    retry_ledger: Optional[Dict[str, RetryRecord]]

    # Policy Layer
    # Individual deterministic policy/rule evaluations.
    policy_results: Annotated[List[PolicyEvaluation], merge_policy_results]

    # Single aggregate Graph-facing policy control signal.
    policy_decision: Optional[PolicyDecisionState]

    # Workflow Errors
    workflow_errors: Annotated[List[WorkflowError], merge_workflow_errors]

    # Audit Trail
    audit_events: Annotated[List[AuditEvent], merge_audit_events]

    # Knowledge / Data Engineering
    data_update_queue: Annotated[List[KnowledgeUpdateEvent], add]

    # Final Output
    final_proposal: Optional[FinalProposal]

    # Workflow Control
    workflow: WorkflowContext

# Graph Configuration
class GraphConfig(TypedDict, total=False):
    """
    Runtime graph configuration.

    These values control execution behavior and therefore belong
    to Graph configuration rather than business state.
    """
    user_id: str
    thread_id: str
    llm_model_name: str
    max_retries: int
    require_human_approval: bool