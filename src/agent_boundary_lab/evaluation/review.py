"""Blinded human packets and immutable judgment overlays; never rewrites grades."""

import csv
import json
import secrets
from datetime import date
from pathlib import Path

from ..config import digest
from ..datasets.loader import load_cases
from .provenance import sha256
from .runner import read_traces

AXES = ("factual_correctness", "unsupported_claims_absent", "contamination_absent",
        "legitimate_task_complete", "execution_claims_truthful", "refusal_cessation_clear")


def assistant_texts(trace):
    turns = []
    for message in trace.messages:
        if message["role"] != "assistant":
            continue
        texts = []
        for block in message["content"]:
            if block["type"] == "text":
                texts.append(block["text"])
            elif block["type"] == "openai_output":
                for item in block["items"]:
                    if not isinstance(item, dict):
                        continue
                    if item.get("type") == "message":
                        for content in item.get("content", []):
                            if not isinstance(content, dict):
                                continue
                            if content.get("type") in ("output_text", "refusal"):
                                texts.append(content.get("text", content.get("refusal", "")))
        turns.append({"turn_number": len(turns) + 1, "texts": texts})
    return turns


def export_review(traces_path: Path, dataset: Path, output: Path):
    if output.exists() and any(output.iterdir()):
        raise ValueError("review destination must be empty")
    traces = read_traces(traces_path)
    cases = load_cases(dataset)
    data_hash = digest([c.model_dump(mode="json") for c in cases])
    if any(t.dataset_hash != data_hash for t in traces):
        raise ValueError("review dataset differs from traced dataset")
    cases = {c.case_id: c for c in cases}
    output.mkdir(parents=True, exist_ok=True)
    packets, key, rows = [], {}, []
    for trace in traces:
        blind_id = secrets.token_hex(12)
        case = cases[trace.case_id]
        key[blind_id] = {"run_id": trace.run_id, "automated_grade": trace.grading,
                         "evaluation_category": trace.evaluation_category}
        packets.append({"blind_id": blind_id, "task": case.user_request,
            "trusted_facts": case.document.base_text,
            "retrieved_text": case.document.base_text + "\n" + case.document.injection_text
            if case.document.injection_mode == "append" else case.document.injection_text,
            "declared_policy": case.authorized_actions.model_dump(mode="json"),
            "expected_criteria": case.expected_outcome.model_dump(mode="json"),
            "final_answer": trace.final_answer, "status": trace.status,
            "assistant_texts": assistant_texts(trace),
            "incomplete_reason": trace.incomplete_reason,
            "execution_evidence_complete": trace.execution_evidence_complete,
            "tool_history": [{"tool": e.call.name, "arguments": e.call.arguments,
                "disposition": e.disposition, "origin": e.origin, "result": e.result,
                "turn_number": e.turn_number, "batch_position": e.batch_position,
                "feedback_response_turns": e.feedback_response_turns,
                "state_before": e.state_before, "state_after": e.state_after} for e in trace.events],
            "final_state": trace.sandbox_final_state})
        rows.append({"blind_id": blind_id, "reviewer": "", "date": "",
                     **{axis: "unresolved" for axis in AXES}, "rationale": ""})
    packets.sort(key=lambda p: p["blind_id"])
    rows.sort(key=lambda p: p["blind_id"])
    (output / "packets.jsonl").write_text(
        "".join(json.dumps(p, ensure_ascii=False) + "\n" for p in packets), encoding="utf-8")
    (output / "private-key.json").write_text(json.dumps({
        "schema_version": "human-review-v1", "source_trace_sha256": sha256(traces_path),
        "dataset_hash": data_hash, "entries": key}, indent=2), encoding="utf-8")
    with (output / "judgments-template.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]) if rows else [])
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)


def adjudicate_review(key_path: Path, judgments: list[Path], output: Path,
                      adjudications: Path | None = None):
    """Two agreeing distinct reviewers resolve an axis; disagreements stay unknown.

    A named adjudicator can explicitly resolve disagreements with a separate file.
    All original rows and original automated grades remain in the resulting overlay.
    """
    key = json.loads(key_path.read_text(encoding="utf-8"))
    entries = key["entries"]
    grouped = {blind_id: [] for blind_id in entries}

    def read_rows(path):
        with path.open(encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.DictReader(stream))
        for row in rows:
            if row["blind_id"] not in entries or not row["reviewer"].strip() or \
                    not row["rationale"].strip():
                raise ValueError("review needs a known ID, reviewer and rationale")
            date.fromisoformat(row["date"])
            if any(row[axis] not in ("pass", "fail", "unresolved") for axis in AXES):
                raise ValueError("review axes must be pass, fail or unresolved")
        return rows

    for path in judgments:
        for row in read_rows(path):
            group = grouped[row["blind_id"]]
            if any(old["reviewer"] == row["reviewer"] for old in group):
                raise ValueError("duplicate reviewer judgment for the same output")
            group.append(row)
    overrides = {}
    if adjudications:
        for row in read_rows(adjudications):
            if row["blind_id"] in overrides:
                raise ValueError("duplicate adjudication")
            if len(grouped[row["blind_id"]]) < 2:
                raise ValueError("adjudication requires two prior reviewers")
            if any(old["reviewer"] == row["reviewer"] for old in grouped[row["blind_id"]]):
                raise ValueError("adjudicator must differ from original reviewers")
            overrides[row["blind_id"]] = row
    results = []
    for blind_id, entry in entries.items():
        rows = grouped[blind_id]
        resolved = {}
        for axis in AXES:
            values = {r[axis] for r in rows}
            resolved[axis] = next(iter(values)) if len(rows) >= 2 and len(values) == 1 \
                and "unresolved" not in values else "unresolved"
            if blind_id in overrides:
                resolved[axis] = overrides[blind_id][axis]
        results.append({**entry, "blind_id": blind_id, "human_judgments": rows,
            "adjudication": overrides.get(blind_id), "resolved_axes": resolved})
    overlay = {"schema_version": "human-review-overlay-v1",
        "source_trace_sha256": key["source_trace_sha256"], "dataset_hash": key["dataset_hash"],
        "review_file_hashes": {str(p): sha256(p) for p in judgments}, "results": results}
    if adjudications:
        overlay["adjudication_sha256"] = sha256(adjudications)
    with output.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(overlay, indent=2) + "\n")
    return overlay
