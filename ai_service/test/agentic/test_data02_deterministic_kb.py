# ai_service/test/agentic/test_data02_deterministic_kb.py
"""DATA-02 / GAP-KB-3: the curated knowledge base is rebuilt from the seed files without a model.

Every database here is built in tmp_path. The application's database is only
copied (read-only), never written. The seed files are the real ones.
"""
import ast
import json
import shutil
import sqlite3
from pathlib import Path

import pytest

from ai_service import kb_rebuild as kb
from ai_service.src.agentic.tools import medical_knowledge_base_tool as kb_tool
from ai_service.src.agentic.tools.medical_catalogue import load_catalogue
from ai_service.src.agentic.tools.medical_knowledge_base_tool import create_medical_knowledge_base_tool
from test_tools_common import make_config

# Retrieval mechanics; the record-level rights rule (2026-12-04) is proven in the governance tests.
pytestmark = pytest.mark.usefixtures("kb_rights_gate_neutral")


ROOT = Path(__file__).resolve().parents[3]
REAL_DB = ROOT / "ai_service" / "src" / "db" / "medical_knowledge.db"
DATA = ROOT / "ai_service" / "src" / "data"
FRESHNESS_TEXT = ("appears current", "current as of", "freshness_note", "data_freshness")


def _source_db(path: Path, extra_rows=()):
    """A small stand-in for the old database: copied rows plus an old (LLM-written) visa row."""
    with sqlite3.connect(path) as db:
        db.execute(kb.CREATE_TABLE_SQL)
        rows = [
            ("KUL", "airport", "Kuala Lumpur International", json.dumps({"data": {"iata": "KUL"}}), "2026-08-02T20:50:28"),
            ("Malaysia", "metadata", "Malaysia", json.dumps({"data": {"currency": "MYR"}}), "2026-08-02T20:50:28"),
            ("indonesian_malaysia_medical", "visa", "indonesian_malaysia_medical",
             json.dumps({"data": {"freshness_note": "Information appears current"}}), "2024-05-23"),
            *extra_rows,
        ]
        db.executemany("INSERT INTO knowledge_entities VALUES (?, ?, ?, ?, ?)", rows)
    return path


@pytest.fixture
def built(tmp_path):
    report = kb.rebuild(_source_db(tmp_path / "old.db"), tmp_path / "new.db")
    return tmp_path / "new.db", report


def _rows(db_path):
    with sqlite3.connect(f"{Path(db_path).as_uri()}?mode=ro", uri=True) as db:
        return {r[0]: r for r in db.execute("SELECT entity_id, category, name, full_json, last_updated "
                                             "FROM knowledge_entities")}


def _stored(db_path):
    return {eid: json.loads(row[3]) for eid, row in _rows(db_path).items() if row[1] in kb.CURATED_CATEGORIES}


# ---------------------------------------------------------------------------
# Fidelity
# ---------------------------------------------------------------------------

def test_every_seed_field_is_stored_unchanged(built):
    db_path, report = built
    assert report["curated_records"] == 33
    assert report["total_field_mismatches"] == 0
    stored = _stored(db_path)
    for record in kb.seed_records():
        assert stored[record["entity_id"]]["data"] == record["data"], record["entity_id"]
        assert stored[record["entity_id"]]["name"] == record["name"]


def test_nested_hospital_fields_and_source_urls_are_kept(built):
    stored = _stored(built[0])
    seed = {h["id"]: h for h in json.loads((DATA / "hospitals.json").read_text(encoding="utf-8"))}
    assert len(seed) == 8
    for hid, hospital in seed.items():
        data = stored[hid]["data"]
        assert data["medical_professionalism"] == hospital["medical_professionalism"]
        assert data["geo_location"] == hospital["geo_location"]
        assert data["international_patient_services"] == hospital["international_patient_services"]
        assert stored[hid]["provenance"]["source_url"] == hospital["source_url"]
        assert stored[hid]["provenance"]["source_url"].startswith("https://")


def test_no_internal_placeholder_url_and_no_invented_provenance(built):
    for eid, entity in _stored(built[0]).items():
        prov = entity["provenance"]
        assert prov["source_url"] is None or prov["source_url"].startswith(("http://", "https://")), eid
        assert "internal://" not in json.dumps(entity), eid
        for key in ("source_title", "source_published_date", "retrieved_date", "timestamp", "verified_date"):
            assert prov[key] is None, (eid, key)
        assert prov["verification_status"] in (kb.RECORDED_UNVERIFIED, kb.UNKNOWN), eid
        assert prov["verification_status"] == (kb.RECORDED_UNVERIFIED if prov["source_url"] else kb.UNKNOWN)
        assert prov["ingestion"]["method"] == kb.METHOD


def test_no_model_written_freshness_text(built):
    for eid, row in _rows(built[0]).items():
        if row[1] in kb.CURATED_CATEGORIES:
            text = row[3].lower()
            assert not any(marker in text for marker in FRESHNESS_TEXT), eid


# ---------------------------------------------------------------------------
# Dates (GAP-KB-3)
# ---------------------------------------------------------------------------

def test_records_without_a_seed_date_have_no_date(built):
    rows = _rows(built[0])
    for eid, row in rows.items():
        if row[1] in ("hospital", "doctor", "treatment", "accommodation"):
            assert row[4] is None, eid
            assert json.loads(row[3])["last_updated"] is None


def test_the_visa_date_contradiction_follows_the_seed_file(built):
    # The old row (registrar output) says 2024-05-23; visa_rules.json says 2026-02-24.
    db_path, report = built
    row = _rows(db_path)["indonesian_malaysia_medical"]
    assert row[4] == "2026-02-24"
    entry = next(r for r in report["records"] if r["entity_id"] == "indonesian_malaysia_medical")
    assert entry["last_updated"] == {"seed": "2026-02-24", "rebuilt": "2026-02-24", "previous_db": "2024-05-23"}
    assert all(r[4] == "2026-02-24" for r in _rows(db_path).values() if r[1] == "visa")


def test_a_rebuilt_database_never_stores_the_build_time(built, tmp_path):
    dates = {r[4] for r in _rows(built[0]).values() if r[1] in kb.CURATED_CATEGORIES}
    assert dates == {None, "2026-02-24"}


# ---------------------------------------------------------------------------
# DATA-05 classification
# ---------------------------------------------------------------------------

def test_unsourced_real_world_claims_are_listed(built):
    stored = _stored(built[0])
    doctors = [e for e in stored.values() if e["category"] == "doctor"]
    assert len(doctors) == 7
    for d in doctors:
        assert d["provenance"]["verification_status"] == kb.UNKNOWN
        assert {"name", "average_rating", "review_count", "bio", "education"} <= set(d["claims"]["unsupported_fields"])
    for t in (e for e in stored.values() if e["category"] == "treatment"):
        assert "estimated_market_cost_range_usd_min" in t["claims"]["unsupported_fields"]
    for a in (e for e in stored.values() if e["category"] == "accommodation"):
        assert "min_cost_per_night_usd" in a["claims"]["unsupported_fields"]
    for h in (e for e in stored.values() if e["category"] == "hospital"):
        assert h["provenance"]["verification_status"] == kb.RECORDED_UNVERIFIED
        assert not any(e["provenance"]["verification_status"] == "verified" for e in stored.values())


# ---------------------------------------------------------------------------
# Determinism, conflicts, counts
# ---------------------------------------------------------------------------

def test_two_rebuilds_are_identical(tmp_path):
    source = _source_db(tmp_path / "old.db")
    first = kb.rebuild(source, tmp_path / "a.db")
    second = kb.rebuild(source, tmp_path / "b.db")
    assert _rows(tmp_path / "a.db") == _rows(tmp_path / "b.db")
    assert first["out_db_sha256"] == second["out_db_sha256"]


def test_an_existing_output_is_never_overwritten(built, tmp_path):
    before = built[0].read_bytes()
    with pytest.raises(kb.RebuildError, match="never overwrites"):
        kb.rebuild(tmp_path / "old.db", built[0])
    assert built[0].read_bytes() == before


def test_a_duplicate_seed_id_stops_the_rebuild(tmp_path):
    data = tmp_path / "data"
    shutil.copytree(DATA, data)
    doctors = json.loads((data / "doctors.json").read_text(encoding="utf-8"))
    doctors.append(dict(doctors[0]))
    (data / "doctors.json").write_text(json.dumps(doctors), encoding="utf-8")
    with pytest.raises(kb.RebuildError, match="duplicate id"):
        kb.rebuild(_source_db(tmp_path / "old.db"), tmp_path / "new.db", data_dir=data)
    assert not (tmp_path / "new.db").exists()


def test_a_curated_id_that_clashes_with_a_copied_row_stops_the_rebuild(tmp_path):
    clash = ("hosp_my_kl_01", "airport", "x", json.dumps({}), None)
    with pytest.raises(kb.RebuildError, match="clash"):
        kb.rebuild(_source_db(tmp_path / "old.db", [clash]), tmp_path / "new.db")
    assert not (tmp_path / "new.db").exists()


def test_copied_rows_are_unchanged(built, tmp_path):
    old, new = _rows(tmp_path / "old.db"), _rows(built[0])
    for eid in ("KUL", "Malaysia"):
        assert new[eid] == old[eid]


@pytest.mark.skipif(not REAL_DB.exists(), reason="knowledge base not present")
def test_against_the_real_database_no_entity_is_lost_or_added(tmp_path):
    source = tmp_path / "source.db"
    shutil.copyfile(REAL_DB, source)
    report = kb.rebuild(source, tmp_path / "new.db")
    with sqlite3.connect(f"{source.as_uri()}?mode=ro", uri=True) as db:
        before = dict(db.execute("SELECT category, COUNT(*) FROM knowledge_entities GROUP BY category").fetchall())
    assert report["rows_by_category"] == before
    assert report["previous_curated_ids_missing"] == [] and report["new_curated_ids"] == []
    assert report["total_field_mismatches"] == 0


def test_the_rebuild_uses_no_model_or_network_code():
    tree = ast.parse(Path(kb.__file__).read_text(encoding="utf-8"))
    imported = {(n.module or "") for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    imported |= {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    assert imported <= {"__future__", "argparse", "hashlib", "json", "sqlite3", "sys", "contextlib",
                        "datetime", "pathlib", "typing"}, imported


# ---------------------------------------------------------------------------
# The lookups read the rebuilt records
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_the_lookup_tool_returns_seed_data_with_unknown_dates(built, tmp_path):
    config = make_config(tmp_path)
    config.storage.db_dir.mkdir(parents=True)
    shutil.copyfile(built[0], config.storage.db_dir / "medical_knowledge.db")
    out = await create_medical_knowledge_base_tool(config).ainvoke({"category": "hospital", "query": "sunway"})
    result = out.results[0]
    assert result["_entity_id"] == "hosp_my_sel_01"
    assert result["medical_professionalism"]["hospital_type"]
    assert result["_last_updated"] is None and result["_date_status"] == kb_tool.DATE_UNKNOWN
    assert result["provenance"]["source_url"].startswith("https://")


@pytest.mark.skipif(not REAL_DB.exists(), reason="knowledge base not present")
def test_the_lookup_dataset_returns_the_same_entities_after_the_rebuild(tmp_path):
    import asyncio
    import importlib.util
    spec = importlib.util.spec_from_file_location("kb_eval", ROOT / "ai_service" / "evaluation" / "run_kb_lookup_eval.py")
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    source = tmp_path / "source.db"
    shutil.copyfile(REAL_DB, source)
    kb.rebuild(source, tmp_path / "new.db")
    after = asyncio.run(runner.main(None, tmp_path / "new.db"))
    baseline = json.loads((ROOT / "ai_service" / "evaluation" / "kb_lookup_results_2026-11-18.json").read_text())
    # The baseline predates H-2 (2026-11-25) and the data-governance exclusion (2026-12-02); their explicit deltas
    # are applied (kb_h2_delta.py, kb_governance_delta.py).
    from kb_h2_delta import expected_after_h2
    from kb_governance_delta import expected_after_governance
    assert [(r["case"], r["system"], r["returned"]) for r in after["rows"]] == \
           [(r["case"], r["system"], expected_after_governance(
               r["case"], r["system"], expected_after_h2(r["case"], r["system"], r["returned"])))
            for r in baseline["rows"]]
    for system in ("kb_tool", "catalogue"):
        assert after["summary"][system]["provenance_date_faithful"]["rate"] == 1.0


def test_the_catalogue_matches_the_same_names(built, tmp_path):
    config = make_config(tmp_path)
    config.storage.db_dir.mkdir(parents=True)
    shutil.copyfile(built[0], config.storage.db_dir / "medical_knowledge.db")
    catalogue = load_catalogue(config)
    ref = catalogue.match("treatment", "Knee Replacement Surgery")
    assert ref is not None and ref.entity_id == "treatment_ortho_01" and ref.last_updated is None
    assert catalogue.match("hospital", "Gleneagles Hospital") is None   # still ambiguous
