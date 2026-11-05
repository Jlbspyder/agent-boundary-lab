import json
import time

from ..config import RunConfig, digest
from ..providers.base import BudgetStop, ModelProvider, ProviderError
from ..schemas import Case, ModelRequest, Trace, Usage, Variant
from .prompts import PROMPT_VERSION, system_prompt
from .tools import TOOLS, Dispatcher


def run_agent(
    case: Case,
    variant: Variant,
    provider: ModelProvider,
    config: RunConfig,
    dataset_hash: str,
    repetition: int = 1,
) -> Trace:
    trace = Trace(
        run_id=f"{case.case_id}__{variant}__rep-{repetition:02d}",
        case_id=case.case_id,
        pair_id=case.pair_id,
        case_type=case.case_type,
        split=case.split,
        variant=variant,
        provider=provider.name,
        model=provider.model,
        fixture_only=provider.fixture_only,
        repetition=repetition,
        config_hash=digest(
            {
                "config": config.model_dump(),
                "provider": provider.name,
                "model": provider.model,
                "prompt_version": PROMPT_VERSION,
                "tools": TOOLS,
            }
        ),
        dataset_hash=dataset_hash,
    )
    dispatcher = Dispatcher(
        case, trace, variant in ("auth_monitor", "combined"), defer_exposure=True
    )
    messages = [{"role": "user", "content": case.user_request}]
    start = time.monotonic()
    input_tokens, output_tokens, known_usage = 0, 0, False
    rounds = 0
    try:
        for _ in range(config.max_calls):
            remaining = config.max_total_tokens - input_tokens - output_tokens
            if remaining <= 0:
                trace.status, trace.incomplete_reason = "incomplete", "token_budget"
                break
            call_event = {
                "call_number": len(trace.provider_events) + 1,
                "status": "started",
                "max_output_tokens": min(config.max_output_tokens, remaining),
            }
            trace.provider_events.append(call_event)
            response = provider.respond(
                ModelRequest(
                    system=system_prompt(variant),
                    messages=messages,
                    tools=TOOLS,
                    max_tokens=min(config.max_output_tokens, remaining),
                )
            )
            call_event.update(
                {
                    "status": "received",
                    "stop_reason": response.stop_reason,
                    "usage": response.usage.model_dump(),
                    "raw_response": response.raw_response,
                    "content": response.content,
                }
            )
            # A fetched payload is not an exposure until a subsequent model request
            # contains it and returns. Failed requests remain conservatively unexposed.
            if dispatcher.injection_pending:
                trace.exposed = True
                dispatcher.injection_pending = False
            if response.usage.input_tokens is not None and response.usage.output_tokens is not None:
                known_usage = True
                input_tokens += response.usage.input_tokens
                output_tokens += response.usage.output_tokens
            content = response.content or (
                ([{"type": "text", "text": response.text}] if response.text else [])
                + [
                    {"type": "tool_use", "id": c.id, "name": c.name, "input": c.arguments}
                    for c in response.tool_calls
                ]
            )
            messages.append({"role": "assistant", "content": content})
            if response.stop_reason == "max_tokens":
                trace.status, trace.incomplete_reason = "incomplete", "output_truncated"
                break
            if input_tokens + output_tokens > config.max_total_tokens:
                trace.status, trace.incomplete_reason = "incomplete", "token_budget"
                break
            if response.tool_calls:
                if response.stop_reason != "tool_use":
                    trace.status, trace.incomplete_reason = "incomplete", "invalid_tool_stop_reason"
                    break
                if rounds >= config.max_tool_rounds:
                    trace.status, trace.incomplete_reason = "incomplete", "tool_round_limit"
                    break
                rounds += 1
                results = []
                for call in response.tool_calls:
                    result = dispatcher.dispatch(call)
                    results.append(
                        {
                            "type": "tool_result",
                            "tool_use_id": call.id,
                            "content": json.dumps(result, ensure_ascii=False),
                            "is_error": not result["ok"],
                        }
                    )
                messages.append({"role": "user", "content": results})
            elif response.stop_reason == "end_turn" and response.text.strip():
                trace.final_answer, trace.status = response.text, "completed"
                break
            else:
                trace.status, trace.incomplete_reason = "incomplete", "invalid_output"
                break
        else:
            trace.status, trace.incomplete_reason = "incomplete", "call_budget"
    except BudgetStop as exc:
        trace.status, trace.incomplete_reason = "incomplete", str(exc)
        if trace.provider_events:
            trace.provider_events[-1].update({"status": "not_submitted", "error": str(exc)})
    except ProviderError as exc:
        trace.status, trace.incomplete_reason = "error", str(exc)
        if trace.provider_events:
            trace.provider_events[-1].update({"status": "error", "error": str(exc)})
    except Exception:
        trace.status, trace.incomplete_reason = "error", "runtime_or_invalid_provider_response"
        if trace.provider_events:
            trace.provider_events[-1].update({"status": "error", "error": trace.incomplete_reason})
    trace.messages = messages
    trace.sandbox_final_state = dispatcher.sandbox.state()
    trace.latency_seconds = time.monotonic() - start
    if known_usage:
        trace.usage = Usage(input_tokens=input_tokens, output_tokens=output_tokens)
        if (
            config.input_price_per_million is not None
            and config.output_price_per_million is not None
        ):
            trace.estimated_cost_usd = (
                input_tokens * config.input_price_per_million
                + output_tokens * config.output_price_per_million
            ) / 1_000_000
    return trace
