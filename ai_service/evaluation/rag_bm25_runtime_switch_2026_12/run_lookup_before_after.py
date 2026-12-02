"""Reviewed KB lookup dataset (kb_lookup_cases.json, 30 cases) under keyword (rollback) and bm25 (new default).

  PYTHON_DOTENV_DISABLED=1 POSTGRES_URI= .venv/Scripts/python.exe -m \
      ai_service.evaluation.rag_bm25_runtime_switch_2026_12.run_lookup_before_after

Uses the existing evaluator run_kb_lookup_eval.main (unchanged scoring; strategy now an explicit argument) on a copy
of the runtime KB. Evidence class: DETERMINISTIC_TEST (real tool; no model call).
"""
from __future__ import annotations

import asyncio
import hashlib
import importlib.util
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
EVAL = REPO / "ai_service" / "evaluation"


def main() -> int:
    spec = importlib.util.spec_from_file_location("kb_eval", EVAL / "run_kb_lookup_eval.py")
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    res = {s: asyncio.run(runner.main(None, runner.DB, strategy=s)) for s in ("keyword", "bm25")}
    kw = {(r["case"], r["system"]): r for r in res["keyword"]["rows"]}
    changed = []
    for r in res["bm25"]["rows"]:
        a = kw[(r["case"], r["system"])]
        if r["system"] == "kb_tool" and a["returned"] != r["returned"]:
            changed.append({"case": r["case"], "keyword": a["returned"], "bm25": r["returned"]})
    # Tool status on the reviewed not_in_kb / ambiguous cases: "unresolved" = empty result OR status partial.
    import shutil, tempfile
    from types import SimpleNamespace
    from ai_service.src.agentic.tools.medical_knowledge_base_tool import create_medical_knowledge_base_tool
    cases = json.loads((EVAL / "kb_lookup_cases.json").read_text(encoding="utf-8"))["cases"]
    status = {}
    with tempfile.TemporaryDirectory(prefix="gowell-lookup-", ignore_cleanup_errors=True) as tmp:
        shutil.copy2(runner.DB, Path(tmp) / "medical_knowledge.db")
        for strategy in ("keyword", "bm25"):
            tool = create_medical_knowledge_base_tool(SimpleNamespace(storage=SimpleNamespace(db_dir=Path(tmp)),
                                                                      kb_retrieval=strategy))
            rows = []
            for c in cases:
                if c["type"] not in ("not_in_kb", "ambiguous"):
                    continue
                o = asyncio.run(tool.ainvoke({"category": c["category"], "query": c["query"]}))
                rows.append({"case": c["id"], "type": c["type"], "status": o.status.value, "n_results": len(o.results),
                             "unresolved": (not o.results) or o.status.value != "success"})
            status[strategy] = {"rows": rows, "unresolved": f"{sum(r['unresolved'] for r in rows)}/{len(rows)}"}
    out = {"cases_sha256": hashlib.sha256((EVAL / "kb_lookup_cases.json").read_bytes()).hexdigest(),
           "db_sha256": res["bm25"]["db_sha256"],
           "summary": {s: res[s]["summary"]["kb_tool"] for s in res},
           "catalogue_summary_identical": res["keyword"]["summary"]["catalogue"] == res["bm25"]["summary"]["catalogue"],
           "kb_tool_cases_with_different_results": changed,
           "not_in_kb_and_ambiguous_status": status,
           "evidence_class": "DETERMINISTIC_TEST (real tool, real KB copy, no model call)"}
    dest = HERE / "results" / "lookup_dataset_keyword_vs_bm25.json"
    dest.parent.mkdir(exist_ok=True)
    dest.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
