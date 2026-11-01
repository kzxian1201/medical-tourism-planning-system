# ai_service/src/agentic/policies/engine.py
from __future__ import annotations
from typing import Dict, Iterable, Optional
from ..models.verification import PolicySeverity,PolicyViolation
from .base import BasePolicy, PolicyContext,PolicyResult

class PolicyEngine:
    """
    Central deterministic policy evaluation engine.

    Responsibilities:

        - register policies
        - prevent duplicate policy names
        - execute policies
        - isolate individual policy failures
        - aggregate PolicyResult objects

    The engine evaluates policies.

    It does NOT:
        - determine Graph routing
        - perform retry decisions
        - call an LLM
        - mutate AgentState
        - execute domain logic
    """
    def __init__(self, policies: Iterable[BasePolicy]) -> None:
        self._policies: Dict[str, BasePolicy] = {}

        for policy in policies:
            if not policy.name:
                raise ValueError(
                    "Policy name cannot be empty."
                )

            if policy.name in self._policies:
                raise ValueError(
                    "Duplicate policy name detected: "
                    f"{policy.name}"
                )

            self._policies[policy.name] = policy

    @property
    def policies(self) -> tuple[BasePolicy, ...]:
        """
        Return registered policies in deterministic registration order.
        """
        return tuple(self._policies.values())

    @property
    def policy_names(self) -> tuple[str, ...]:
        """
        Return registered policy names.
        """
        return tuple(self._policies.keys())

    def get(self, name: str) -> Optional[BasePolicy]:
        """
        Retrieve a registered policy by name.
        """
        return self._policies.get(name)

    def evaluate(self, context: PolicyContext, phase: str | None = None) -> Dict[str, PolicyResult]:
        """
        Evaluate every registered policy independently.

        A failure inside one policy does not prevent other policies
        from executing.

        Unexpected policy failures become CRITICAL violations so
        that the system fails closed.
        """
        results: Dict[str, PolicyResult] = {}

        for policy in self._policies.values():
            if (phase is not None and not policy.applies_to(phase)):
                continue

            try:
                results[policy.name] = policy.evaluate(context)
            except Exception:
                results[policy.name] = self._evaluation_failure_result(policy.name)

        return results

    def evaluate_one(self, policy_name: str, context: PolicyContext) -> PolicyResult:
        """
        Evaluate one named policy.

        Unknown policies fail closed with a CRITICAL result.
        """
        policy = self.get(policy_name)

        if policy is None:
            return PolicyResult(
                violations=[
                    PolicyViolation(
                        policy="policy_engine",
                        rule="policy_not_found",
                        severity=PolicySeverity.CRITICAL,
                        message=(
                            f"Policy '{policy_name}' "
                            "is not registered."
                        ),
                    )
                ]
            )

        try:
            return policy.evaluate(context)
        except Exception:
            return self._evaluation_failure_result(policy.name)

    @staticmethod
    def _evaluation_failure_result(policy_name: str) -> PolicyResult:
        """
        Create a deterministic fail-closed result for unexpected
        policy execution failures.

        The failure is deliberately NOT marked retryable because
        the engine must not guess whether retrying is safe.
        """
        return PolicyResult(
            violations=[
                PolicyViolation(
                    policy=policy_name,
                    rule="policy_evaluation_failure",
                    severity=PolicySeverity.CRITICAL,
                    message=(
                        "Policy evaluation failed "
                        "unexpectedly."
                    ),
                )
            ]
        )

    @staticmethod
    def aggregate(results: Dict[str, PolicyResult]) -> PolicyResult:
        """
        Aggregate all individual PolicyResult objects into one
        PolicyResult.

        This method performs data aggregation only.
        Workflow decisions belong to `build_policy_decision()`.
        """
        violations = []

        for result in results.values():
            violations.extend(result.violations)

        return PolicyResult(violations=violations)

    @staticmethod
    def has_blocking_violation(results: Dict[str, PolicyResult]) -> bool:
        """
        Return True when any ERROR or CRITICAL violation exists.
        """
        return any(result.has_blocking_violation for result in results.values())

    @staticmethod
    def has_critical_violation(results: Dict[str, PolicyResult]) -> bool:
        """
        Return True when any CRITICAL violation exists.
        """
        return any(result.has_critical_violation for result in results.values())

    @staticmethod
    def requires_human_review(results: Dict[str, PolicyResult]) -> bool:
        """
        Return True only when a policy explicitly requests human review.

        Human review is determined solely by
        `PolicyViolation.human_review_required`.
        """
        return any(violation.human_review_required is True for result in results.values() for violation in result.violations)