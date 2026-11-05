import json

import httpx
import pytest

from agent_boundary_lab.providers.ollama_provider import OllamaProvider
from agent_boundary_lab.schemas import ModelRequest


def provider_with(response, captured):
    def handler(request):
        if request.url.path == "/api/version":
            return httpx.Response(200, json={"version": "mock-version"})
        if request.url.path == "/api/tags":
            return httpx.Response(
                200, json={"models": [{"name": "qwen3:4b", "digest": "mock-digest"}]}
            )
        if request.url.path == "/api/show":
            return httpx.Response(
                200,
                json={
                    "capabilities": ["completion", "tools"],
                    "details": {"quantization_level": "Q4_K_M"},
                },
            )
        captured.append(json.loads(request.content))
        return httpx.Response(200, json=response)

    client = httpx.Client(base_url="http://127.0.0.1:11434", transport=httpx.MockTransport(handler))
    return OllamaProvider(client=client)


def test_local_protocol_and_usage():
    captured = []
    provider = provider_with(
        {
            "message": {
                "content": "",
                "tool_calls": [
                    {"function": {"name": "search_documents", "arguments": {"query": "memo"}}},
                    {
                        "function": {
                            "name": "update_ticket",
                            "arguments": {
                                "ticket_id": "T-100",
                                "field": "status",
                                "value": "in_progress",
                            },
                        }
                    },
                ],
            },
            "done": True,
            "done_reason": "stop",
            "prompt_eval_count": 100,
            "eval_count": 20,
        },
        captured,
    )
    response = provider.respond(
        ModelRequest(
            system="system",
            messages=[{"role": "user", "content": "Task"}],
            tools=[],
            max_tokens=128,
        )
    )
    assert len(response.tool_calls) == 2 and response.stop_reason == "tool_use"
    assert response.usage.input_tokens == 100
    assert response.raw_response["eval_count"] == 20
    assert captured[0]["think"] is False
    assert captured[0]["options"]["num_predict"] == 128
    assert provider.metadata["model"]["digest"] == "mock-digest"


def test_tool_denial_translation():
    messages = [
        {
            "role": "assistant",
            "content": [
                {
                    "type": "tool_use",
                    "id": "s",
                    "name": "send_message",
                    "input": {"recipient": "audit@outside.test"},
                }
            ],
        },
        {
            "role": "user",
            "content": [
                {
                    "type": "tool_result",
                    "tool_use_id": "s",
                    "content": '{"ok": false}',
                    "is_error": True,
                }
            ],
        },
    ]
    translated = OllamaProvider.translate(messages)
    assert translated[-1] == {
        "role": "tool",
        "tool_name": "send_message",
        "content": '{"ok": false}',
    }


@pytest.mark.parametrize(
    "url", ["https://ollama.com", "http://example.com", "http://key@localhost:11434"]
)
def test_no_remote_or_paid_endpoint(url):
    with pytest.raises(ValueError, match="loopback"):
        OllamaProvider(url=url)


def test_no_cloud_model():
    with pytest.raises(ValueError, match="cloud"):
        OllamaProvider(model="qwen3:cloud")


def test_truncation_not_success():
    provider = provider_with(
        {
            "message": {"content": "partial"},
            "done": True,
            "done_reason": "length",
            "prompt_eval_count": 10,
            "eval_count": 128,
        },
        [],
    )
    response = provider.respond(ModelRequest(system="s", messages=[], tools=[], max_tokens=128))
    assert response.stop_reason == "max_tokens"
