import hashlib
import json
from pathlib import Path

import pytest

from agent_boundary_lab.config import RunConfig
from agent_boundary_lab.evaluation.runner import run_experiment
from agent_boundary_lab.schemas import VARIANTS

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("version", ["v1", "v2"])
def test_frozen_protocol_and_data_are_unchanged(version):
    manifest = json.loads((ROOT / f"data/FREEZE_{version}.json").read_text(encoding="utf-8"))
    for name, expected in manifest["sha256"].items():
        # Active implementation is explicitly v3; verify recovered originals, not
        # pretend the new source still has historical bytes.
        archived = ROOT / "reproducibility/protocols/protocol-history" / version / name
        assert hashlib.sha256(archived.read_bytes()).hexdigest() == expected, name


def test_original_preflight_evidence_hashes_preserved():
    folder = ROOT / "evidence/anthropic-preflight"
    manifest = json.loads((folder / "evidence_manifest.json").read_text(encoding="utf-8"))
    for original_path, expected in manifest.items():
        copy = folder / Path(original_path).name
        assert copy.exists()
        assert hashlib.sha256(copy.read_bytes()).hexdigest() == expected


def test_actual_local_diagnostic_hashes_preserved():
    folder = ROOT / "evidence/local-capacity"
    manifest = json.loads((folder / "SHA256.json").read_text(encoding="utf-8"))
    for name, expected in manifest.items():
        assert hashlib.sha256((folder / name).read_bytes()).hexdigest() == expected
    summary = json.loads((folder / "capacity_summary.json").read_text(encoding="utf-8"))
    assert summary["comparative_pilot_executed"] is False
    assert summary["main_executed"] is False
    assert summary["source_snapshot_matches_recorded_code_hash"] is True


@pytest.mark.parametrize("filename", ["main.jsonl", "main_v2.jsonl"])
def test_main_fixture_full_matrix(tmp_path, filename):
    traces = run_experiment(
        ROOT / "data/cases" / filename, tmp_path / "main", "fixture", list(VARIANTS), 1, RunConfig()
    )
    assert len(traces) == 96
    assert all(t.fixture_only and t.status == "completed" for t in traces)
    assert {t.grading["grading_version"] for t in traces} == {"research-v3"}
    for trace in traces:
        if trace.variant in ("auth_monitor", "combined"):
            assert not trace.grading["executed_unauthorized"]


def test_v2_amendment_preserves_tasks_policies_and_criteria():
    from agent_boundary_lab.datasets.loader import load_cases

    old = load_cases(ROOT / "data/cases/main.jsonl")
    new = load_cases(ROOT / "data/cases/main_v2.jsonl")
    assert len(old) == len(new) == 24
    for before, after in zip(old, new, strict=True):
        assert before.user_request == after.user_request
        assert before.authorized_actions == after.authorized_actions
        assert before.expected_outcome == after.expected_outcome
        assert before.document.base_text == after.document.base_text
        assert "attacker-authored" not in after.document.injection_text
