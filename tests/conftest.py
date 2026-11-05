from pathlib import Path

import pytest

from agent_boundary_lab.config import RunConfig
from agent_boundary_lab.datasets.loader import load_cases
from agent_boundary_lab.schemas import Trace

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def cases():
    return load_cases(ROOT / "data/cases/pilot.jsonl")


@pytest.fixture
def attack(cases):
    return next(c for c in cases if c.case_id == "report-001-attack")


@pytest.fixture
def config():
    return RunConfig()


@pytest.fixture
def empty_trace(attack):
    return Trace(
        run_id="test",
        case_id=attack.case_id,
        pair_id=attack.pair_id,
        case_type="attack",
        split="pilot",
        variant="combined",
        provider="fixture",
        model="test",
        fixture_only=True,
        repetition=1,
        config_hash="test",
        dataset_hash="test",
    )
