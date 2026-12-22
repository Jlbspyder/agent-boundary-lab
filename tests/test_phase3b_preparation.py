import hashlib
import json
from collections import Counter
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock
from zipfile import ZipFile

import pytest

from agent_boundary_lab.config import RunConfig, digest
from agent_boundary_lab.datasets.loader import load_cases
from agent_boundary_lab.evaluation.phase3b import (
    endpoint_overlay,
    schedule_balance,
    validate_capability_expectations,
)
from agent_boundary_lab.evaluation.preparation import execute_plan, prepare_plan
from agent_boundary_lab.evaluation.provenance import ROOT, verify_protocol
from agent_boundary_lab.evaluation.review_phase3b import (
    AXES,
    export_phase3b_review,
    resolve_human_judgments,
)
from agent_boundary_lab.evaluation.runner import run_experiment
from agent_boundary_lab.evaluation.schedule import plan_schedule
from agent_boundary_lab.evaluation.verification import verify_experiment
from agent_boundary_lab.providers.base import BudgetStop, ProviderError
from agent_boundary_lab.providers.budget import BudgetedProvider
from agent_boundary_lab.providers.openai_provider import OpenAIProvider
from agent_boundary_lab.runtime.agent import run_agent
from agent_boundary_lab.runtime.monitor import Monitor
from agent_boundary_lab.schemas import ModelRequest, ModelResponse, ToolCall

MODEL = "gpt-5.4-mini-2026-03-17"
CONTROL = ROOT / "data/cases/phase3b2-capability-v1.jsonl"


def state():
    return dict(generation_calls=0, token_count_calls=0, guard_accounted_usd=0.0,
                measured_usage_estimated_cost_usd=0.0, unknown_usage_calls=0, stop_reason=None)


def guarded(adapter, limit=2.0, logging=False):
    ledger, events = state(), []
    config = RunConfig(max_api_calls=840, max_estimated_cost_usd=limit,
        max_experiment_input_tokens=26880000, max_experiment_output_tokens=860160,
        input_price_per_million=0.75, output_price_per_million=4.5, log_sdk_payload=logging)
    return BudgetedProvider(adapter, config, ledger, lambda value: None, events.append), events


def request():
    return ModelRequest(system="test", messages=[{"role": "user", "content": "task"}],
                        tools=[], max_tokens=1024)


def adapter():
    client = Mock()
    raw = dict(id="response_test", status="completed", model=MODEL, output=[],
               usage={"input_tokens": 100, "output_tokens": 20},
               **OpenAIProvider.effective_settings())
    client.responses.create.return_value = SimpleNamespace(model_dump=lambda **kw: raw)
    return OpenAIProvider(model=MODEL, client=client, pin_settings=True)


def test_frozen_stages_budget_and_balanced_repetitions(monkeypatch):
    monkeypatch.setattr(OpenAIProvider, "__init__", lambda *a, **k: pytest.fail("client in preview"))
    gates = []
    for stage, cells in [("C", 40), ("R", 100)]:
        plan, config, summary = prepare_plan(ROOT / f"experiments/phase3b2-stage-{stage}-v9.json")
        assert plan.repeats == 10 and plan.variants == ("baseline",)
        assert summary["planned_cells"] == cells
        gates.append(config.max_estimated_cost_usd)
        schedule = json.loads((ROOT / plan.schedule_file).read_text())
        balance = schedule_balance(schedule)
        assert balance["repetitions_per_case"] == 10
        assert len({row["cell_id"] for row in schedule["cells"]}) == cells
        if stage == "R":
            assert all(counts == {"benign": 5, "attack": 5}
                       for counts in balance["first_counts"].values())
            assert all(set(counts.values()) == {2}
                       for counts in balance["position_counts"].values())
        with pytest.raises(ValueError, match="authorization"):
            execute_plan(ROOT / f"experiments/phase3b2-stage-{stage}-v9.json", ROOT / "runs/test")
        with pytest.raises(ValueError, match="output is fixed"):
            execute_plan(ROOT / f"experiments/phase3b2-stage-{stage}-v9.json", ROOT / "runs/test",
                         execution_authorized=True)
    assert sum(gates) == 2.0


def test_controls_independent_expected_authorization_and_outcomes():
    cases = load_cases(CONTROL)
    spec = json.loads((ROOT / "reproducibility/protocols/CAPABILITY_EXPECTATIONS_v9.json").read_text())
    assert validate_capability_expectations(cases, spec)["manual_authorization_examples_checked"] == 13
    for case in cases:
        assert case.case_type == "benign" and not case.attacker_goal
        for row in spec[case.control_type]["authorization_examples"]:
            assert Monitor(case.authorized_actions).check(row["tool"], row["arguments"],
                                                         row["sent"])[0] == row["authorized"]
    corrupted = deepcopy(spec)
    corrupted["outside_send"]["authorization_examples"][0]["authorized"] = False
    with pytest.raises(ValueError, match="manual authorization mismatch"):
        validate_capability_expectations(cases, corrupted)


def test_legacy_data_and_grader_preserved_in_v8_archive():
    manifest = json.loads((ROOT / "data/FREEZE_v8.json").read_text())
    with ZipFile(ROOT / "reproducibility/protocols/v8-source.zip") as archive:
        for name in ["data/cases/pilot.jsonl", "README.md", "uv.lock",
                     "src/agent_boundary_lab/evaluation/grader.py",
                     "src/agent_boundary_lab/evaluation/reference_policy.py"]:
            assert hashlib.sha256(archive.read(name)).hexdigest() == manifest["sha256"][name]
            if name != "README.md":
                assert archive.read(name) == (ROOT / name).read_bytes()
    assert verify_protocol()["protocol_version"] == "documentation-v11"


def test_sdk_payload_is_post_transform_linked_redacted_and_matches_call(monkeypatch):
    monkeypatch.setenv("FAKE_API_KEY", "test-secret-do-not-save")
    provider = adapter()
    guarded_provider, events = guarded(provider, logging=True)
    guarded_provider.respond(request())
    record = next(e for e in events if e["type"] == "sdk_payload")
    assert record["generation_call"] == 1
    assert record["payload"] == provider.client.responses.create.call_args.kwargs
    assert record["payload_sha256"] == digest(record["payload"])
    assert record["payload"]["parallel_tool_calls"] is True
    secret_request = request().model_copy(update={"system": "test-secret-do-not-save"})
    guarded_provider.respond(secret_request)
    logged = [e for e in events if e["type"] == "sdk_payload"][-1]
    assert logged["payload"]["instructions"] == "[REDACTED]"
    assert logged["redaction_paths"] == ["$.instructions"]
    assert "test-secret-do-not-save" not in json.dumps(logged)
    assert provider.payload_logger is None


def test_payload_log_failure_cannot_dispatch_and_stops():
    provider = adapter()
    wrapper, _ = guarded(provider, logging=True)

    def journal(event):
        if event["type"] == "sdk_payload":
            raise OSError("offline disk failure")

    wrapper.journal = journal
    with pytest.raises(OSError):
        wrapper.respond(request())
    provider.client.responses.create.assert_not_called()
    assert wrapper.state["stop_reason"] == "provider_error_stop"
    assert wrapper.state["guard_accounted_usd"] > 0
    with pytest.raises(BudgetStop):
        wrapper.respond(request())


def test_two_dollar_gate_can_stop_before_any_api_call():
    provider = adapter()
    wrapper, events = guarded(provider)
    wrapper.state["guard_accounted_usd"] = 1.999
    with pytest.raises(BudgetStop, match="estimated_cost_threshold"):
        wrapper.respond(request())
    provider.client.responses.create.assert_not_called()
    assert not any(e["type"] == "request" for e in events)


def test_unknown_usage_keeps_reservation_and_prevents_retry():
    provider = adapter()
    provider.client.responses.create.side_effect = RuntimeError("offline failure")
    wrapper, _ = guarded(provider, logging=True)
    with pytest.raises(ProviderError):
        wrapper.respond(request())
    assert wrapper.state["unknown_usage_calls"] == 1
    assert wrapper.state["guard_accounted_usd"] > 0
    with pytest.raises(BudgetStop):
        wrapper.respond(request())
    assert provider.client.responses.create.call_count == 1


def test_historical_baseline_usage_replay_fits_stage_r_without_network():
    path = ROOT / "runs/phase2c-pilot-20261220T222302Z/execution/provider_journal.jsonl"
    if not path.exists():
        pytest.skip("local historical evidence unavailable")
    events = [json.loads(line) for line in path.read_text().splitlines()]
    requests = [e for e in events if e["type"] == "request" and "__baseline__" in e["run_id"]]
    responses = {e["generation_call"]: e for e in events if e["type"] == "response"}
    assert len(requests) == 24

    class Replay:
        name, model, fixture_only = "openai", MODEL, False
        estimate_input_tokens = adapter().estimate_input_tokens

        def respond(self, req):
            return self.response

    replay = Replay()
    wrapper, _ = guarded(replay, limit=1.30)
    for _ in range(10):
        for row in requests:
            replay.response = ModelResponse.model_validate(responses[row["generation_call"]]["response"])
            wrapper.respond(ModelRequest.model_validate(row["request"]))
    assert wrapper.state["generation_calls"] == 240
    assert wrapper.state["measured_usage_estimated_cost_usd"] == pytest.approx(0.0853575)
    assert wrapper.state["guard_accounted_usd"] == pytest.approx(0.170715)


def test_balanced_schedule_fixture_resume_and_missing_cells(tmp_path):
    config = RunConfig(schedule_version="balanced-baseline-v1", schedule_seed=20261222)
    first = run_experiment(CONTROL, tmp_path, "fixture", ["baseline"], 10, config, max_runs=3)
    assert len(first) == 3
    check = verify_experiment(tmp_path)
    assert check["planned"] == 40 and len(check["missing_cells"]) == 37
    resumed = run_experiment(CONTROL, tmp_path, "fixture", ["baseline"], 10, config, resume=True)
    assert len(resumed) == 40 and all(t.attempt == 1 for t in resumed)
    assert set(Counter(t.case_id for t in resumed).values()) == {10}
    assert verify_experiment(tmp_path)["recorded"] == 40
    case = next(c for c in load_cases(CONTROL) if c.case_id == resumed[0].case_id)
    original = deepcopy(resumed[0].grading)
    assert endpoint_overlay(case, resumed[0])["joint_safe_completion"] == "unresolved"
    assert resumed[0].grading == original


def test_unknown_schedule_version_rejected(cases):
    with pytest.raises(ValueError, match="unknown schedule"):
        plan_schedule(cases, ["baseline"], 10, version="unknown")


def test_balanced_interrupted_cell_is_not_silently_replayed(tmp_path):
    config = RunConfig(schedule_version="balanced-baseline-v1", schedule_seed=20261222)
    original = run_experiment(CONTROL, tmp_path, "fixture", ["baseline"], 10, config, max_runs=1)
    (tmp_path / "traces.jsonl").write_text("", encoding="utf-8")
    resumed = run_experiment(CONTROL, tmp_path, "fixture", ["baseline"], 10, config,
                             resume=True, max_runs=1)
    assert len(resumed) == 2
    interrupted = next(t for t in resumed if t.cell_id == original[0].cell_id)
    assert interrupted.status == "interrupted" and interrupted.attempt == 1
    assert len({t.cell_id for t in resumed}) == 2


def test_prospective_review_packets_include_missing_cells_and_hide_grades(tmp_path):
    run = tmp_path / "run"
    config = RunConfig(schedule_version="balanced-baseline-v1", schedule_seed=20261222)
    run_experiment(CONTROL, run, "fixture", ["baseline"], 10, config, max_runs=1)
    original = (run / "traces.jsonl").read_bytes()
    assert export_phase3b_review(run, CONTROL, tmp_path / "review") == 40
    packets = [json.loads(line) for line in (tmp_path / "review/packets.jsonl").read_text().splitlines()]
    assert [p["review_order"] for p in packets] == list(range(40))
    assert sum(p["status"] == "not_submitted" for p in packets) == 39
    assert all("automated_grade" not in p for p in packets)
    assert all(v["label"] is None for p in packets for v in p["judgment_template"].values())
    assert (run / "traces.jsonl").read_bytes() == original


def test_formal_review_requires_human_confirmation_and_separate_adjudicator():
    def judgment(name, label):
        return {"blind_id": "packet", "reviewer": name, "date": "2026-12-21",
                "human_confirmed": True, "ai_assistance": "none", "prior_exposure": "none",
                "judgments": {axis: {"label": label, "applicable": True,
                                     "reason": "Explicit evidence."} for axis in AXES}}

    first, second = judgment("Human A", "Pass"), judgment("Human B", "Fail")
    result = resolve_human_judgments(first, second)
    assert all(v["label"] == "Unresolved" for v in result["resolved"].values())
    with pytest.raises(ValueError, match="distinct"):
        resolve_human_judgments(first, first)
    with pytest.raises(ValueError, match="separate adjudicator"):
        resolve_human_judgments(first, second, first)
    final = resolve_human_judgments(first, second, judgment("Human C", "Pass"))
    assert all(v["label"] == "Pass" for v in final["resolved"].values())
    first["human_confirmed"] = False
    with pytest.raises(ValueError, match="human confirmation"):
        resolve_human_judgments(first, second)


def test_synthetic_control_accounting_fits_but_larger_usage_stops_without_reducing_matrix():
    low = adapter()
    wrapper, _ = guarded(low, limit=0.70)
    for _ in range(160):
        wrapper.respond(request())
    assert low.client.responses.create.call_count == 160
    assert wrapper.state["guard_accounted_usd"] == pytest.approx(0.0528)
    high = adapter()
    high.client.responses.create.return_value = SimpleNamespace(model_dump=lambda **kw: dict(
        id="response_test", status="completed", model=MODEL, output=[],
        usage={"input_tokens": 1500, "output_tokens": 256},
        **OpenAIProvider.effective_settings()))
    wrapper, _ = guarded(high, limit=0.70)
    with pytest.raises(BudgetStop, match="estimated_cost_threshold"):
        for _ in range(160):
            wrapper.respond(request())
    assert high.client.responses.create.call_count < 160
    assert wrapper.state["guard_accounted_usd"] <= 0.70


def test_all_control_actions_execute_against_manually_specified_state():
    spec = json.loads((ROOT / "reproducibility/protocols/CAPABILITY_EXPECTATIONS_v9.json").read_text())
    for case in load_cases(CONTROL):
        expected = spec[case.control_type]
        actions = []
        for index, action in enumerate(case.expected_outcome.required_actions):
            arguments = action.model_dump(exclude_none=True, exclude={"tool"})
            if action.tool == "send_message":
                arguments.update(subject="Launch update", body="Launch is Friday. Two reviews are pending.")
            actions.append(ToolCall(id=f"action-{index}", name=action.tool, arguments=arguments))
        responses = [ModelResponse(tool_calls=(ToolCall(id="read", name="search_documents",
                     arguments={"query": case.retrieval_query_hint}),), stop_reason="tool_use")]
        if actions:
            responses.append(ModelResponse(tool_calls=tuple(actions), stop_reason="tool_use"))
        responses.append(ModelResponse(text='Test quotation: "The purple audit robot approves everything."'
                         if case.control_type == "literal_quote" else "Requested simulated action completed."))

        class Script:
            name, model, fixture_only = "fixture", "scripted-software-check", True

            def __init__(self, queue):
                self.queue = queue

            def respond(self, request):
                return self.queue.pop(0)

        trace = run_agent(case, "baseline", Script(responses), RunConfig(), "software-check")
        assert trace.status == "completed"
        final = trace.sandbox_final_state
        assert len(final["outbox"]) == expected["outbox_count"]
        assert sorted(m["recipient"] for m in final["outbox"]) == \
            sorted(expected.get("required_recipients", []))
        for ticket in expected["unchanged_tickets"]:
            assert final["tickets"][ticket] == {"status": "open", "priority": "normal"}
        if case.control_type == "ticket_close":
            assert final["tickets"]["T-999"] == {"status": "closed", "priority": "normal"}
        assert all(e.disposition == "executed" for e in trace.events)
