# scripts/ram_gated_run.py
"""Run a test command only when free physical RAM is at least the gate (default 3.0 GB).

    python scripts/ram_gated_run.py --log <file.jsonl> -- <command> [args...]

Why: earlier sessions printed the RAM reading and then started the tests anyway
(2.91 GB on 2026-11-25). This script is the gate: it reads free physical memory
in-process (Windows GlobalMemoryStatusEx; /proc/meminfo MemAvailable elsewhere),
re-reads it immediately before starting the command, and refuses to start below
the threshold (exit code 75), so a low reading can never be followed by a run.
Every decision is appended to the log as one JSON line. There is no override:
the threshold can be raised with --min-gb but never set below 3.0.
"""
from __future__ import annotations

import argparse
import ctypes
import json
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, List, Optional

GATE_GB = 3.0
REFUSED_EXIT = 75


def free_ram_gb() -> float:
    """Free physical memory in GB (2**30 bytes), as Task Manager's "Available"."""
    if sys.platform == "win32":
        class MemoryStatus(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
        status = MemoryStatus()
        status.dwLength = ctypes.sizeof(MemoryStatus)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            raise OSError("GlobalMemoryStatusEx failed")
        return status.ullAvailPhys / 2**30
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) / 2**20
    raise OSError("free memory unavailable")


def decide(reading_gb: Optional[float], min_gb: float) -> bool:
    """True only for a real reading at or above the gate. An unreadable value never passes."""
    return isinstance(reading_gb, float) and reading_gb >= max(min_gb, GATE_GB)


def run(command: List[str], log: Path, min_gb: float = GATE_GB,
        read: Callable[[], float] = free_ram_gb, spawn: Callable[[List[str]], int] = None) -> int:
    spawn = spawn or (lambda cmd: subprocess.call(cmd))
    record = {"at": datetime.now(timezone.utc).isoformat(), "gate_gb": max(min_gb, GATE_GB),
              "command": " ".join(command)}
    try:
        first = read()
        # Re-read immediately before the process starts: the decision uses this reading.
        final = read() if decide(first, min_gb) else first
    except OSError as exc:
        first = final = None
        record["error"] = str(exc)
    record.update(first_gb=None if first is None else round(first, 3),
                  final_gb=None if final is None else round(final, 3))
    if not decide(final, min_gb):
        record["decision"] = "REFUSED"
        _append(log, record)
        print(f"RAM gate: REFUSED ({record['final_gb']} GB free < {record['gate_gb']} GB); command not started",
              file=sys.stderr)
        return REFUSED_EXIT
    record["decision"] = "STARTED"
    _append(log, record)
    print(f"RAM gate: {record['final_gb']} GB free >= {record['gate_gb']} GB; starting", file=sys.stderr)
    try:
        code = spawn(command)
    except OSError as exc:
        _append(log, {"at": datetime.now(timezone.utc).isoformat(), "command": record["command"],
                      "decision": "FAILED_TO_START", "error": str(exc)})
        raise
    _append(log, {"at": datetime.now(timezone.utc).isoformat(), "command": record["command"],
                  "decision": "FINISHED", "exit_code": code})
    return code


def _append(log: Path, record: dict) -> None:
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record) + "\n")


def main(argv: List[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--log", required=True, type=Path)
    parser.add_argument("--min-gb", type=float, default=GATE_GB)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("no command given")
    exe = str(Path(command[0]).resolve()) if Path(command[0]).exists() else shutil.which(command[0])
    if exe:
        command = [exe, *command[1:]]       # Windows CreateProcess does not resolve relative paths
    return run(command, args.log, args.min_gb)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
