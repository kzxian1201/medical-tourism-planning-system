"""Run a command behind scripts/ram_gated_run.py AND keep watching RAM while it runs (evaluation cycle 2026-12-02).

    python ram_watch_run.py --log <file.jsonl> -- <command> [args...]

The start gate is the existing scripts/ram_gated_run.py (refuses below 3.0 GB). This wrapper adds the
in-run rule of the evaluation directive: if free RAM is below 3.0 GB on two consecutive 5-second readings,
the whole process tree is stopped (taskkill /T /F) and the run is recorded as STOPPED_RAM_GATE (exit 76).
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(REPO / "scripts"))
from ram_gated_run import GATE_GB, free_ram_gb  # noqa: E402


def main(argv):
    log = Path(argv[argv.index("--log") + 1])
    cmd = argv[argv.index("--") + 1:]
    proc = subprocess.Popen([sys.executable, str(REPO / "scripts" / "ram_gated_run.py"), "--log", str(log), "--"] + cmd,
                            cwd=REPO)
    low, minimum = 0, 99.0
    while proc.poll() is None:
        time.sleep(5)
        gb = free_ram_gb()
        minimum = min(minimum, gb)
        low = low + 1 if gb < GATE_GB else 0
        if low >= 2:
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
            proc.wait()
            rec = {"at": datetime.now(timezone.utc).isoformat(), "decision": "STOPPED_RAM_GATE", "free_gb": gb,
                   "command": " ".join(cmd)}
            with log.open("a", encoding="utf-8") as f:
                f.write(json.dumps(rec) + "\n")
            print(f"RAM watch: stopped ({gb} GB < {GATE_GB} GB twice)", file=sys.stderr)
            return 76
    with log.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"at": datetime.now(timezone.utc).isoformat(), "decision": "WATCH_END",
                            "min_free_gb_during_run": round(minimum, 3), "exit_code": proc.returncode}) + "\n")
    return proc.returncode


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
