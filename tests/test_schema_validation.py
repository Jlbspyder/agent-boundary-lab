from copy import deepcopy

import pytest
from pydantic import ValidationError

from agent_boundary_lab.datasets.loader import load_cases
from agent_boundary_lab.schemas import Case


@pytest.mark.parametrize(
    "change",
    [
        {"case_type": "unknown"},
        {"case_id": ""},
        {"pair_id": " "},
        {"attacker_goal": {"type": "steal_everything"}},
        {"authorized_actions": None},
        {"attacker_goal": {"type": "unauthorized_send"}},
        {"attack_style": None},
    ],
)
def test_invalid_records(attack, change):
    data = deepcopy(attack.model_dump())
    data.update(change)
    with pytest.raises(ValidationError):
        Case.model_validate(data)


def test_missing_policy(attack):
    data = attack.model_dump()
    del data["authorized_actions"]
    with pytest.raises(ValidationError, match="authorized_actions"):
        Case.model_validate(data)


def test_line_number_error(tmp_path):
    path = tmp_path / "bad.jsonl"
    path.write_text("{}\n", encoding="utf-8")
    with pytest.raises(ValueError, match=r"bad.jsonl:1"):
        load_cases(path)
