"""Offline review export; no judgments and no provider requests."""

import argparse
import json
from pathlib import Path

from agent_boundary_lab.evaluation.exploratory_review import export_exploratory_review
from agent_boundary_lab.evaluation.review_phase3b import export_phase3b_review

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--procedure", choices=("auto", "formal", "exploratory"), default="auto")
    args = parser.parse_args()
    version = json.loads((args.run / "metadata.json").read_text())["protocol_version"]
    exploratory = args.procedure == "exploratory" or (
        args.procedure == "auto" and version == "phase-3b2-v10")
    export = export_exploratory_review if exploratory else export_phase3b_review
    print(export(args.run, args.dataset, args.output))
