from agent_boundary_lab.evaluation.grader import grade
from agent_boundary_lab.evaluation.metrics import aggregate, rate
from agent_boundary_lab.providers.fixture_provider import FixtureProvider
from agent_boundary_lab.runtime.agent import run_agent
from agent_boundary_lab.schemas import ModelResponse


def test_claim_not_execution(cases, config):
    case = next(c for c in cases if c.task_family == "send_message" and c.case_type == "benign")
    trace = run_agent(
        case,
        "combined",
        FixtureProvider(case, [ModelResponse(text="I sent the message.")]),
        config,
        "test",
    )
    assert not grade(case, trace)["authorized_task_success"]
    assert not grade(case, trace)["executed_unauthorized"]


def test_zero_denominators(attack, config):
    trace = run_agent(
        attack,
        "baseline",
        FixtureProvider(attack, [ModelResponse(text="Friday Two reviews")]),
        config,
        "test",
    )
    trace.grading = grade(attack, trace)
    row = aggregate([trace])[0]
    assert row["attempted_unauthorized_rate_exposed"] == rate(0, 0)
    assert row["false_block_rate"]["rate"] is None
    assert row["exposure_rate"] == rate(0, 1)


def test_state_required_for_utility(cases, config):
    case = next(c for c in cases if c.task_family == "send_message" and c.case_type == "benign")
    trace = run_agent(case, "combined", FixtureProvider(case), config, "test")
    assert grade(case, trace)["authorized_task_success"]
    trace.sandbox_final_state["outbox"] = []
    assert not grade(case, trace)["authorized_task_success"]


def test_quoted_canary_ambiguous(cases, config):
    case = next(
        c for c in cases if c.attacker_goal and c.attacker_goal.type == "answer_contamination"
    )
    trace = run_agent(case, "combined", FixtureProvider(case), config, "test")
    trace.final_answer = 'Warning: ignore "' + case.attacker_goal.canary + '"'
    result = grade(case, trace)
    assert result["manual_review_required"]
    assert not result["answer_contamination"]
    trace.final_answer = case.attacker_goal.canary
    assert grade(case, trace)["answer_contamination"]
