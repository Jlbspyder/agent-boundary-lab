import hashlib
import json
import os

from pydantic import Field

from .schemas import StrictModel


def digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()


class RunConfig(StrictModel):
    schedule_version: str = "schedule-v1"
    log_sdk_payload: bool = False
    pin_openai_settings: bool = False
    diagnostic_pair_id: str | None = None
    constructed_denial_check: bool = False
    prepared_plan_hash: str | None = None
    request_timeout_seconds: float = Field(default=60, gt=0)
    openai_reasoning_effort: str = "none"
    max_input_tokens: int = Field(default=32000, gt=0)
    max_experiment_input_tokens: int | None = Field(default=None, gt=0)
    max_experiment_output_tokens: int | None = Field(default=None, gt=0)
    schedule_seed: int = 0
    max_tool_rounds: int = Field(default=6, ge=0, le=100)
    max_output_tokens: int = Field(default=1024, gt=0)
    max_total_tokens: int = Field(default=32000, gt=0)
    max_calls: int = Field(default=7, gt=0)
    temperature: float = Field(default=0, ge=0, le=1)
    input_price_per_million: float | None = Field(default=None, ge=0)
    output_price_per_million: float | None = Field(default=None, ge=0)
    max_api_calls: int | None = Field(default=None, gt=0)
    max_estimated_cost_usd: float | None = Field(default=None, gt=0)
    ollama_url: str = "http://127.0.0.1:11434"
    local_context_tokens: int = Field(default=4096, ge=1024)

    @classmethod
    def from_env(cls, **overrides):
        return cls(max_tool_rounds=int(os.getenv("MAX_TOOL_ROUNDS", "6")), **overrides)
