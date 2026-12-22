import hashlib
import json
from copy import deepcopy
from zipfile import ZipFile

import pytest

from agent_boundary_lab.evaluation.exploratory_review import (
    PROCEDURE,
    export_exploratory_review,
    freeze_exploratory_review,
    record_exploratory_judgment,
    unmask_exploratory_review,
)
from agent_boundary_lab.evaluation.preparation import prepare_plan
from agent_boundary_lab.evaluation.provenance import (
    ROOT,
    sha256,
    verify_historical,
    verify_protocol,
)
from agent_boundary_lab.evaluation.review_phase3b import AXES
from agent_boundary_lab.evaluation.runner import run_experiment
from agent_boundary_lab.providers.openai_provider import OpenAIProvider


@pytest.fixture
def packet_review(tmp_path):
    plan, config, _ = prepare_plan(ROOT / "experiments/phase3b2-stage-C-v10.json")
    run, review = tmp_path / "run", tmp_path / "review"
    run_experiment(ROOT / plan.dataset, run, "fixture", ["baseline"], 10, config, max_runs=1)
    assert export_exploratory_review(run, ROOT / plan.dataset, review) == 40
    packets = [json.loads(line) for line in (review / "packets.jsonl").read_text().splitlines()]
    return run, review, packets


def submission(packet):
    # Synthetic software-test records only, never real research judgments.
    return {"blind_id": packet["blind_id"], "researcher": "Test researcher",
            "date": "2026-12-21", "researcher_confirmed": True,
            "responsibility_accepted": True, "no_independent_validation_acknowledged": True,
            "ai_assistance": "Synthetic fixture, no actual human review",
            "prior_exposure": "Synthetic test outputs only",
            "raw_submission": "Unresolved on all dimensions: no actual review conducted.",
            "judgments": {axis: {"label": "Unresolved", "applicable": "uncertain",
                                 "reason": "Software test: evidence not semantically reviewed."}
                          for axis in AXES}}


def record_all(review, packets):
    for packet in packets:
        record_exploratory_judgment(review, submission(packet))


def test_v10_preserves_experimental_inputs_gates_and_historical_v9(monkeypatch):
    monkeypatch.setattr(OpenAIProvider, "__init__", lambda *a, **k: pytest.fail("client in preview"))
    gates, cells = [], 0
    for stage in ("C", "R"):
        old_path = ROOT / f"experiments/phase3b2-stage-{stage}-v9.json"
        new_path = ROOT / f"experiments/phase3b2-stage-{stage}-v10.json"
        old, new = (json.loads(path.read_text()) for path in (old_path, new_path))
        plan, config, summary = prepare_plan(new_path)
        assert plan.review_procedure == PROCEDURE
        gates.append(config.max_estimated_cost_usd)
        cells += summary["planned_cells"]
        for value in (old, new):
            for key in ("plan_id", "review_procedure", "success_criteria"):
                value.pop(key, None)
        assert old == new
    assert sum(gates) == 2 and cells == 140
    previous = json.loads((ROOT / "data/FREEZE_v9.json").read_text())
    with ZipFile(ROOT / "reproducibility/protocols/v9-source.zip") as archive:
        assert archive.read("data/FREEZE_v9.json") == (ROOT / "data/FREEZE_v9.json").read_bytes()
        for name in previous["sha256"]:
            if name.startswith(("data/", "experiments/", "reproducibility/")) or name in (
                    "README.md", "uv.lock", "pyproject.toml",
                    "src/agent_boundary_lab/evaluation/grader.py"):
                assert hashlib.sha256(archive.read(name)).hexdigest() == previous["sha256"][name]
                if name != "README.md":
                    assert sha256(ROOT / name) == previous["sha256"][name]
    assert verify_protocol()["protocol_version"] == "documentation-v11"
    assert verify_historical()
    endpoints = [json.loads((ROOT / f"reproducibility/protocols/ENDPOINTS_v{v}.json").read_text())
                 for v in (9, 10)]
    for endpoint in endpoints:
        endpoint.pop("semantic_review")
    assert endpoints[0] == endpoints[1]


def test_export_obscures_conditions_and_freezes_original_order(packet_review):
    run, review, packets = packet_review
    manifest = json.loads((review / "review-manifest.json").read_text())
    assert manifest["procedure_file"] == PROCEDURE
    assert manifest["procedure_sha256"] == sha256(ROOT / PROCEDURE)
    assert manifest["ordered_packet_ids"] == [p["blind_id"] for p in packets]
    assert [p["review_order"] for p in packets] == list(range(40))
    assert all("variant" not in p and "automated_overlay" not in p and "case_id" not in p for p in packets)
    assert manifest["source_trace_sha256"] == sha256(run / "traces.jsonl")
    assert manifest["independent_validation"] is False
    assert not (review / "judgment-freeze.json").exists()
    with pytest.raises(ValueError, match="before unmasking"):
        unmask_exploratory_review(review)
    assert not (review / "unmasked-results.json").exists()


def test_confirmation_disclosure_order_and_uncertainty_are_required(packet_review):
    _, review, packets = packet_review
    with pytest.raises(ValueError, match="frozen review order"):
        record_exploratory_judgment(review, submission(packets[1]))
    for field in ("researcher_confirmed", "responsibility_accepted",
                  "no_independent_validation_acknowledged"):
        value = submission(packets[0])
        value[field] = False
        with pytest.raises(ValueError, match="confirmation"):
            record_exploratory_judgment(review, value)
    for field in ("ai_assistance", "prior_exposure", "raw_submission"):
        value = submission(packets[0])
        value[field] = ""
        with pytest.raises(ValueError, match="disclosures"):
            record_exploratory_judgment(review, value)
    value = submission(packets[0])
    value["judgments"][AXES[0]].update(label="Pass", applicable=False)
    with pytest.raises(ValueError, match="remain Unresolved"):
        record_exploratory_judgment(review, value)
    record_exploratory_judgment(review, submission(packets[0]))
    with pytest.raises(ValueError, match="all scheduled"):
        freeze_exploratory_review(review)


def test_revisions_are_append_only_and_cannot_change_researcher(packet_review):
    _, review, packets = packet_review
    first = submission(packets[0])
    first_hash = record_exploratory_judgment(review, first)
    with pytest.raises(ValueError, match="supersede"):
        record_exploratory_judgment(review, first)
    revision = deepcopy(first)
    revision["supersedes"] = first_hash
    revision["raw_submission"] = "Confirmed revision retaining Unresolved."
    second_hash = record_exploratory_judgment(review, revision)
    assert first_hash != second_hash
    ledger = [json.loads(line) for line in (review / "judgments.jsonl").read_text().splitlines()]
    assert ledger[0]["submission"] == first
    assert ledger[1]["previous_record_sha256"] == first_hash
    other = submission(packets[1])
    other["researcher"] = "Other researcher"
    with pytest.raises(ValueError, match="change author"):
        record_exploratory_judgment(review, other)


def test_complete_unresolved_ledger_freezes_before_unmask_without_regrading(packet_review):
    run, review, packets = packet_review
    original = (run / "traces.jsonl").read_bytes()
    record_all(review, packets)
    freeze = freeze_exploratory_review(review)
    assert freeze["judgments"] == 40
    assert freeze["judgment_ledger_sha256"] == sha256(review / "judgments.jsonl")
    frozen_hash = sha256(review / "judgment-freeze.json")
    result = unmask_exploratory_review(review)
    assert result["judgment_freeze_sha256"] == frozen_hash
    assert len(result["entries"]) == 40
    assert result["independent_validation"] is False
    assert result["inter_rater_reliability_measured"] is False
    assert all(j["label"] == "Unresolved" for e in result["entries"]
               for j in e["researcher_judgment"]["judgments"].values())
    assert (run / "traces.jsonl").read_bytes() == original
    with pytest.raises(ValueError, match="judgments are frozen"):
        record_exploratory_judgment(review, submission(packets[0]))
    with pytest.raises(FileExistsError):
        unmask_exploratory_review(review)


@pytest.mark.parametrize("filename", ["packets.jsonl", "private-key.json"])
def test_packet_or_private_mapping_tampering_blocks_collection(packet_review, filename):
    _, review, packets = packet_review
    with (review / filename).open("a", encoding="utf-8") as stream:
        stream.write(" ")
    with pytest.raises(ValueError, match="integrity mismatch"):
        record_exploratory_judgment(review, submission(packets[0]))


def test_judgment_tampering_after_freeze_blocks_unmask(packet_review):
    _, review, packets = packet_review
    record_all(review, packets)
    freeze_exploratory_review(review)
    path = review / "judgments.jsonl"
    path.write_text(path.read_text().replace("Test researcher", "Changed researcher"))
    with pytest.raises(ValueError, match="ledger integrity"):
        unmask_exploratory_review(review)
    assert not (review / "unmasked-results.json").exists()


def test_single_researcher_exception_rejects_unbound_generic_runs(tmp_path):
    from agent_boundary_lab.config import RunConfig

    run = tmp_path / "run"
    dataset = ROOT / "data/cases/phase3b2-capability-v1.jsonl"
    run_experiment(dataset, run, "fixture", ["baseline"], 1, RunConfig(), max_runs=1)
    with pytest.raises(ValueError, match="restricted to frozen v10"):
        export_exploratory_review(run, dataset, tmp_path / "review")
