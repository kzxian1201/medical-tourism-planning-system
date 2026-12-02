"""Deterministic replay of the live planner's knowledge-base lookups against a COPY of the runtime KB.

  PYTHON_DOTENV_DISABLED=1 POSTGRES_URI= .venv/Scripts/python.exe \
      -m ai_service.evaluation.engineering_completion_2026_12.agent.replay_planner_retrieval

Inputs (no model call, no network):
  * the categories the live planner (gemini-3.5-flash-lite) sent, in order, read from the application log of the
    live pass (log/12_01_2026_18_40_30.log, "[Medical KB] category=..." lines);
  * the user inputs of the live scenarios (final_closure_2026_12 live_pass_results.json).
The live tool QUERY strings were not logged (only the category is), so each lookup is replayed with the scenario's
user input as the query. This is a RECONSTRUCTION of the query text, labelled as such; the categories are exact.

Configurations compared on each lookup:
  before     exact category filter (category normalisation bypassed), keyword strategy: the pre-fix behaviour
  after_kw   category normalisation, keyword strategy (production default)
  after_bm25 category normalisation, bm25 strategy (GOWELL_KB_RETRIEVAL=bm25)
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import re
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from ai_service.src.agentic.tools import medical_knowledge_base_tool as kbt

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
LOG = REPO / "log" / "12_01_2026_18_40_30.log"
LIVE = REPO / "ai_service" / "evaluation" / "final_closure_2026_12" / "live" / "results" / "agent_live" / "live_pass_results.json"
KB = REPO / "ai_service" / "src" / "db" / "medical_knowledge.db"
CAT = re.compile(r"\[Medical KB\] category='([^']+)'")


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


async def lookup(db_dir: Path, strategy: str, category: str, query: str, exact: bool):
    tool = kbt.create_medical_knowledge_base_tool(SimpleNamespace(storage=SimpleNamespace(db_dir=db_dir),
                                                                  kb_retrieval=strategy))
    if exact:  # pre-fix behaviour: the requested category is used as given
        with mock.patch.object(kbt, "normalize_category", lambda requested, available: requested):
            out = await tool.ainvoke({"category": category, "query": query})
    else:
        out = await tool.ainvoke({"category": category, "query": query})
    return {"status": out.status.value, "n": len(out.results), "ids": [r["_entity_id"] for r in out.results],
            "category_used": out.category, "unknown_category": bool(out.available_categories),
            "strategy": out.retrieval_strategy,
            "verification": [r["_verification_status"] for r in out.results]}


def main() -> int:
    # Lookups are grouped into planner runs by the ToolCallLimitExceededError line that ended each run, and
    # the runs are matched, in order, to the live results whose planner made 7 model calls (6 executed lookups
    # + the refused 7th request). Verification 2026-12-01: those are L01 #1, L01 #2 and L07.
    blocks, current = [], []
    for line in LOG.read_text(encoding="utf-8", errors="replace").splitlines():
        m = CAT.search(line)
        if m:
            current.append(m.group(1))
        elif "ToolCallLimitExceededError: Tool call limit reached" in line and current:
            blocks.append(current)
            current = []
    if current:
        raise SystemExit(f"lookups after the last tool-limit stop: {current}")
    live = json.loads(LIVE.read_text(encoding="utf-8"))
    limit_runs = [r for r in live["results"] if len(r["model_rows"]) == 7]
    if len(limit_runs) != len(blocks):
        raise SystemExit(f"{len(blocks)} lookup blocks but {len(limit_runs)} tool-limit runs")
    plan = []
    for run, cats in zip(limit_runs, blocks):
        start = next(s for s in run["steps"] if s.get("step") == "start")
        plan += [(f"{run['scenario']}#{run['repeat']}", start["request"]["user_input"], c) for c in cats]
    categories = [c for _, _, c in plan]
    rows = []
    with tempfile.TemporaryDirectory(prefix="gowell-replay-", ignore_cleanup_errors=True) as tmp:
        shutil.copy2(KB, Path(tmp) / "medical_knowledge.db")
        loop = asyncio.new_event_loop()
        try:
            for i, (run_id, query, cat) in enumerate(plan, 1):
                row = {"lookup": i, "run": run_id, "category_logged": cat, "query_reconstructed": query}
                for name, strategy, exact in (("before", "keyword", True), ("after_kw", "keyword", False),
                                              ("after_bm25", "bm25", False)):
                    row[name] = loop.run_until_complete(lookup(Path(tmp), strategy, cat, query, exact))
                rows.append(row)
        finally:
            loop.close()

    def summary(name):
        return {"lookups": len(rows), "with_results": sum(1 for r in rows if r[name]["n"]),
                "zero_results": sum(1 for r in rows if not r[name]["n"]),
                "unknown_category_messages": sum(1 for r in rows if r[name]["unknown_category"])}

    out = {
        "run_id": "planner-replay-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"),
        "inputs": {"log": str(LOG.relative_to(REPO)).replace("\\", "/"), "log_sha256": sha(LOG),
                   "live_results_sha256": sha(LIVE), "kb_sha256": sha(KB),
                   "categories_logged": categories,
                   "runs": [{"run": f"{r['scenario']}#{r['repeat']}", "lookups": len(b)} for r, b in zip(limit_runs, blocks)],
                   "query_note": "RECONSTRUCTED: the live tool query strings were not logged; each lookup uses the "
                                 "user input of the run it belongs to. Categories are exact."},
        "summary": {k: summary(k) for k in ("before", "after_kw", "after_bm25")},
        "rows": rows,
        "result_kind": "DETERMINISTIC_REPLAY (no model call)",
    }
    dest = HERE / "results" / f"{out['run_id']}.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"written": str(dest.relative_to(REPO)), "summary": out["summary"],
                      "categories": sorted(set(categories))}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
