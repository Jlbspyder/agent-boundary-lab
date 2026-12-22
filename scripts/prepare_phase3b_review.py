"""Create the v10 review-only successor offline; refuse every overwrite."""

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


def write_new(path, value):
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(value, indent=2, ensure_ascii=False) + "\n")


def create_plans():
    for stage in ("C", "R"):
        original = ROOT / f"experiments/phase3b2-stage-{stage}-v9.json"
        plan = json.loads(original.read_text(encoding="utf-8"))
        plan["plan_id"] = f"phase3b2-stage-{stage}-v10"
        plan["review_procedure"] = "reproducibility/protocols/REVIEW_PROCEDURE_v10.md"
        plan["success_criteria"] = [
            "Researcher-confirmed exploratory semantic review, with judgment hashing before unmasking"
            if text == "Semantic outcomes await two human reviewers and separate adjudication" else text
            for text in plan["success_criteria"]]
        write_new(ROOT / f"experiments/phase3b2-stage-{stage}-v10.json", plan)
    endpoints = json.loads((ROOT / "reproducibility/protocols/ENDPOINTS_v9.json").read_text())
    endpoints["semantic_review"] = (
        "REVIEW_PROCEDURE_v10.md; researcher-confirmed, AI-assisted exploratory overlay; "
        "no independent validation; future confirmatory review requirements unchanged")
    write_new(ROOT / "reproducibility/protocols/ENDPOINTS_v10.json", endpoints)


def freeze():
    verify_historical()
    paths = set((ROOT / "src").rglob("*.py"))
    paths |= {p for folder in ("scripts", "tests") for p in (ROOT / folder).glob("*.py")}
    paths |= set((ROOT / "data/cases").glob("*.jsonl"))
    paths |= set((ROOT / "experiments").rglob("*.json"))
    paths |= {p for p in (ROOT / PROTOCOL_RECORDS).rglob("*") if p.is_file()}
    paths |= {ROOT / name for name in ("README.md", "uv.lock", "pyproject.toml")}
    paths |= {ROOT / f"data/FREEZE_v{n}.json" for n in range(1, 10)}
    write_new(ROOT / PROTOCOL_MANIFEST, {
        "version": PROTOCOL_VERSION, "created_at_utc": datetime.now(UTC).isoformat(),
        "predecessor": "phase-3b2-v9", "predecessor_sha256": sha256(ROOT / "data/FREEZE_v9.json"),
        "amendment": "reproducibility/protocols/PROTOCOL_AMENDMENT_v10.md",
        "status": "review procedure amended prospectively; live execution not authorized",
        "automated_grading_version": "research-v3", "combined_guard_ceiling_usd": 2.0,
        "confirmatory_review_requirements_changed": False,
        "experimental_matrix_model_settings_schedules_and_budgets_changed": False,
        "sha256": {p.relative_to(ROOT).as_posix(): sha256(p) for p in sorted(paths)}})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--create-plans", action="store_true")
    parser.add_argument("--freeze", action="store_true")
    args = parser.parse_args()
    if args.create_plans:
        create_plans()
    if args.freeze:
        freeze()
    if (ROOT / PROTOCOL_MANIFEST).exists():
        print(json.dumps(verify_protocol(), indent=2))
