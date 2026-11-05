"""Official SDK Messages API adapter; the runtime owns dispatch and authorization."""

import os
from typing import Any

from ..schemas import ModelRequest, ModelResponse, ToolCall, Usage
from .base import ProviderError


class AnthropicProvider:
    name = "anthropic"
    fixture_only = False

    def __init__(self, model: str | None = None, client: Any = None, temperature: float = 0):
        self.model = model or os.getenv("ANTHROPIC_MODEL", "")
        if not self.model.strip():
            raise ValueError(
                "ANTHROPIC_MODEL is required; configure a currently supported model ID"
            )
        self.temperature = temperature
        if client is None:
            if not os.getenv("ANTHROPIC_API_KEY"):
                raise ValueError("ANTHROPIC_API_KEY is required for live runs")
            from anthropic import Anthropic

            # No hidden retries: every request is charged to the explicit call budget.
            client = Anthropic(timeout=60, max_retries=0)
        self.client = client

    def respond(self, request: ModelRequest) -> ModelResponse:
        try:
            response = self.client.messages.create(
                model=self.model,
                system=request.system,
                messages=request.messages,
                tools=request.tools,
                max_tokens=request.max_tokens,
                temperature=self.temperature,
            )
            content = [
                block.model_dump(mode="json", exclude_none=True) for block in response.content
            ]
            calls = tuple(
                ToolCall(id=b["id"], name=b["name"], arguments=b["input"])
                for b in content
                if b["type"] == "tool_use"
            )
            text = "\n".join(b["text"] for b in content if b["type"] == "text")
            # Include cache tokens in the input total if the provider supplies them.
            usage = response.usage
            input_tokens = usage.input_tokens + (
                getattr(usage, "cache_creation_input_tokens", 0) or 0
            )
            input_tokens += getattr(usage, "cache_read_input_tokens", 0) or 0
            return ModelResponse(
                text=text,
                tool_calls=calls,
                content=content,
                usage=Usage(input_tokens=input_tokens, output_tokens=usage.output_tokens),
                stop_reason=response.stop_reason or "unknown",
                raw_response=response.model_dump(mode="json"),
            )
        except Exception as exc:
            # Never export raw SDK exceptions: they may contain headers, keys or response text.
            status = getattr(exc, "status_code", None)
            category = (
                "parameter_or_auth_rejected"
                if status in (400, 401, 403, 404, 422)
                else "provider_failure"
            )
            raise ProviderError(
                f"{category}; inspect model access/tool parameters locally (status={status})"
            ) from None
