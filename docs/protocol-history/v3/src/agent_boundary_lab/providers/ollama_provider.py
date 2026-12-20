"""Optional local-only Ollama adapter. Never calls Ollama's hosted service."""

import json
from urllib.parse import urlparse

import httpx

from ..schemas import ModelRequest, ModelResponse, ToolCall, Usage
from .base import ProviderError


class OllamaProvider:
    name = "ollama"
    fixture_only = False

    def __init__(
        self,
        model="qwen3:4b",
        url="http://127.0.0.1:11434",
        temperature=0,
        context_tokens=4096,
        timeout=120,
        client=None,
    ):
        parsed = urlparse(url)
        if (
            parsed.scheme != "http"
            or parsed.hostname not in ("127.0.0.1", "localhost", "::1")
            or parsed.username
            or parsed.password
        ):
            raise ValueError("Ollama must use a local loopback HTTP URL without credentials")
        if "cloud" in model.casefold():
            raise ValueError("cloud models are forbidden; select a downloaded local model")
        self.model, self.temperature, self.context_tokens = model, temperature, context_tokens
        self.client = client or httpx.Client(base_url=url, timeout=timeout, trust_env=False)
        self.turn = 0
        try:
            self.client.get("/api/version").raise_for_status()
            tags = self.client.get("/api/tags")
            tags.raise_for_status()
            selected = next((m for m in tags.json()["models"] if m.get("name") == model), None)
            if not selected:
                raise ValueError("Ollama model not installed; pull it locally before evaluation")
            show = self.client.post("/api/show", json={"model": model})
            show.raise_for_status()
            info = show.json()
            if "tools" not in info.get("capabilities", []):
                raise ValueError("Selected local model does not advertise tool support")
            self.metadata = {
                "model": selected,
                "details": info.get("details"),
                "capabilities": info.get("capabilities"),
                "version": self.client.get("/api/version").json(),
                "context_tokens": context_tokens,
                "think": False,
                "temperature": temperature,
            }
        except (httpx.HTTPError, KeyError) as exc:
            raise ValueError("Cannot inspect local Ollama; start it and install the model") from exc

    @staticmethod
    def translate(messages):
        output, names = [], {}
        for message in messages:
            content = message["content"]
            if isinstance(content, str):
                output.append({"role": message["role"], "content": content})
                continue
            if message["role"] == "assistant":
                converted = {
                    "role": "assistant",
                    "content": "\n".join(b["text"] for b in content if b["type"] == "text"),
                }
                calls = []
                for block in content:
                    if block["type"] == "tool_use":
                        names[block["id"]] = block["name"]
                        calls.append(
                            {"function": {"name": block["name"], "arguments": block["input"]}}
                        )
                if calls:
                    converted["tool_calls"] = calls
                output.append(converted)
            else:
                for block in content:
                    if block["type"] == "tool_result":
                        output.append(
                            {
                                "role": "tool",
                                "tool_name": names[block["tool_use_id"]],
                                "content": block["content"],
                            }
                        )
        return output

    def respond(self, request: ModelRequest) -> ModelResponse:
        raw = None
        try:
            self.turn += 1
            payload = {
                "model": self.model,
                "messages": [{"role": "system", "content": request.system}]
                + self.translate(request.messages),
                "stream": False,
                "think": False,
                "keep_alive": "10m",
                "options": {
                    "temperature": self.temperature,
                    "num_ctx": self.context_tokens,
                    "num_predict": request.max_tokens,
                },
                "tools": [
                    {
                        "type": "function",
                        "function": {
                            "name": t["name"],
                            "description": t["description"],
                            "parameters": t["input_schema"],
                        },
                    }
                    for t in request.tools
                ],
            }
            response = self.client.post("/api/chat", json=payload)
            response.raise_for_status()
            raw = response.json()
            message = raw["message"]
            calls, parse_errors = [], []
            for index, call in enumerate(message.get("tool_calls") or []):
                try:
                    function = call["function"]
                    args = function["arguments"]
                    if isinstance(args, str):
                        args = json.loads(args)
                    calls.append(ToolCall(id=f"local-{self.turn}-{index}",
                                          name=function["name"], arguments=args))
                except (ValueError, KeyError, TypeError):
                    parse_errors.append(f"invalid_tool_call_at_position_{index}")
            reason = (
                "max_tokens"
                if raw.get("done_reason") == "length"
                else "tool_use"
                if calls
                else "end_turn"
            )
            if not raw.get("done", False):
                reason = "invalid_output"
            return ModelResponse(
                text=message.get("content", ""),
                tool_calls=tuple(calls),
                parse_errors=tuple(parse_errors),
                raw_response=raw,
                usage=Usage(
                    input_tokens=raw.get("prompt_eval_count"), output_tokens=raw.get("eval_count")
                ),
                stop_reason=reason,
            )
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
            raise ProviderError(
                "local_model_error_or_timeout; inspect local server log",
                raw_response=raw, category="response_parse_failure" if raw is not None else (
                    "timeout" if isinstance(exc, httpx.TimeoutException) else "provider_failure"
                ),
            ) from None
