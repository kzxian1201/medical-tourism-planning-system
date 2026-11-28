# ai_service/test/agentic/test_data_integrity_checks.py
"""RAG data integrity checks (NED-01 preparation): every check fires on a known defect,
and nothing is upgraded. Synthetic fixtures only; the Active KB is read from a copy."""
import hashlib
from datetime import date
from pathlib import Path

import pytest

from ai_service.evaluation.data_integrity import integrity as I

TODAY = date(2026, 11, 25)
ROOT = Path(__file__).resolve().parents[3]

SRC = {"source_id": "S1", "title": "Synthetic test source", "publisher": "Test Publisher",
       "reference": "https://example.org/page", "source_type": "provider_official", "last_verified": "2026-11-01",
       "jurisdiction": "MY", "supported_fields": ["city"], "verification_status": "VERIFIED",
       "verification_method": "manual check", "reviewer": "tester"}
SOURCES = {"S1": SRC}


def rec(**k):
    base = {"record_id": "r1", "category": "hospital", "synthetic": False, "fields": {"city": "KL"},
            "field_provenance": {"city": [{"source_id": "S1", "passage": "p.2 'located in KL'"}]},
            "verification_status": "VERIFIED", "last_verified": "2026-11-01"}
    base.update(k)
    return base


def codes(report):
    return {f.code for f in report.findings}


# --- references ----------------------------------------------------------------

@pytest.mark.parametrize("ref,code", [
    (None, "MISSING_SOURCE_REF"), ("", "MISSING_SOURCE_REF"), ("internal://seed_file", "NOT_EXTERNAL_SOURCE"),
    ("not a url", "MALFORMED_REF"), ("ftp://x.org/a", "MALFORMED_REF"), ("https://localhost", "MALFORMED_REF"),
    ("https://example.org/a", None), ("doi:10.1000/xyz", None),
])
def test_R1_reference_form_checks(ref, code):
    assert I.reference_problem(ref) == code


# --- sources ----------------------------------------------------------------------

def test_S1_a_complete_reviewed_source_passes():
    assert not I.check_sources([SRC], today=TODAY).findings


@pytest.mark.parametrize("change,code", [
    ({"source_id": None}, "MISSING_SOURCE_ID"), ({"reference": None}, "MISSING_SOURCE_REF"),
    ({"last_verified": None}, "MISSING_VERIFIED_DATE"), ({"reviewer": None}, "VERIFIED_WITHOUT_REVIEW"),
    ({"verification_status": "TRUSTED"}, "STATUS_INCONSISTENT"),
    ({"source_type": "synthetic"}, "STATUS_INCONSISTENT"),
    ({"reference": "internal://seed_file"}, "NOT_EXTERNAL_SOURCE"),
])
def test_S2_source_defects_are_reported(change, code):
    assert code in codes(I.check_sources([{**SRC, **change}], today=TODAY))


def test_S3_duplicate_source_ids():
    assert "DUPLICATE_RECORD" in codes(I.check_sources([SRC, SRC], today=TODAY))


# --- corpus ------------------------------------------------------------------------

def test_K1_a_fully_evidenced_record_passes():
    rep = I.check_corpus([rec()], SOURCES, today=TODAY, name="t")
    assert not rep.findings and rep.counts["fields_with_evidence_pct"] == 100.0


def test_K2_one_source_does_not_verify_the_whole_record():
    r = rec(fields={"city": "KL", "price": 5000})            # price has no evidence
    rep = I.check_corpus([r], SOURCES, today=TODAY, name="t")
    assert {"UNSUPPORTED_FIELD", "STATUS_INCONSISTENT"} <= codes(rep)   # VERIFIED claims more than PARTIALLY
    ok = I.check_corpus([{**r, "verification_status": "PARTIALLY_VERIFIED"}], SOURCES, today=TODAY, name="t")
    assert "STATUS_INCONSISTENT" not in codes(ok) and "UNSUPPORTED_FIELD" in codes(ok)


def test_K3_statuses_are_never_upgraded():
    unsupported = rec(field_provenance={})
    rep = I.check_corpus([unsupported], SOURCES, today=TODAY, name="t")
    assert "STATUS_INCONSISTENT" in codes(rep)              # VERIFIED with no evidence
    rep = I.check_corpus([{**unsupported, "verification_status": "UNVERIFIED"}], SOURCES, today=TODAY, name="t")
    assert "STATUS_INCONSISTENT" not in codes(rep)          # an honest UNVERIFIED stays UNVERIFIED


@pytest.mark.parametrize("change,code", [
    ({"record_id": None}, "MISSING_SOURCE_ID"),
    ({"field_provenance": {"city": [{"source_id": "S9", "passage": "x"}]}}, "UNKNOWN_SOURCE_ID"),
    ({"field_provenance": {"city": [{"source_id": "S1", "passage": None}]}}, "BROKEN_TRACE"),
    ({"last_verified": None}, "MISSING_VERIFIED_DATE"),
    ({"last_verified": "2024-01-01"}, "OUTDATED_EVIDENCE"),
    ({"conflicts": [{"source_id": "S2"}]}, "CONFLICTING_EVIDENCE"),
    ({"verification_status": None}, "STATUS_INCONSISTENT"),
    ({"chunks": [{"chunk_id": "c1", "record_id": "other", "source_id": "S1", "passage": "x"}]}, "BROKEN_TRACE"),
])
def test_K4_corpus_defects_are_reported(change, code):
    assert code in codes(I.check_corpus([rec(**change)], SOURCES, today=TODAY, name="t"))


def test_K5_traceable_chunks_pass():
    r = rec(chunks=[{"chunk_id": "c1", "record_id": "r1", "source_id": "S1", "passage": "p.2"}])
    assert not I.check_corpus([r], SOURCES, today=TODAY, name="t").findings


def test_K6_duplicates_by_id_and_by_content():
    rep = I.check_corpus([rec(), rec(), rec(record_id="r2")], SOURCES, today=TODAY, name="t")
    assert sum(f.code == "DUPLICATE_RECORD" for f in rep.findings) >= 2


def test_K7_synthetic_and_real_are_never_mixed():
    syn = rec(record_id="s1", synthetic=True, verification_status="SYNTHETIC", field_provenance={})
    assert "SYNTHETIC_MIXED" in codes(I.check_corpus([rec(), syn], SOURCES, today=TODAY, name="real"))
    assert "SYNTHETIC_MIXED" in codes(I.check_corpus([rec()], SOURCES, today=TODAY, name="syn", synthetic_corpus=True))
    pure = I.check_corpus([syn], SOURCES, today=TODAY, name="syn", synthetic_corpus=True)
    assert not pure.findings and pure.counts["synthetic"] == 1     # synthetic is fine where it is labelled
    as_real = I.check_corpus([{**syn, "verification_status": "VERIFIED"}], SOURCES, today=TODAY, name="syn",
                             synthetic_corpus=True)
    assert "STATUS_INCONSISTENT" in codes(as_real)                # SYNTHETIC can never claim VERIFIED


# --- queries and labels ----------------------------------------------------------------

def query(**k):
    base = {"query_id": "q1", "text": "Prince Court in Kuala Lumpur", "information_need": "find the hospital",
            "expected_scope": "hospital record", "classification": "exact", "origin": "independent author",
            "labelling_method": "two labellers + adjudication", "label_status": "REVIEWED",
            "expected": [{"record_id": "r1", "source_id": "S1", "passage": "p.2", "grade": 2, "rationale": "named"}]}
    base.update(k)
    return base


RECORDS = {"r1": rec()}


def test_Q1_a_complete_reviewed_query_set_is_ready():
    rep = I.check_queries([query()], RECORDS, SOURCES, name="t")
    assert not rep.findings and rep.evaluation_ready


@pytest.mark.parametrize("change,code", [
    ({"information_need": None}, "MISSING_QUERY_FIELD"),
    ({"expected": []}, "QUERY_WITHOUT_EXPECTED_EVIDENCE"),
    ({"expected": [{"record_id": "r1", "source_id": None, "passage": None, "rationale": None}]}, "LABEL_WITHOUT_EVIDENCE"),
    ({"expected": [{"record_id": "zz", "source_id": "S1", "passage": "p", "rationale": "x"}]}, "BROKEN_TRACE"),
])
def test_Q2_query_and_label_defects_are_reported(change, code):
    assert code in codes(I.check_queries([query(**change)], RECORDS, SOURCES, name="t"))


def test_Q3_duplicate_queries_by_id_and_normalised_text():
    rep = I.check_queries([query(), query(query_id="q2", text="prince court, in KUALA lumpur!")], RECORDS, SOURCES, name="t")
    assert "DUPLICATE_QUERY" in codes(rep)


def test_Q4_provisional_labels_are_never_evaluation_ready():
    rep = I.check_queries([query(label_status="PROVISIONAL")], RECORDS, SOURCES, name="t")
    assert not rep.findings and not rep.evaluation_ready         # loads fine, still not ready


def test_Q5_not_in_kb_queries_need_no_gold_but_get_a_trap_reminder():
    rep = I.check_queries([query(classification="not_in_kb", expected=[])], RECORDS, SOURCES, name="t")
    assert codes(rep) == {"INFO_NO_FORBIDDEN_LIST"} and rep.evaluation_ready


# --- existing assets (read-only; Active KB via a copy) ----------------------------------------

# The Active KB is git-ignored and cannot be rebuilt from tracked data (the seed-faithful
# rebuild is a different dataset), so a clean CI checkout does not have it. Skip only then.
ACTIVE_KB = ROOT / "ai_service/src/db/medical_knowledge.db"


@pytest.mark.skipif(not ACTIVE_KB.is_file(),
                    reason="Active KB fixture absent: ai_service/src/db/medical_knowledge.db (git-ignored, not reproducible from tracked data)")
def test_A1_the_existing_assets_are_assessed_honestly_and_the_kb_is_untouched():
    db = ROOT / "ai_service/src/db/medical_knowledge.db"
    before = hashlib.sha256(db.read_bytes()).hexdigest()
    result = I.assess_existing_assets(ROOT, today=TODAY)
    kb, cases, syn = result["reports"]
    assert hashlib.sha256(db.read_bytes()).hexdigest() == before == result["active_kb_sha256"]
    assert kb["evaluation_ready"] is False and kb["counts"]["fields_with_evidence"] == 0
    assert kb["findings_by_code"].get("NOT_EXTERNAL_SOURCE") == kb["counts"]["records"]
    assert cases["evaluation_ready"] is False and cases["labels_reviewed"] is False
    assert "QUERY_WITHOUT_EXPECTED_EVIDENCE" not in cases["findings_by_code"]      # ambiguous gold = "acceptable"
    assert syn["counts"]["real"] == 0 and "SYNTHETIC_MIXED" not in syn["findings_by_code"]
    assert syn["scope"] == "synthetic track only" and kb["scope"] == "real-world"
    assert result["source_registry"]["sources"] == 0 and result["recovery_evidence_registry"]["entries"] == 0
