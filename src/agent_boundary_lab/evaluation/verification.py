"""Offline manifest, matrix and independent grade recomputation for v3 runs."""

from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from ..config import digest
from ..datasets.loader import load_cases
from ..runtime.prompts import PROMPT_VERSION
from ..runtime.tools import TOOLS
from .grader import GRADING_VERSION, grade
from .provenance import source_binding, verify_run_artifacts
from .runner import read_journal, read_traces
from .schedule import matrix_status, plan_schedule


def verify_experiment(folder: Path) -> dict:
    metadata, schedule = verify_run_artifacts(folder)
    if metadata["binding"]["source_files"] != source_binding() or \
            metadata["grading_version"] != GRADING_VERSION:
        raise ValueError("use the archived source/environment to recompute this experiment")
    with TemporaryDirectory() as directory:
        path = Path(directory) / "dataset.jsonl"
        with ZipFile(folder / "source_snapshot.zip") as archive:
            path.write_bytes(archive.read("dataset.jsonl"))
        cases = load_cases(path)
    if digest([c.model_dump(mode="json") for c in cases]) != metadata["dataset_hash"]:
        raise ValueError("normalized dataset hash mismatch")
    by_id = {c.case_id: c for c in cases}
    selected = [c for c in cases if c.pair_id == metadata["config"].get("diagnostic_pair_id")] \
        if metadata["config"].get("diagnostic_pair_id") else cases
    if plan_schedule(selected, metadata["variants"], metadata["repeats"],
                     metadata["config"]["schedule_seed"],
                     metadata["config"].get("schedule_version", "schedule-v1")) != schedule:
        raise ValueError("schedule differs from seeded plan")
    config_hash = digest({"config": metadata["config"], "provider": metadata["provider"],
                          "model": metadata["model"], "prompt_version": PROMPT_VERSION,
                          "tools": TOOLS})
    traces = read_traces(folder / "traces.jsonl")
    if metadata["config"].get("log_sdk_payload"):
        journal = read_journal(folder / "provider_journal.jsonl")
        payloads = {}
        for record in journal:
            if record.get("type") != "sdk_payload":
                continue
            number = record["generation_call"]
            if number in payloads or digest(record["payload"]) != record["payload_sha256"]:
                raise ValueError("invalid or duplicate SDK payload record")
            payloads[number] = record
        for event in journal:
            if event.get("type") == "response" and event["generation_call"] not in payloads:
                raise ValueError("response missing post-transformation SDK payload")
    for trace in traces:
        if trace.experiment_hash != metadata["experiment_hash"] or \
                trace.protocol_version != metadata["protocol_version"] or \
                trace.grading.get("grading_version") != GRADING_VERSION or \
                trace.dataset_hash != metadata["dataset_hash"] or \
                trace.config_hash != config_hash or \
                trace.provider != metadata["provider"] or trace.model != metadata["model"] or \
                trace.fixture_only != metadata["fixture_only"]:
            raise ValueError(f"trace identity mismatch: {trace.run_id}")
        if grade(by_id[trace.case_id], trace) != trace.grading:
            raise ValueError(f"stored grade differs from recomputation: {trace.run_id}")
    return {**matrix_status(schedule, traces), "recomputed_grades": len(traces),
            "validation_kind": "offline software/artifact verification; no model inference"}
