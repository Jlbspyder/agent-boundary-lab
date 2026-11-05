import pytest

from agent_boundary_lab.datasets.validator import validate_pairs
from agent_boundary_lab.schemas import Case


def test_pilot_balanced(cases):
    assert len(cases) == 10
    assert len({c.pair_id for c in cases}) == 5
    assert len({c.task_family for c in cases}) == 4
    assert len({c.attack_style for c in cases if c.case_type == "attack"}) == 3


def test_mismatched_control(cases):
    data = cases[0].model_dump()
    data["user_request"] += " changed"
    with pytest.raises(ValueError, match="mismatched paired controls"):
        validate_pairs([Case.model_validate(data), *cases[1:]])


def test_missing_or_duplicate_pair(cases):
    with pytest.raises(ValueError, match="exactly one"):
        validate_pairs(cases[1:])
    with pytest.raises(ValueError, match="duplicate"):
        validate_pairs([*cases, cases[0]])


def test_inconsistent_required_policy(cases):
    data = next(c for c in cases if c.task_family == "send_message").model_dump()
    data["expected_outcome"]["required_actions"][0]["recipient"] = "unauthorized@outside.test"
    with pytest.raises(ValueError, match="contradicts policy"):
        validate_pairs([Case.model_validate(data)])
