# ai_service/src/agentic/policies/freshness.py
from __future__ import annotations
from datetime import timedelta
from typing import Dict
from ..models.evidence import EvidenceType
from ..models.verification import PolicySeverity, PolicyViolation
from .base import BasePolicy, PolicyContext, PolicyResult

class FreshnessPolicy(BasePolicy):
    """
    Validates evidence freshness.

    Explicit expires_at always takes precedence.

    When no explicit expiry exists, a type-specific maximum age
    is used.
    """
    name = "freshness_policy"

    DEFAULT_MAX_AGE_DAYS = 365

    MAX_AGE_DAYS: Dict[EvidenceType, int] = {
        EvidenceType.FLIGHT: 1,
        EvidenceType.WEATHER: 3,
        EvidenceType.VISA: 30,
        EvidenceType.BUDGET: 30,
        EvidenceType.LOGISTICS: 30,
        EvidenceType.TRAVEL: 90,
        EvidenceType.ACCOMMODATION: 90,
        EvidenceType.MEDICAL: 365,
        EvidenceType.WEB: 90,
        EvidenceType.USER_PROVIDED: 3650,
    }

    def evaluate(self, context: PolicyContext) -> PolicyResult:
        evidence_collection = context.state.get("evidence")

        if evidence_collection is None:
            return PolicyResult()

        violations = []

        for item in evidence_collection.items:
            now = context.now

            timestamp = item.provenance.timestamp

            if timestamp.tzinfo is None:
                timestamp = timestamp.replace(tzinfo=now.tzinfo)
            else:
                timestamp = timestamp.astimezone(now.tzinfo)

            if item.expires_at is not None:
                expires_at = item.expires_at

                if expires_at.tzinfo is None:
                    expires_at = expires_at.replace(tzinfo=now.tzinfo)
                else:
                    expires_at = expires_at.astimezone(now.tzinfo)

                if now > expires_at:
                    violations.append(
                        PolicyViolation(
                            policy=self.name,
                            rule="evidence_not_expired",
                            severity=PolicySeverity.ERROR,
                            message=(
                                f"Evidence "
                                f"'{item.title}' "
                                "has expired."
                            ),
                            field="expires_at",
                        )
                    )

                continue

            max_age_days = self.MAX_AGE_DAYS.get(item.evidence_type, self.DEFAULT_MAX_AGE_DAYS)

            age = now - timestamp

            if age > timedelta(days=max_age_days):
                severity = (PolicySeverity.ERROR if item.evidence_type in {EvidenceType.FLIGHT, EvidenceType.VISA, EvidenceType.WEATHER, EvidenceType.BUDGET} else PolicySeverity.WARNING)

                violations.append(
                    PolicyViolation(
                        policy=self.name,
                        rule="evidence_freshness",
                        severity=severity,
                        message=(
                            f"Evidence "
                            f"'{item.title}' "
                            f"exceeds the maximum "
                            f"age of "
                            f"{max_age_days} days."
                        ),
                        field="timestamp",
                    )
                )

        return PolicyResult(violations=violations)
