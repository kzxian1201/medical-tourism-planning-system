# ai_service/src/agentic/policies/runner.py
from __future__ import annotations
from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, Iterable, List, Optional
from ..graph.state import AgentState
from .adapter import PolicyEvaluationAdapter
from .base import PolicyContext
from .decision import PolicyAction, PolicyStatus
from .engine import PolicyEngine

class PolicyPhase(str, Enum):
    """
    Workflow phases in which policies can be evaluated.

    Phase selection is a Graph concern, not an LLM concern.
    """
    PREFLIGHT = "preflight"
    MEDICAL = "medical"
    TRAVEL = "travel"
    LOGISTICS = "logistics"
    FINANCIAL = "financial"
    VERIFICATION = "verification"
    FINALIZATION = "finalization"

@dataclass(frozen=True)
class PolicyRunResult:
    """
    Complete output of one policy execution cycle.

    This runtime object stays outside AgentState.

    Graph nodes should call to_state_update() when they need
    to persist the deterministic result into state.
    """
    phase: PolicyPhase
    policy_results: List[Dict[str, Any]]
    policy_decision: Dict[str, Any]

    @property
    def status(self) -> str:
        return self.policy_decision["status"]

    @property
    def action(self) -> str:
        return self.policy_decision["action"]

    @property
    def should_continue(self) -> bool:
        return (self.action == PolicyAction.CONTINUE.value)

    @property
    def should_retry(self) -> bool:
        return (self.action == PolicyAction.RETRY.value)

    @property
    def should_halt(self) -> bool:
        return (self.action == PolicyAction.HALT.value)

    @property
    def requires_human_review(self) -> bool:
        return (self.action == PolicyAction.HUMAN_REVIEW.value)

    def to_state_update(self) -> Dict[str, Any]:
        """
        Convert the runtime result into a LangGraph-compatible
        AgentState update.
        """
        return {
            "policy_results": self.policy_results,
            "policy_decision": self.policy_decision,
        }

class PolicyRunner:
    """
    Graph-facing policy execution boundary.

    Responsibilities:
        1. Build PolicyContext from AgentState.
        2. Select policies for the requested phase.
        3. Execute the configured PolicyEngine.
        4. Convert PolicyResults into state-safe structures.
        5. Build the aggregate policy decision.
        6. Preserve workflow phase information.

    The runner does NOT:
        - call an LLM
        - mutate AgentState directly
        - perform domain logic
        - route the Graph
    """

    def __init__(self, engine: PolicyEngine, *, phase_policies: Optional[Dict[PolicyPhase, Iterable[str]]] = None) -> None:
        self.engine = engine

        if phase_policies is not None:
            self._phase_policies = {phase: tuple(policy_names) for phase, policy_names in phase_policies.items()}
        else:
            self._phase_policies = (self._default_phase_mapping())

        self._validate_phase_mapping()

    @staticmethod
    def _default_phase_mapping() -> Dict[PolicyPhase, tuple[str, ...]]:
        """
        Default policy-to-phase mapping.
        Phase ownership remains explicit and deterministic.
        """
        return {
            PolicyPhase.PREFLIGHT: (
                "data_integrity_policy",
                "destination_policy",
                "travel_policy",
            ),

            PolicyPhase.MEDICAL: (
                "data_integrity_policy",
                "provenance_policy",
                "freshness_policy",
                "destination_policy",
                "medical_safety_policy",
                "recovery_policy",
            ),

            PolicyPhase.TRAVEL: (
                "data_integrity_policy",
                "provenance_policy",
                "freshness_policy",
                "destination_policy",
                "travel_policy",
                "visa_policy",
                "accessibility_policy",
            ),

            PolicyPhase.LOGISTICS: (
                "data_integrity_policy",
                "provenance_policy",
                "freshness_policy",
                "destination_policy",
                "accessibility_policy",
                "recovery_policy",
            ),

            PolicyPhase.FINANCIAL: (
                "data_integrity_policy",
                "budget_policy",
            ),

            PolicyPhase.VERIFICATION: (
                "data_integrity_policy",
                "provenance_policy",
                "freshness_policy",
                "destination_policy",
                "medical_safety_policy",
                "recovery_policy",
                "travel_policy",
                "budget_policy",
                "accessibility_policy",
                "visa_policy",
            ),

            PolicyPhase.FINALIZATION: (
                "data_integrity_policy",
                "freshness_policy",
                "provenance_policy",
                "destination_policy",
                "medical_safety_policy",
                "recovery_policy",
                "travel_policy",
                "budget_policy",
                "accessibility_policy",
                "visa_policy",
                "compliance_policy",
            ),
        }

    def _validate_phase_mapping(self) -> None:
        """
        Fail fast when phase configuration references
        an unregistered policy.
        """
        registered = set(self.engine.policy_names)

        for phase, policy_names in self._phase_policies.items():
            for policy_name in policy_names:
                if policy_name not in registered:
                    raise ValueError(
                        f"Policy '{policy_name}' "
                        f"configured for phase "
                        f"'{phase.value}' is not "
                        "registered."
                    )

    def policies_for_phase(self, phase: PolicyPhase,) -> tuple[str, ...]:
        """
        Return policy names configured for a phase.
        """
        return self._phase_policies.get(phase, ())

    def run(self, state: AgentState, phase: PolicyPhase) -> PolicyRunResult:
        """
        Evaluate all policies assigned to the requested phase.

        This method is deterministic and side-effect free.
        """
        policy_names = self.policies_for_phase(phase)

        if not policy_names:
            return PolicyRunResult(
                phase=phase,
                policy_results=[],
                policy_decision={
                    "status": PolicyStatus.PASS.value,
                    "action": PolicyAction.CONTINUE.value,
                    "violations": [],
                    "failed_policies": [],
                    "warning_policies": [],
                    "retryable_policies": [],
                    "human_review_reasons": [],
                    "metadata": {
                        "policy_count": 0,
                        "violation_count": 0,
                        "phase": phase.value,
                    },
                },
            )

        context = PolicyContext(state=dict(state))

        results = {policy_name: self.engine.evaluate_one(policy_name,context) for policy_name in policy_names}

        policy_results, policy_decision = PolicyEvaluationAdapter.evaluate(results)

        for result in policy_results:
            # `phase` is a first-class field on PolicyEvaluation
            # (see graph/state.py). It is intentionally NOT duplicated
            # into `metadata` as well.
            result["phase"] = phase.value

        # PolicyDecisionState has no dedicated `phase` field, so the
        # aggregate decision continues to carry phase inside metadata.
        decision_metadata = (policy_decision.setdefault("metadata",{}))
        decision_metadata["phase"] = phase.value

        return PolicyRunResult(phase=phase, policy_results=policy_results, policy_decision=policy_decision)

def run_policies(state: AgentState, phase: PolicyPhase, runner: PolicyRunner) -> Dict[str, Any]:
    """
    Convenience function for Graph nodes.
    """
    result = runner.run(state=state, phase=phase)

    return result.to_state_update()