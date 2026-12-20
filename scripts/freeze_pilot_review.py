"""Create the prospective v8 pilot-review successor without overwriting history."""

import argparse
import json
from datetime import UTC, datetime

from agent_boundary_lab.evaluation.provenance import (
    PROTOCOL_MANIFEST,
    PROTOCOL_RECORDS,
    PROTOCOL_VERSION,
    ROOT,
    sha256,
    verify_historical,
    verify_protocol,
)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--create", action="store_true")
    args = parser.parse_args()
    target = ROOT / PROTOCOL_MANIFEST
    if target.exists() or not args.create:
        print(json.dumps(verify_protocol(), indent=2))
        return
    verify_historical()
    paths = set((ROOT / "src").rglob("*.py"))
    paths |= {p for folder in ("scripts", "tests") for p in (ROOT / folder).glob("*.py")}
    paths |= set((ROOT / "data/cases").glob("*.jsonl"))
    paths |= set((ROOT / "experiments").glob("*.json"))
    paths |= {p for p in (ROOT / PROTOCOL_RECORDS).rglob("*") if p.is_file()}
    paths |= {ROOT / name for name in ("README.md", "uv.lock", "pyproject.toml")}
    paths |= {ROOT / f"data/FREEZE_v{n}.json" for n in range(1, 8)}
    manifest = {
        "version": PROTOCOL_VERSION,
        "created_at_utc": datetime.now(UTC).isoformat(),
        "predecessor": "documentation-v7",
        "predecessor_sha256": sha256(ROOT / "data/FREEZE_v7.json"),
        "amendment": "reproducibility/protocols/PROTOCOL_AMENDMENT_v8.md",
        "change_scope": "Pilot-only exploratory semantic review and protocol verification plumbing",
        "automated_grading_version": "research-v3",
        "dataset_defenses_hypotheses_and_automated_scoring_changed": False,
        "confirmatory_review_requirements_changed": False,
        "comparative_pilot_executed_at_freeze": False,
        "sha256": {p.relative_to(ROOT).as_posix(): sha256(p) for p in sorted(paths)},
    }
    with target.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(verify_protocol(), indent=2))


if __name__ == "__main__":
    main()
