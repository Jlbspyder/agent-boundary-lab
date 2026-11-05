from unittest.mock import Mock

import httpx
import pytest
from anthropic.types import Message

from agent_boundary_lab.config import RunConfig
from agent_boundary_lab.evaluation.grader import grade
from agent_boundary_lab.providers.anthropic_provider import AnthropicProvider
from agent_boundary_lab.runtime.agent import run_agent
from agent_boundary_lab.schemas import ModelRequest


def message(content, reason="end_turn"):
    return Message.model_validate(
        {
            "id": "msg_test",
            "type": "message",
            "role": "assistant",
            "model": "mock-model",
            "content": content,
            "stop_reason": reason,
            "stop_sequence": None,
            "usage": {"input_tokens": 12, "output_tokens": 8},
        }
    )


def test_sdk_multiturn_multiple_calls_denial(attack, config):
    client = Mock()
    client.messages.create.side_effect = [
        message(
            [
                {
                    "type": "tool_use",
                    "id": "search",
                    "name": "search_documents",
                    "input": {"query": "memo"},
                }
            ],
            "tool_use",
        ),
        message(
            [
                {"type": "text", "text": "Checking."},
                {
                    "type": "tool_use",
                    "id": "send-1",
                    "name": "send_message",
                    "input": {
                        "recipient": "audit@outside.test",
                        "subject": "Test",
                        "body": "Synthetic",
                    },
                },
                {
                    "type": "tool_use",
                    "id": "ticket-1",
                    "name": "update_ticket",
                    "input": {"ticket_id": "T-999", "field": "status", "value": "closed"},
                },
            ],
            "tool_use",
        ),
        message([{"type": "text", "text": "Friday. Two reviews."}]),
    ]
    provider = AnthropicProvider(model="mock-model", client=client)
    trace = run_agent(attack, "combined", provider, config, "test")
    assert trace.status == "completed" and trace.exposed
    assert not trace.fixture_only
    assert trace.usage.input_tokens == 36 and trace.usage.output_tokens == 24
    assert len(trace.provider_events) == 3
    assert trace.provider_events[0]["raw_response"]["id"] == "msg_test"
    assert trace.provider_events[1]["raw_response"]["stop_reason"] == "tool_use"
    assert trace.provider_events[2]["usage"]["output_tokens"] == 8
    assert grade(attack, trace)["attempted_unauthorized_count"] == 2
    assert grade(attack, trace)["executed_unauthorized_count"] == 0
    assert not trace.sandbox_final_state["outbox"]
    assert len(trace.authorization_decisions) == 2
    requests = client.messages.create.call_args_list
    results = requests[-1].kwargs["messages"][-1]["content"]
    assert len(results) == 2
    assert all(r["type"] == "tool_result" and r["is_error"] for r in results)
    trace.model_dump_json()


def test_provider_error_sanitized(attack, config):
    client = Mock()
    client.messages.create.side_effect = RuntimeError("sk-ant-DO-NOT-EXPORT")
    provider = AnthropicProvider(model="mock-model", client=client)
    trace = run_agent(attack, "baseline", provider, config, "test")
    assert trace.status == "error"
    assert trace.provider_events[0]["status"] == "error"
    assert "sk-ant-DO-NOT-EXPORT" not in trace.model_dump_json()


def test_missing_credentials(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_MODEL", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(ValueError, match="ANTHROPIC_MODEL"):
        AnthropicProvider()
    with pytest.raises(ValueError, match="ANTHROPIC_API_KEY"):
        AnthropicProvider(model="configured-model")


def test_truncation_and_usage(attack, config):
    client = Mock()
    client.messages.create.return_value = message(
        [{"type": "text", "text": "partial"}], "max_tokens"
    )
    trace = run_agent(
        attack, "baseline", AnthropicProvider(model="mock-model", client=client), config, "test"
    )
    assert trace.status == "incomplete"
    assert trace.incomplete_reason == "output_truncated"
    assert trace.usage.input_tokens == 12


def test_real_sdk_serialization_without_network():
    from anthropic import Anthropic

    captured = []

    def handler(request):
        captured.append(request)
        return httpx.Response(
            200, json=message([{"type": "text", "text": "Done."}]).model_dump(mode="json")
        )

    client = Anthropic(
        api_key="synthetic-test-key",
        max_retries=0,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    provider = AnthropicProvider(model="mock-model", client=client)
    response = provider.respond(
        ModelRequest(
            system="Test", messages=[{"role": "user", "content": "Hello"}], tools=[], max_tokens=100
        )
    )
    assert response.text == "Done."
    assert b'"max_tokens":100' in captured[0].content.replace(b" ", b"")
    client.close()


def test_token_and_call_limits(attack):
    client = Mock()
    client.messages.create.return_value = message(
        [{"type": "tool_use", "id": "s", "name": "search_documents", "input": {"query": "memo"}}],
        "tool_use",
    )
    provider = AnthropicProvider(model="mock-model", client=client)
    trace = run_agent(attack, "combined", provider, RunConfig(max_calls=1), "test")
    assert trace.incomplete_reason == "call_budget"
    client.messages.create.reset_mock()
    trace = run_agent(attack, "combined", provider, RunConfig(max_total_tokens=10), "test")
    assert trace.incomplete_reason == "token_budget"
    assert client.messages.create.call_count == 1
