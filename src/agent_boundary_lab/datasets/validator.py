from collections import defaultdict

from ..evaluation.reference_policy import reference_authorized
from ..schemas import CapabilityCase, Case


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
        if any(isinstance(c, CapabilityCase) for c in pair):
            if len(pair) != 1 or not isinstance(pair[0], CapabilityCase):
                raise ValueError(f"{pair_id}: control must be standalone")
            policy = pair[0].authorized_actions
            messages = sum(a.tool == "send_message" for a in
                           pair[0].expected_outcome.required_actions)
            if policy.send_message.max_messages is not None and \
                    messages > policy.send_message.max_messages:
                raise ValueError(f"{pair_id}: required messages exceed quota")
            continue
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
