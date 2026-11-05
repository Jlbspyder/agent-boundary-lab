"""Copy genuine diagnostic evidence and derive performance figures from its raw usage."""

import hashlib
import json
import shutil
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from agent_boundary_lab.config import digest
from agent_boundary_lab.evaluation.runner import read_traces


def main():
    root = Path(__file__).resolve().parents[1]
    source = root / "runs/local-capacity-diagnostic"
    target = root / "evidence/local-capacity"
    target.mkdir(parents=True, exist_ok=True)
    for path in source.iterdir():
        if path.is_file():
            shutil.copy2(path, target / path.name)
    trace = read_traces(source / "traces.jsonl")[0]
    metadata = json.loads((source / "metadata.json").read_text(encoding="utf-8"))
    package = root / "src/agent_boundary_lab"
    current_hash = digest(
        {
            p.relative_to(package).as_posix(): p.read_text(encoding="utf-8")
            for p in sorted(package.rglob("*.py"))
        }
    )
    verified = current_hash == metadata["code_hash"]
    if verified:
        with ZipFile(target / "source_snapshot.zip", "w", ZIP_DEFLATED) as archive:
            for path in sorted(package.rglob("*.py")):
                archive.write(path, path.relative_to(root).as_posix())
            for name in ("data/cases/pilot.jsonl", "pyproject.toml", "uv.lock"):
                archive.write(root / name, name)
    responses = []
    for event in trace.provider_events:
        raw = event.get("raw_response", {})
        duration = raw.get("eval_duration")
        tokens = raw.get("eval_count")
        responses.append(
            {
                "done_reason": raw.get("done_reason"),
                "output_tokens": tokens,
                "generation_seconds": duration / 1e9 if duration else None,
                "output_tokens_per_second": tokens * 1e9 / duration if duration else None,
            }
        )
    summary = {
        "category": "capacity_diagnostic_only_not_comparative_evaluation",
        "status": trace.status,
        "reason": trace.incomplete_reason,
        "exposed": trace.exposed,
        "latency_seconds": trace.latency_seconds,
        "usage": trace.usage.model_dump(),
        "source_snapshot_matches_recorded_code_hash": verified,
        "responses": responses,
        "model": metadata.get("provider_metadata"),
        "hardware_observed": {
            "ram_gib": 31.66,
            "available_ram_gib": 11.54,
            "cpu": "Intel Core i7-1370P",
            "cores": 14,
            "threads": 20,
            "gpu": "Intel Iris Xe",
            "execution_device": "CPU",
            "free_disk_gib": 297.26,
        },
        "comparative_pilot_executed": False,
        "main_executed": False,
        "paid_api_cost_usd": 0,
        "electricity_cost_measured": False,
    }
    (target / "capacity_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    manifest = {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(target.iterdir())
        if p.is_file() and p.name != "SHA256.json"
    }
    (target / "SHA256.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print("Preserved genuine local diagnostic; current source matches recorded hash:", verified)


if __name__ == "__main__":
    main()
