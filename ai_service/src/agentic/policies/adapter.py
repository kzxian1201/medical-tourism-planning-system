# ai_service/src/agentic/policies/adapter.py
from __future__ import annotations
from typing import Any, Dict, List
from .base import PolicyResult
from .decision import PolicyDecision, build_policy_decision

class PolicyEvaluationAdapter:
    """
    Adapter between PolicyEngine results and AgentState.

    Responsibilities:
        PolicyEngine
            Dict[str, PolicyResult]
                    ↓
        PolicyEvaluationAdapter
                    ↓
            AgentState-safe structures

    The adapter does NOT:
        - evaluate policies
        - implement domain rules
        - mutate AgentState
        - perform LLM reasoning
        - decide Graph routing directly

    It only converts deterministic policy results into the
    state contract consumed by Graph nodes.
    """
    @staticmethod
    def to_state_results(results: Dict[str, PolicyResult]) -> List[Dict[str, Any]]:
        """
        Convert PolicyEngine results into AgentState.policy_results.

        Each violation becomes one PolicyEvaluation record.

        Policies with no violations receive an explicit PASS record
        so the state preserves the fact that the policy was evaluated.

        WARNING violations are represented as non-blocking warnings.
        ERROR and CRITICAL violations are represented as blocking
        results.
        """
        state_results: List[Dict[str, Any]] = []

        for policy_name, result in results.items():
            # Policy passed without any violations.
            if not result.violations:
                state_results.append(
                    {
                        "policy_name": policy_name,
                        "rule": "__policy__",
                        "passed": True,
                        "status": "PASS",
                        "severity": None,
                        "message": "",
                        "field": None,
                        "retryable": False,
                        "human_review_required": False,
                        "metadata": {},
                    }
                )
                continue

            for violation in result.violations:
                severity = getattr(violation.severity,"value",violation.severity)

                if severity in {"ERROR", "CRITICAL"}:
                    status = "BLOCK"
                    passed = False

                elif severity == "WARNING":
                    status = "WARNING"
                    passed = True

                else:
                    status = "PASS"
                    passed = True

                metadata = getattr(violation, "metadata", None)

                if not isinstance(metadata, dict):
                    metadata = {}

                # Canonical workflow-control signals must be declared
                # explicitly by the violation, never inferred here.
                retryable = bool(getattr(violation, "retryable", False))
                human_review_required = bool(
                    getattr(violation, "human_review_required", False)
                )

                state_results.append(
                    {
                        "policy_name": policy_name,
                        "rule": violation.rule,
                        "passed": passed,
                        "status": status,
                        "severity": severity,
                        "message": violation.message,
                        "field": violation.field,
                        "retryable": retryable,
                        "human_review_required": human_review_required,
                        "metadata": dict(metadata),
                    }
                )

        return state_results

    @staticmethod
    def evaluate(results: Dict[str, PolicyResult]) -> tuple[List[Dict[str, Any]], Dict[str, Any]]:
        """
        Convert PolicyEngine output into: (policy_results, policy_decision)
        Both outputs are safe to place into AgentState.
        """
        policy_results = PolicyEvaluationAdapter.to_state_results(results)
        decision: PolicyDecision = build_policy_decision(results)

        return (policy_results, decision.to_dict(),)