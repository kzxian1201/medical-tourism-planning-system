# ai_service/src/agentic/policies/__init__.py
from .base import BasePolicy, PolicyContext, PolicyResult
from .engine import PolicyEngine
from .decision import PolicyAction, PolicyDecision, PolicyStatus, build_policy_decision, determine_policy_status
from .adapter import PolicyEvaluationAdapter
from .runner import PolicyPhase, PolicyRunner, PolicyRunResult, run_policies
from .destination import DestinationPolicy
from .medical_safety import MedicalSafetyPolicy
from .recovery import RecoveryPolicy
from .travel import TravelPolicy
from .budget import BudgetPolicy
from .accessibility import AccessibilityPolicy
from .visa import VisaPolicy
from .freshness import FreshnessPolicy
from .provenance import ProvenancePolicy
from .data_integrity import DataIntegrityPolicy
from .compliance import CompliancePolicy

# Default Policy Registry
DEFAULT_POLICIES = [
    # Layer 1 — Data Integrity
    DataIntegrityPolicy(),

    # Layer 2 — Evidence Quality
    FreshnessPolicy(),
    ProvenancePolicy(),

    # Layer 3 — Domain Constraints
    DestinationPolicy(),
    MedicalSafetyPolicy(),
    RecoveryPolicy(),
    TravelPolicy(),
    BudgetPolicy(),
    AccessibilityPolicy(),
    VisaPolicy(),

    # Layer 4 — Governance / Finalization
    CompliancePolicy(),
]

DEFAULT_POLICY_ENGINE = PolicyEngine(DEFAULT_POLICIES)
DEFAULT_POLICY_RUNNER = PolicyRunner(DEFAULT_POLICY_ENGINE)

__all__ = [
    # Base
    "BasePolicy",
    "PolicyContext",
    "PolicyResult",

    # Engine
    "PolicyEngine",

    # Decision
    "PolicyAction",
    "PolicyDecision",
    "PolicyStatus",
    "build_policy_decision",
    "determine_policy_status",

    # Adapter
    "PolicyEvaluationAdapter",

    # Runner
    "PolicyPhase",
    "PolicyRunner",
    "PolicyRunResult",
    "run_policies",

    # Policies
    "DestinationPolicy",
    "MedicalSafetyPolicy",
    "RecoveryPolicy",
    "TravelPolicy",
    "BudgetPolicy",
    "AccessibilityPolicy",
    "VisaPolicy",
    "FreshnessPolicy",
    "ProvenancePolicy",
    "DataIntegrityPolicy",
    "CompliancePolicy",

    # Defaults
    "DEFAULT_POLICIES",
    "DEFAULT_POLICY_ENGINE",
    "DEFAULT_POLICY_RUNNER"
]