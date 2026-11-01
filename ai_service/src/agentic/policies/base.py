# ai_service/src/agentic/policies/base.py
from __future__ import annotations
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from pydantic import Field
from ..models.common import AgenticBaseModel
from ..models.verification import PolicySeverity, PolicyViolation

class PolicyContext:
    """
    Read-only workflow context supplied to policies.

    Policies:
        - read AgentState
        - perform deterministic evaluation
        - never mutate AgentState
        - return PolicyResult

    `now` is the single authoritative "current time" reference for
    this evaluation cycle. It defaults to the current UTC time, but
    callers (e.g. PolicyRunner, or tests) may inject an explicit
    value so that every policy evaluated within the same run agrees
    on what "now" means and so evaluation stays reproducible.
    """
    def __init__(self, state: Dict[str, Any], now: Optional[datetime] = None) -> None:
        self.state = state
        self.now = now if now is not None else datetime.now(timezone.utc)

    def get(self, key: str, default: Any = None) -> Any:
        """
        Convenience accessor for policy implementations.
        """
        return self.state.get(key, default)

class PolicyResult(AgenticBaseModel):
    """
    Structured deterministic policy evaluation result.
    A policy may produce zero or more violations.

    Severity semantics:
        INFO
            Informational observation.
            Does not affect routing.

        WARNING
            Non-blocking planning issue that should be surfaced.

        ERROR
            Recoverable blocking issue.
            The Graph may retry or request additional information.

        CRITICAL
            Non-recoverable or safety/governance issue.
            The Graph must halt or route to human review.
    """
    violations: List[PolicyViolation] = Field(default_factory=list)

    @property
    def passed(self) -> bool:
        """
        Return True when no blocking violation exists.

        WARNING and INFO do not cause the policy to fail.
        """
        return not self.has_blocking_violation

    @property
    def has_warning(self) -> bool:
        """Return True when at least one WARNING exists."""
        return any(violation.severity == PolicySeverity.WARNING for violation in self.violations)

    @property
    def has_error(self) -> bool:
        """Return True when at least one ERROR exists."""
        return any(violation.severity == PolicySeverity.ERROR for violation in self.violations)

    @property
    def has_critical_violation(self) -> bool:
        """Return True when at least one CRITICAL exists."""
        return any(violation.severity == PolicySeverity.CRITICAL for violation in self.violations)

    @property
    def has_blocking_violation(self) -> bool:
        """
        Return True when ERROR or CRITICAL violations exist.
        """
        return (self.has_error or self.has_critical_violation)

    @property
    def highest_severity(self) -> PolicySeverity | None:
        """
        Return the highest severity contained in this result.

        Priority:
            CRITICAL > ERROR > WARNING > INFO
        """
        if not self.violations:
            return None

        priority = {
            PolicySeverity.CRITICAL: 4,
            PolicySeverity.ERROR: 3,
            PolicySeverity.WARNING: 2,
            PolicySeverity.INFO: 1,
        }

        return max(self.violations, key=lambda violation: priority.get(violation.severity,0)).severity

    @property
    def violation_count(self) -> int:
        """Return the number of policy violations."""
        return len(self.violations)

class BasePolicy(ABC):
    """
    Base interface for deterministic policies.

    Policies must remain:
        - deterministic
        - side-effect free
        - state-read-only
        - domain-focused

    Workflow phase selection is owned by PolicyRunner.
    """
    name: str = "base_policy"

    @abstractmethod
    def evaluate(self, context: PolicyContext) -> PolicyResult:
        raise NotImplementedError