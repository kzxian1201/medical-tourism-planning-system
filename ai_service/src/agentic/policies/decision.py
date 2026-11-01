# ai_service/src/agentic/policies/decision.py
from __future__ import annotations
from enum import Enum
from typing import Any, Dict, List, Optional, Sequence
from ..models.verification import PolicySeverity, PolicyViolation
from .base import PolicyResult

class PolicyStatus(str, Enum):
    """
    Normalized aggregate status of policy evaluation.

    PASS: No policy violations.
    WARNING: Only non-blocking warnings exist.
    BLOCK: At least one ERROR or CRITICAL violation exists.
    UNKNOWN: Policy evaluation could not establish a safe decision.
    UNKNOWN is intentionally conservative and is expected to be handled by the workflow layer as unsafe / non-continuable.
    """
    PASS = "PASS"
    WARNING = "WARNING"
    BLOCK = "BLOCK"
    UNKNOWN = "UNKNOWN"

class PolicyAction(str, Enum):
    """
    Workflow action requested after policy evaluation.

    CONTINUE: Continue normal graph execution.
    RETRY: Retry the current operation when a blocking violation is explicitly marked retryable.
    HUMAN_REVIEW: Pause workflow and request human intervention.
    HALT: Stop the workflow because continuing is unsafe or invalid.
    """
    CONTINUE = "continue"
    RETRY = "retry"
    HUMAN_REVIEW = "human_review"
    HALT = "halt"

class PolicyDecision:
    """
    Immutable aggregate decision produced by the policy layer.

    PolicyResult answers: "What did one policy find?"
    PolicyDecision answers: "What should the Graph do next?"

    The object itself remains outside AgentState.
    `to_dict()` provides the state-safe representation.
    """
    def __init__(self, *, status: PolicyStatus, action: PolicyAction, violations: Sequence[PolicyViolation] = (), failed_policies: Sequence[str] = (), warning_policies: Sequence[str] = (), retryable_policies: Sequence[str] = (), human_review_reasons: Sequence[str] = (), metadata: Optional[Dict[str, Any]] = None) -> None:
        self.status = status
        self.action = action
        self.violations = tuple(violations)
        self.failed_policies = tuple(failed_policies)
        self.warning_policies = tuple(warning_policies)
        self.retryable_policies = tuple(retryable_policies)
        self.human_review_reasons = tuple(human_review_reasons)
        self.metadata = dict(metadata or {})

    @property
    def passed(self) -> bool:
        return self.status == PolicyStatus.PASS

    @property
    def blocked(self) -> bool:
        return self.status == PolicyStatus.BLOCK

    @property
    def requires_human_review(self) -> bool:
        return self.action == PolicyAction.HUMAN_REVIEW

    @property
    def should_retry(self) -> bool:
        return self.action == PolicyAction.RETRY

    @property
    def should_halt(self) -> bool:
        return self.action == PolicyAction.HALT

    @property
    def should_continue(self) -> bool:
        return self.action == PolicyAction.CONTINUE

    def to_dict(self) -> Dict[str, Any]:
        """
        Convert the decision into an AgentState-safe dictionary.

        No Python Enum instances or PolicyDecision objects are stored
        directly in AgentState.
        """
        return {
            "status": self.status.value,
            "action": self.action.value,
            "violations": [_violation_to_dict(violation) for violation in self.violations],
            "failed_policies": list(self.failed_policies),
            "warning_policies": list(self.warning_policies),
            "retryable_policies": list(self.retryable_policies),
            "human_review_reasons": list(self.human_review_reasons),
            "metadata": dict(self.metadata),
        }

def _violation_to_dict(violation: PolicyViolation) -> Dict[str, Any]:
    """
    Convert PolicyViolation into a serialization-safe dictionary.
    Severity is normalized to its string value.
    """
    if hasattr(violation, "model_dump"):
        data = violation.model_dump(mode="python")
    elif isinstance(violation, dict):
        data = dict(violation)
    else:
        data = {
            "policy": getattr(violation, "policy", None),
            "rule": getattr(violation, "rule", None),
            "severity": getattr(getattr(violation, "severity", None), "value", getattr(violation, "severity", None)),
            "message": getattr(violation, "message", ""),
            "field": getattr(violation, "field", None),
            "retryable": getattr(violation,"retryable",False),
            "human_review_required": getattr(violation, "human_review_required", False),
            "metadata": getattr(violation, "metadata", {}),
        }

    severity = data.get("severity")

    if isinstance(severity, Enum):
        data["severity"] = severity.value

    return data

def determine_policy_status(results: Dict[str, PolicyResult]) -> PolicyStatus:
    """
    Determine the aggregate policy status.

    Precedence:
        CRITICAL / ERROR -> BLOCK
        WARNING          -> WARNING
        no violations    -> PASS

    UNKNOWN is reserved for future explicit uncertainty states.
    """

    has_warning = False

    for result in results.values():
        for violation in result.violations:
            if violation.severity in {PolicySeverity.CRITICAL, PolicySeverity.ERROR}:
                return PolicyStatus.BLOCK

            if violation.severity == PolicySeverity.WARNING:
                has_warning = True

    if has_warning:
        return PolicyStatus.WARNING

    return PolicyStatus.PASS

def _is_retryable_violation(violation: PolicyViolation) -> bool:
    """
    Read the canonical retry signal.

    Retryability MUST be declared explicitly by the policy through
    `PolicyViolation.retryable`.

    The policy layer must never infer retryability from severity.
    """
    return violation.retryable is True

def _requires_human_review(violation: PolicyViolation) -> bool:
    """
    Read the canonical human-review signal.

    Human review is explicit and does not automatically follow from
    CRITICAL severity.
    """
    return violation.human_review_required is True

def build_policy_decision(results: Dict[str, PolicyResult]) -> PolicyDecision:
    """
    Convert individual PolicyResults into one deterministic workflow
    decision.

    Decision precedence:
        1. Explicit human review
        2. Retryable blocking violation
        3. Non-retryable blocking violation
        4. Warning
        5. Pass

    The Graph remains responsible for routing execution.
    """

    status = determine_policy_status(results)

    violations: List[PolicyViolation] = []
    failed_policies: List[str] = []
    warning_policies: List[str] = []
    retryable_policies: List[str] = []
    human_review_reasons: List[str] = []

    for policy_name, result in results.items():
        if not result.violations:
            continue

        if policy_name not in failed_policies:
            failed_policies.append(policy_name)

        for violation in result.violations:
            violations.append(violation)

            if (violation.severity == PolicySeverity.WARNING and policy_name not in warning_policies):
                warning_policies.append(policy_name)

            if (_is_retryable_violation(violation)and policy_name not in retryable_policies):
                retryable_policies.append(policy_name)

            if _requires_human_review(violation):
                reason = (f"{policy_name}:{violation.rule}")

                if reason not in human_review_reasons:
                    human_review_reasons.append(reason)

    # Explicit human review always takes precedence.
    if human_review_reasons:
        action = PolicyAction.HUMAN_REVIEW

    # Retry is allowed only for explicitly retryable BLOCK results.
    elif (status == PolicyStatus.BLOCK and retryable_policies):
        action = PolicyAction.RETRY

    # Fail closed for all other blocking failures.
    elif status == PolicyStatus.BLOCK:
        action = PolicyAction.HALT

    else:
        action = PolicyAction.CONTINUE

    return PolicyDecision(
        status=status,
        action=action,
        violations=violations,
        failed_policies=failed_policies,
        warning_policies=warning_policies,
        retryable_policies=retryable_policies,
        human_review_reasons=human_review_reasons,
        metadata={
            "policy_count": len(results),
            "violation_count": len(violations),
        },
    )

