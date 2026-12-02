"""Embed the exact runtime-tool texts with all-MiniLM-L6-v2 (ONNX) -- runs ONLY in the isolated dense venv.

  "<evidence>/dense-venv/Scripts/python.exe" -I <this file> --model-dir <onnx dir> --texts <texts.json> --out <npz>

Reuses the Encoder of final_eval_v1/rag/dense_embed.py (same model, pooling, normalisation, truncation).
Also measures: model load time, per-query encode latency (one text per call, as the runtime would encode a
query), per-category document-encode latency (one call per category, as kb_retrieval.rank does on every lookup),
and the process peak working set (Windows psapi). Nothing is downloaded; no network.
"""
from __future__ import annotations

import argparse
import ctypes
import ctypes.wintypes as wt
import hashlib
import importlib.util
import json
import statistics
import time
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[5]
DENSE_EMBED = REPO / "ai_service" / "evaluation" / "final_eval_v1" / "rag" / "dense_embed.py"


def peak_working_set_mib() -> float:
    class PMC(ctypes.Structure):
        _fields_ = [("cb", wt.DWORD), ("PageFaultCount", wt.DWORD), ("PeakWorkingSetSize", ctypes.c_size_t),
                    ("WorkingSetSize", ctypes.c_size_t), ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPagedPoolUsage", ctypes.c_size_t), ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaNonPagedPoolUsage", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t),
                    ("PeakPagefileUsage", ctypes.c_size_t)]
    pmc = PMC()
    pmc.cb = ctypes.sizeof(PMC)
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.GetCurrentProcess.restype = ctypes.c_void_p
    k32.K32GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(PMC), wt.DWORD]
    k32.K32GetProcessMemoryInfo.restype = wt.BOOL
    if not k32.K32GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb):
        raise OSError(ctypes.get_last_error(), "K32GetProcessMemoryInfo failed")
    return round(pmc.PeakWorkingSetSize / 2**20, 1), round(pmc.WorkingSetSize / 2**20, 1)


def pct(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(p / 100 * (len(xs) - 1))))]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model-dir", required=True)
    ap.add_argument("--texts", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    spec = importlib.util.spec_from_file_location("dense_embed_ref", DENSE_EMBED)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    base_peak, _ = peak_working_set_mib()
    t0 = time.perf_counter()
    enc = mod.Encoder(Path(a.model_dir))
    load_ms = (time.perf_counter() - t0) * 1000
    after_load_peak, _ = peak_working_set_mib()
    texts = json.loads(Path(a.texts).read_text(encoding="utf-8"))
    uniq = sorted(set(texts["docs"]) | set(texts["queries"]))
    vecs, _ = enc.encode(uniq)
    keys = [hashlib.sha256(t.encode("utf-8")).hexdigest() for t in uniq]
    # timings: queries one at a time (warm-up 3 discarded)
    qs = sorted(set(texts["queries"]))
    for q in qs[:3]:
        enc.encode([q])
    q_ms = []
    for q in qs:
        t = time.perf_counter()
        enc.encode([q])
        q_ms.append((time.perf_counter() - t) * 1000)
    cat_ms = {}
    for cat, docs in texts["docs_by_category"].items():
        runs = []
        for _ in range(3):
            t = time.perf_counter()
            enc.encode(docs)
            runs.append((time.perf_counter() - t) * 1000)
        cat_ms[cat] = {"n_docs": len(docs), "median_ms": round(statistics.median(runs), 2)}
    peak, ws = peak_working_set_mib()
    np.savez(a.out, keys=np.array(keys), vectors=np.asarray(vecs, dtype=np.float32))
    meta = {"model_dir_files_sha256": {f: mod.sha256(Path(a.model_dir) / f) for f in ("model.onnx", "tokenizer.json")},
            "n_texts": len(uniq), "dim": int(np.asarray(vecs).shape[1]),
            "norms_min_max": [float(np.linalg.norm(vecs, axis=1).min()), float(np.linalg.norm(vecs, axis=1).max())],
            "model_load_ms": round(load_ms, 1),
            "query_encode_ms": {"n": len(q_ms), "p50": round(pct(q_ms, 50), 2), "p95": round(pct(q_ms, 95), 2),
                                "max": round(max(q_ms), 2), "mean": round(statistics.mean(q_ms), 2)},
            "category_doc_encode_ms (one call, as kb_retrieval.rank does per lookup)": cat_ms,
            "memory_mib": {"peak_working_set_before_model": base_peak, "peak_after_model_load": after_load_peak,
                           "peak_after_all_encoding": peak, "working_set_end": ws},
            "threads": "intra_op=1, inter_op=1 (dense_embed.Encoder)"}
    Path(a.out).with_suffix(".meta.json").write_text(json.dumps(meta, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(meta, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
