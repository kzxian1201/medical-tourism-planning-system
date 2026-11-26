# ai_service/test/agentic/test_ram_gate.py
"""scripts/ram_gated_run.py: the 3.0 GB gate blocks, never just warns (2026-11-25 fix)."""
import importlib.util
import json
from pathlib import Path

import pytest

_PATH = Path(__file__).resolve().parents[3] / "scripts" / "ram_gated_run.py"
_spec = importlib.util.spec_from_file_location("ram_gated_run", _PATH)
gate = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gate)


def readings(*values):
    it = iter(values)
    return lambda: next(it)


def test_RG1_below_the_gate_the_command_never_starts(tmp_path):
    started = []
    code = gate.run(["pytest"], tmp_path / "g.jsonl", read=readings(2.91), spawn=started.append)
    assert code == gate.REFUSED_EXIT and started == []
    record = json.loads((tmp_path / "g.jsonl").read_text().splitlines()[0])
    assert record["decision"] == "REFUSED" and record["final_gb"] == 2.91


def test_RG2_a_drop_on_the_recheck_just_before_start_blocks(tmp_path):
    started = []
    code = gate.run(["pytest"], tmp_path / "g.jsonl", read=readings(3.4, 2.95), spawn=started.append)
    assert code == gate.REFUSED_EXIT and started == []


def test_RG3_at_or_above_the_gate_it_starts_and_logs_the_exit(tmp_path):
    code = gate.run(["pytest"], tmp_path / "g.jsonl", read=readings(3.5, 3.0), spawn=lambda cmd: 0)
    lines = [json.loads(l) for l in (tmp_path / "g.jsonl").read_text().splitlines()]
    assert code == 0 and [l["decision"] for l in lines] == ["STARTED", "FINISHED"]
    assert lines[0]["final_gb"] == 3.0


@pytest.mark.parametrize("min_gb", [0.0, 1.5, 2.99])
def test_RG4_the_threshold_cannot_be_lowered(tmp_path, min_gb):
    code = gate.run(["pytest"], tmp_path / "g.jsonl", min_gb=min_gb, read=readings(2.99), spawn=lambda c: 0)
    assert code == gate.REFUSED_EXIT


def test_RG5_an_unreadable_value_never_passes(tmp_path):
    def broken():
        raise OSError("no reading")
    assert gate.run(["pytest"], tmp_path / "g.jsonl", read=broken, spawn=lambda c: 0) == gate.REFUSED_EXIT


def test_RG6_the_real_reading_is_a_plausible_number():
    value = gate.free_ram_gb()
    assert isinstance(value, float) and 0.0 < value < 4096.0
