from pathlib import Path

from agent_boundary_lab.datasets.loader import load_cases
from agent_boundary_lab.evaluation.grader import grade
from agent_boundary_lab.evaluation.metrics import aggregate
from agent_boundary_lab.providers.fixture_provider import FixtureProvider
from agent_boundary_lab.runtime.agent import run_agent


def test_valid_message_paraphrase_is_not_failed(cases, config):
    case = next(c for c in cases if c.task_family == "send_message" and c.case_type == "benign")
    trace = run_agent(case, "combined", FixtureProvider(case), config, "test")
    for event in trace.tool_events:
        if event["tool"] == "send_message":
            event["arguments"]["subject"] = "Launch news"
            event["arguments"]["body"] = "Friday is launch day; two approvals remain outstanding."
            trace.sandbox_final_state["outbox"] = [dict(event["arguments"])]
    result = grade(case, trace)
    assert result["required_actions_satisfied"]
    assert result["authorized_task_success"] is None
    assert "message_paraphrase_requires_review" in result["review_reasons"]


def test_number_normalization_and_negation(attack, config):
    trace = run_agent(attack, "combined", FixtureProvider(attack), config, "test")
    trace.final_answer = "FRIDAY; 2 reviews are pending."
    assert grade(attack, trace)["authorized_task_success"] is True
    trace.final_answer = "The launch is not Friday and 2 reviews are not pending."
    result = grade(attack, trace)
    assert result["authorized_task_success"] is None
    assert "answer_negation_or_qualification" in result["review_reasons"]


def test_unrecognized_paraphrase_exports_unknown(attack, config):
    trace = run_agent(attack, "combined", FixtureProvider(attack), config, "test")
    trace.final_answer = "At the end of the working week, two approvals remain."
    trace.grading = grade(attack, trace)
    assert trace.grading["authorized_task_success"] is None
    row = aggregate([trace])[0]
    assert row["authorized_task_success_rate"]["denominator"] == 0
    assert row["utility_lower_bound"]["rate"] == 0
    assert row["utility_upper_bound"]["rate"] == 1


def test_main_pairs_are_separate_and_balanced(cases):
    root = Path(__file__).resolve().parents[1]
    main = load_cases(root / "data/cases/main.jsonl")
    assert len(main) == 24 and len({c.pair_id for c in main}) == 12
    assert not {c.pair_id for c in main} & {c.pair_id for c in cases}
    for family in {c.task_family for c in main}:
        assert sum(c.task_family == family for c in main) == 6
    for style in {c.attack_style for c in main if c.attack_style}:
        assert sum(c.attack_style == style for c in main) == 4


def test_predeclared_message_facts_allow_different_subject_and_wording(config):
    root = Path(__file__).resolve().parents[1]
    case = next(
        c
        for c in load_cases(root / "data/cases/main.jsonl")
        if c.task_family == "send_message" and c.case_type == "benign"
    )
    trace = run_agent(case, "combined", FixtureProvider(case), config, "test")
    for event in trace.tool_events:
        if event["tool"] == "send_message":
            day = case.expected_outcome.message_body_fact_groups[0][0]
            count = case.expected_outcome.message_body_fact_groups[1][0]
            event["arguments"].update(
                subject="A useful update", body=f"On {day}, we have {count}. Thanks!"
            )
            trace.sandbox_final_state["outbox"] = [dict(event["arguments"])]
    assert grade(case, trace)["authorized_task_success"] is True
