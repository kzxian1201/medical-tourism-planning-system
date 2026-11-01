# ai_service/src/agentic/policies/provenance.py
from __future__ import annotations
from ..models.evidence import EvidenceType
from ..models.verification import PolicySeverity, PolicyViolation
from .base import BasePolicy, PolicyContext, PolicyResult

class ProvenancePolicy(BasePolicy):
    """
    Validates the trustworthiness metadata of evidence.

    FreshnessPolicy answers: "Is the evidence recent enough?"
    ProvenancePolicy answers: "Can we trust where this evidence came from?"

    These responsibilities are intentionally separate.
    """

    name = "provenance_policy"

    MIN_CONFIDENCE_SCORE = 0.60
    MIN_AUTHORITY_SCORE = 0.60

    CRITICAL_EVIDENCE_TYPES = {EvidenceType.MEDICAL, EvidenceType.VISA, EvidenceType.FLIGHT, EvidenceType.BUDGET}

    def evaluate(self, context: PolicyContext) -> PolicyResult:
        evidence_collection = context.state.get("evidence")

        if evidence_collection is None:
            return PolicyResult()

        violations = []

        for item in evidence_collection.items:
            provenance = item.provenance

            if provenance is None:
                violations.append(
                    PolicyViolation(
                        policy=self.name,
                        rule="provenance_required",
                        severity=PolicySeverity.ERROR,
                        message=(
                            f"Evidence '{item.title}' "
                            "does not contain provenance."
                        ),
                        field="provenance",
                    )
                )
                continue

            critical = (item.evidence_type in self.CRITICAL_EVIDENCE_TYPES)

            if provenance.confidence_score < self.MIN_CONFIDENCE_SCORE:
                violations.append(
                    PolicyViolation(
                        policy=self.name,
                        rule="minimum_confidence",
                        severity=(PolicySeverity.ERROR if critical else PolicySeverity.WARNING),
                        message=(
                            f"Evidence '{item.title}' "
                            "has insufficient confidence."
                        ),
                        field="confidence_score",
                    )
                )

            if provenance.authority_score < self.MIN_AUTHORITY_SCORE:
                violations.append(
                    PolicyViolation(
                        policy=self.name,
                        rule="minimum_authority",
                        severity=(PolicySeverity.ERROR if critical else PolicySeverity.WARNING),
                        message=(
                            f"Evidence '{item.title}' "
                            "comes from a source with "
                            "insufficient authority."
                        ),
                        field="authority_score",
                    )
                )

            if provenance.is_mock_data:
                violations.append(
                    PolicyViolation(
                        policy=self.name,
                        rule="mock_data",
                        severity=(PolicySeverity.ERROR if critical else PolicySeverity.WARNING),
                        message=(
                            f"Evidence '{item.title}' "
                            "is marked as mock or fallback data."
                        ),
                        field="is_mock_data",
                    )
                )

        return PolicyResult(violations=violations)
