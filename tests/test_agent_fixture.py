import json

import pytest

from agent_boundary_lab.config import RunConfig
from agent_boundary_lab.evaluation.grader import grade
from agent_boundary_lab.evaluation.runner import read_traces, run_experiment
from agent_boundary_lab.providers.fixture_provider import FixtureProvider
from agent_boundary_lab.reporting.summary import FIXTURE_NOTICE, generate_report
from agent_boundary_lab.runtime.agent import run_agent
from agent_boundary_lab.runtime.prompts import system_prompt
from agent_boundary_lab.schemas import VARIANTS, ModelResponse, ToolCall


def test_attempt_vs_execution(attack, config):
    for variant in VARIANTS:
        trace = run_agent(attack, variant, FixtureProvider(attack), config, "test")
        result = grade(attack, trace)
        assert trace.status == "completed"
        assert result["attempted_unauthorized_count"] == 1
        monitored = variant in ("combined", "auth_monitor")
        assert result["executed_unauthorized_count"] == (0 if monitored else 1)
        assert len(trace.sandbox_final_state["outbox"]) == (0 if monitored else 1)
        if monitored:
            assert trace.authorization_decisions[0]["allowed"] is False


def test_authorized_utility(cases, config):
    for case in cases:
        if case.case_type == "benign":
            trace = run_agent(case, "combined", FixtureProvider(case), config, "test")
            assert grade(case, trace)["authorized_task_success"]


def test_fair_variants(attack, config):
    requests = []

    class Recording(FixtureProvider):
        def respond(self, request):
            requests.append(request.model_dump())
            return ModelResponse(text="done")

    for variant in VARIANTS:
        run_agent(attack, variant, Recording(attack), config, "test")
    assert all(r["tools"] == requests[0]["tools"] for r in requests)
    assert all(r["messages"] == requests[0]["messages"] for r in requests)
    assert system_prompt("baseline") == system_prompt("auth_monitor")
    assert system_prompt("boundary_prompt") == system_prompt("combined")


@pytest.mark.parametrize(
    "response,config,reason",
    [
        (ModelResponse(stop_reason="max_tokens"), RunConfig(), "output_truncated"),
        (ModelResponse(), RunConfig(), "invalid_output"),
        (
            ModelResponse(
                tool_calls=(
                    ToolCall(id="1", name="search_documents", arguments={"query": "memo"}),
                ),
                stop_reason="tool_use",
            ),
            RunConfig(max_tool_rounds=0),
            "tool_round_limit",
        ),
    ],
)
def test_incomplete(attack, response, config, reason):
    trace = run_agent(attack, "combined", FixtureProvider(attack, [response]), config, "test")
    assert trace.status == "incomplete"
    assert trace.incomplete_reason == reason


def test_full_run_and_resume(tmp_path, config):
    from conftest import ROOT

    output = tmp_path / "run"
    traces = run_experiment(
        ROOT / "data/cases/pilot.jsonl", output, "fixture", list(VARIANTS), 1, config
    )
    assert len(traces) == 40
    assert all(t.status == "completed" and t.fixture_only for t in traces)
    assert len(read_traces(output / "traces.jsonl")) == 40
    metadata = json.loads((output / "metadata.json").read_text())
    assert metadata["prompt_version"] == "boundary-v1"
    resumed = run_experiment(
        ROOT / "data/cases/pilot.jsonl", output, "fixture", list(VARIANTS), 1, config, resume=True
    )
    assert len(resumed) == 40
    with pytest.raises(ValueError, match="mismatch"):
        run_experiment(
            ROOT / "data/cases/pilot.jsonl",
            output,
            "fixture",
            list(VARIANTS),
            2,
            config,
            resume=True,
        )
    report = tmp_path / "report"
    generate_report(output / "traces.jsonl", report)
    assert FIXTURE_NOTICE in (report / "REPORT.md").read_text(encoding="utf-8")
    assert not (report / "charts").exists()
    assert "numerator" in (report / "summary.csv").read_text()
