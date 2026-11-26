"""RAG_DATASET_V4 schema (GOWELLMY-ODR-20261126-R2; design baseline
consolidated-remediation-20261126/DATASET_SCHEMA_DESIGN_PROPOSAL.md).

Reconciliations with the design, all recorded in 05_DATASET_V4_SCHEMA_IMPLEMENTATION_REPORT.md:
- Traceability statuses follow the owner instruction (TRACEABLE / PARTIALLY_TRACEABLE /
  NO_EVIDENCE / UNRESOLVED). They replace the design's TRACEABLE / PARTIAL / UNTRACEABLE /
  NOT_APPLICABLE.
- `captured_at` is "required-or-explicit-unknown": V3 records only a shared access window, so the
  value stays null and the window is kept in `capture_window`. Nothing is manufactured.
- `negative_control_basis` adds NOT_RECORDED: V3 does not say whether a "cannot verify" query
  rests on NOT_FOUND or NOT_CHECKED.

Every dimension is a separate field and must never be collapsed into another:
traceability, factual support, source verification, rights eligibility, validity, review.
"""
from __future__ import annotations

SCHEMA_VERSION = "rag-dataset-v4-schema-1.0.0"

PARTITIONS = ("dev", "validation", "test")
TRACEABILITY = ("TRACEABLE", "PARTIALLY_TRACEABLE", "NO_EVIDENCE", "UNRESOLVED")
FACTUAL_SUPPORT = ("DIRECT", "PARTIAL", "WEAK", "CONTRADICTS", "NONE")
SOURCE_VERIFICATION = ("Verified", "Partially Verified", "Unverified", "NONE")
DISPOSITIONS = ("CONFIRMED", "PARTIALLY_SUPPORTED", "CONFLICT", "NOT_FOUND", "NOT_CHECKED", "WEAK", "EXCLUDED",
                "UNRESOLVED", "CONFIRMED_ABSENT")
VALUE_MATCH = ("EXACT", "ENTAILED", "SUBSET", "RELATED", "DIFFERENT", "NOT_APPLICABLE")
LINK_SUPPORT = ("DIRECT", "PARTIAL", "WEAK", "CONTRADICTS", "AS_RECORDED_IN_V3")
MAPPING_METHODS = ("HUMAN", "RULE_TABLE", "V3_RECORDED")
CLAIM_ORIGINS = ("SEED_KB", "QUERY_ANSWER_POINT")
CLAIM_ROLES = ("answer_point", "must_disclose_gap", "must_not_state")
RIGHTS_CLASSES = ("OPEN_LICENSE_APPROVED", "GOVERNMENT_OPEN_DATA_APPROVED", "FACTUAL_REFERENCE_ONLY",
                  "ATTRIBUTION_REQUIRED", "PERMISSION_REQUIRED", "RIGHTS_UNCLEAR", "RESTRICTED", "PROHIBITED")
USE_PERMITTED = ("NONE", "METADATA_ONLY", "EXCERPT_WITH_ATTRIBUTION", "FULL")
EXCERPT_STORAGE = ("VERBATIM", "PARAPHRASE", "NONE")
CAPTURE_METHODS = ("HUMAN_BROWSER", "AUTOMATED_GET", "HUMAN_TRANSCRIPTION")
VALIDITY_BASIS = ("STATED_ON_SOURCE", "REGISTRY_LISTING", "UNKNOWN")
REVIEW_STATUS = ("PENDING", "IN_REVIEW", "ACCEPTED", "REJECTED")
CONTRADICTION_FINDINGS = ("NOT_FOUND", "CONFLICT", "OUTDATED")
CONTROL_TYPES = ("NONE", "ABSTAIN_NOT_IN_KB", "CANNOT_VERIFY", "CLARIFY", "OUTDATED")
CONTROL_BASIS = ("KB_ABSENCE", "NOT_FOUND_ON_SOURCES_READ", "NOT_CHECKED", "CONFIRMED_ABSENT", "AMBIGUITY",
                 "NOT_RECORDED")

# Use permitted per screening class. No class is approved, so nothing is reusable as text yet:
# "minimum source metadata only until reviewed" is the register's own wording for RIGHTS_UNCLEAR,
# and the NHS OGL conditions (s.3.5 exclusions, 7-day refresh) are unconfirmed.
USE_FOR_CLASS = {"PROHIBITED": "NONE", "RESTRICTED": "METADATA_ONLY", "RIGHTS_UNCLEAR": "METADATA_ONLY",
                 "ATTRIBUTION_REQUIRED": "METADATA_ONLY", "PERMISSION_REQUIRED": "METADATA_ONLY",
                 "FACTUAL_REFERENCE_ONLY": "METADATA_ONLY",
                 "OPEN_LICENSE_APPROVED": "FULL", "GOVERNMENT_OPEN_DATA_APPROVED": "FULL"}
RESTRICTIVENESS = ("PROHIBITED", "RESTRICTED", "PERMISSION_REQUIRED", "RIGHTS_UNCLEAR", "ATTRIBUTION_REQUIRED",
                   "FACTUAL_REFERENCE_ONLY", "GOVERNMENT_OPEN_DATA_APPROVED", "OPEN_LICENSE_APPROVED")

REVIEW_PENDING = {"status": "PENDING", "reviewer_id": None, "reviewer_role": None, "independent": False,
                  "reviewed_at": None, "outcome": None, "checklist_ref": None}

# Required fields per table ("required" = key present; a null value is allowed only where the
# field is listed in NULLABLE, meaning "explicitly unknown").
REQUIRED = {
    "queries": ("query_id", "query_text", "partition", "query_group", "entity_ids", "claim_links", "evidence_ids",
                "source_rights", "derived_rights", "corpus_eligible", "traceability_status", "factual_support",
                "source_verification", "validity_status", "control_type", "negative_control_basis",
                "basis_accepted_by_owner", "review", "approved_for_evaluation", "v3_ref"),
    "claims": ("claim_id", "claim_origin", "subject", "predicate", "value", "disposition", "validity", "review",
               "contradiction_ids", "v3_ref"),
    "evidence_claim_links": ("link_id", "claim_id", "evidence_id", "support", "value_match", "mapping_method",
                             "unsupported_parts"),
    "evidence": ("evidence_id", "source_id", "entity_id", "claim_text", "evidence_location", "support",
                 "source_verification", "provenance", "excerpt_storage", "excerpt_sha256", "limitations",
                 "incident_ref", "corpus_eligible", "validity", "review", "v3_ref"),
    "sources": ("source_id", "entity_id", "source_url", "rights_id", "access_status", "verification_status",
                "publication_date", "last_updated_date", "review", "v3_ref"),
    "rights": ("rights_id", "domain", "classification", "use_permitted", "automated_access", "review_status",
               "reviewer", "review_date", "source_ids"),
    "contradictions": ("contradiction_id", "entity_id", "source_id", "predicate", "finding", "v3_finding", "status",
                       "claim_ids", "duplicate_of", "detail"),
}
NULLABLE = {"publication_date", "last_updated_date", "incident_ref", "excerpt_sha256", "negative_control_basis",
            "reviewer", "review_date", "duplicate_of", "source_id", "value", "limitations", "predicate",
            "evidence_location", "entity_id",
            # conditional nulls, enforced by validator check 1:
            "disposition",       # null only for QUERY_ANSWER_POINT claims (V3 labels; no matcher disposition)
            "derived_rights"}    # null only when the query has no evidence (no source -> no rights to derive)
ENUMS = {
    ("queries", "partition"): PARTITIONS, ("queries", "traceability_status"): TRACEABILITY,
    ("queries", "factual_support"): FACTUAL_SUPPORT, ("queries", "control_type"): CONTROL_TYPES,
    ("queries", "negative_control_basis"): CONTROL_BASIS + (None,),
    ("claims", "claim_origin"): CLAIM_ORIGINS, ("claims", "disposition"): DISPOSITIONS + (None,),
    ("evidence_claim_links", "support"): LINK_SUPPORT, ("evidence_claim_links", "value_match"): VALUE_MATCH,
    ("evidence_claim_links", "mapping_method"): MAPPING_METHODS,
    ("evidence", "excerpt_storage"): EXCERPT_STORAGE, ("evidence", "source_verification"): SOURCE_VERIFICATION,
    ("rights", "classification"): RIGHTS_CLASSES, ("rights", "use_permitted"): USE_PERMITTED,
    ("contradictions", "finding"): CONTRADICTION_FINDINGS,
}
TABLES = tuple(REQUIRED)
ID_FIELD = {"queries": "query_id", "claims": "claim_id", "evidence_claim_links": "link_id", "evidence": "evidence_id",
            "sources": "source_id", "rights": "rights_id", "contradictions": "contradiction_id"}
