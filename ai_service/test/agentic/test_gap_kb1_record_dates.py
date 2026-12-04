# ai_service/test/agentic/test_gap_kb1_record_dates.py
"""GAP-KB-1: the medical_knowledge_base tool reports each record's own date.

Before the fix the tool dropped the stored date and KnowledgeEntity filled
last_updated with the current time, so 2024 seed data reached the planners
dated as just verified (0/29 on the knowledge-base lookup dataset).

Now: the stored date (column, then full_json) is returned as a calendar date
with the status "recorded_unverified" and a note that it is not a verification
date; a missing or unreadable date, and the load time stored for airports and
metadata, are "unknown". Matching, ranking and the top-3 limit are unchanged.
All databases here are temporary copies; nothing is written to the real one.
"""
import hashlib
import json
import shutil
import sqlite3
from datetime import date, datetime, timezone
from pathlib import Path

import aiosqlite
import pytest

from ai_service.src.agentic.models.common import DataProvenance, KnowledgeEntity, OperationStatus
from ai_service.src.agentic.tools import medical_knowledge_base_tool as mod
from ai_service.src.agentic.tools.medical_knowledge_base_tool import create_medical_knowledge_base_tool
from test_tools_common import make_config

# Retrieval mechanics; the record-level rights rule (2026-12-04) is proven in the governance tests.
pytestmark = pytest.mark.usefixtures("kb_rights_gate_neutral")


ROOT = Path(__file__).resolve().parents[3]
REAL_DB = ROOT / "ai_service" / "src" / "db" / "medical_knowledge.db"
EVAL_DIR = ROOT / "ai_service" / "evaluation"
CASES = EVAL_DIR / "kb_lookup_cases.json"
BASELINE = EVAL_DIR / "kb_lookup_baseline_2026-11-17.json"
CASES_SHA256 = "26179563f0ac7be65dfa908f6379e41809783542463b320ba17f9830acdb411e"
LOAD_TIME = "2026-08-02T20:50:28.459969"


def _row(eid, category, name, column_date, json_date=None, data=None):
    payload = {"entity_id": eid, "category": category, "name": name, "data": data or {"city": "Kuala Lumpur"},
               "provenance": {"source": "GoCare Curated Seed Data", "source_url": "internal://seed_file"}}
    if json_date is not None:
        payload["last_updated"] = json_date
    return (eid, category, name, json.dumps(payload), column_date)


async def _db(config, rows):
    config.storage.db_dir.mkdir(parents=True, exist_ok=True)
    async with aiosqlite.connect(config.storage.db_dir / "medical_knowledge.db") as db:
        await db.execute("CREATE TABLE knowledge_entities (entity_id TEXT PRIMARY KEY, category TEXT, name TEXT, "
                         "full_json TEXT, last_updated TEXT)")
        await db.executemany("INSERT INTO knowledge_entities VALUES (?, ?, ?, ?, ?)", rows)
        await db.commit()


async def _lookup(config, category, query):
    return await create_medical_knowledge_base_tool(config).ainvoke({"category": category, "query": query})


# ---------------------------------------------------------------------------
# Date semantics
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
@pytest.mark.parametrize("stored", ["2024-07-24", "2024-07-24T00:00:00Z", "2024-07-24T14:30:00"])
async def test_a_stored_record_date_is_returned_as_that_date(tmp_path, stored):
    config = make_config(tmp_path)
    await _db(config, [_row("h1", "hospital", "Sunway Medical Centre", stored)])
    out = await _lookup(config, "hospital", "sunway")

    assert out.status == OperationStatus.SUCCESS
    result = out.results[0]
    assert result["_last_updated"] == "2024-07-24"
    assert result["_date_status"] == mod.DATE_RECORDED
    assert "not a verification date" in result["_date_note"]
    assert out.matched_entities[0].last_updated == datetime(2024, 7, 24, tzinfo=timezone.utc)


@pytest.mark.asyncio
async def test_the_full_json_date_is_used_when_the_column_is_empty(tmp_path):
    config = make_config(tmp_path)
    await _db(config, [_row("h1", "hospital", "Sunway Medical Centre", None, json_date="2024-05-25")])
    out = await _lookup(config, "hospital", "sunway")
    assert out.results[0]["_last_updated"] == "2024-05-25"
    assert out.results[0]["_date_status"] == mod.DATE_RECORDED


@pytest.mark.asyncio
@pytest.mark.parametrize("column,json_date", [(None, None), ("", None), ("   ", None), ("not a date", None),
                                              ("2024-13-40", None), (None, "sometime in 2024")])
async def test_a_missing_or_unreadable_date_stays_unknown(tmp_path, column, json_date):
    config = make_config(tmp_path)
    await _db(config, [_row("h1", "hospital", "Sunway Medical Centre", column, json_date=json_date)])
    out = await _lookup(config, "hospital", "sunway")

    result = out.results[0]
    assert result["_last_updated"] is None
    assert result["_date_status"] == mod.DATE_UNKNOWN
    assert "do not treat it as current" in result["_date_note"]
    assert out.matched_entities[0].last_updated is None


@pytest.mark.asyncio
@pytest.mark.parametrize("category", sorted(mod.LOAD_TIME_CATEGORIES))
async def test_the_database_load_time_is_not_reported_as_a_record_date(tmp_path, category):
    # rag_setup stores datetime.now() for airports and metadata: that is when the
    # database was built, not when the record was last updated.
    config = make_config(tmp_path)
    await _db(config, [_row("KUL", category, "Kuala Lumpur International", LOAD_TIME, json_date=LOAD_TIME)])
    out = await _lookup(config, category, "kuala")

    result = out.results[0]
    assert result["_last_updated"] is None
    assert result["_date_status"] == mod.DATE_UNKNOWN
    assert "2026-08-02" not in str(out)


@pytest.mark.asyncio
async def test_old_seed_data_is_not_presented_as_recently_verified(tmp_path):
    # The defect: every result was dated with the time of the lookup. Nothing the
    # planner receives (results or matched_entities, as text) may carry today's date.
    config = make_config(tmp_path)
    await _db(config, [_row("h1", "hospital", "Sunway Medical Centre", "2024-07-24"),
                       _row("h2", "hospital", "Sunway Specialist", None)])
    out = await _lookup(config, "hospital", "sunway")

    today = datetime.now(timezone.utc).date().isoformat()
    assert len(out.results) == 2
    assert today not in str(out)
    assert today not in json.dumps(out.results)
    assert {r["_last_updated"] for r in out.results} == {"2024-07-24", None}


@pytest.mark.asyncio
async def test_the_stored_provenance_timestamp_is_kept_and_a_missing_one_stays_unknown(tmp_path):
    config = make_config(tmp_path)
    stamped = _row("h1", "hospital", "Sunway Medical Centre", "2024-07-24")
    payload = json.loads(stamped[3])
    payload["provenance"]["timestamp"] = "2024-07-24T10:00:00Z"
    await _db(config, [stamped[:3] + (json.dumps(payload),) + stamped[4:],
                       _row("h2", "hospital", "Sunway Specialist", "2024-05-25")])
    out = await _lookup(config, "hospital", "sunway")

    by_id = {r["_entity_id"]: r for r in out.results}
    assert by_id["h1"]["provenance"]["timestamp"] == "2024-07-24T10:00:00Z"
    assert by_id["h2"]["provenance"]["timestamp"] is None
    entities = {e.entity_id: e for e in out.matched_entities}
    assert entities["h1"].provenance.timestamp == datetime(2024, 7, 24, 10, tzinfo=timezone.utc)
    assert entities["h2"].provenance.timestamp is None


def test_other_callers_keep_the_provenance_timestamp_default():
    # Flights, weather and the other tools still get "obtained now" by default.
    assert DataProvenance(source="s").timestamp is not None


def test_knowledge_entity_no_longer_defaults_its_date_to_now():
    entity = KnowledgeEntity(entity_id="e", category="hospital", name="n", provenance=DataProvenance(source="s"))
    assert entity.last_updated is None


@pytest.mark.parametrize("category,stored,expected", [
    ("hospital", "2024-07-24T00:00:00Z", date(2024, 7, 24)),
    ("visa", "2026-02-24", date(2026, 2, 24)),
    ("airport", "2026-08-02T20:50:28", None),
    ("metadata", "2026-08-02T20:50:28", None),
    ("hospital", None, None),
    ("hospital", 20240724, None),
])
def test_record_date(category, stored, expected):
    assert mod.record_date(category, stored) == expected


# ---------------------------------------------------------------------------
# The real knowledge base (temporary copy) and the 30-case dataset
# ---------------------------------------------------------------------------

@pytest.fixture
def kb_copy(tmp_path):
    if not REAL_DB.exists():
        pytest.skip("knowledge base not present")
    config = make_config(tmp_path)
    config.storage.db_dir.mkdir(parents=True)
    shutil.copyfile(REAL_DB, config.storage.db_dir / "medical_knowledge.db")
    return config


def _stored_dates(config):
    path = config.storage.db_dir / "medical_knowledge.db"
    with sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True) as con:
        return {eid: str(lu)[:10] for eid, lu in con.execute("SELECT entity_id, last_updated FROM knowledge_entities")}


def test_the_lookup_dataset_is_unchanged():
    assert hashlib.sha256(CASES.read_bytes()).hexdigest() == CASES_SHA256
    assert len(json.loads(CASES.read_text(encoding="utf-8"))["cases"]) == 30


@pytest.mark.asyncio
async def test_entity_matching_is_unchanged_on_the_lookup_dataset(kb_copy):
    # Same ids in the same order as the baseline recorded before the fix, except
    # for the explicit, owner-approved H-2 delta (kb_h2_delta.py). The baseline is a keyword baseline:
    # the strategy is pinned (runtime default bm25 since 2026-12-02).
    kb_copy.kb_retrieval = "keyword"
    from kb_h2_delta import expected_after_h2
    from kb_governance_delta import expected_after_governance   # 2026-12-02: withheld records (R-2, R-3)
    cases = {c["id"]: c for c in json.loads(CASES.read_text(encoding="utf-8"))["cases"]}
    before = [r for r in json.loads(BASELINE.read_text(encoding="utf-8"))["rows"] if r["system"] == "kb_tool"]
    assert len(before) == 30
    for row in before:
        case = cases[row["case"]]
        out = await _lookup(kb_copy, case["category"], case["query"])
        expected = expected_after_governance(row["case"], "kb_tool",
                                             expected_after_h2(row["case"], "kb_tool", row["returned"]))
        assert [r["_entity_id"] for r in out.results] == expected, row["case"]


@pytest.mark.asyncio
@pytest.mark.parametrize("strategy", ["keyword", "bm25"])
async def test_every_dataset_result_carries_its_own_stored_date(kb_copy, strategy):
    # Provenance must hold for every strategy (2026-12-02: bm25 is the default; keyword the override).
    kb_copy.kb_retrieval = strategy
    dates = _stored_dates(kb_copy)
    returned = 0
    for case in json.loads(CASES.read_text(encoding="utf-8"))["cases"]:
        out = await _lookup(kb_copy, case["category"], case["query"])
        for r in out.results:
            returned += 1
            assert r["_last_updated"] == dates[r["_entity_id"]], (case["id"], r["_entity_id"])
            assert r["_date_status"] == mod.DATE_RECORDED
    if strategy == "keyword":
        # H-2: KB-27 now finds its record (kb_h2_delta.py); data governance: KB-05 and KB-16 lose their withheld
        # record (kb_governance_delta.py); 2026-12-04: the Gleneagles rows lose their 10 results (KB-06/07/08/29 one
        # each, KB-18/19 three each)
        assert returned == 29 + 1 - 2 - 10
    else:
        assert returned >= 29 + 1             # ranked: at least the keyword matches' worth of records


@pytest.mark.asyncio
async def test_real_airport_rows_report_an_unknown_date(kb_copy):
    out = await _lookup(kb_copy, "airport", "kuala lumpur")
    assert out.results
    assert all(r["_last_updated"] is None and r["_date_status"] == mod.DATE_UNKNOWN for r in out.results)
