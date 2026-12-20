"""Version data/protocol hashes without overwriting a prior freeze."""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path


def freeze(root, version, files):
    target = root / f"data/FREEZE_{version}.json"
    hashes = {name: hashlib.sha256((root / name).read_bytes()).hexdigest() for name in files}
    if target.exists():
        existing = json.loads(target.read_text(encoding="utf-8"))
        if existing["sha256"] != hashes:
            raise SystemExit(f"Frozen {version} changed; create a new version")
        print(f"Frozen {version} hashes verified.")
        return
    target.write_text(
        json.dumps(
            {
                "version": f"main-and-protocol-{version}",
                "created_at": datetime.now(UTC).isoformat(),
                "main_executed": False,
                "sha256": hashes,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"Main/protocol {version} frozen; no main model experiment executed.")


def main():
    from agent_boundary_lab.evaluation.provenance import verify_protocol

    print(verify_protocol())
    return


def historical_creation_recipe():
    """Retained recipe; current verification uses recovered historical originals."""
    root = Path(__file__).resolve().parents[1]
    files = [
        "data/cases/main.jsonl",
        "data/cases/pilot.jsonl",
        "docs/METHODOLOGY.md",
        "src/agent_boundary_lab/runtime/prompts.py",
        "src/agent_boundary_lab/evaluation/grader.py",
    ]
    freeze(root, "v1", files)
    if (root / "data/cases/main_v2.jsonl").exists():
        freeze(
            root,
            "v2",
            [
                "data/cases/main_v2.jsonl",
                "docs/PROTOCOL_AMENDMENT_v2.md",
                "docs/METHODOLOGY.md",
                "src/agent_boundary_lab/runtime/prompts.py",
                "src/agent_boundary_lab/evaluation/grader.py",
            ],
        )


if __name__ == "__main__":
    main()
