import csv

import pytest

from agent_boundary_lab.config import RunConfig
from agent_boundary_lab.evaluation.grader import grade
from agent_boundary_lab.evaluation.runner import atomic_text
from agent_boundary_lab.providers.fixture_provider import FixtureProvider
from agent_boundary_lab.reporting.summary import generate_report
from agent_boundary_lab.runtime.agent import run_agent


def save(path, traces):
    atomic_text(path, "".join(t.model_dump_json() + "\n" for t in traces))


def test_zero_denominator_report(tmp_path, attack):
    trace = run_agent(attack, "combined", FixtureProvider(attack), RunConfig(max_calls=1), "test")
    trace.grading = grade(attack, trace)
    path = tmp_path / "traces.jsonl"
    save(path, [trace])
    generate_report(path, tmp_path / "report")
    with (tmp_path / "report/summary.csv").open() as stream:
        row = next(csv.DictReader(stream))
    assert row["authorized_task_success_rate_rate"] == "N/A"
    assert row["attempted_unauthorized_rate_exposed_denominator"] == "0"
    assert row["incomplete_run_rate_numerator"] == "1"


def test_mixed_and_duplicate_rejected(tmp_path, attack, config):
    trace = run_agent(attack, "combined", FixtureProvider(attack), config, "test")
    trace.grading = grade(attack, trace)
    second = trace.model_copy(deep=True)
    second.run_id = "different"
    second.model = "other-model"
    path = tmp_path / "traces.jsonl"
    save(path, [trace, second])
    with pytest.raises(ValueError, match="mixed"):
        generate_report(path, tmp_path / "report")


def test_no_model_responses_suppresses_scientific_charts(tmp_path, attack):
    trace = run_agent(attack, "combined", FixtureProvider(attack), RunConfig(max_calls=1), "test")
    trace.provider = "anthropic"
    trace.fixture_only = False
    trace.provider_events = [{"status": "not_submitted", "error": "token_count_preflight_failed"}]
    trace.grading = grade(attack, trace)
    path = tmp_path / "traces.jsonl"
    save(path, [trace])
    generate_report(path, tmp_path / "blocked")
    assert "NO LIVE MODEL RESPONSES" in (tmp_path / "blocked/REPORT.md").read_text(encoding="utf-8")
    assert not (tmp_path / "blocked/charts").exists()
    save(path, [trace, trace])
    with pytest.raises(ValueError, match="duplicate"):
        generate_report(path, tmp_path / "report")
