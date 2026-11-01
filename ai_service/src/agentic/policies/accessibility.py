# ai_service/src/agentic/policies/accessibility.py
from __future__ import annotations
from typing import Any, List
from ..models.verification import PolicySeverity, PolicyViolation
from .base import BasePolicy, PolicyContext, PolicyResult

def _normalize(value: Any) -> str:
    if value is None:
        return ""

    return " ".join(str(value).strip().casefold().split())

class AccessibilityPolicy(BasePolicy):
    """
    Validates accessibility requirements against the selected
    accommodation.

    Current matching is deterministic text matching.

    A future canonical accessibility taxonomy can replace the
    matcher without changing the policy contract.
    """

    name = "accessibility_policy"

    def evaluate(self, context: PolicyContext) -> PolicyResult:
        state = context.state
        requirements = state.get("requirements")
        profile = state.get("user_profile")
        accommodation = state.get("final_selected_accommodation")

        if accommodation is None:
            return PolicyResult()

        required: List[str] = []

        if requirements is not None:
            for item in (getattr(requirements,"accessibility_needs",[]) or []):
                normalized = _normalize(item)

                if normalized and normalized not in required:
                    required.append(normalized)

        if profile is not None:
            preferences = getattr(profile, "preferences", None)
            profile_needs = getattr(preferences, "accessibility_needs",[]) or []

            for item in profile_needs:
                normalized = _normalize(item)

                if normalized and normalized not in required:
                    required.append(normalized)

        if not required:
            return PolicyResult()

        provided = {
            _normalize(item)
            for item in (
                getattr(
                    accommodation,
                    "accessibility_features",
                    [],
                )
                or []
            )
            if _normalize(item)
        }

        violations = []

        for requirement in required:
            matched = any(requirement in feature or feature in requirement for feature in provided)

            if not matched:
                violations.append(
                    PolicyViolation(
                        policy=self.name,
                        rule="accessibility_requirement",
                        severity=PolicySeverity.WARNING,
                        message=(
                            f"Required accessibility "
                            f"feature '{requirement}' "
                            "was not verified."
                        ),
                        field="accessibility_features",
                    )
                )

        return PolicyResult(violations=violations)
