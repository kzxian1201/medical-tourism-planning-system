# ai_service/kb_rebuild.py
"""Deterministic, seed-faithful rebuild of the curated knowledge base (DATA-02 / GAP-KB-3).

`rag_setup.py` sends every curated seed record through an LLM curator and
registrar and stores the registrar's rewrite: fields renamed or dropped, real
source URLs replaced by `internal://seed_file`, freshness claims and dates
written by the model. This module rebuilds the same table without any model:

- each curated record's `data` is the seed record exactly as written (an
  accommodation also gets the `country` and `city` of the group it is listed
  under, which the seed file states once per group);
- ids, names and nested structures are kept; nothing is invented, renamed or
  defaulted;
- provenance says only what the seed says: a source URL when the seed gives a
  real one, the seed's own date when it has one (visa rules), and otherwise
  `None`; `verification_status` is `recorded_unverified` with a source URL and
  `unknown` without one. Nothing is marked `verified` because it is in a seed
  file, and no ingestion time is stored as a record date;
- claims about real people, prices and services with no source are listed in
  `claims.unsupported_fields` (DATA-05), so they can be labelled downstream;
- non-curated rows (airport cache, country metadata) are copied unchanged from
  the source database: they are not part of this rebuild.

The output is written to a new file and never over an existing one. Run:

    python -m ai_service.kb_rebuild --source-db <current.db> --out <new.db> [--report <report.json>]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import sys
from contextlib import closing
from datetime import date
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "ai_service" / "src" / "data"

METHOD = "deterministic_seed_v1"
RECORDED_UNVERIFIED = "recorded_unverified"
UNKNOWN = "unknown"

# (seed file, category, how records are listed)
CURATED: Tuple[Tuple[str, str, str], ...] = (
    ("hospitals.json", "hospital", "list"),
    ("doctors.json", "doctor", "list"),
    ("treatments.json", "treatment", "list"),
    ("accommodations.json", "accommodation", "grouped"),
    ("visa_rules.json", "visa", "keyed"),
)
CURATED_CATEGORIES = tuple(category for _, category, _ in CURATED)
# Copied unchanged from the source database (not rebuilt here).
COPIED_CATEGORIES = ("airport", "metadata")

# Real-world claims that no seed record backs with a source (DATA-05). Listed
# per record only for the fields the record actually has.
UNSUPPORTED_CLAIMS: Dict[str, Tuple[str, ...]] = {
    "doctor": ("name", "specialty", "education", "experience_years", "bio", "average_rating",
               "review_count", "affiliated_hospital_ids", "languages_spoken"),
    "treatment": ("estimated_market_cost_range_usd_min", "estimated_market_cost_range_usd_max",
                  "typical_hospital_stay", "estimated_recovery_time"),
    "accommodation": ("min_cost_per_night_usd", "max_cost_per_night_usd", "accessibility_features",
                      "near_hospital_flag", "contact_info", "booking_link", "pet_friendly", "with_kitchen"),
}

CREATE_TABLE_SQL = """
CREATE TABLE knowledge_entities (
    entity_id TEXT PRIMARY KEY,
    category TEXT,
    name TEXT,
    full_json TEXT,
    last_updated TEXT
)
"""


class RebuildError(ValueError):
    """The seed data cannot be rebuilt faithfully; nothing is written."""


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _real_url(value: Any) -> Optional[str]:
    return value.strip() if isinstance(value, str) and value.strip().startswith(("http://", "https://")) else None


def _seed_date(value: Any) -> Optional[str]:
    """A seed's own YYYY-MM-DD date, or None. Never a processing time."""
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value.strip()[:10]).isoformat() if len(value.strip()) >= 10 else None
    except ValueError:
        return None


def seed_records(data_dir: Path = DATA_DIR) -> List[Dict[str, Any]]:
    """Every curated seed record as (category, entity_id, name, data, source file)."""
    records: List[Dict[str, Any]] = []
    for file_name, category, shape in CURATED:
        path = data_dir / file_name
        raw = json.loads(path.read_text(encoding="utf-8"))
        items: Iterable[Tuple[str, Dict[str, Any]]]
        if shape == "list":
            items = ((str(item.get("id") or ""), dict(item)) for item in raw)
        elif shape == "grouped":
            items = ((str(item.get("id") or ""), {**item, "country": group.get("country"), "city": group.get("city")})
                     for group in raw for item in group.get("accommodations", []))
        else:
            items = ((str(key), dict(value)) for key, value in raw.items())
        for entity_id, data in items:
            if not entity_id:
                raise RebuildError(f"{file_name}: a record has no id")
            records.append({"category": category, "entity_id": entity_id,
                            "name": str(data.get("name") or entity_id), "data": data, "seed_file": file_name})
    return records


def build_entity(record: Dict[str, Any], seed_sha256: str) -> Dict[str, Any]:
    """The stored JSON for one curated record. Deterministic: same input, same output."""
    category, data = record["category"], record["data"]
    source_url = _real_url(data.get("source_url")) or _real_url(data.get("official_source"))
    unsupported = [f for f in UNSUPPORTED_CLAIMS.get(category, ()) if f in data]
    return {
        "entity_id": record["entity_id"],
        "category": category,
        "name": record["name"],
        "data": data,
        "last_updated": _seed_date(data.get("last_updated")),
        "conflict_warning": None,
        "provenance": {
            "source": f"GoCare seed file {record['seed_file']}",
            "source_url": source_url,
            "source_title": None,
            "source_published_date": None,
            "retrieved_date": None,
            "timestamp": None,
            "verification_status": RECORDED_UNVERIFIED if source_url else UNKNOWN,
            "verified_date": None,
            "is_mock_data": False,
            "ingestion": {"method": METHOD, "seed_file": record["seed_file"], "seed_sha256": seed_sha256},
        },
        "claims": {"unsupported_fields": unsupported},
    }


def _old_rows(source_db: Path) -> List[Tuple[str, str, str, str, Optional[str]]]:
    with closing(sqlite3.connect(f"{source_db.as_uri()}?mode=ro", uri=True)) as db:
        return db.execute("SELECT entity_id, category, name, full_json, last_updated FROM knowledge_entities "
                          "ORDER BY entity_id").fetchall()


def rebuild(source_db: Path, out_db: Path, data_dir: Path = DATA_DIR) -> Dict[str, Any]:
    """Write a new database at out_db; return a field-level fidelity report.

    Refuses to overwrite an existing file. The source database is only read.
    """
    out_db = Path(out_db)
    if out_db.exists():
        raise RebuildError(f"{out_db} already exists; the rebuild never overwrites a database")
    records = seed_records(data_dir)
    seen: Dict[str, str] = {}
    for r in records:
        if r["entity_id"] in seen:
            raise RebuildError(f"duplicate id {r['entity_id']!r} in {seen[r['entity_id']]} and {r['seed_file']}")
        seen[r["entity_id"]] = r["seed_file"]

    old = _old_rows(Path(source_db))
    copied = [row for row in old if row[1] in COPIED_CATEGORIES]
    clashes = sorted(set(seen) & {row[0] for row in copied})
    if clashes:
        raise RebuildError(f"curated ids clash with copied rows: {clashes}")
    old_curated = {row[0]: row for row in old if row[1] in CURATED_CATEGORIES}

    hashes = {name: _sha256(data_dir / name) for name, _, _ in CURATED}
    entities = [build_entity(r, hashes[r["seed_file"]]) for r in records]

    out_db.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(out_db)) as db:
        db.execute(CREATE_TABLE_SQL)
        db.executemany("INSERT INTO knowledge_entities VALUES (?, ?, ?, ?, ?)",
                       [(e["entity_id"], e["category"], e["name"], json.dumps(e, ensure_ascii=False, sort_keys=True),
                         e["last_updated"]) for e in entities])
        db.executemany("INSERT INTO knowledge_entities VALUES (?, ?, ?, ?, ?)", copied)
        db.commit()

    return fidelity_report(records, out_db, old_curated, len(copied), hashes)


def fidelity_report(records: List[Dict[str, Any]], out_db: Path, old_curated: Dict[str, tuple],
                    copied_count: int, hashes: Dict[str, str]) -> Dict[str, Any]:
    """Compare every seed record with its rebuilt row, field by field, and with the old row."""
    with closing(sqlite3.connect(f"{Path(out_db).as_uri()}?mode=ro", uri=True)) as db:
        rows = {r[0]: r for r in db.execute("SELECT entity_id, category, name, full_json, last_updated "
                                             "FROM knowledge_entities")}
    per_record, mismatches = [], 0
    for r in records:
        row = rows.get(r["entity_id"])
        stored = json.loads(row[3]) if row else {}
        fields = {k: stored.get("data", {}).get(k) == v for k, v in r["data"].items()}
        extra = sorted(set(stored.get("data", {})) - set(r["data"]))
        bad = [k for k, ok in fields.items() if not ok]
        mismatches += len(bad) + len(extra) + (0 if row else 1)
        old = old_curated.get(r["entity_id"])
        old_data = (json.loads(old[3]).get("data") or {}) if old else {}
        per_record.append({
            "entity_id": r["entity_id"], "category": r["category"], "present": row is not None,
            "fields_checked": len(fields), "field_mismatches": bad, "unexpected_fields": extra,
            "name_equal": bool(row) and row[2] == r["name"],
            "last_updated": {"seed": _seed_date(r["data"].get("last_updated")), "rebuilt": row[4] if row else None,
                             "previous_db": old[4] if old else None},
            "previous_db_only_fields_dropped": sorted(set(old_data) - set(r["data"])),
            "seed_fields_restored": sorted(set(r["data"]) - set(old_data)),
            "verification_status": stored.get("provenance", {}).get("verification_status"),
            "source_url": stored.get("provenance", {}).get("source_url"),
            "unsupported_fields": stored.get("claims", {}).get("unsupported_fields"),
        })
    counts: Dict[str, int] = {}
    for row in rows.values():
        counts[row[1]] = counts.get(row[1], 0) + 1
    return {
        "method": METHOD, "seed_sha256": hashes, "out_db_sha256": _sha256(Path(out_db)),
        "curated_records": len(records), "copied_rows": copied_count, "rows_by_category": dict(sorted(counts.items())),
        "previous_curated_ids_missing": sorted(set(old_curated) - {r["entity_id"] for r in records}),
        "new_curated_ids": sorted({r["entity_id"] for r in records} - set(old_curated)),
        "total_field_mismatches": mismatches, "records": per_record,
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--source-db", required=True, type=Path, help="current database (read only)")
    parser.add_argument("--out", required=True, type=Path, help="new database path (must not exist)")
    parser.add_argument("--report", type=Path, help="write the fidelity report here (must not exist)")
    args = parser.parse_args(argv)
    if args.report is not None and args.report.exists():
        raise RebuildError(f"{args.report} already exists")
    report = rebuild(args.source_db, args.out)
    text = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    if args.report is not None:
        args.report.write_text(text, encoding="utf-8")
    summary = {k: report[k] for k in ("curated_records", "copied_rows", "rows_by_category",
                                      "total_field_mismatches", "out_db_sha256")}
    print(json.dumps(summary, indent=2))
    return 0 if report["total_field_mismatches"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
