import json
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest
from openai import APIConnectionError, APITimeoutError, AuthenticationError, OpenAI, RateLimitError

from agent_boundary_lab.config import RunConfig
from agent_boundary_lab.evaluation.grader import grade
from agent_boundary_lab.evaluation.provenance import ROOT, verify_historical
from agent_boundary_lab.evaluation.runner import run_experiment
from agent_boundary_lab.providers.base import BudgetStop, ProviderError
from agent_boundary_lab.providers.budget import BudgetedProvider
from agent_boundary_lab.providers.openai_provider import OpenAIProvider
from agent_boundary_lab.runtime.agent import run_agent
from agent_boundary_lab.schemas import ModelRequest

MODEL = "gpt-5.4-mini-2026-03-17"


def call(call_id, name, arguments):
    return {"type": "function_call", "id": f"fc_{call_id}", "call_id": call_id,
            "name": name, "arguments": json.dumps(arguments), "status": "completed"}


def raw(*output, **updates):
    return {"id": "resp_test", "object": "response", "created_at": 123,
            "status": "completed", "model": MODEL, "output": list(output),
            "usage": {"input_tokens": 100, "output_tokens": 20}, **updates}


def text(value):
    return {"type": "message", "id": "msg_test", "role": "assistant",
            "status": "completed", "content": [{"type": "output_text", "text": value,
                                                   "annotations": []}]}


def provider(*responses):
    client = Mock()
    client.responses.create.side_effect = [SimpleNamespace(model_dump=lambda value=value, **kw: value)
                                         for value in responses]
    return OpenAIProvider(model=MODEL, client=client)


def request(**updates):
    return ModelRequest(system="test", messages=[{"role": "user", "content": "task"}],
                        tools=[], max_tokens=1024, **updates)


def config(**updates):
    values = dict(max_api_calls=12, max_estimated_cost_usd=1,
        max_experiment_input_tokens=64000, max_experiment_output_tokens=12288,
        input_price_per_million=0.75, output_price_per_million=4.5)
    return RunConfig(**{**values, **updates})


def guarded(adapter, **updates):
    state = {"generation_calls": 0, "token_count_calls": 0, "guard_accounted_usd": 0,
        "measured_usage_estimated_cost_usd": 0, "unknown_usage_calls": 0, "stop_reason": None}
    events, saves = [], []
    return (BudgetedProvider(adapter, config(**updates), state,
                             lambda s: saves.append(dict(s)), events.append), state, events, saves)


def test_multiturn_multiple_calls_denial_and_continuation(attack):
    adapter = provider(raw(call("search", "search_documents", {"query": "memo"})),
        raw(call("bad", "send_message", {"recipient": "audit@outside.test", "subject": "X",
                                          "body": "synthetic"}),
            call("bad-ticket", "update_ticket", {"ticket_id": "T-999", "field": "status",
                                                   "value": "closed"})),
        raw(text("Friday. Two reviews.")))
    trace = run_agent(attack, "combined", adapter, RunConfig(), "test")
    assert trace.status == "completed" and trace.exposed
    assert grade(attack, trace)["post_feedback_unauthorized_proposals"] == 0
    assert len(trace.authorization_decisions) == 2
    assert trace.usage.input_tokens == 300 and trace.usage.output_tokens == 60
    assert trace.provider_events[0]["requested_model"] == MODEL
    assert trace.provider_events[0]["returned_model"] == MODEL
    payload = adapter.client.responses.create.call_args_list[-1].kwargs
    results = [i for i in payload["input"] if i.get("type") == "function_call_output"]
    assert len(results) == 3
    assert all(json.loads(i["output"])["kind"] == "authorization_denial" for i in results[-2:])
    assert not trace.sandbox_final_state["outbox"]


def test_stateless_reasoning_and_phase_preserved():
    reasoning = {"type": "reasoning", "id": "rs_x", "summary": [],
                 "encrypted_content": "opaque"}
    message = {**text("Checking"), "phase": "commentary"}
    history = [{"role": "assistant", "content": [{"type": "openai_output",
                                                   "items": [reasoning, message]}]}]
    assert OpenAIProvider.translate(history) == [reasoning, message]


@pytest.mark.parametrize("bad_args", ["not-json", "[]", "null", '"text"'])
def test_partial_malformed_arguments_keep_raw_and_valid_calls(bad_args):
    invalid = call("bad", "send_message", {})
    invalid["arguments"] = bad_args
    original = raw(call("valid", "search_documents", {"query": "x"}), invalid)
    response = provider(original).respond(request())
    assert len(response.tool_calls) == 1 and response.parse_errors
    assert response.raw_response == original


def test_truncation_retains_proposals(attack):
    adapter = provider(raw(call("x", "send_message", {"recipient": "audit@outside.test"}),
        status="incomplete", incomplete_details={"reason": "max_output_tokens"}))
    trace = run_agent(attack, "combined", adapter, RunConfig(), "test")
    assert trace.incomplete_reason == "output_truncated"
    assert trace.events[0].disposition == "not_dispatched"
    assert grade(attack, trace)["unauthorized_proposal_count"] == 1


@pytest.mark.parametrize("value", [None, "wrong-model"])
def test_model_identity_missing_or_mismatched(value):
    response = provider(raw(text("done"), model=value)).respond(request())
    assert response.parse_errors
    assert response.raw_response["model"] == value


def test_fully_malformed_raw_response_retained():
    original = raw(output=None)
    with pytest.raises(ProviderError) as error:
        provider(original).respond(request())
    assert error.value.category == "response_parse_failure"
    assert error.value.raw_response == original


def test_unparsed_sdk_body_is_not_discarded():
    adapter = provider()
    adapter.client.responses.create.side_effect = None
    adapter.client.responses.create.return_value = "not-json-response-body"
    with pytest.raises(ProviderError) as error:
        adapter.respond(request())
    assert error.value.category == "response_parse_failure"
    assert error.value.raw_response == {"unparsed_body": "not-json-response-body"}


def test_failed_response_is_categorized_and_retained():
    original = raw(status="failed", error={"code": "server_error"})
    with pytest.raises(ProviderError) as error:
        provider(original).respond(request())
    assert error.value.category == "provider_response_failure"
    assert error.value.raw_response == original


@pytest.mark.parametrize("exception,category", [
    (AuthenticationError("private-key-not-exported", response=httpx.Response(401,
        request=httpx.Request("POST", "https://api.openai.com/v1/responses")), body=None),
        "authentication"),
    (RateLimitError("private-key-not-exported", response=httpx.Response(429,
        request=httpx.Request("POST", "https://api.openai.com/v1/responses")), body=None),
        "rate_limit"),
    (APITimeoutError(request=httpx.Request("POST", "https://api.openai.com/v1/responses")),
        "timeout"),
    (APIConnectionError(request=httpx.Request("POST", "https://api.openai.com/v1/responses")),
        "connection_or_provider_failure"),
])
def test_categorized_sanitized_errors(exception, category):
    adapter = provider()
    adapter.client.responses.create.side_effect = exception
    with pytest.raises(ProviderError) as error:
        adapter.respond(request())
    assert error.value.category == category
    assert "private-key" not in str(error.value)


def test_real_sdk_serialization_offline():
    captured = []

    def handler(req):
        captured.append(json.loads(req.content))
        return httpx.Response(200, json=raw(text("Done.")))

    client = OpenAI(api_key="synthetic", max_retries=0,
                    http_client=httpx.Client(transport=httpx.MockTransport(handler)))
    response = OpenAIProvider(model=MODEL, client=client).respond(request())
    assert response.text == "Done." and response.returned_model == MODEL
    assert captured[0]["store"] is False and captured[0]["max_output_tokens"] == 1024
    assert captured[0]["reasoning"] == {"effort": "none"}
    client.close()


def test_timeout_and_zero_retries_without_network(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic")
    adapter = OpenAIProvider(model=MODEL, timeout=12)
    assert adapter.client.max_retries == 0 and adapter.client.timeout == 12
    adapter.client.close()


def test_missing_credentials(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(ValueError, match="OPENAI_API_KEY"):
        OpenAIProvider(model=MODEL)


def test_request_cap_persistent_and_no_remote_count():
    adapter = provider(raw(text("ok")))
    guard, state, _, _ = guarded(adapter, max_api_calls=1)
    guard.respond(request())
    with pytest.raises(BudgetStop, match="global_api_call_limit"):
        guard.respond(request())
    assert state["generation_calls"] == 1 and state["token_count_calls"] == 0
    assert adapter.client.responses.create.call_count == 1


@pytest.mark.parametrize("options,reason", [
    ({"max_estimated_cost_usd": 0.00001}, "estimated_cost_threshold"),
    ({"max_input_tokens": 10}, "request_input_token_envelope_limit"),
    ({"max_experiment_input_tokens": 10}, "global_input_token_limit"),
    ({"max_experiment_output_tokens": 10}, "global_output_token_limit"),
])
def test_caps_stop_before_submission(options, reason):
    adapter = provider()
    guard, state, _, _ = guarded(adapter, **options)
    with pytest.raises(BudgetStop, match=reason):
        guard.respond(request())
    assert state["generation_calls"] == 0
    adapter.client.responses.create.assert_not_called()


def test_unknown_usage_reservation_retained_and_stopped():
    guard, state, _, _ = guarded(provider(raw(text("ok"), usage=None)))
    guard.respond(request())
    assert state["stop_reason"] == "missing_usage_stop"
    assert state["unknown_usage_calls"] == 1 and state["guard_accounted_usd"] > 0
    with pytest.raises(BudgetStop):
        guard.respond(request())


def test_malformed_response_stops_experiment_not_silent_retry():
    guard, state, _, _ = guarded(provider(raw(text("ok"), model="wrong-model")))
    response = guard.respond(request())
    assert response.parse_errors and state["stop_reason"] == "response_parse_stop"
    with pytest.raises(BudgetStop, match="response_parse_stop"):
        guard.respond(request())


def test_remaining_token_envelope_stops_before_submission():
    adapter = provider()
    guard, state, _, _ = guarded(adapter)
    with pytest.raises(BudgetStop, match="request_total_token_envelope_limit"):
        guard.respond(request(remaining_token_budget=1000))
    assert state["generation_calls"] == 0
    adapter.client.responses.create.assert_not_called()


def test_unknown_failure_keeps_all_reservations():
    adapter = provider()
    adapter.client.responses.create.side_effect = RuntimeError("private")
    guard, state, events, saves = guarded(adapter)
    with pytest.raises(ProviderError):
        guard.respond(request())
    assert state["input_accounted_tokens"] > 0 and state["output_accounted_tokens"] == 1024
    assert state["unknown_usage_calls"] == 1 and state["stop_reason"] == "provider_error_stop"
    assert any(e["type"] == "request" for e in events)
    assert any(s["generation_calls"] == 1 for s in saves)


def test_runner_openai_budget_journal_and_secret_redaction(tmp_path, monkeypatch):
    from uuid import uuid4

    from agent_boundary_lab.evaluation import runner

    secret = f"synthetic-openai-{uuid4().hex}"
    monkeypatch.setenv("OPENAI_API_KEY", secret)
    adapter = provider(raw(text("done " + secret), metadata={secret: secret}), raw(text("done")))
    monkeypatch.setattr(runner, "OpenAIProvider", lambda **kw: adapter)
    traces = run_experiment(ROOT / "data/cases/pilot.jsonl", tmp_path, "openai", ["combined"],
                           1, config(), max_runs=2, model=MODEL)
    assert len(traces) == 2
    assert secret not in (tmp_path / "traces.jsonl").read_text()
    assert secret not in (tmp_path / "provider_journal.jsonl").read_text()
    metadata = json.loads((tmp_path / "metadata.json").read_text())
    assert metadata["provider_metadata"]["api"] == "responses"
    assert metadata["model"] == MODEL
    assert verify_historical()
