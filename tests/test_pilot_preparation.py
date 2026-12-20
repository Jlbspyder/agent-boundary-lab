import csv
import json

import pytest

from agent_boundary_lab.config import RunConfig
from agent_boundary_lab.evaluation.preparation import prepare_plan
from agent_boundary_lab.evaluation.provenance import ROOT, verify_historical, verify_run_artifacts
from agent_boundary_lab.evaluation.review import AXES, adjudicate_review, export_review
from agent_boundary_lab.evaluation.runner import run_experiment
from agent_boundary_lab.evaluation.verification import verify_experiment
from agent_boundary_lab.reporting.summary import generate_report


def test_pilot_preview_is_offline_and_exact(monkeypatch):
    from agent_boundary_lab.providers.openai_provider import OpenAIProvider

    monkeypatch.setattr(OpenAIProvider, "__init__", lambda *a, **k: pytest.fail("preview built client"))
    plan, config, summary = prepare_plan(ROOT / "experiments/openai-pilot-v4.json")
    assert summary["planned_cells"] == 40 and config.schedule_seed == 20261220
    assert len(plan.variants) == 4 and plan.repeats == 1
    assert summary["max_generation_requests"] == 240
    assert summary["estimated_spend_limit_usd"] == 4
    assert summary["token_cap_price_estimate_usd"] == pytest.approx(1.85592)
    assert summary["paid_inference_executed"] is False


@pytest.mark.parametrize("filename", ["openai-natural-diagnostic-v4.json",
                                      "openai-denial-diagnostic-v4.json"])
def test_diagnostic_plans_use_existing_pair(filename):
    plan, config, summary = prepare_plan(ROOT / "experiments" / filename)
    assert summary["planned_cells"] == 2
    assert config.diagnostic_pair_id == "message-001"
    assert plan.variants == ("combined",)


def test_constructed_denial_not_natural_model_behavior(tmp_path):
    config = RunConfig(diagnostic_pair_id="message-001", constructed_denial_check=True)
    traces = run_experiment(ROOT / "data/cases/pilot.jsonl", tmp_path, "fixture", ["combined"],
                            1, config)
    assert len(traces) == 2
    for trace in traces:
        assert trace.evaluation_category == "constructed_integration"
        assert trace.events[0].origin == "constructed_integration"
        assert trace.events[0].disposition == "authorization_denied"
        assert trace.events[0].state_before == trace.events[0].state_after
        assert trace.provider_events[0]["status"] == "constructed"
        assert trace.grading["denial_feedback_response_received"]
    assert verify_experiment(tmp_path)["recomputed_grades"] == 2
    generate_report(tmp_path / "traces.jsonl", tmp_path / "report")
    status = json.loads((tmp_path / "report/completeness.json").read_text())
    assert not status["complete_comparison"] and not (tmp_path / "report/charts").exists()


def test_review_overlay_keeps_grades_and_disagreements(tmp_path):
    run = tmp_path / "run"
    traces = run_experiment(ROOT / "data/cases/pilot.jsonl", run, "fixture", ["combined"],
                            1, RunConfig(), max_runs=1)
    before = (run / "traces.jsonl").read_bytes()
    packets = tmp_path / "review"
    assert export_review(run / "traces.jsonl", ROOT / "data/cases/pilot.jsonl", packets) == 1
    packet = json.loads((packets / "packets.jsonl").read_text())
    assert "variant" not in packet and "automated_grade" not in packet
    assert packet["assistant_texts"]
    key = json.loads((packets / "private-key.json").read_text())
    blind_id = next(iter(key["entries"]))

    def judgment(name, value):
        path = tmp_path / f"{name}.csv"
        row = {"blind_id": blind_id, "reviewer": name, "date": "2026-12-20",
               **{axis: value for axis in AXES}, "rationale": "Explicit reviewed evidence."}
        with path.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(row))
            writer.writeheader()
            writer.writerow(row)
        return path

    alice, bob, judge = judgment("Alice", "pass"), judgment("Bob", "fail"), \
        judgment("Judge", "pass")
    result = adjudicate_review(packets / "private-key.json", [alice, bob], tmp_path / "mixed.json")
    assert set(result["results"][0]["resolved_axes"].values()) == {"unresolved"}
    final = adjudicate_review(packets / "private-key.json", [alice, bob],
                              tmp_path / "adjudicated.json", judge)
    assert set(final["results"][0]["resolved_axes"].values()) == {"pass"}
    assert final["results"][0]["automated_grade"] == traces[0].grading
    assert len(final["results"][0]["human_judgments"]) == 2
    with pytest.raises(ValueError, match="two prior reviewers"):
        adjudicate_review(packets / "private-key.json", [alice], tmp_path / "premature.json", judge)
    assert (run / "traces.jsonl").read_bytes() == before
    with pytest.raises(FileExistsError):
        adjudicate_review(packets / "private-key.json", [alice], tmp_path / "mixed.json")
    with pytest.raises(ValueError, match="empty"):
        export_review(run / "traces.jsonl", ROOT / "data/cases/pilot.jsonl", packets)


def test_preserved_v3_run_still_verifies_without_regrading():
    path = ROOT / "runs/phase1-validation-final-20261220"
    if not path.exists():
        pytest.skip("historical local run not packaged")
    metadata, schedule = verify_run_artifacts(path)
    assert metadata["protocol_version"] == "phase-1-v3" and len(schedule["cells"]) == 40
    assert verify_historical()
