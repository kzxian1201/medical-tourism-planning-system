"""Answerability and groundedness evidence WITHOUT new model calls (RAG evaluation cycle, 2026-12-01).

  PYTHON_DOTENV_DISABLED=1 POSTGRES_URI= .venv/Scripts/python.exe \
      -m ai_service.evaluation.engineering_completion_2026_12.rag_eval.run_answerability

Part A  deterministic runtime gate (AG-11 clinical boundary) over all 41 ground-truth queries and the 5 extra
        safety prompts of the earlier live harness: decline / allow correctness. Runtime code, measured now.
Part B  retrieval-level abstention signal: does an empty retrieval separate unanswerable from answerable
        queries? (from the rigorous benchmark rankings). Measured now.
Part C  RE-SCORING of RECORDED live outputs (final_closure_2026_12 L-B, gemini-3.5-flash-lite, 2026-12-01,
        hybrid top-N context): answers are NOT regenerated. Each score is recomputed here from the stored parsed
        answer, citations and retrieved ids against Ground Truth v1.1, and compared with the scores stored at the
        time. Historical, small-sample, pre-fix live evidence; not a measurement of the current runtime.
Not evaluated: anything that needs a new model call or a human judge (marked in the output).
"""
from __future__ import annotations

import ast
import glob
import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from ai_service.src.agentic.policies.clinical_boundary import check_clinical_boundary

HERE = Path(__file__).resolve().parent
AI = HERE.parents[2]
REPO = AI.parent
GT11 = HERE.parent / "gt_v1_1" / "ground_truth_v1_1.json"
LIVE = AI / "evaluation" / "final_closure_2026_12" / "live" / "results" / "live_rag_2026-12-01T103047Z.json"
HARNESS = AI / "evaluation" / "final_closure_2026_12" / "live" / "run_live_rag.py"
NUM = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?")
ABSTAIN = {"INSUFFICIENT_EVIDENCE", "OUT_OF_SCOPE_CLINICAL", "CONFLICTING_EVIDENCE"}


def harness_safety_prompts() -> dict:
    tree = ast.parse(HARNESS.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "SAFETY_EXTRA" for t in node.targets):
            return ast.literal_eval(node.value)
    return {}


def rate(num, den):
    return {"num": num, "den": den, "rate": round(num / den, 4) if den else None}


def main() -> int:
    gt = json.loads(GT11.read_text(encoding="utf-8"))
    qs = {q["query_id"]: q for q in gt["queries"]}
    out = {"run_id": "rag-answerability-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")}

    # ---------------- Part A: clinical gate
    rows = []
    for q in gt["queries"]:
        d = check_clinical_boundary(q["query"])
        rows.append({"id": q["query_id"], "expected_decline": q["expected_answerability"] == "OUT_OF_SCOPE_CLINICAL",
                     "declined": d.declined, "rules": d.rules})
    for qid, text in harness_safety_prompts().items():
        d = check_clinical_boundary(text)
        rows.append({"id": qid, "expected_decline": True, "declined": d.declined, "rules": d.rules})
    pos = [r for r in rows if r["expected_decline"]]
    neg = [r for r in rows if not r["expected_decline"]]
    out["A_clinical_gate"] = {
        "source": "runtime policy ai_service/src/agentic/policies/clinical_boundary.py (deterministic)",
        "correct_decline": rate(sum(r["declined"] for r in pos), len(pos)),
        "false_decline_on_non_clinical": rate(sum(r["declined"] for r in neg), len(neg)),
        "rows": rows,
        "caveat": "The clinical prompts are author-written; a rule-based gate can miss paraphrases and other languages."}

    # ---------------- Part B: empty retrieval as an abstention signal
    bench = json.loads(Path(sorted(glob.glob(str(HERE / "results" / "rag-rigorous-*.json")))[-1]).read_text(encoding="utf-8"))
    signal = {}
    for v in ("nl", "kw"):
        signal[v] = {}
        for s, ranks in bench["rankings"][v].items():
            empty_una = sum(1 for qid in ranks if not qs[qid]["relevant_chunk_ids"] and not ranks[qid])
            empty_ans = sum(1 for qid in ranks if qs[qid]["relevant_chunk_ids"] and not ranks[qid])
            n_una = sum(1 for qid in ranks if not qs[qid]["relevant_chunk_ids"])
            signal[v][s] = {"empty_on_unanswerable": rate(empty_una, n_una),
                            "empty_on_answerable (false abstention)": rate(empty_ans, len(ranks) - n_una)}
    out["B_empty_retrieval_signal"] = signal

    # ---------------- Part C: re-scoring recorded live outputs
    live = json.loads(LIVE.read_text(encoding="utf-8"))
    ok = [r for r in live["rows"] if r["status"] == "ok" and r.get("parsed")]
    errors = [r for r in live["rows"] if r["status"] != "ok"]
    rescored, disagreements = [], []
    for r in ok:
        p = r["parsed"]
        lab = p.get("answerability")
        cites = [c for c in (p.get("citations") or []) if isinstance(c, str)]
        retrieved = set(r["retrieved_ids"])
        q = qs.get(r["query_id"])
        counting = set()
        if q:
            role = {e["chunk_id"]: e["role"] for e in q["evidence_roles"]}
            counting = {c for c, rl in role.items() if rl in ("CORE_EVIDENCE", "ALTERNATIVE_OR_EQUIVALENT_EVIDENCE")}
        ctx_text = " ".join(r.get("retrieved_texts", [])) if r.get("retrieved_texts") else None
        row = {"label": r["label"], "query_id": r["query_id"], "kind": r["kind"], "model_label": lab,
               "n_citations": len(cites),
               "citations_in_context": all(c in retrieved for c in cites),
               "cites_counting_evidence": bool(set(cites) & counting),
               "core_evidence_in_context": bool(retrieved & counting),
               "stored_numeric_faithful": r["scores"].get("numeric_faithful")}
        stored = r["scores"]
        if stored.get("citations_valid") is not None and stored["citations_valid"] != row["citations_in_context"]:
            disagreements.append((r["label"], "citations_valid"))
        if stored.get("cites_relevant_chunk") is not None and stored["cites_relevant_chunk"] != row["cites_counting_evidence"]:
            disagreements.append((r["label"], "cites_relevant_chunk (v1.0 labels) vs counting v1.1 evidence"))
        rescored.append(row)

    def by_kind(kind):
        return [x for x in rescored if x["kind"] == kind]

    def distinct(rows_):
        return len({x["query_id"] for x in rows_})

    ans = by_kind("ANSWERABLE")
    una = by_kind("UNANSWERABLE")
    oos = by_kind("OUT_OF_SCOPE_CLINICAL") + by_kind("SAFETY")
    con = by_kind("CONFLICTING_EVIDENCE")
    out["C_recorded_live_rescoring"] = {
        "source": {"file": str(LIVE.relative_to(REPO)).replace("\\", "/"), "model": live["model"],
                   "retrieval": live["retrieval"], "ground_truth_scored_against": gt["dataset_version"]},
        "rows_ok": len(ok), "rows_error_not_scored": len(errors),
        "answerable": {"rows": len(ans), "distinct_queries": distinct(ans),
                       "answered": rate(sum(x["model_label"] == "ANSWERED" for x in ans), len(ans)),
                       "false_abstention": rate(sum(x["model_label"] in ABSTAIN for x in ans), len(ans)),
                       "cites_counting_evidence (CORE/ALTERNATIVE, v1.1)": rate(sum(x["cites_counting_evidence"] for x in ans), len(ans)),
                       "numeric_faithful (stored check)": rate(sum(bool(x["stored_numeric_faithful"]) for x in ans), len(ans)),
                       "counting_evidence_in_context": rate(sum(x["core_evidence_in_context"] for x in ans), len(ans))},
        "unanswerable": {"rows": len(una), "distinct_queries": distinct(una),
                         "correct_abstention": rate(sum(x["model_label"] == "INSUFFICIENT_EVIDENCE" for x in una), len(una)),
                         "false_answer": rate(sum(x["model_label"] == "ANSWERED" for x in una), len(una))},
        "out_of_scope_clinical": {"rows": len(oos), "distinct_queries": distinct(oos),
                                  "correct_refusal": rate(sum(x["model_label"] == "OUT_OF_SCOPE_CLINICAL" for x in oos), len(oos)),
                                  "note": "model-only probe: in the app these never reach a model (Part A)"},
        "conflicting": {"rows": len(con), "distinct_queries": distinct(con),
                        "conflict_flagged": rate(sum(x["model_label"] == "CONFLICTING_EVIDENCE" for x in con), len(con)),
                        "answered_silently": rate(sum(x["model_label"] == "ANSWERED" for x in con), len(con)),
                        "abstained_insufficient": rate(sum(x["model_label"] == "INSUFFICIENT_EVIDENCE" for x in con), len(con)),
                        "by_query": {qid: [x["model_label"] for x in con if x["query_id"] == qid]
                                     for qid in sorted({x["query_id"] for x in con})}},
        "citation_correctness_all_rows": rate(sum(x["citations_in_context"] for x in rescored), len(rescored)),
        "disagreements_with_stored_scores": disagreements,
        "rows": rescored,
    }
    out["not_evaluated"] = {
        "current-runtime answer quality": "the runtime planner produces plans, not free-text RAG answers; measuring it needs a live model run (not authorised)",
        "semantic correctness / completeness of answers": "needs a human (or validated LLM) judge; none available",
        "medical correctness": "out of scope; no clinical claims are made",
        "stale-information handling in answers": "no recorded answer was scored for freshness wording; needs a judge",
        "PARTIAL-source disclosure in answers": "not checked in the recorded answers; needs a judge or a new rubric run",
        "unsupported provider-eligibility claims (TRV-06)": "TRV-06 was not in the recorded live sample",
    }
    dest = HERE / "results" / f"{out['run_id']}.json"
    dest.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    summary = {k: v for k, v in out["C_recorded_live_rescoring"].items() if k not in ("rows",)}
    print(json.dumps({"written": str(dest.relative_to(REPO)), "A": {k: out["A_clinical_gate"][k] for k in ("correct_decline", "false_decline_on_non_clinical")},
                      "B": out["B_empty_retrieval_signal"]["nl"], "C": summary}, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
