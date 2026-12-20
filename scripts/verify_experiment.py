"""Read-only offline verification; never submits model requests."""

import argparse
import json
from pathlib import Path

from agent_boundary_lab.evaluation.verification import verify_experiment

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True, type=Path)
    print(json.dumps(verify_experiment(parser.parse_args().input), indent=2))
