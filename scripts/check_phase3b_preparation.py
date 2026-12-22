"""Read-only preparation/evidence checks plus temporary offline write preflight."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from agent_boundary_lab.datasets.loader import load_cases
from agent_boundary_lab.evaluation.phase3b import schedule_balance, validate_capability_expectations
from agent_boundary_lab.evaluation.preparation import prepare_plan
from agent_boundary_lab.evaluation.provenance import (
    ROOT,
    sha256,
    verify_historical,
    verify_protocol,
)
from agent_boundary_lab.evaluation.runner import atomic_text


def main():
    result = {"protocol": verify_protocol(), "history": verify_historical(),
              "live_requests": 0, "validation_kind": "offline software/input preservation only"}
    spec = json.loads((ROOT / "reproducibility/protocols/CAPABILITY_EXPECTATIONS_v9.json").read_text())
    result["controls"] = validate_capability_expectations(
        load_cases(ROOT / "data/cases/phase3b2-capability-v1.jsonl"), spec)
    result["stages"] = {}
    total_gate = 0.0
    for stage in ("C", "R"):
        plan, config, preview = prepare_plan(ROOT / f"experiments/phase3b2-stage-{stage}-v10.json")
        schedule = json.loads((ROOT / plan.schedule_file).read_text())
        output = (ROOT / plan.execution_output).resolve()
        output.relative_to(ROOT.resolve())
        output.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix="offline-write-", dir=output) as directory:
            probe = Path(directory) / "probe.json"
            atomic_text(probe, "first")
            atomic_text(probe, "replacement")
            if probe.read_text() != "replacement":
                raise ValueError("atomic replacement failed")
        total_gate += config.max_estimated_cost_usd
        result["stages"][stage] = {"preview": preview, "balance": schedule_balance(schedule),
            "output_write_atomic_replacement": "passed", "dataset_sha256": sha256(ROOT / plan.dataset),
            "schedule_file_sha256": sha256(ROOT / plan.schedule_file)}
    if total_gate > 2:
        raise ValueError("combined stage guard exceeds $2")
    result["combined_guard_ceiling_usd"] = total_gate
    inventories = [
        ("phase2c", ROOT / "runs/phase2c-pilot-20261220T222302Z/final-deliverables-sha256.json"),
        ("phase2d", ROOT / "reviews/phase2c-pilot-20261220T222302Z/phase2d-results/final-review-verification.json"),
    ]
    result["preserved_evidence"] = {}
    for name, path in inventories:
        if not path.exists():
            result["preserved_evidence"][name] = "not packaged locally; not verified"
            continue
        entries = json.loads(path.read_text())["sha256"]
        for relative, checksum in entries.items():
            if sha256(ROOT / relative) != checksum:
                raise ValueError(f"historical evidence changed: {relative}")
        result["preserved_evidence"][name] = len(entries)
    earlier = ROOT / ".tools/phase2c-environment-repair/baseline.json"
    if earlier.exists():
        entries = {name: value for name, value in json.loads(earlier.read_text()).items()
                   if name.startswith(("runs/", "reviews/"))}
        for relative, checksum in entries.items():
            if sha256(ROOT / relative) != checksum:
                raise ValueError(f"earlier evidence changed: {relative}")
        result["preserved_evidence"]["earlier_diagnostics_reviews"] = len(entries)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
