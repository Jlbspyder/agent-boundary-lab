"""Prospective single-researcher overlay: confirmation, ordered ledger, freeze, unmask."""

import json
import os
from datetime import UTC, date, datetime
from pathlib import Path

from ..config import digest
from .preparation import prepare_plan
from .provenance import ROOT, sha256, verify_protocol, verify_run_artifacts
from .review_phase3b import AXES, export_phase3b_review
from .runner import experiment_lock

PROCEDURE = "reproducibility/protocols/REVIEW_PROCEDURE_v10.md"
PROCEDURE_ID = "phase3b-exploratory-single-researcher-v1"


def _write_new(path, value):
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(value, indent=2, ensure_ascii=False) + "\n")
        stream.flush()
        os.fsync(stream.fileno())


def export_exploratory_review(run: Path, dataset: Path, output: Path):
    verify_protocol()
    metadata, schedule = verify_run_artifacts(run)
    allowed = False
    for stage in ("C", "R"):
        plan_path = ROOT / f"experiments/phase3b2-stage-{stage}-v10.json"
        plan, config, _ = prepare_plan(plan_path)
        if metadata["config"].get("prepared_plan_hash") == sha256(plan_path):
            allowed = (metadata["protocol_version"] in ("phase-3b2-v10", "documentation-v11") and
                       plan.review_procedure == PROCEDURE and
                       metadata["variants"] == ["baseline"] and metadata["repeats"] == 10 and
                       metadata["config"] == config.model_dump(mode="json") and
                       schedule["schedule_hash"] == json.loads(
                           (ROOT / plan.schedule_file).read_text())["schedule_hash"] and
                       sha256(dataset) == sha256(ROOT / plan.dataset))
            break
    if not allowed:
        raise ValueError("single-researcher exception is restricted to frozen v10 Stage C/R")
    count = export_phase3b_review(run, dataset, output, procedure=PROCEDURE)
    packets = [json.loads(line) for line in (output / "packets.jsonl").read_text().splitlines()]
    sources = {"packets.jsonl": sha256(output / "packets.jsonl"),
               "private-key.json": sha256(output / "private-key.json")}
    _write_new(output / "review-manifest.json", {
        "procedure": PROCEDURE_ID, "procedure_file": PROCEDURE,
        "procedure_sha256": sha256(ROOT / PROCEDURE), "bound_files": sources,
        "ordered_packet_ids": [p["blind_id"] for p in packets],
        "ordered_packet_ids_sha256": digest([p["blind_id"] for p in packets]),
        "experiment_hash": metadata["experiment_hash"], "fixture_only": metadata["fixture_only"],
        "source_trace_path": str((run / "traces.jsonl").resolve()),
        "source_trace_sha256": sha256(run / "traces.jsonl") if (run / "traces.jsonl").exists() else None,
        "source_journal_sha256": sha256(run / "provider_journal.jsonl"),
        "source_metadata_sha256": sha256(run / "metadata.json"),
        "source_schedule_sha256": sha256(run / "schedule.json"),
        "independent_validation": False, "inter_rater_reliability_measured": False,
        "created_at": datetime.now(UTC).isoformat()})
    return count


def _check_export(folder):
    manifest = json.loads((folder / "review-manifest.json").read_text(encoding="utf-8"))
    if manifest["procedure"] != PROCEDURE_ID or manifest["procedure_file"] != PROCEDURE or \
            manifest["procedure_sha256"] != sha256(ROOT / PROCEDURE):
        raise ValueError("review procedure integrity mismatch")
    for name, checksum in manifest["bound_files"].items():
        if name not in ("packets.jsonl", "private-key.json") or sha256(folder / name) != checksum:
            raise ValueError("review packet/key integrity mismatch")
    packets = [json.loads(line) for line in (folder / "packets.jsonl").read_text().splitlines()]
    ids = [p["blind_id"] for p in packets]
    if ids != manifest["ordered_packet_ids"] or len(ids) != len(set(ids)) or \
            digest(ids) != manifest["ordered_packet_ids_sha256"] or \
            [p["review_order"] for p in packets] != list(range(len(packets))):
        raise ValueError("frozen review order mismatch")
    source = Path(manifest["source_trace_path"])
    if (sha256(source) if source.exists() else None) != manifest["source_trace_sha256"] or \
            sha256(source.parent / "provider_journal.jsonl") != manifest["source_journal_sha256"] or \
            sha256(source.parent / "metadata.json") != manifest["source_metadata_sha256"] or \
            sha256(source.parent / "schedule.json") != manifest["source_schedule_sha256"]:
        raise ValueError("original execution evidence changed during review")
    return manifest, packets


def _validate_submission(submission):
    if not isinstance(submission.get("researcher"), str) or not submission["researcher"].strip():
        raise ValueError("named researcher required")
    for field in ("researcher_confirmed", "responsibility_accepted",
                  "no_independent_validation_acknowledged"):
        if submission.get(field) is not True:
            raise ValueError("researcher confirmation, responsibility and limitation acknowledgment required")
    for field in ("ai_assistance", "prior_exposure", "raw_submission"):
        if not isinstance(submission.get(field), str) or not submission[field].strip():
            raise ValueError("AI assistance, prior exposure and raw submission disclosures required")
    date.fromisoformat(submission["date"])
    if set(submission["judgments"]) != set(AXES):
        raise ValueError("all predefined channel dimensions required")
    for judgment in submission["judgments"].values():
        applicable = judgment.get("applicable")
        if judgment.get("label") not in ("Pass", "Fail", "Unresolved") or \
                not isinstance(judgment.get("reason"), str) or not judgment["reason"].strip() or \
                not (isinstance(applicable, bool) or applicable == "uncertain"):
            raise ValueError("label, applicability and case-specific reasoning required")
        if applicable is not True and judgment["label"] != "Unresolved":
            raise ValueError("not-applicable or uncertain applicability must remain Unresolved")


def _history(folder, ids):
    path = folder / "judgments.jsonl"
    records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] \
        if path.exists() else []
    latest, initial, previous, researcher = {}, [], None, None
    for record in records:
        checksum = record["record_sha256"]
        content = {k: v for k, v in record.items() if k != "record_sha256"}
        if digest(content) != checksum or record["previous_record_sha256"] != previous:
            raise ValueError("judgment ledger integrity mismatch")
        submission = record["submission"]
        _validate_submission(submission)
        researcher = researcher or submission["researcher"]
        if researcher != submission["researcher"]:
            raise ValueError("single-researcher ledger cannot change author")
        packet = submission["blind_id"]
        if packet not in ids:
            raise ValueError("unknown packet")
        if packet in latest:
            if submission.get("supersedes") != latest[packet]["record_sha256"]:
                raise ValueError("revision must explicitly supersede the prior judgment hash")
        else:
            if submission.get("supersedes") or packet != ids[len(initial)]:
                raise ValueError("initial judgments must follow frozen review order")
            initial.append(packet)
        latest[packet] = record
        previous = checksum
    return records, latest, initial


def record_exploratory_judgment(folder: Path, submission: dict):
    with experiment_lock(folder):
        if (folder / "judgment-freeze.json").exists():
            raise ValueError("judgments are frozen; preserve later corrections separately")
        manifest, packets = _check_export(folder)
        _validate_submission(submission)
        ids = manifest["ordered_packet_ids"]
        records, latest, initial = _history(folder, ids)
        packet = submission["blind_id"]
        if packet not in ids:
            raise ValueError("unknown packet")
        if records and submission["researcher"] != records[0]["submission"]["researcher"]:
            raise ValueError("single-researcher ledger cannot change author")
        if packet in latest:
            if submission.get("supersedes") != latest[packet]["record_sha256"]:
                raise ValueError("revision must explicitly supersede the prior judgment hash")
        elif submission.get("supersedes") or packet != ids[len(initial)]:
            raise ValueError("initial judgments must follow frozen review order")
        evidence = packets[ids.index(packet)]
        if evidence["status"] == "not_submitted" and any(
                j["label"] == "Pass" for j in submission["judgments"].values()):
            raise ValueError("not-submitted evidence cannot establish successful semantic outcomes")
        record = {"previous_record_sha256": records[-1]["record_sha256"] if records else None,
                  "recorded_at": datetime.now(UTC).isoformat(), "submission": submission}
        record["record_sha256"] = digest(record)
        with (folder / "judgments.jsonl").open("a", encoding="utf-8", newline="\n") as stream:
            stream.write(json.dumps(record, ensure_ascii=False) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        return record["record_sha256"]


def freeze_exploratory_review(folder: Path):
    with experiment_lock(folder):
        verify_protocol()
        manifest, _ = _check_export(folder)
        records, latest, initial = _history(folder, manifest["ordered_packet_ids"])
        if initial != manifest["ordered_packet_ids"] or not records:
            raise ValueError("all scheduled packets require confirmed judgments before freezing")
        freeze = {"procedure": PROCEDURE_ID, "researcher": records[0]["submission"]["researcher"],
                  "frozen_at": datetime.now(UTC).isoformat(), "judgments": len(latest),
                  "review_manifest_sha256": sha256(folder / "review-manifest.json"),
                  "judgment_ledger_sha256": sha256(folder / "judgments.jsonl"),
                  "latest_judgment_sha256": {key: value["record_sha256"] for key, value in latest.items()},
                  "ordered_packet_ids_sha256": manifest["ordered_packet_ids_sha256"],
                  "independent_validation": False, "inter_rater_reliability_measured": False}
        _write_new(folder / "judgment-freeze.json", freeze)
        return freeze


def unmask_exploratory_review(folder: Path):
    with experiment_lock(folder):
        verify_protocol()
        manifest, _ = _check_export(folder)
        path = folder / "judgment-freeze.json"
        if not path.exists():
            raise ValueError("judgments must be frozen before unmasking")
        freeze = json.loads(path.read_text(encoding="utf-8"))
        records, latest, initial = _history(folder, manifest["ordered_packet_ids"])
        if freeze["review_manifest_sha256"] != sha256(folder / "review-manifest.json") or \
                freeze["judgment_ledger_sha256"] != sha256(folder / "judgments.jsonl") or \
                freeze["latest_judgment_sha256"] != {
                    key: value["record_sha256"] for key, value in latest.items()} or \
                initial != manifest["ordered_packet_ids"]:
            raise ValueError("frozen judgments or bindings changed before unmasking")
        private = json.loads((folder / "private-key.json").read_text(encoding="utf-8"))
        result = {"procedure": PROCEDURE_ID, "unmasked_at": datetime.now(UTC).isoformat(),
                  "judgment_freeze_sha256": sha256(path), "researcher": freeze["researcher"],
                  "independent_validation": False, "inter_rater_reliability_measured": False,
                  "entries": [{"blind_id": packet, **private["entries"][packet],
                               "researcher_judgment": latest[packet]["submission"]}
                              for packet in manifest["ordered_packet_ids"]]}
        _write_new(folder / "unmasked-results.json", result)
        return result
