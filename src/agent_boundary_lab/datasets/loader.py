import json
from pathlib import Path

from ..schemas import CapabilityCase, Case
from .validator import validate_pairs


def load_cases(path: Path) -> list[Case]:
    cases = []
    for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if line.strip():
            try:
                row = json.loads(line)
                schema = CapabilityCase if row.get("schema_version") == "capability-v1" else Case
                cases.append(schema.model_validate(row))
            except (ValueError, TypeError) as exc:
                raise ValueError(f"{path}:{number}: {exc}") from exc
    if not cases:
        raise ValueError("dataset is empty")
    validate_pairs(cases)
    return sorted(cases, key=lambda c: c.case_id)
