"""Record researcher-confirmed judgments, freeze them, then release mappings offline."""

import argparse
import json
from pathlib import Path

from agent_boundary_lab.evaluation.exploratory_review import (
    freeze_exploratory_review,
    record_exploratory_judgment,
    unmask_exploratory_review,
)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("record", "freeze", "unmask"))
    parser.add_argument("--review", type=Path, required=True)
    parser.add_argument("--submission", type=Path)
    args = parser.parse_args()
    if args.action == "record":
        if args.submission is None:
            parser.error("record requires an explicitly researcher-confirmed submission JSON")
        result = record_exploratory_judgment(args.review,
            json.loads(args.submission.read_text(encoding="utf-8")))
    elif args.action == "freeze":
        result = freeze_exploratory_review(args.review)
    else:
        result = unmask_exploratory_review(args.review)
    print(json.dumps(result, indent=2))
