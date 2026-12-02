"""Knowledge-base lookup evaluation (deterministic, offline, read-only).

Runs kb_lookup_cases.json against the two real lookups in the application:
the `medical_knowledge_base` tool and the E-4 catalogue matcher. The knowledge
base is copied to a temporary folder first, so the real file is never opened
for writing. No model, network or provider is used.

    python ai_service/evaluation/run_kb_lookup_eval.py [--out results.json]

Metrics (each over the cases it applies to, per system; never pooled across systems):
  top1            answerable cases whose first result is the expected entity
  recall_at_3     mean share of the expected entities among the first 3 results
  mrr             mean of 1/rank of the first expected entity (0 when absent)
  abstention      not-in-KB cases that returned nothing
  ambiguity_safe  kb_tool: every result is one of the acceptable entities and at least
                  one is returned; catalogue: no match is claimed (abstains)
  provenance      returned entities whose source is named and whose record date equals
                  the knowledge base's own date for that record (a known date only)
  date_faithful   returned entities whose reported date equals the stored date, where an
                  unknown stored date reported as unknown also counts (added for DATA-02,
                  whose rebuilt records have no date unless the seed states one)

    python ai_service/evaluation/run_kb_lookup_eval.py --db <other.db>   evaluate another database copy
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import shutil
import sqlite3
import sys
import tempfile
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ai_service.src.agentic.tools.medical_catalogue import load_catalogue  # noqa: E402
from ai_service.src.agentic.tools.medical_knowledge_base_tool import create_medical_knowledge_base_tool  # noqa: E402

HERE = Path(__file__).resolve().parent
CASES = HERE / "kb_lookup_cases.json"
DB = ROOT / "ai_service" / "src" / "db" / "medical_knowledge.db"
ANSWERABLE = {"exact", "partial", "abbreviation", "variant"}
SYSTEMS = ("kb_tool", "catalogue")
CATALOGUE_CATEGORIES = {"hospital", "treatment"}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _record_dates(db_file: Path) -> dict:
    # closing(): a bare `with sqlite3.connect()` leaves the file open on Windows.
    with closing(sqlite3.connect(f"{db_file.as_uri()}?mode=ro", uri=True)) as con:
        return {eid: (str(lu)[:10] if lu else None)
                for eid, lu in con.execute("SELECT entity_id, last_updated FROM knowledge_entities")}


async def _kb_tool(tool, case) -> list:
    out = await tool.ainvoke({"category": case["category"], "query": case["query"]})
    return [{"id": r.get("_entity_id"),
             "source": (r.get("provenance") or {}).get("source"),
             "date": str(r.get("_last_updated") or "")[:10] or None}
            for r in out.results]


def _catalogue(catalogue, case) -> list:
    ref = catalogue.match(case["category"], case["query"])
    return [] if ref is None else [{"id": ref.entity_id, "source": ref.source, "date": ref.last_updated}]


def _applies(case, system) -> bool:
    if "systems" in case:
        return system in case["systems"]
    return system == "kb_tool" or case["category"] in CATALOGUE_CATEGORIES


def _score(case, system, results, dates) -> dict:
    ids = [r["id"] for r in results]
    row = {"case": case["id"], "type": case["type"], "system": system, "returned": ids}
    if case["type"] in ANSWERABLE:
        expected = case["expected"]
        rank = next((i + 1 for i, x in enumerate(ids) if x in expected), None)
        row.update(top1=bool(ids) and ids[0] in expected,
                   recall_at_3=len(set(ids[:3]) & set(expected)) / len(expected),
                   rr=(1 / rank) if rank else 0.0)
    elif case["type"] == "ambiguous":
        acceptable = set(case["acceptable"])
        safe = (not ids) if system == "catalogue" else (bool(ids) and set(ids) <= acceptable)
        row.update(ambiguity_safe=safe, acceptable_covered=len(set(ids) & acceptable), acceptable_total=len(acceptable))
    elif case["type"] == "not_in_kb":
        row.update(abstained=not ids)
    row["provenance"] = [{"id": r["id"], "source_named": bool(r["source"]),
                          "date_matches_record": r["date"] is not None and r["date"] == dates.get(r["id"]),
                          "date_faithful": r["date"] == dates.get(r["id"])}
                         for r in results]
    return row


def _summary(rows) -> dict:
    out = {}
    for system in SYSTEMS:
        mine = [r for r in rows if r["system"] == system]
        ans = [r for r in mine if r["type"] in ANSWERABLE]
        amb = [r for r in mine if r["type"] == "ambiguous"]
        nik = [r for r in mine if r["type"] == "not_in_kb"]
        prov = [p for r in mine for p in r["provenance"]]

        def ratio(hits, total):
            return {"hits": hits, "total": total, "rate": round(hits / total, 3) if total else None}

        out[system] = {
            "cases": len(mine),
            "top1": ratio(sum(r["top1"] for r in ans), len(ans)),
            "recall_at_3": round(sum(r["recall_at_3"] for r in ans) / len(ans), 3) if ans else None,
            "mrr": round(sum(r["rr"] for r in ans) / len(ans), 3) if ans else None,
            "abstention": ratio(sum(r["abstained"] for r in nik), len(nik)),
            "ambiguity_safe": ratio(sum(r["ambiguity_safe"] for r in amb), len(amb)),
            "provenance_source_named": ratio(sum(p["source_named"] for p in prov), len(prov)),
            "provenance_date_matches_record": ratio(sum(p["date_matches_record"] for p in prov), len(prov)),
            "provenance_date_faithful": ratio(sum(p["date_faithful"] for p in prov), len(prov)),
        }
    return out


async def main(out_path: Path | None, db: Path = DB, strategy: str = "keyword") -> dict:
    """strategy: the KB tool retrieval strategy. Default keyword: this script reproduces the reviewed 2026-11-17/18
    keyword baseline; the runtime default became bm25 on 2026-12-02, so the baseline strategy is now explicit."""
    spec = json.loads(CASES.read_text(encoding="utf-8"))
    if not db.exists():
        raise SystemExit(f"Knowledge base not found: {db}")
    with tempfile.TemporaryDirectory(prefix="gowell-kb-eval-") as tmp:
        copy = Path(tmp) / "medical_knowledge.db"
        shutil.copyfile(db, copy)
        config = SimpleNamespace(storage=SimpleNamespace(db_dir=Path(tmp)), kb_retrieval=strategy)
        tool = create_medical_knowledge_base_tool(config)
        catalogue = load_catalogue(config)
        dates = _record_dates(copy)
        rows = []
        for case in spec["cases"]:
            if _applies(case, "kb_tool"):
                rows.append(_score(case, "kb_tool", await _kb_tool(tool, case), dates))
            if _applies(case, "catalogue"):
                rows.append(_score(case, "catalogue", _catalogue(catalogue, case), dates))
    result = {"dataset_id": spec["dataset_id"], "execution_mode": "deterministic", "db_sha256": _sha256(db),
              "summary": _summary(rows), "rows": rows}
    if out_path is not None:
        out_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--db", type=Path, default=DB, help="database to evaluate (copied first; default: the app's)")
    args = parser.parse_args()
    res = asyncio.run(main(args.out, args.db))
    print(json.dumps(res["summary"], indent=2))
