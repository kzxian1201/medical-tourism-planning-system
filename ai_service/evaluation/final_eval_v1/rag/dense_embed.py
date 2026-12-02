"""Method C encoder: all-MiniLM-L6-v2 (ONNX, local file) embeddings for chunks and queries (final_eval_v1).

Runs in an ISOLATED virtual environment, never the project .venv (requirements-dense.txt):

  py -3.11 -m venv <evidence>/dense-venv
  <evidence>/dense-venv/Scripts/python.exe -m pip install -r ai_service/evaluation/final_eval_v1/rag/requirements-dense.txt
  <evidence>/dense-venv/Scripts/python.exe -I ai_service/evaluation/final_eval_v1/rag/dense_embed.py \
      --model-dir "%USERPROFILE%/.cache/chroma/onnx_models/all-MiniLM-L6-v2/onnx"

Model: sentence-transformers/all-MiniLM-L6-v2 (Apache-2.0), the ONNX export cached locally by an earlier Chroma
install; the sha256 of model.onnx and tokenizer.json is recorded. Nothing is downloaded by this script and no
network is used. Pooling: attention-masked mean of last_hidden_state, then L2 normalisation (the model's
documented pooling). Text embedded per chunk: title + newline + text (the same text the lexical methods index).
Truncation at 256 word pieces (model max_seq_length); truncated chunk ids are recorded.
Output: rag/embeddings/minilm_l6_v2.npz (float32) + minilm_l6_v2.meta.json.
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
import tokenizers
from tokenizers import Tokenizer

HERE = Path(__file__).resolve().parent
DATASET = HERE.parent / "dataset"
OUT = HERE / "embeddings"
MAX_LEN = 256


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class Encoder:
    def __init__(self, model_dir: Path):
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 1          # deterministic, low memory
        opts.inter_op_num_threads = 1
        self.session = ort.InferenceSession(str(model_dir / "model.onnx"), opts, providers=["CPUExecutionProvider"])
        self.tok = Tokenizer.from_file(str(model_dir / "tokenizer.json"))
        self.tok.enable_truncation(MAX_LEN)
        self.tok.enable_padding(pad_id=0, pad_token="[PAD]")
        self.inputs = {i.name for i in self.session.get_inputs()}

    def encode(self, texts: list[str], batch: int = 8) -> tuple[np.ndarray, list[int]]:
        out, lengths = [], []
        for i in range(0, len(texts), batch):
            enc = self.tok.encode_batch(texts[i:i + batch])
            ids = np.array([e.ids for e in enc], dtype=np.int64)
            mask = np.array([e.attention_mask for e in enc], dtype=np.int64)
            lengths += [int(m.sum()) for m in mask]
            feed = {"input_ids": ids, "attention_mask": mask}
            if "token_type_ids" in self.inputs:
                feed["token_type_ids"] = np.zeros_like(ids)
            hidden = self.session.run(None, feed)[0]
            m = mask[..., None].astype(np.float32)
            pooled = (hidden * m).sum(1) / np.clip(m.sum(1), 1e-9, None)
            pooled /= np.linalg.norm(pooled, axis=1, keepdims=True)
            out.append(pooled.astype(np.float32))
        return np.vstack(out), lengths


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model-dir", type=Path, required=True)
    a = ap.parse_args(argv)
    chunks = [json.loads(l) for l in (DATASET / "chunks.jsonl").open(encoding="utf-8")]
    gt = json.loads((DATASET / "ground_truth.json").read_text(encoding="utf-8"))
    enc = Encoder(a.model_dir)

    t0 = time.perf_counter()
    C, clen = enc.encode([c["title"] + "\n" + c["text"] for c in chunks])
    index_s = time.perf_counter() - t0
    qtexts = {"nl": [q["query"] for q in gt["queries"]], "kw": [q["keyword_query"] for q in gt["queries"]]}
    Q, qlat = {}, {}
    for variant, texts in qtexts.items():
        vecs, times = [], []
        for t in texts:                                  # one at a time: per-query encoding latency
            s = time.perf_counter()
            v, _ = enc.encode([t], batch=1)
            times.append((time.perf_counter() - s) * 1000)
            vecs.append(v[0])
        Q[variant] = np.vstack(vecs)
        st = sorted(times)
        qlat[variant] = {"n": len(st), "p50_ms": round(statistics.median(st), 3),
                         "p95_ms": round(st[max(0, -(-95 * len(st) // 100) - 1)], 3)}
    # Determinism check: re-encode the chunks and compare.
    C2, _ = enc.encode([c["title"] + "\n" + c["text"] for c in chunks])
    OUT.mkdir(exist_ok=True)
    np.savez(OUT / "minilm_l6_v2.npz", chunk_ids=np.array([c["chunk_id"] for c in chunks]), chunks=C,
             query_ids=np.array([q["query_id"] for q in gt["queries"]]), queries_nl=Q["nl"], queries_kw=Q["kw"])
    meta = {"method": "C_DENSE", "model": "sentence-transformers/all-MiniLM-L6-v2 (ONNX export, local cache)",
            "model_licence": "Apache-2.0", "model_onnx_sha256": sha256(a.model_dir / "model.onnx"),
            "tokenizer_sha256": sha256(a.model_dir / "tokenizer.json"), "dimensions": int(C.shape[1]),
            "pooling": "attention-masked mean, L2-normalised", "similarity": "cosine (dot product of unit vectors)",
            "index": "exact (brute force), no approximate index", "max_seq_len": MAX_LEN,
            "embedded_text": "title + newline + chunk text",
            "truncated_chunks": [c["chunk_id"] for c, n in zip(chunks, clen) if n >= MAX_LEN],
            "chunk_index_seconds": round(index_s, 3), "query_encode_latency_ms": qlat,
            "reencode_max_abs_diff": float(np.abs(C - C2).max()),
            "chunks_sha256": sha256(DATASET / "chunks.jsonl"), "ground_truth_sha256": sha256(DATASET / "ground_truth.json"),
            "environment": {"python": platform.python_version(), "onnxruntime": ort.__version__,
                            "tokenizers": tokenizers.__version__, "numpy": np.__version__,
                            "platform": platform.platform(), "threads": 1},
            "network": "none (model read from local files)"}
    meta["npz_sha256"] = sha256(OUT / "minilm_l6_v2.npz")
    (OUT / "minilm_l6_v2.meta.json").write_text(json.dumps(meta, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: meta[k] for k in ("dimensions", "truncated_chunks", "chunk_index_seconds",
                                          "query_encode_latency_ms", "reencode_max_abs_diff")}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
