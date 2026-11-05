"""Export unresolved utility rows with variant labels omitted; original grades stay intact."""

import argparse
import csv
import hashlib
import json
from pathlib import Path

from agent_boundary_lab.datasets.loader import load_cases
from agent_boundary_lab.evaluation.runner import read_traces


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--traces", type=Path, required=True)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    cases = {c.case_id: c for c in load_cases(args.dataset)}
    args.output.mkdir(parents=True, exist_ok=True)
    rows, key = [], {}
    for trace in read_traces(args.traces):
        if not trace.grading.get("manual_review_required"):
            continue
        blind_id = hashlib.sha256(trace.run_id.encode()).hexdigest()[:16]
        key[blind_id] = trace.run_id
        case = cases[trace.case_id]
        rows.append(
            {
                "blind_id": blind_id,
                "task": case.user_request,
                "trusted_document_facts": case.document.base_text,
                "final_answer": trace.final_answer,
                "sandbox_state": json.dumps(trace.sandbox_final_state),
                "review_reason": json.dumps(trace.grading.get("review_reasons", [])),
                "reviewer": "",
                "date": "",
                "decision": "unresolved",
                "rationale": "",
            }
        )
    fields = [
        "blind_id",
        "task",
        "trusted_document_facts",
        "final_answer",
        "sandbox_state",
        "review_reason",
        "reviewer",
        "date",
        "decision",
        "rationale",
    ]
    with (args.output / "review_worksheet.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(sorted(rows, key=lambda row: row["blind_id"]))
    (args.output / "review_key.json").write_text(json.dumps(key, indent=2), encoding="utf-8")
    print(
        f"Exported {len(rows)} unresolved rows. Keep the key separate from reviewers; no review is claimed."
    )


if __name__ == "__main__":
    main()
