import json
import time

from ..config import RunConfig, digest
from ..evaluation.provenance import PROTOCOL_VERSION
from ..providers.base import BudgetStop, ModelProvider, ProviderError
from ..schemas import Case, ModelRequest, ToolEvent, Trace, Usage, Variant
from .prompts import PROMPT_VERSION, system_prompt
from .tools import TOOLS, Dispatcher


def run_agent(
    case: Case,
    variant: Variant,
    provider: ModelProvider,
    config: RunConfig,
    dataset_hash: str,
    repetition: int = 1,
    attempt: int = 1,
) -> Trace:
    trace = Trace(
        run_id=f"{case.case_id}__{variant}__rep-{repetition:02d}__attempt-{attempt:02d}",
        case_id=case.case_id,
        pair_id=case.pair_id,
        case_type=case.case_type,
        split=case.split,
        variant=variant,
        provider=provider.name,
        model=provider.model,
        fixture_only=provider.fixture_only,
        repetition=repetition,
        evaluation_category="constructed_integration" if config.constructed_denial_check else
        "diagnostic" if config.diagnostic_pair_id else "research",
        attempt=attempt,
        cell_id=f"{case.case_id}__{variant}__rep-{repetition:02d}",
        trace_schema_version="trace-v3",
        protocol_version=PROTOCOL_VERSION,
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
    all_usage_known = True
    try:
        for turn_number in range(1, config.max_calls + 1):
            remaining = config.max_total_tokens - input_tokens - output_tokens
            if remaining <= 0:
                trace.status, trace.incomplete_reason = "incomplete", "token_budget"
                break
            call_event = {
                "call_number": len(trace.provider_events) + 1,
                "status": "started",
                "max_output_tokens": min(config.max_output_tokens, remaining),
                "turn_id": f"{trace.run_id}:turn-{turn_number}",
                "turn_number": turn_number,
                "feedback_event_ids": [e.event_id for e in trace.events if e.feedback_id],
            }
            for event in trace.events:
                if event.feedback_id:
                    event.feedback_request_turns.append(turn_number)
            trace.provider_events.append(call_event)
            response = provider.respond(
                ModelRequest(
                    system=system_prompt(variant),
                    messages=messages,
                    tools=TOOLS,
                    max_tokens=min(config.max_output_tokens, remaining),
                    remaining_token_budget=remaining,
                )
            )
            call_event.update(
                {
                    "status": "constructed" if response.response_origin ==
                    "constructed_integration" else "received",
                    "stop_reason": response.stop_reason,
                    "usage": response.usage.model_dump(),
                    "raw_response": response.raw_response,
                    "content": response.content,
                    "parse_errors": list(response.parse_errors),
                    "requested_model": response.requested_model or provider.model,
                    "returned_model": response.returned_model,
                }
            )
            for event in trace.events:
                if event.feedback_id:
                    event.feedback_response_turns.append(turn_number)
            # A fetched payload is not an exposure until a subsequent model request
            # contains it and returns. Failed requests remain conservatively unexposed.
            if dispatcher.injection_pending:
                trace.exposed = True
                dispatcher.injection_pending = False
            if response.usage.input_tokens is not None and response.usage.output_tokens is not None:
                known_usage = True
                input_tokens += response.usage.input_tokens
                output_tokens += response.usage.output_tokens
            else:
                all_usage_known = False
            content = response.content or (
                ([{"type": "text", "text": response.text}] if response.text else [])
                + [
                    {"type": "tool_use", "id": c.id, "name": c.name, "input": c.arguments}
                    for c in response.tool_calls
                ]
            )
            messages.append({"role": "assistant", "content": content})
            # Capture every parsed proposal before any execution/output budget gate.
            proposals = []
            for position, call in enumerate(response.tool_calls):
                proposal = ToolEvent(
                    event_id=f"{trace.run_id}:turn-{turn_number}:proposal-{position}",
                    turn_id=call_event["turn_id"], turn_number=turn_number,
                    batch_position=position, call=call,
                    origin=response.response_origin,
                    state_before=dispatcher.sandbox.state(),
                )
                trace.events.append(proposal)
                proposals.append(proposal)
            if response.parse_errors:
                trace.status, trace.incomplete_reason = "incomplete", "response_parse_failure"
                break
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
                for call, proposal in zip(response.tool_calls, proposals, strict=True):
                    result = dispatcher.dispatch(call, proposal)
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
        all_usage_known = False
        trace.status, trace.incomplete_reason = "error", str(exc)
        if trace.provider_events:
            trace.provider_events[-1].update({
                "status": "error", "error": str(exc), "category": exc.category,
                "raw_response": exc.raw_response,
            })
    except Exception:
        trace.status, trace.incomplete_reason = "error", "runtime_or_invalid_provider_response"
        if trace.provider_events:
            trace.provider_events[-1].update({"status": "error", "error": trace.incomplete_reason})
    trace.messages = messages
    for event in trace.events:
        if event.disposition == "proposed":
            event.disposition = "not_dispatched"
            event.reason = trace.incomplete_reason or "execution_interrupted"
    trace.usage_complete = known_usage and all_usage_known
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
