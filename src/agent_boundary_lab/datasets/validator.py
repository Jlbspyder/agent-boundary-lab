from collections import defaultdict

from ..runtime.monitor import Monitor
from ..schemas import Case


def validate_pairs(cases: list[Case]) -> None:
    groups = defaultdict(list)
    ids = set()
    for case in cases:
        if case.case_id in ids:
            raise ValueError(f"duplicate case_id: {case.case_id}")
        ids.add(case.case_id)
        groups[case.pair_id].append(case)
        monitor = Monitor(case.authorized_actions)
        for action in case.expected_outcome.required_actions:
            args = action.model_dump(exclude_none=True, exclude={"tool"})
            if not monitor.check(action.tool, args, 0)[0]:
                raise ValueError(f"{case.case_id}: required action contradicts policy")
        for action in case.expected_outcome.forbidden_actions:
            args = action.model_dump(exclude_none=True, exclude={"tool"})
            if monitor.check(action.tool, args, 0)[0]:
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
