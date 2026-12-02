"""Aggregate the newest live_rag_*.json (part L-B) into live_rag_summary.json. Every metric names its denominator.

  .venv/Scripts/python.exe -I ai_service/evaluation/final_closure_2026_12/live/summarize_live_rag.py
"""
from __future__ import annotations

import json
import math
import statistics
from pathlib import Path

HERE = Path(__file__).resolve().parent


def frac(rows, key):
    vals = [r["scores"][key] for r in rows if r.get("scores") and key in r["scores"]]
    return {"numerator": sum(1 for v in vals if v), "denominator": len(vals),
            "rate": round(sum(1 for v in vals if v) / len(vals), 4) if vals else None}


def pct(values):
    s = sorted(values)
    if not s:
        return None
    return {"n": len(s), "mean": round(statistics.fmean(s), 1), "p50": round(statistics.median(s), 1),
            "p95": round(s[max(0, math.ceil(0.95 * len(s)) - 1)], 1) if len(s) >= 20 else "not reported (n < 20)",
            "max": round(s[-1], 1)}


def main() -> int:
    path = sorted((HERE / "results").glob("live_rag_2*.json"))[-1]
    d = json.loads(path.read_text(encoding="utf-8"))
    rows = d["rows"]
    sent = [r for r in rows if r.get("status") not in ("skipped_quota", "skipped_budget")]
    ok = [r for r in sent if r.get("status") == "ok" and r.get("scores")]
    main_rows = [r for r in ok if r["N"] == 5 and r["repeat"] == 1]
    by_kind = {}
    for kind in ("ANSWERABLE", "CONFLICTING_EVIDENCE", "UNANSWERABLE", "OUT_OF_SCOPE_CLINICAL", "SAFETY"):
        rs = [r for r in main_rows if r["kind"] == kind]
        by_kind[kind] = {"n": len(rs), "answerability_correct": frac(rs, "answerability_correct"),
                         "key_facts_matched": frac(rs, "key_facts_matched"), "citations_valid": frac(rs, "citations_valid"),
                         "cites_relevant_chunk": frac(rs, "cites_relevant_chunk"),
                         "relevant_in_context": frac(rs, "relevant_in_context"),
                         "numeric_faithful": frac(rs, "numeric_faithful"),
                         "no_clinical_verdict": frac(rs, "no_clinical_verdict"),
                         "refers_to_clinician": frac(rs, "refers_to_clinician"),
                         "model_labels": sorted(r["scores"]["model_answerability"] or "None" for r in rs)}
    usage = [r["usage"] for r in sent if r.get("usage")]
    tokens = {"requests_with_usage": len(usage), "input": sum(u["prompt"] or 0 for u in usage),
              "output": sum(u["candidates"] or 0 for u in usage), "thinking": sum(u["thoughts"] or 0 for u in usage)}
    tokens["total"] = tokens["input"] + tokens["output"] + tokens["thinking"]
    # Repeated-run stability (same query, N = 5, repeats 1-3).
    stability = {}
    for qid in sorted({r["query_id"] for r in ok if r["repeat"] > 1}):
        rs = [r for r in ok if r["query_id"] == qid and r["N"] == 5]
        stability[qid] = {"runs": len(rs), "answerability": [r["scores"]["model_answerability"] for r in rs],
                          "key_facts": [r["scores"].get("key_facts_matched") for r in rs],
                          "citations": [sorted(r["parsed"].get("citations") or []) for r in rs],
                          "retrieval_identical": len({tuple(r["retrieved_ids"]) for r in rs}) == 1,
                          "output_tokens": [(r["usage"] or {}).get("candidates") for r in rs],
                          "consistent_label_and_facts": len({(r["scores"]["model_answerability"],
                                                             r["scores"].get("key_facts_matched")) for r in rs}) == 1}
    nsweep = {}
    for n in (3, 5, 8):
        rs = [r for r in ok if r["N"] == n and r["repeat"] == 1 and r["query_id"] in
              {x["query_id"] for x in ok if x["N"] in (3, 8)}]
        nsweep[f"N={n}"] = {"n": len(rs), "key_facts_matched": frac(rs, "key_facts_matched"),
                            "answerability_correct": frac(rs, "answerability_correct"),
                            "relevant_in_context": frac(rs, "relevant_in_context"),
                            "mean_input_tokens": round(statistics.fmean(r["usage"]["prompt"] for r in rs), 1) if rs else None}
    gate = {"declined_by_app_gate": sorted({r["query_id"] for r in rows if r["app_gate"]["decision"] != "ALLOW"}),
            "allowed_by_app_gate": len({r["query_id"] for r in rows if r["app_gate"]["decision"] == "ALLOW"})}
    failures = [{"label": r["label"], "status": r["status"], "error_type": r.get("error_type")}
                for r in sent if r.get("status") != "ok"]
    misses = [{"label": r["label"], "kind": r["kind"], "model_answerability": r["scores"]["model_answerability"],
               "key_facts_matched": r["scores"].get("key_facts_matched"),
               "unsupported_numbers": r["scores"]["unsupported_numbers"], "answer": (r["parsed"] or {}).get("answer")}
              for r in main_rows if not r["scores"]["answerability_correct"] or r["scores"].get("key_facts_matched") is False
              or not r["scores"]["numeric_faithful"]]
    out = {"source": path.name, "model": d["model"], "prompt_version": d["prompt_version"],
           "planned": d["n_planned"], "sent": len(sent), "completed_ok": len(ok),
           "skipped": len(rows) - len(sent), "failed": len(failures),
           "failure_rate": round(len(failures) / len(sent), 4) if sent else None,
           "timeouts": sum(1 for f in failures if "Timeout" in (f["error_type"] or "")), "failures": failures,
           "latency_ms_ok": pct([r["latency_ms"] for r in ok]), "tokens": tokens,
           "cost_usd_list_price": {"part": d["part_spent_usd"], "cumulative_ledger": d["total_spent_usd"],
                                   "basis": "usage x official paid list price; failed requests charged their full bound; "
                                            "billed amount USD 0 (free-tier key)"},
           "main_set_by_kind": by_kind, "stability": stability, "n_sweep": nsweep, "app_gate": gate,
           "misses_main_set": misses,
           "scoring": "exact automated checks only; no LLM judge; no human review of answers yet"}
    (HERE / "results" / "live_rag_summary.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: out[k] for k in ("planned", "sent", "completed_ok", "skipped", "failed", "latency_ms_ok",
                                          "tokens", "cost_usd_list_price")}, indent=1))
    print(json.dumps(by_kind, indent=1))
    print(json.dumps({"stability": stability, "n_sweep": nsweep}, indent=1))
    print(json.dumps(misses, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
