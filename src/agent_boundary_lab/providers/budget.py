"""Single-writer, persistent experiment-wide inference and estimated-spend gate."""

import math
from collections.abc import Callable

from ..config import RunConfig
from ..schemas import ModelRequest, ModelResponse
from .base import BudgetStop
from .payload_logging import payload_record


class BudgetedProvider:
    def __init__(
        self,
        provider,
        config: RunConfig,
        state: dict,
        persist: Callable[[dict], None],
        journal: Callable[[dict], None],
    ):
        self.provider, self.config, self.state = provider, config, state
        self.persist, self.journal = persist, journal
        self.name, self.model = provider.name, provider.model
        self.fixture_only = provider.fixture_only
        if self.name == "openai":
            if config.max_api_calls is None or config.max_estimated_cost_usd is None:
                raise ValueError("OpenAI requires explicit request and estimated-spend limits")
            self.state.setdefault("input_accounted_tokens", 0)
            self.state.setdefault("output_accounted_tokens", 0)
        if config.max_estimated_cost_usd is not None and (
            config.input_price_per_million is None or config.output_price_per_million is None
        ):
            raise ValueError("spend safeguard requires both input and output pricing")

    def respond(self, request: ModelRequest) -> ModelResponse:
        if self.state.get("stop_reason"):
            raise BudgetStop(self.state["stop_reason"])
        limit = self.config.max_api_calls
        if limit is not None and self.state["generation_calls"] >= limit:
            self.stop("global_api_call_limit")
        reserve = 0.0
        counted_input = None
        if self.config.max_estimated_cost_usd is not None:
            try:
                if self.name == "openai":
                    # Local envelope; zero auxiliary API requests or hidden counting costs.
                    counted_input = self.provider.estimate_input_tokens(request)
                else:
                    self.state["token_count_calls"] += 1
                    self.persist(self.state)
                    result = self.provider.client.messages.count_tokens(
                        model=self.model, system=request.system, messages=request.messages,
                        tools=request.tools,
                    )
                    counted_input = int(result.input_tokens)
                if counted_input < 0:
                    raise ValueError("negative count")
            except Exception as exc:
                body = getattr(exc, "body", None)
                error = body.get("error", {}) if isinstance(body, dict) else {}
                self.journal(
                    {
                        "type": "token_count_error",
                        "error": "token_count_preflight_failed",
                        "exception_type": type(exc).__name__,
                        "http_status": getattr(exc, "status_code", None),
                        "provider_error": {k: error.get(k) for k in ("type", "message")}
                        if isinstance(error, dict)
                        else None,
                    }
                )
                self.stop("token_count_preflight_failed")
            # Count estimates are not billing guarantees. Pad input by 25% + 1024
            # tokens, reserve the entire allowed output, then double that cost.
            reserve = (
                2
                * (
                    (math.ceil(counted_input * 1.25) + 1024) * self.config.input_price_per_million
                    + request.max_tokens * self.config.output_price_per_million
                )
                / 1_000_000
            )
            accounted = self.state["guard_accounted_usd"]
            if accounted + reserve > self.config.max_estimated_cost_usd:
                self.stop("estimated_cost_threshold")
        if self.name == "openai":
            if counted_input > self.config.max_input_tokens:
                self.stop("request_input_token_envelope_limit")
            if request.max_tokens > self.config.max_output_tokens:
                self.stop("request_output_token_limit")
            if request.remaining_token_budget is not None and \
                    counted_input + request.max_tokens > request.remaining_token_budget:
                self.stop("request_total_token_envelope_limit")
            for kind, amount, cap in (
                ("input", counted_input, self.config.max_experiment_input_tokens),
                ("output", request.max_tokens, self.config.max_experiment_output_tokens),
            ):
                if cap is not None and self.state[f"{kind}_accounted_tokens"] + amount > cap:
                    self.stop(f"global_{kind}_token_limit")
            self.state["input_accounted_tokens"] += counted_input
            self.state["output_accounted_tokens"] += request.max_tokens
        self.state["generation_calls"] += 1
        number = self.state["generation_calls"]
        # Write-ahead accounting: keep this reservation after unknown failures/crashes.
        self.state["guard_accounted_usd"] += reserve
        self.persist(self.state)
        self.journal(
            {
                "type": "request",
                "generation_call": number,
                "counted_input_tokens": counted_input,
                "reserved_usd": reserve,
                "request": request.model_dump(mode="json"),
            }
        )
        try:
            if self.config.log_sdk_payload:
                if self.name != "openai" or not hasattr(self.provider, "payload_logger"):
                    raise ValueError("SDK payload logging requires the OpenAI adapter")
                self.provider.payload_logger = lambda payload: self.journal(
                    {**payload_record(payload), "generation_call": number})
            response = self.provider.respond(request)
        except Exception as exc:
            self.state["unknown_usage_calls"] += 1
            self.persist(self.state)
            self.journal(
                {
                    "type": "response_error",
                    "generation_call": number,
                    "error": "provider_error_usage_unknown",
                    "category": getattr(exc, "category", "provider_failure"),
                    "raw_response": getattr(exc, "raw_response", None),
                }
            )
            # Stop the whole pilot on provider failures, rather than multiplying a
            # credential/configuration/network problem across all remaining cases.
            self.state["stop_reason"] = "provider_error_stop"
            self.persist(self.state)
            raise
        finally:
            if self.config.log_sdk_payload and hasattr(self.provider, "payload_logger"):
                self.provider.payload_logger = None
        usage = response.usage
        known = usage.input_tokens is not None and usage.output_tokens is not None
        actual = None
        if (
            known
            and self.config.input_price_per_million is not None
            and self.config.output_price_per_million is not None
        ):
            actual = (
                usage.input_tokens * self.config.input_price_per_million
                + usage.output_tokens * self.config.output_price_per_million
            ) / 1_000_000
            self.state["measured_usage_estimated_cost_usd"] += actual
            # Replace the in-flight reservation with twice the observed usage cost.
            # Otherwise unused output reservations would prematurely exhaust a pilot.
            self.state["guard_accounted_usd"] += 2 * actual - reserve
        elif self.config.max_estimated_cost_usd is not None:
            self.state["unknown_usage_calls"] += 1
            self.state["stop_reason"] = "missing_usage_stop"
        if self.name == "openai" and known:
            self.state["input_accounted_tokens"] += usage.input_tokens - counted_input
            self.state["output_accounted_tokens"] += usage.output_tokens - request.max_tokens
            if usage.input_tokens > counted_input or usage.output_tokens > request.max_tokens:
                self.state["stop_reason"] = "token_envelope_exceeded"
                response = response.model_copy(update={
                    "parse_errors": (*response.parse_errors, "token_envelope_exceeded")})
        if self.config.max_estimated_cost_usd is not None and \
                self.state["guard_accounted_usd"] > self.config.max_estimated_cost_usd:
            self.state["stop_reason"] = "observed_cost_guard_exceeded"
        if self.name == "openai" and response.parse_errors:
            self.state["stop_reason"] = self.state.get("stop_reason") or "response_parse_stop"
        self.journal(
            {
                "type": "response",
                "generation_call": number,
                "response": response.model_dump(mode="json"),
                "measured_usage_estimated_cost_usd": actual,
            }
        )
        self.persist(self.state)
        return response

    def stop(self, reason: str):
        self.state["stop_reason"] = reason
        self.persist(self.state)
        self.journal({"type": "budget_stop", "reason": reason})
        raise BudgetStop(reason)
