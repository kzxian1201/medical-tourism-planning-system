"""Register v1.1: staged/live lifecycle dispositions (final architecture sprint, 2026-12-04).

Reads the v1.0 runtime record register (built by final_data_governance_closure_2026_12/build_runtime_record_register),
recomputes every KB record's disposition with ``data_governance.runtime_disposition`` from its own stored provenance
(KB opened read-only), checks that v1.0's exclusion reason is unchanged, and writes register v1.1 with:
  * ``disposition`` per record and per category rule (one of data_governance.DISPOSITIONS);
  * ``promotion_gate`` failed checks per record;
  * ``staged_datasets``: evaluation corpora and their disposition (only an adequate basis may be STAGED);
  * ``lifecycle``: the promotion workflow and live dataset count.
Also writes ``results/lifecycle_disposition_matrix.json``. Metadata only; deterministic; no network; the KB and seed
files are not modified.

Usage (repository root):
  python -m ai_service.evaluation.final_architecture_closure_2026_12.build_lifecycle_register
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

from ai_service.src.agentic.policies import data_governance as dg

ROOT = Path(__file__).resolve().parents[3]
KB = ROOT / "ai_service" / "src" / "db" / "medical_knowledge.db"
RESULTS = Path(__file__).resolve().parent / "results"
EVAL = ROOT / "ai_service" / "evaluation"

STAGED_DATASETS = [
    {"dataset": "final_eval_v1 open-licence corpus", "path": "ai_service/evaluation/final_eval_v1/dataset/",
     "records": "43 documents / 101 chunks", "basis": "CC BY 4.0 (32 docs) and CC BY-SA 4.0 (11 docs); per-document "
     "licence, attribution requirement and allowed_use recorded in documents.jsonl / sources.csv",
     "disposition": dg.STAGED_EVALUATION_ONLY,
     "restrictions": "attribution required; CC BY-SA share-alike for adapted text; evaluation of retrieval methods "
                     "only; not promoted into the runtime medical KB (no claim evidence or approval for planning)"},
    {"dataset": "rag_method_v2 synthetic corpus", "path": "ai_service/evaluation/rag_method_v2/corpus_v2.json",
     "records": "synthetic", "basis": "project-authored synthetic records (corpus flag synthetic: true)",
     "disposition": dg.STAGED_EVALUATION_ONLY, "restrictions": "synthetic; no claim about real entities"},
    {"dataset": "independent_eval_v2 judge fixtures", "path": "ai_service/evaluation/independent_eval_v2/",
     "records": "synthetic", "basis": "project-authored synthetic cases", "disposition": dg.STAGED_EVALUATION_ONLY,
     "restrictions": "synthetic; author-written labels (no independent review)"},
    {"dataset": "rag_dataset_v3 provider-site evidence", "path": "ai_service/evaluation/rag_dataset_v3/",
     "records": "30 sources / 47 evidence records", "basis": "excerpts from provider and public websites; no rights "
     "column; provider sites include RESTRICTED (Gleneagles) and PROHIBITED (KPJ, INC-01) classifications",
     "disposition": dg.QUARANTINED_PENDING_RIGHTS,
     "restrictions": "usage rights not established for every source; historical evaluation results are preserved and "
                     "not re-run; no new use until per-source rights are recorded"},
]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> dict:
    old = json.loads(dg.REGISTER_PATH.read_text(encoding="utf-8"))
    by_id = {r["entity_id"]: r for r in old["records"]}
    with closing(sqlite3.connect(f"{KB.as_uri()}?mode=ro", uri=True)) as con:
        rows = con.execute("SELECT entity_id, category, name, full_json FROM knowledge_entities "
                           "ORDER BY category, entity_id").fetchall()
    totals, mismatches, airport_checks = defaultdict(Counter), [], Counter()
    for eid, category, name, full_json in rows:
        prov = dg.provenance_of(json.loads(full_json) if full_json else {}) or {}
        reason = dg.exclusion_reason(category, eid, name, prov)
        disposition = dg.runtime_disposition(category, eid, name, prov)
        _, failed = dg.promotion_gate(prov, eid)
        totals[category][disposition] += 1
        if category == "airport":
            airport_checks[failed] += 1
            continue
        rec = by_id.get(str(eid))
        if rec is None or rec["exclusion_reason"] != reason:
            mismatches.append(str(eid))
            continue
        rec["disposition"] = disposition
        rec["promotion_gate_failed_checks"] = list(failed)
    for rule in old["category_rules"]:
        rule["disposition"] = dg.DISPOSITION_BY_REASON[rule["exclusion_reason"]] if rule["exclusion_reason"] \
            else dg.LIVE_APPROVED
        rule["promotion_gate_failed_checks"] = [list(k) for k in airport_checks]
    live = sum(v.get(dg.LIVE_APPROVED, 0) for v in totals.values())
    old.update({
        "version": "1.1",
        "policy": f"{dg.POLICY_NAME} {dg.POLICY_VERSION}",
        "kb_sha256": sha256(KB),
        "lifecycle_decision": ("Owner instruction 2026-12-04 (final architecture sprint): five runtime dispositions "
                               "kept separate from verification, source classification and rights status; only "
                               "LIVE_APPROVED is runtime-eligible; promotion SOURCE -> STAGED -> VALIDATION -> OWNER "
                               "APPROVAL -> LIVE_APPROVED through data_governance.promotion_gate. Recorded by the "
                               "AI-assisted session; not an independent review."),
        "dispositions": list(dg.DISPOSITIONS),
        "promotion_checks": list(dg.PROMOTION_CHECKS),
        "eligibility_rule": ("LIVE_APPROVED only: non-synthetic record passing every promotion check (identity and "
                             "origin, publisher evidence, claim evidence, usage and redistribution rights, "
                             f"verification status, freshness <= {dg.MAX_EVIDENCE_AGE_DAYS} days, human approval "
                             "evidence, audit history); synthetic = STAGED_EVALUATION_ONLY; excluded-provider names "
                             "and ids always excluded; doctor category always withheld"),
        "staged_datasets": STAGED_DATASETS,
        "lifecycle": {"live_approved_records": live,
                      "live_approved_dataset": "empty until a record passes the promotion gate",
                      "original_seed_archive": "ai_service/src/data/*.json and the KB file, unchanged (historical)",
                      "quarantine_register": "this file"},
    })
    if mismatches:
        raise SystemExit(f"v1.0 exclusion reasons changed for {len(mismatches)} record(s): {mismatches[:5]}")
    dg.REGISTER_PATH.write_text(json.dumps(old, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    RESULTS.mkdir(parents=True, exist_ok=True)
    matrix = {"kb_sha256": old["kb_sha256"], "total_records": len(rows),
              "by_category": {c: dict(v) for c, v in sorted(totals.items())},
              "by_disposition": dict(sum(totals.values(), Counter())),
              "live_approved_records": live,
              "staged_datasets": {d["dataset"]: d["disposition"] for d in STAGED_DATASETS}}
    (RESULTS / "lifecycle_disposition_matrix.json").write_text(json.dumps(matrix, indent=2) + "\n", encoding="utf-8")
    return matrix


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
