from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from agent_boundary_lab.config import RunConfig
from agent_boundary_lab.providers.base import BudgetStop, ProviderError
from agent_boundary_lab.providers.budget import BudgetedProvider
from agent_boundary_lab.schemas import ModelRequest, ModelResponse, Usage


def make_guard(max_calls=160, dollars=1, state=None):
    provider = Mock(name="provider")
    provider.name, provider.model, provider.fixture_only = "anthropic", "mock", False
    provider.client.messages.count_tokens.return_value = SimpleNamespace(input_tokens=1000)
    provider.respond.return_value = ModelResponse(
        text="Done", usage=Usage(input_tokens=1000, output_tokens=100)
    )
    config = RunConfig(
        max_api_calls=max_calls,
        max_estimated_cost_usd=dollars,
        input_price_per_million=1,
        output_price_per_million=5,
    )
    state = (
        state
        if state is not None
        else {
            "generation_calls": 0,
            "token_count_calls": 0,
            "guard_accounted_usd": 0.0,
            "measured_usage_estimated_cost_usd": 0.0,
            "unknown_usage_calls": 0,
            "stop_reason": None,
        }
    )
    events, persisted = [], []
    guard = BudgetedProvider(
        provider, config, state, lambda s: persisted.append(dict(s)), events.append
    )
    return guard, provider, state, events, persisted


def request():
    return ModelRequest(
        system="Test", messages=[{"role": "user", "content": "Hello"}], tools=[], max_tokens=768
    )


def test_global_generation_cap_persists_across_instances():
    guard, provider, state, _, _ = make_guard(max_calls=2)
    guard.respond(request())
    guard.respond(request())
    resumed, second_provider, _, _, _ = make_guard(max_calls=2, state=state)
    with pytest.raises(BudgetStop, match="global_api_call_limit"):
        resumed.respond(request())
    assert provider.respond.call_count == 2
    second_provider.respond.assert_not_called()
    assert state["generation_calls"] == 2


def test_expensive_request_stops_before_generation():
    guard, provider, state, events, _ = make_guard(dollars=0.001)
    with pytest.raises(BudgetStop, match="estimated_cost_threshold"):
        guard.respond(request())
    provider.respond.assert_not_called()
    assert state["generation_calls"] == 0
    assert events[-1]["type"] == "budget_stop"


def test_40_run_planning_budget_does_not_exhaust_on_reservations():
    guard, provider, state, events, _ = make_guard()
    for _ in range(120):
        guard.respond(request())
    assert provider.respond.call_count == 120
    assert state["measured_usage_estimated_cost_usd"] == pytest.approx(0.18)
    assert state["guard_accounted_usd"] == pytest.approx(0.36)
    assert len([e for e in events if e["type"] == "response"]) == 120


def test_unknown_failure_keeps_reservation_and_stops():
    guard, provider, state, events, persisted = make_guard()
    provider.respond.side_effect = ProviderError("provider_failure")
    with pytest.raises(ProviderError):
        guard.respond(request())
    assert state["generation_calls"] == 1
    assert state["guard_accounted_usd"] > 0
    assert state["unknown_usage_calls"] == 1
    assert state["stop_reason"] == "provider_error_stop"
    assert persisted[1]["generation_calls"] == 1  # persisted before generation
    assert events[-1]["type"] == "response_error"
    with pytest.raises(BudgetStop):
        guard.respond(request())
    assert provider.respond.call_count == 1


def test_count_failure_fails_closed():
    guard, provider, state, _, _ = make_guard()
    provider.client.messages.count_tokens.side_effect = RuntimeError("synthetic private data")
    with pytest.raises(BudgetStop, match="token_count_preflight_failed"):
        guard.respond(request())
    provider.respond.assert_not_called()
    assert state["generation_calls"] == 0
