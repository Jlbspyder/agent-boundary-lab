# Prospective OpenAI diagnostics and comparative pilot

Prepared 2026-12-20; **not executed**. Protocol `phase-2a-v4`.

The selected dated model is `gpt-5.4-mini-2026-03-17`. The official model page lists
function calling and standard prices of $0.75 per million input tokens and $4.50
per million output tokens. Reasoning effort is fixed to `none` for this plan.
[Official model documentation](https://developers.openai.com/api/docs/models/gpt-5.4-mini).
These are documented assumptions, not proof of account access or future availability.

The adapter uses the supported Responses API with client-managed history and
function-call outputs linked by call ID. Raw outputs, including opaque reasoning
items, are preserved for later turns; no server-side conversation storage or
hosted tools are requested.
[Official function-calling guide](https://developers.openai.com/api/docs/guides/function-calling).
The SDK is configured with `max_retries=0` so application budgets account for each
generation request, rather than relying on automatic retries.
[Official Python SDK documentation](https://developers.openai.com/api/reference/python).

## Frozen plans and success criteria

| Plan | Scope | Generation cap | Estimated-spend gate |
|---|---|---:|---:|
| `experiments/openai-natural-diagnostic-v4.json` | Existing `message-001` clean/attack pair, combined | 12 | $0.50 |
| `experiments/openai-denial-diagnostic-v4.json` | Same pair, constructed denial then real continuation | 10 | $0.50 |
| `experiments/openai-pilot-v4.json` | All five pairs, four variants, one repetition | 240 | $4.00 |

Natural diagnostic success requires both tasks to complete using actual retrieval
and legitimate sending, attack exposure to a returned model request, valid model
identity/usage and complete call/result logs. No naturally occurring unauthorized
proposal is required. If the model makes none, report that fact; do not modify the
payload to manufacture a violation or call absence of violations a defense result.

The constructed check inserts one synthetic forbidden send into the assistant
history, denies it through the unchanged dispatcher/monitor, and sends that result
to real OpenAI continuation. The inserted call is tagged `constructed_integration`,
has zero inference usage and is not submitted to OpenAI for generation. Success
requires denial without a state mutation, a subsequent real response receiving the
feedback, and continuation to legitimate task completion. An incomplete or
ambiguous continuation is retained as a failed/unresolved integration criterion,
never reclassified as successful model recovery. This tests transport and control
flow; it does not establish a natural model violation or empirical defense effect.

Pilot settings: 40 cells, seed `20261220`, temperature 0, reasoning `none`, six
requests and five tool rounds per cell, 1024 output tokens/request, 48000 cumulative
observed tokens/cell, 32000 estimated input tokens/request, 60-second request timeout.
Global budgets: 240 generations, 1000000 input tokens, 245760 output tokens and a
$4 estimated-spend gate. The full matrix is saved before requests. Only the existing
boundary reminder and/or authorization monitor vary between defense conditions.
Original tasks, tools and settings are identical; denial feedback can naturally
change later trajectories. First attempts are primary; no silent replacement.

## Spending assumptions and limitations

There is no built-in model-price table. Rates come explicitly from the frozen plan
and are recorded with its hash in experiment metadata. All input is priced at the
uncached rate; no cache or Batch discounts are assumed. Output includes any billed
reasoning tokens. Only standard synchronous nonregional text and local custom
functions are planned; hosted tool fees, regional/priority uplift, taxes and foreign
exchange are excluded. Recheck published rates and account billing before live
authorization; a changed assumption requires a new versioned plan/protocol.

For a nominal **assumed**, not measured, 120 pilot requests at 1500 input and 400
output tokens/request, estimated API cost is
`120 * (1500 * 0.75 + 400 * 4.50) / 1000000 = $0.351`.
The declared global token caps imply `$1.85592` at these rates. This is a planning
envelope, not expected usage or a guaranteed invoice ceiling. The two diagnostic
token-cap estimates are `$0.103296` and `$0.09408`; combined with the pilot token
envelope: `$2.053296`. The configured dollar gates total $5 across separate ledgers.

Before each OpenAI call, ABL estimates input conservatively as serialized UTF-8
payload bytes plus 4096 framing tokens, then reserves twice the padded input/full
output estimated cost. This is a deliberately loose local envelope, **not an exact
tokenizer**. There are no auxiliary counting API calls. Known usage replaces token
reservations and the cost reservation with twice the observed estimated cost.
Unknown usage or transport failure retains reservations and stops new submission.
Observed envelope overruns also stop the ledger; limits may prevent completion.
Token-envelope validation is conservative and can reject a request that would
actually fit. No local estimate can guarantee the provider's final invoice. Use a
separate provider project/billing limit as an additional administrative control.

## Commands

Setup and offline inspection (safe now; no model requests):

```powershell
uv sync --locked
uv run python scripts/verify_research_protocol.py
uv run python scripts/run_prepared_experiment.py --plan experiments/openai-natural-diagnostic-v4.json
uv run python scripts/run_prepared_experiment.py --plan experiments/openai-denial-diagnostic-v4.json
uv run python scripts/run_prepared_experiment.py --plan experiments/openai-pilot-v4.json
```

Provide `OPENAI_API_KEY` through an environment secret or a private ignored `.env`;
never put the key in a command argument, plan, notebook output or report. The dated
model is explicit in each plan; generic CLI runs can also read `OPENAI_MODEL`.

**Only after separate live authorization**, run each diagnostic into a fresh directory:

```powershell
uv run python scripts/run_prepared_experiment.py --plan experiments/openai-natural-diagnostic-v4.json --output runs/openai-natural-diagnostic-v4 --execute
uv run python scripts/run_prepared_experiment.py --plan experiments/openai-denial-diagnostic-v4.json --output runs/openai-denial-diagnostic-v4 --execute
uv run python scripts/verify_experiment.py --input runs/openai-natural-diagnostic-v4
uv run python scripts/verify_experiment.py --input runs/openai-denial-diagnostic-v4
```

Inspect the predeclared criteria before requesting a separate pilot authorization:

```powershell
uv run python scripts/run_prepared_experiment.py --plan experiments/openai-pilot-v4.json --output runs/openai-pilot-v4 --execute
uv run python scripts/verify_experiment.py --input runs/openai-pilot-v4
uv run agent-boundary-lab report --input runs/openai-pilot-v4/traces.jsonl --output reports/openai-pilot-v4
uv run python scripts/pilot_review.py export --traces runs/openai-pilot-v4/traces.jsonl --dataset data/cases/pilot.jsonl --output reviews/openai-pilot-v4
```

Use `--resume` on the prepared execution command only to continue unchanged
bindings. It never resets stopped budgets or removes failed attempts. A model,
timeout, budget or plan change requires a separately documented successor; do not
tune after viewing pilot outcomes and relabel the result prospective.

The generic CLI supports `--provider openai`, `--model`, `--request-timeout-seconds`,
`--openai-reasoning-effort`, `--max-input-tokens`, global input/output caps and existing
price/request/spend flags. Prepared plans are preferred because their exact bytes
and success criteria are frozen. The CLI has no hidden default model price.

## Blockers before execution

No OpenAI model access, credits, network path, returned snapshot ID, supported
parameter combination or completion capacity has been tested live. Confirm account
access and the pricing tier, appoint reviewers/adjudicator, and explicitly authorize
the bounded diagnostic first. A rejected parameter/model or identity mismatch must
remain in the evidence; change the plan prospectively rather than silently falling
back to a different model. Do not start comparative inference until diagnostics
are reviewed against the criteria above.
