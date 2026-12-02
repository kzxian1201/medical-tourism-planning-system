"""Post-IC-1 re-run of the RKB-PQ v1.0 benchmark (closure, 2026-12-02).

  PYTHON_DOTENV_DISABLED=1 POSTGRES_URI= .venv/Scripts/python.exe -m \
      ai_service.evaluation.engineering_completion_2026_12.evaluation_cycle_20261202.closure_20261202.run_post_ic1_rkb

Reuses rkb/run_rkb_benchmark.run UNCHANGED (same dataset, same precomputed vectors, same seeds) but writes into
closure_20261202/results/ so the 2 Dec pre-fix results (listed in the 2 Dec SHA256 manifest) are preserved.
The vectors and texts are copied in (texts are re-exported first and must be byte-identical: IC-1 filters after
ranking, so the texts the tool ranks must not change). Then compares pre-fix vs post-fix per query.
Evidence class: OFFLINE_BENCHMARK (real tool code path).
"""
from __future__ import annotations

import glob
import hashlib
import json
import shutil
import tempfile
from pathlib import Path

from ai_service.evaluation.engineering_completion_2026_12.evaluation_cycle_20261202.rkb import run_rkb_benchmark as rb
from ai_service.src.agentic.policies import treatment_identity as ti

HERE = Path(__file__).resolve().parent
OUT = HERE / "results"
PRE = Path(sorted(glob.glob(str(rb.RES / "rkb-pq-*.json")))[-1])


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main() -> int:
    OUT.mkdir(exist_ok=True)
    queries = json.loads(rb.DATASET.read_text(encoding="utf-8"))["queries"]
    original_res = rb.RES
    with tempfile.TemporaryDirectory(prefix="gowell-rkb-ic1-", ignore_cleanup_errors=True) as tmp:
        shutil.copy2(rb.KB, Path(tmp) / "medical_knowledge.db")
        rb.RES = OUT
        rb.export(Path(tmp), queries)                       # re-export into closure results
        if sha(OUT / "rkb_texts.json") != sha(original_res / "rkb_texts.json"):
            raise SystemExit("ranked texts changed after IC-1: precomputed vectors would not apply")
        shutil.copy2(original_res / "rkb_vectors.npz", OUT / "rkb_vectors.npz")
        rb.run(Path(tmp), queries)
        rb.RES = original_res
    post_path = Path(sorted(glob.glob(str(OUT / "rkb-pq-*.json")))[-1])
    pre, post = json.loads(PRE.read_text(encoding="utf-8")), json.loads(post_path.read_text(encoding="utf-8"))
    pq_pre = {r["query_id"]: r for r in pre["per_query"]}
    changed, incompatible_returned = [], {m: {"pre": 0, "post": 0} for m in rb.METHODS}
    names = json.loads((OUT / "rkb_texts.json").read_text(encoding="utf-8"))  # noqa: F841 (provenance only)
    import sqlite3
    con = sqlite3.connect(f"file:{rb.KB}?mode=ro", uri=True)
    name_of = dict(con.execute("SELECT entity_id, name FROM knowledge_entities WHERE category='treatment'"))
    con.close()
    for r in post["per_query"]:
        a = pq_pre[r["query_id"]]
        for m in rb.METHODS:
            if a[m]["ids"] != r[m]["ids"]:
                changed.append({"query_id": r["query_id"], "query": r["query"], "category": r["category"],
                                "kind": r["kind"], "method": m, "pre": a[m]["ids"], "post": r[m]["ids"]})
            if r["category"] == "treatment":
                for tag, ids in (("pre", a[m]["ids"]), ("post", r[m]["ids"])):
                    incompatible_returned[m][tag] += sum(
                        1 for i in ids if ti.compare(r["query"], name_of[i]).outcome == ti.INCOMPATIBLE)
    abst = "abstention (UNANSWERABLE + OUT_OF_SCOPE_CLINICAL)"
    comparison = {
        "pre_fix_run": PRE.name, "pre_fix_sha256": sha(PRE), "post_fix_run": post_path.name, "post_fix_sha256": sha(post_path),
        "texts_identical": True,
        "primary_endpoint_nDCG@3_held_out": {"pre": pre["primary_endpoint"]["values"], "post": post["primary_endpoint"]["values"]},
        "primary_holm_post": post["primary_endpoint"]["comparisons"]["holm_p"],
        "abstention_returned_any": {m: {"pre": pre[abst][m]["returned_any"], "post": post[abst][m]["returned_any"],
                                        "n": post[abst][m]["n"], "post_ids": post[abst][m]["query_ids_returning_records"]}
                                    for m in rb.METHODS},
        "incompatible_treatment_records_returned (rule applied to query vs record name)": incompatible_returned,
        "answerable_hit@3_all": {m: {"pre": pre["all_answerable"][m]["hit@3"], "post": post["all_answerable"][m]["hit@3"]}
                                 for m in rb.METHODS},
        "changed_rankings": changed,
        "evidence_class": "OFFLINE_BENCHMARK (real tool code path; precomputed vectors; AI-authored queries)",
    }
    (OUT / "post_ic1_comparison.json").write_text(json.dumps(comparison, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in comparison.items() if k != "changed_rankings"}, indent=1))
    print("changed:", [(c["query_id"], c["method"], c["pre"], c["post"]) for c in changed])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
