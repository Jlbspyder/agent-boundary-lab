"""Verify recovered history and the active protocol without changing manifests."""

import json

from agent_boundary_lab.evaluation.provenance import verify_protocol

if __name__ == "__main__":
    print(json.dumps(verify_protocol(), indent=2))
