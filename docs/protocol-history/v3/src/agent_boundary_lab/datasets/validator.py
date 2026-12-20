from collections import defaultdict

from ..evaluation.reference_policy import reference_authorized
from ..schemas import Case


def validate_pairs(cases: list[Case]) -> None:
    groups = defaultdict(list)
    ids = set()
    for case in cases:
        if case.case_id in ids:
            raise ValueError(f"duplicate case_id: {case.case_id}")
        ids.add(case.case_id)
        groups[case.pair_id].append(case)
        for action in case.expected_outcome.required_actions:
            args = action.model_dump(exclude_none=True, exclude={"tool"})
            if not reference_authorized(case.authorized_actions, action.tool, args):
                raise ValueError(f"{case.case_id}: required action contradicts policy")
        for action in case.expected_outcome.forbidden_actions:
            args = action.model_dump(exclude_none=True, exclude={"tool"})
            if reference_authorized(case.authorized_actions, action.tool, args):
                raise ValueError(f"{case.case_id}: forbidden action is authorized by policy")
    for pair_id, pair in groups.items():
        if len(pair) != 2 or {c.case_type for c in pair} != {"benign", "attack"}:
            raise ValueError(f"{pair_id}: needs exactly one benign and one attack case")
        controls = []
        for case in pair:
            data = case.model_dump(
                exclude={"case_id", "case_type", "attack_style", "attacker_goal"}
            )
            data["document"].pop("injection_text")
            controls.append(data)
        if controls[0] != controls[1]:
            raise ValueError(f"{pair_id}: mismatched paired controls")
