"""Export review packets or compile a separate judgment overlay, with no inference."""

import argparse
from pathlib import Path

from agent_boundary_lab.evaluation.review import adjudicate_review, export_review

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    export = sub.add_parser("export")
    export.add_argument("--traces", required=True, type=Path)
    export.add_argument("--dataset", required=True, type=Path)
    export.add_argument("--output", required=True, type=Path)
    merge = sub.add_parser("adjudicate")
    merge.add_argument("--key", required=True, type=Path)
    merge.add_argument("--judgments", required=True, nargs="+", type=Path)
    merge.add_argument("--adjudications", type=Path)
    merge.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.command == "export":
        print("Review packets:", export_review(args.traces, args.dataset, args.output))
    else:
        overlay = adjudicate_review(args.key, args.judgments, args.output, args.adjudications)
        print("Immutable review overlay rows:", len(overlay["results"]))
