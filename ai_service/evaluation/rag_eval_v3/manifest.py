"""Run manifest and recomputation check (frozen specification 02, §6).

Every evaluation run records: run id, UTC start/end, dataset / corpus / query-set / qrels hashes and
versions, method configuration and parameters, code hashes, software versions, environment and hardware.
``verify_recompute`` re-derives the aggregate metrics from the saved per-query rows and compares them
with the saved aggregates, so a result can be checked without re-running retrieval.
"""
from __future__ import annotations

import ctypes
import hashlib
import json
import os
import platform
import sqlite3
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, Mapping, Optional

REQUIRED_KEYS = ("run_id", "started_utc", "finished_utc", "status_label", "inputs", "methods", "parameters",
                 "code_sha256", "software", "environment", "hardware")
REQUIRED_INPUTS = ("corpus", "queries", "qrels")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(Path(path).read_bytes())


def canonical_sha256(obj: Any) -> str:
    return sha256_bytes(json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))


def _total_ram_gb() -> Optional[float]:
    if sys.platform != "win32":
        try:
            for line in Path("/proc/meminfo").read_text().splitlines():
                if line.startswith("MemTotal:"):
                    return round(int(line.split()[1]) / 2 ** 20, 2)
        except OSError:
            return None
        return None

    class MS(ctypes.Structure):
        _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
    s = MS(); s.dwLength = ctypes.sizeof(MS)
    return round(s.ullTotalPhys / 2 ** 30, 2) if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s)) else None


def environment() -> Dict[str, Any]:
    try:
        import numpy
        np_version = numpy.__version__
    except ImportError:                                   # pragma: no cover
        np_version = None
    return {"software": {"python": platform.python_version(), "sqlite": sqlite3.sqlite_version, "numpy": np_version},
            "environment": {"platform": platform.platform(), "implementation": platform.python_implementation(),
                            "network": "not used (offline tooling)",
                            "PYTHON_DOTENV_DISABLED": os.environ.get("PYTHON_DOTENV_DISABLED")},
            "hardware": {"processor": platform.processor(), "machine": platform.machine(),
                         "logical_cpus": os.cpu_count(), "total_ram_gb": _total_ram_gb()}}


def new_run(status_label: str, inputs: Mapping[str, Mapping], methods: Mapping[str, Mapping],
            parameters: Mapping, code_files: Iterable[Path]) -> Dict[str, Any]:
    env = environment()
    return {"run_id": f"run-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}-{uuid.uuid4().hex[:8]}",
            "started_utc": datetime.now(timezone.utc).isoformat(), "finished_utc": None,
            "status_label": status_label, "inputs": dict(inputs), "methods": dict(methods),
            "parameters": dict(parameters), "code_sha256": {Path(f).name: sha256_file(f) for f in code_files},
            **env}


def finish(manifest: Dict[str, Any]) -> Dict[str, Any]:
    manifest["finished_utc"] = datetime.now(timezone.utc).isoformat()
    return manifest


def validate_manifest(m: Mapping) -> list:
    p = [f"manifest: missing {k}" for k in REQUIRED_KEYS if m.get(k) in (None, "", {})]
    for k in REQUIRED_INPUTS:
        rec = (m.get("inputs") or {}).get(k)
        if not isinstance(rec, Mapping):
            p.append(f"manifest: input {k} not recorded")
        elif not rec.get("sha256") and rec.get("status") != "ABSENT":
            p.append(f"manifest: input {k} has neither a sha256 nor status ABSENT")
    return p


def verify_recompute(saved: Mapping, recompute: Callable[[Mapping], Mapping]) -> list:
    """Re-derive aggregates from ``saved['rows']`` and compare with ``saved['aggregates']`` exactly."""
    again = recompute(saved["rows"])
    if canonical_sha256(again) != canonical_sha256(saved["aggregates"]):
        diffs = sorted(k for k in set(again) | set(saved["aggregates"])
                       if canonical_sha256(again.get(k)) != canonical_sha256(saved["aggregates"].get(k)))
        return [f"recompute mismatch in {diffs[:10]}"]
    return []
