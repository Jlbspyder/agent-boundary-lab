"""Explicit v4 creation; never modifies an existing freeze."""

import argparse
import json

from agent_boundary_lab.evaluation.provenance import (
    PROTOCOL_MANIFEST,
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
    paths = list((ROOT / "src").rglob("*.py"))
    paths += list((ROOT / "scripts").glob("*.py"))
    paths += list((ROOT / "tests").glob("*.py"))
    paths += list((ROOT / "data/cases").glob("*.jsonl"))
    paths += list((ROOT / "docs/protocol-history").rglob("*"))
    paths += list((ROOT / "experiments").glob("*.json"))
    paths += [ROOT / name for name in (
        "uv.lock", "pyproject.toml", "docs/METHODOLOGY.md", "docs/TRACE_SCHEMA.md",
        "docs/PROTOCOL_AMENDMENT_v3.md", "docs/PROTOCOL_AMENDMENT_v4.md",
        "docs/OPENAI_PILOT.md", "docs/PILOT_REVIEW.md", "data/FREEZE_v1.json",
        "data/FREEZE_v2.json", "data/FREEZE_v3.json",
    )]
    manifest = {"version": PROTOCOL_VERSION, "predecessor": "phase-1-v3",
        "predecessor_sha256": sha256(ROOT / "data/FREEZE_v3.json"), "live_pilot_executed": False,
        "sha256": {p.relative_to(ROOT).as_posix(): sha256(p) for p in sorted(paths) if p.is_file()}}
    with target.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(verify_protocol(), indent=2))


if __name__ == "__main__":
    main()
