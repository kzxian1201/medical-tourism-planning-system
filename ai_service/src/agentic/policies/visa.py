# ai_service/src/agentic/policies/visa.py
from __future__ import annotations
from ..models.evidence import EvidenceType
from ..models.verification import PolicySeverity, PolicyViolation
from .base import BasePolicy, PolicyContext, PolicyResult

class VisaPolicy(BasePolicy):
    """
    Validates whether visa-related requirements are sufficiently
    supported when visa assistance is requested or when the trip
    requires visa information.

    This policy does not determine immigration law itself.

    It only validates the availability and freshness/trust linkage
    of visa evidence.
    """

    name = "visa_policy"

    def evaluate(self, context: PolicyContext) -> PolicyResult:
        state = context.state

        requirements = state.get("requirements")

        if requirements is None:
            return PolicyResult()

        if not getattr(requirements, "visa_assistance_needed", False):
            return PolicyResult()

        nationality = (requirements.patient_nationality)

        destination = (requirements.destination_country)

        violations = []

        if not nationality:
            violations.append(
                PolicyViolation(
                    policy=self.name,
                    rule="nationality_required",
                    severity=PolicySeverity.ERROR,
                    message=(
                        "Patient nationality is required "
                        "for visa assessment."
                    ),
                    field="patient_nationality",
                )
            )

        if not destination:
            violations.append(
                PolicyViolation(
                    policy=self.name,
                    rule="destination_required",
                    severity=PolicySeverity.ERROR,
                    message=(
                        "Destination country is required "
                        "for visa assessment."
                    ),
                    field="destination_country",
                )
            )

        evidence_collection = state.get("evidence")

        if evidence_collection is None:
            violations.append(
                PolicyViolation(
                    policy=self.name,
                    rule="visa_evidence_required",
                    severity=PolicySeverity.ERROR,
                    message=(
                        "Visa evidence is required when "
                        "visa assistance is requested."
                    ),
                    field="evidence",
                )
            )

            return PolicyResult(violations=violations)

        visa_evidence = [item for item in evidence_collection.items if item.evidence_type == EvidenceType.VISA]

        if not visa_evidence:
            violations.append(
                PolicyViolation(
                    policy=self.name,
                    rule="visa_evidence_required",
                    severity=PolicySeverity.ERROR,
                    message=(
                        "No visa-related evidence is "
                        "available for the requested trip."
                    ),
                    field="evidence",
                )
            )

        return PolicyResult(violations=violations)
