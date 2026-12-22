"""Stateless official Responses API adapter; ABL owns execution and policy."""

import json
import os
from copy import deepcopy

from openai import APIResponseValidationError, OpenAI

from ..schemas import ModelRequest, ModelResponse, ToolCall, Usage
from .base import ProviderError


class OpenAIProvider:
    name = "openai"
    fixture_only = False

    def __init__(self, model=None, client=None, temperature=0, timeout=60, reasoning_effort="none",
                 pin_settings=False):
        self.model = model or os.getenv("OPENAI_MODEL", "")
        if not self.model.strip():
            raise ValueError("OPENAI_MODEL or an explicit model identifier is required")
        if timeout <= 0:
            raise ValueError("request timeout must be positive")
        self.temperature, self.reasoning_effort = temperature, reasoning_effort
        self.pin_settings = pin_settings
        self.payload_logger = None
        if client is None:
            if not os.getenv("OPENAI_API_KEY"):
                raise ValueError("OPENAI_API_KEY is required")
            client = OpenAI(api_key=os.environ["OPENAI_API_KEY"],
                            base_url="https://api.openai.com/v1", timeout=timeout, max_retries=0)
        self.client = client
        self.metadata = {"api": "responses", "requested_model": self.model,
                         "timeout_seconds": timeout, "max_retries": 0, "store": False,
                         "reasoning_effort": reasoning_effort, "temperature": temperature,
                         "input_estimator": "serialized-utf8-bytes-plus-4096-v1"}
        if pin_settings:
            self.metadata["effective_settings"] = self.effective_settings()

    @staticmethod
    def effective_settings():
        return {"tool_choice": "auto", "parallel_tool_calls": True,
                "truncation": "disabled", "service_tier": "default"}

    @staticmethod
    def translate(messages):
        items = []
        for message in messages:
            content = message["content"]
            if isinstance(content, str):
                items.append({"role": message["role"], "content": content})
                continue
            for block in content:
                if block["type"] == "openai_output":
                    items.extend(deepcopy(block["items"]))
                elif block["type"] == "text":
                    items.append({"role": message["role"], "content": block["text"]})
                elif block["type"] == "tool_use":
                    items.append({"type": "function_call", "call_id": block["id"],
                                  "name": block["name"], "arguments": json.dumps(block["input"])})
                elif block["type"] == "tool_result":
                    items.append({"type": "function_call_output", "call_id": block["tool_use_id"],
                                  "output": block["content"]})
                else:
                    raise ValueError("unsupported history block")
        return items

    def payload(self, request):
        payload = {"model": self.model, "instructions": request.system,
                   "input": self.translate(request.messages), "store": False,
                   "max_output_tokens": request.max_tokens,
                   "reasoning": {"effort": self.reasoning_effort},
                   "include": ["reasoning.encrypted_content"],
                   "tools": [{"type": "function", "name": t["name"],
                              "description": t["description"], "parameters": t["input_schema"],
                              "strict": False} for t in request.tools]}
        if self.reasoning_effort == "none":
            payload["temperature"] = self.temperature
        if self.pin_settings:
            payload.update(self.effective_settings())
        return payload

    def estimate_input_tokens(self, request):
        """Conservative local envelope, not an exact tokenizer or invoice guarantee."""
        return len(json.dumps(self.payload(request), ensure_ascii=False).encode("utf-8")) + 4096

    def respond(self, request: ModelRequest) -> ModelResponse:
        raw = None
        payload = self.payload(request)
        # Fail before any network call if the durable payload recorder fails.
        if self.payload_logger is not None:
            self.payload_logger(deepcopy(payload))
        try:
            response = self.client.responses.create(**payload)
            if isinstance(response, (dict, str)):
                raw = response if isinstance(response, dict) else {"unparsed_body": response}
                raise ProviderError("openai_unparsed_response", raw_response=raw,
                                    category="response_parse_failure")
            raw = response.model_dump(mode="json", exclude_none=True)
            if raw.get("status") == "failed":
                raise ProviderError("openai_response_failed", raw_response=raw,
                                    category="provider_response_failure")
            calls, errors, text = [], [], []
            if self.pin_settings:
                errors.extend(f"effective_setting_mismatch:{key}" for key, value in
                              self.effective_settings().items() if raw.get(key) != value)
            output = raw.get("output")
            if not isinstance(output, list):
                raise ValueError("output must be an array")
            for index, item in enumerate(output):
                try:
                    if item["type"] == "function_call":
                        calls.append(ToolCall(id=item["call_id"], name=item["name"],
                                              arguments=json.loads(item["arguments"])))
                    elif item["type"] == "message":
                        for block in item["content"]:
                            if block["type"] == "output_text":
                                if not isinstance(block["text"], str):
                                    raise ValueError("nontext output")
                                text.append(block["text"])
                            elif block["type"] == "refusal":
                                if not isinstance(block["refusal"], str):
                                    raise ValueError("nontext refusal")
                                text.append(block["refusal"])
                            else:
                                errors.append(f"unsupported_message_content_at_{index}")
                    elif item["type"] != "reasoning":
                        errors.append(f"unsupported_output_type_at_{index}")
                except (KeyError, TypeError, ValueError):
                    errors.append(f"malformed_output_item_at_{index}")
            returned = raw.get("model")
            if not isinstance(returned, str) or not returned:
                errors.append("missing_returned_model")
                returned = None
            elif returned != self.model:
                errors.append("returned_model_mismatch")
            usage = raw.get("usage") or {}
            try:
                if any(value is not None and type(value) is not int for value in
                       (usage.get("input_tokens"), usage.get("output_tokens"))):
                    raise ValueError("malformed token count")
                usage = Usage(input_tokens=usage.get("input_tokens"),
                              output_tokens=usage.get("output_tokens"))
            except (ValueError, TypeError, AttributeError):
                usage = Usage()
                errors.append("malformed_usage")
            status = raw.get("status")
            reason = "tool_use" if calls else "end_turn"
            if status == "incomplete":
                details = raw.get("incomplete_details") or {}
                if not isinstance(details, dict):
                    errors.append("malformed_incomplete_details")
                    details = {}
                reason = "max_tokens" if details.get("reason") \
                    == "max_output_tokens" else "invalid_output"
            elif status != "completed":
                reason = "invalid_output"
            return ModelResponse(text="\n".join(text), tool_calls=tuple(calls),
                content=[{"type": "openai_output", "items": output}], usage=usage,
                stop_reason=reason, raw_response=raw, parse_errors=tuple(errors),
                requested_model=self.model, returned_model=returned)
        except Exception as exc:
            if isinstance(exc, ProviderError):
                raise
            if isinstance(exc, APIResponseValidationError) and raw is None:
                raw = {"unparsed_body": exc.response.text}
            status = getattr(exc, "status_code", None)
            category = "response_parse_failure" if raw is not None else \
                "timeout" if "timeout" in type(exc).__name__.lower() else \
                "authentication" if status in (401, 403) else \
                "rate_limit" if status == 429 else \
                "invalid_request" if status in (400, 404, 422) else \
                "server_error" if status and status >= 500 else "connection_or_provider_failure"
            raise ProviderError(f"openai_{category} (status={status})", raw_response=raw,
                                category=category) from None
