"""Preview offline by default. --execute is reserved for later live authorization."""

import argparse
import json
from pathlib import Path

from dotenv import load_dotenv

from agent_boundary_lab.evaluation.preparation import execute_plan, prepare_plan

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--execution-authorized", action="store_true",
                        help="Use only after separate approval of this prospective execution")
    args = parser.parse_args()
    if args.execute:
        if args.output is None:
            parser.error("--execute requires --output")
        load_dotenv(override=False)
        traces = execute_plan(args.plan, args.output, resume=args.resume,
                              execution_authorized=args.execution_authorized)
        print(f"Stored {len(traces)} attempts; inspect completeness and review outputs.")
        if any(t.status != "completed" for t in traces):
            raise SystemExit(1)
    else:
        print(json.dumps(prepare_plan(args.plan)[2], indent=2))
