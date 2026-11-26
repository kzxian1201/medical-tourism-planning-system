# ai_service/test/agentic/test_data_provenance_v1.py
"""Phase 3 real-data slice (2026-11-23): provenance manifest and normalisation integrity. No network."""
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
HERE = ROOT / "ai_service" / "evaluation" / "data_provenance_v1"
MANIFEST = json.loads((HERE / "PROVENANCE_MANIFEST.json").read_text(encoding="utf-8"))
SLICE = json.loads((HERE / "normalised_hospital_beds_2024.json").read_text(encoding="utf-8"))
SRC = MANIFEST["sources"][0]


def test_the_raw_file_matches_its_recorded_hash():
    assert hashlib.sha256((HERE / "raw/hospital_beds.csv").read_bytes()).hexdigest() == SRC["raw_files"]["raw/hospital_beds.csv"]
    assert hashlib.sha256((HERE / SLICE_FILE).read_bytes()).hexdigest() == MANIFEST["normalised"]["sha256"]


SLICE_FILE = "normalised_hospital_beds_2024.json"


def test_every_required_provenance_field_is_present_and_nothing_is_invented():
    for field in ("data_owner", "catalogue_url", "download_url", "retrieved_utc", "licence",
                  "licence_statement_verbatim", "attribution_required", "verification_status", "limitations"):
        assert SRC[field], field
    excerpt = (HERE / "raw/licence_statement_excerpt.txt").read_text(encoding="utf-8")
    assert SRC["licence_statement_verbatim"] in excerpt
    assert SRC["verification_status"] == "retrieval_verified"       # never "verified" for the counts themselves


def test_every_normalised_value_equals_its_raw_row():
    with open(HERE / "raw/hospital_beds.csv", encoding="utf-8", newline="") as f:
        raw = {(r["date"], r["state"], r["district"], r["type"]): int(r["beds"]) for r in csv.DictReader(f)}
    assert SLICE["record_count"] == len(SLICE["records"]) == 68
    for rec in SLICE["records"]:
        district = "All" if rec["state"] == "Malaysia" else "All Districts"
        assert raw[(rec["date"], rec["state"], district, rec["hospital_type"])] == rec["beds"]


def test_the_slice_is_real_data_with_its_restriction_and_names_no_provider():
    assert SLICE["synthetic"] is False and "not a provider list" in SLICE["use_restriction"]
    assert all(set(r) == {"record_id", "date", "state", "level", "hospital_type", "beds", "claim"} for r in SLICE["records"])


def test_the_runtime_knowledge_base_does_not_contain_the_slice():
    kb = ROOT / "ai_service" / "src" / "db" / "medical_knowledge.db"
    if kb.exists():
        assert b"moh-beds-2024" not in kb.read_bytes()
