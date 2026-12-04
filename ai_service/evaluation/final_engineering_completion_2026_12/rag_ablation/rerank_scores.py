"""Cross-encoder pair scores for the RAG ablation (PREPARED, NOT RUN on 2026-12-04: no cross-encoder is cached).

Runs in an ISOLATED virtual environment (the same one dense_embed.py uses; requirements-dense.txt), never the
project .venv, and reads a model from LOCAL files only (no network):

  <venv>/Scripts/python.exe -I ai_service/evaluation/final_engineering_completion_2026_12/rag_ablation/rerank_scores.py \
      --model-dir <dir with model.onnx + tokenizer.json> --out <scores.json> [--depth 50]

Suggested model (needs OWNER APPROVAL to download, about 90 MB): cross-encoder/ms-marco-MiniLM-L6-v2
(Apache-2.0), ONNX export. The model outputs one relevance logit per (query, chunk) pair; higher = more relevant.

Candidates scored per query: the union of the BM25, DENSE and HYBRID top `depth` lists computed by run_ablation's
own first stage (so every pipeline's candidates have a score). Text pair: (query, title + newline + chunk text),
truncated to 512 word pieces (only_second). Output: {"nl"|"kw": {query_id: {chunk_id: logit}}, "_meta": {...}};
pass it to run_ablation.py --rerank-scores.
"""
from __future__ import annotations

import argparse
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

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
DATASET = ROOT / "ai_service" / "evaluation" / "final_eval_v1" / "dataset"
CANDIDATES = HERE / "results" / "rerank_candidates.json"   # written by: run_ablation --write-candidates
MAX_LEN = 512


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class CrossEncoder:
    def __init__(self, model_dir: Path):
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 1
        opts.inter_op_num_threads = 1
        self.session = ort.InferenceSession(str(model_dir / "model.onnx"), opts, providers=["CPUExecutionProvider"])
        self.tok = Tokenizer.from_file(str(model_dir / "tokenizer.json"))
        self.tok.enable_truncation(MAX_LEN, strategy="only_second")
        self.tok.enable_padding(pad_id=0, pad_token="[PAD]")
        self.inputs = {i.name for i in self.session.get_inputs()}

    def score(self, query: str, texts: list[str], batch: int = 8) -> list[float]:
        out = []
        for i in range(0, len(texts), batch):
            enc = self.tok.encode_batch([(query, t) for t in texts[i:i + batch]])
            feed = {"input_ids": np.array([e.ids for e in enc], dtype=np.int64),
                    "attention_mask": np.array([e.attention_mask for e in enc], dtype=np.int64)}
            if "token_type_ids" in self.inputs:
                feed["token_type_ids"] = np.array([e.type_ids for e in enc], dtype=np.int64)
            logits = self.session.run(None, feed)[0]
            out += [float(x) for x in np.asarray(logits).reshape(len(enc), -1)[:, 0]]
        return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model-dir", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    chunks = {c["chunk_id"]: c for c in (json.loads(l) for l in (DATASET / "chunks.jsonl").open(encoding="utf-8"))}
    cands = json.loads(CANDIDATES.read_text(encoding="utf-8"))
    ce = CrossEncoder(a.model_dir)
    scores, times = {}, []
    for variant in ("nl", "kw"):
        scores[variant] = {}
        for qid, row in cands[variant].items():
            ids = row["candidates"]
            t = time.perf_counter()
            s = ce.score(row["query"], [chunks[c]["title"] + "\n" + chunks[c]["text"] for c in ids])
            times.append((time.perf_counter() - t) * 1000)
            scores[variant][qid] = dict(zip(ids, s))
    scores["_meta"] = {"model_onnx_sha256": sha256(a.model_dir / "model.onnx"),
                       "tokenizer_sha256": sha256(a.model_dir / "tokenizer.json"), "max_len": MAX_LEN,
                       "candidates_sha256": sha256(CANDIDATES), "per_query_ms_p50": round(statistics.median(times), 3),
                       "per_query_ms_max": round(max(times), 3), "n_queries": len(times),
                       "environment": {"python": platform.python_version(), "onnxruntime": ort.__version__,
                                       "platform": platform.platform(), "threads": 1},
                       "network": "none (model read from local files)"}
    a.out.write_text(json.dumps(scores, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(scores["_meta"], indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
