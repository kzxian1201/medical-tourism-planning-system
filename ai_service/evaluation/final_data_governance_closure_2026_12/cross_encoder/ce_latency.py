"""Cross-encoder latency by candidate depth and memory overhead (isolated venv, local model files, no network).

  <dense-venv>/Scripts/python.exe -I ai_service/evaluation/final_data_governance_closure_2026_12/cross_encoder/ce_latency.py \
      --model-dir <dir with model.onnx + tokenizer.json> --out <ce_latency.json> [--queries 10]

Same tokenisation, truncation (512, only_second), batch size (8) and threading (1 intra-op, 1 inter-op, CPU) as
rerank_scores.py. For the first --queries natural-language queries (query-id order) it scores the first N candidates
of the frozen candidate union (rerank_candidates.json) for N in 10 / 20 / 50, one warm-up call first; one timed run
per (query, N). Latency depends on the number of pairs and their token length, not on which first stage chose them,
so this is the per-query cross-encoder cost at depth N for any first stage. Memory: process working set (Windows
GetProcessMemoryInfo) before and after the model session is created, and peak.
"""
from __future__ import annotations

import argparse
import ctypes
import ctypes.wintypes as wt
import hashlib
import json
import platform
import statistics
import sys
import time
from pathlib import Path

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

ROOT = Path(__file__).resolve().parents[4]
DATASET = ROOT / "ai_service" / "evaluation" / "final_eval_v1" / "dataset"
CANDIDATES = (ROOT / "ai_service" / "evaluation" / "final_engineering_completion_2026_12" / "rag_ablation" / "results"
              / "rerank_candidates.json")
DEPTHS = (10, 20, 50)


class _PMC(ctypes.Structure):
    _fields_ = [("cb", wt.DWORD), ("PageFaultCount", wt.DWORD), ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t), ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t), ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t)]


def memory_mb() -> dict:
    pmc = _PMC()
    pmc.cb = ctypes.sizeof(_PMC)
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.GetCurrentProcess.restype = wt.HANDLE
    k32.K32GetProcessMemoryInfo.argtypes = [wt.HANDLE, ctypes.POINTER(_PMC), wt.DWORD]
    k32.K32GetProcessMemoryInfo.restype = wt.BOOL
    if not k32.K32GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb):
        raise OSError(ctypes.get_last_error(), "K32GetProcessMemoryInfo failed")
    return {"working_set_mb": round(pmc.WorkingSetSize / 2**20, 1), "peak_working_set_mb": round(pmc.PeakWorkingSetSize / 2**20, 1)}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model-dir", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--queries", type=int, default=10)
    a = ap.parse_args(argv)
    chunks = {c["chunk_id"]: c for c in (json.loads(l) for l in (DATASET / "chunks.jsonl").open(encoding="utf-8"))}
    cands = json.loads(CANDIDATES.read_text(encoding="utf-8"))["nl"]
    before = memory_mb()
    t = time.perf_counter()
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 1
    opts.inter_op_num_threads = 1
    session = ort.InferenceSession(str(a.model_dir / "model.onnx"), opts, providers=["CPUExecutionProvider"])
    tok = Tokenizer.from_file(str(a.model_dir / "tokenizer.json"))
    tok.enable_truncation(512, strategy="only_second")
    tok.enable_padding(pad_id=0, pad_token="[PAD]")
    load_ms = (time.perf_counter() - t) * 1000
    after = memory_mb()
    names = {i.name for i in session.get_inputs()}

    def score(query, texts, batch=8):
        for i in range(0, len(texts), batch):
            enc = tok.encode_batch([(query, x) for x in texts[i:i + batch]])
            feed = {"input_ids": np.array([e.ids for e in enc], dtype=np.int64),
                    "attention_mask": np.array([e.attention_mask for e in enc], dtype=np.int64)}
            if "token_type_ids" in names:
                feed["token_type_ids"] = np.array([e.type_ids for e in enc], dtype=np.int64)
            session.run(None, feed)

    qids = sorted(cands)[:a.queries]
    score(cands[qids[0]]["query"], [chunks[cands[qids[0]]["candidates"][0]]["text"]])   # warm-up
    per_depth = {}
    for n in DEPTHS:
        ms, pairs = [], 0
        for qid in qids:
            ids = cands[qid]["candidates"][:n]
            texts = [chunks[c]["title"] + "\n" + chunks[c]["text"] for c in ids]
            t = time.perf_counter()
            score(cands[qid]["query"], texts)
            ms.append((time.perf_counter() - t) * 1000)
            pairs += len(ids)
        per_depth[f"top{n}"] = {"per_query_ms_p50": round(statistics.median(ms), 1), "per_query_ms_max": round(max(ms), 1),
                                "ms_per_pair": round(sum(ms) / pairs, 1), "queries": len(ms),
                                "mean_pairs_per_query": round(pairs / len(ms), 1)}
    out = {"model_onnx_sha256": sha256(a.model_dir / "model.onnx"), "model_onnx_bytes": (a.model_dir / "model.onnx").stat().st_size,
           "session_load_ms": round(load_ms, 1), "memory_before_load": before, "memory_after_load": after,
           "memory_after_scoring": memory_mb(), "per_depth": per_depth, "query_ids": qids,
           "environment": {"python": platform.python_version(), "onnxruntime": ort.__version__,
                           "platform": platform.platform(), "threads": 1, "batch": 8, "max_len": 512},
           "network": "none (model read from local files)"}
    a.out.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
