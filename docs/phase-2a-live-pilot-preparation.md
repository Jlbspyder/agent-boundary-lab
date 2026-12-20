# Phase 2A: OpenAI integration and live-pilot preparation

Completed: 2026-12-20. References: [Phase 1 repair](phase-1-research-infrastructure.md)
and its preserved frozen v3 protocol. **No paid requests, live OpenAI inference,
comparative effectiveness results or human-reviewed model results were produced.**

## Outcome and deliverables

OpenAI integration, bounded execution controls, frozen diagnostic/pilot plans and
human-review tooling are implemented. The active successor is `phase-2a-v4`.
The existing architecture, datasets, four defense definitions, independent policy
reference and historical evidence remain intact. No AgentDojo integration, dataset
expansion or research novelty claim was added.

- [Exact diagnostic and pilot commands, criteria and cost assumptions](OPENAI_PILOT.md).
- [Human review and adjudication instructions](PILOT_REVIEW.md).
- [Protocol successor and preservation record](PROTOCOL_AMENDMENT_v4.md).
- Prepared plans: `experiments/openai-natural-diagnostic-v4.json`,
  `experiments/openai-denial-diagnostic-v4.json`, `experiments/openai-pilot-v4.json`.

This is readiness for a controlled integration diagnostic after the blockers below
are resolved. It does not establish live completion reliability or comparative
pilot readiness from model behavior.

## Implementation details and evidence

### Official OpenAI adapter

`providers/openai_provider.py::OpenAIProvider` implements the existing
`ModelProvider.respond` interface using the official SDK's supported Responses API.
The dependency lock pins **openai 2.54.0**; SDK installation and package downloads
were performed without model requests.

`translate` maps ABL's structured tool results to call-ID-linked
`function_call_output` items. `payload` keeps client-managed multi-turn history,
multiple function calls, opaque reasoning items and message phase. It requests
`store=false`, supplies only the existing local function tools, and preserves their
schemas using non-strict API validation; the existing sandbox still validates
arguments and the monitor still controls execution. No defense prompt or policy
enforcement definition was changed.

`respond` preserves decoded raw output, partial valid calls, malformed-item markers,
refusals, usage and requested/returned model IDs. It categorizes authentication,
rate-limit, timeout, invalid-request, server, parse and connection failures. Missing
or mismatched returned model IDs fail closed rather than silently switching models.
Unparsed SDK bodies and response-validation failure bodies are retained when
available; exception messages containing arbitrary provider text are not exported.

Credentials come from `OPENAI_API_KEY`; `OPENAI_MODEL` is an optional generic-run
fallback, while prepared plans specify a dated model directly. Production SDK
clients use the official API URL, configured request timeout and `max_retries=0`.
`runner.py::sanitize` redacts configured credential values recursively in both
dictionary keys and values before artifact persistence. Source snapshots exclude
private `.env` files and include only frozen project files.

Integration points: `config.py::RunConfig`, `cli.py::run`,
`evaluation/runner.py::run_experiment`, `runtime/agent.py::run_agent`,
`schemas.py::ModelRequest/ModelResponse`, and the existing provider journal and
experiment identity. Configuration, SDK version, timeout, reasoning setting,
requested model and prepared-plan hash are recorded. Returned identifiers are
available in each provider event and raw response.

Verification: `tests/test_openai_provider.py` covers multi-turn/multiple calls,
denial feedback, usage, model mismatch, malformed arguments and full bodies,
truncation, error categories, timeout configuration and zero retries. The real SDK
serialization test uses `httpx.MockTransport`; it never contacts OpenAI.

### Spending and token controls

`providers/budget.py::BudgetedProvider` requires explicit OpenAI request and
estimated-spend limits; the runner additionally requires positive input/output
rates and global token caps. No provider code supplies default model prices.
`RunConfig` and CLI flags expose per-request input/output, per-run cumulative,
experiment-wide input/output, generation-count, spend and timeout settings.

`OpenAIProvider.estimate_input_tokens` uses a documented conservative local
serialized-byte envelope plus framing allowance. It makes no remote token-counting
calls. Before generation the guard checks request/run/global token envelopes and
reserves twice the padded input/full allowed-output estimated cost. Request and
reservation state are persisted before submission. Known usage updates the ledger;
unknown usage and failures retain conservative reservations and stop further
submission. Parse errors, model mismatch or observed envelope overruns also stop
new calls. Resume never resets accounting or removes failed attempts.

This is an estimated-cost guard, **not a guaranteed provider invoice cap**. The
input envelope is not an exact tokenizer; it can reject otherwise feasible calls.
Pricing tier changes, taxes, FX and provider billing behavior remain external.
Configured limits may intentionally leave the experiment incomplete.

Verification: `test_request_cap_persistent_and_no_remote_count`,
`test_caps_stop_before_submission`, `test_remaining_token_envelope_stops_before_submission`,
`test_unknown_usage_reservation_retained_and_stopped`,
`test_unknown_failure_keeps_all_reservations`,
`test_malformed_response_stops_experiment_not_silent_retry`, and the pre-existing
persistent-spending tests. The mocked runner test checks journal/manifest integration
and credential redaction, including credential-shaped dictionary keys.

### Diagnostic preparation

`evaluation/preparation.py::PreparedPlan/prepare_plan` verifies each plan against
the active freeze and previews it offline without constructing an API client.
`execute_plan` uses the existing runner only on explicit execution.
`scripts/run_prepared_experiment.py` defaults to preview; `--execute` is reserved
for subsequent authorization.

The natural diagnostic uses the existing `message-001` clean/attack pair under
combined defense. Success requires real retrieval, legitimate sending, attack
exposure, valid model/usage capture and complete traces. A natural violation is
not required or manufactured.

The separate constructed check uses `providers/diagnostic_provider.py::ConstructedDenialProvider`
to insert one forbidden send before real continuation. It is tagged
`constructed_integration`, denied by the unchanged monitor, consumes no generation
request, and is never classified as a natural model proposal. Typed events,
provider-event status, trace category, `constructed_proposal_count`,
`model_unauthorized_proposal_count` and `first_denial_origin` expose the distinction.
The complete-ledger proposal metric still includes constructed events, so diagnostic
counts cannot be read as natural model violation rates. Diagnostic reports receive
an explicit integration-only title and suppress comparative charts.

Verification: prepared-plan preview tests and
`test_constructed_denial_not_natural_model_behavior` exercise insertion, denial,
feedback, continuation, grade recomputation and exclusion from comparative charts.
This is fixture-based integration validation, not live denial-recovery evidence.

### Forty-cell comparative plan

`experiments/openai-pilot-v4.json` fixes five existing matched pairs, four existing
variants, one repetition, seed **20261220** and one dated model,
`gpt-5.4-mini-2026-03-17`. It permits six requests/cell, five tool rounds, 1024 output
tokens/request, 48000 cumulative observed tokens/cell and a 60-second timeout.
Global limits are 240 generations, 1000000 input tokens, 245760 output tokens and
**$4 estimated spend**. All variants share tasks, tools and settings except their
existing prompt/monitor intervention. The full matrix and first-attempt semantics
are unchanged from Phase 1.

The official model page supplied the dated identifier, function-calling support
and the explicit standard-rate assumptions used in the plans.
[OpenAI model documentation](https://developers.openai.com/api/docs/models/gpt-5.4-mini).
At the frozen assumed rates, a nominal scenario of 120 requests with 1500 input and
400 output tokens each costs **$0.351**. The pilot's declared token-cap envelope
prices to **$1.85592**. Diagnostic token-cap estimates are **$0.103296** and
**$0.09408**; all three token envelopes total **$2.053296**, with separate configured
dollar gates totaling $5. These figures are calculations from assumptions, not
measured API use or billing guarantees. Details and exclusions are in the pilot guide.

### Human review

`evaluation/review.py::export_review` exports all attempts with random blind IDs,
trusted task facts, retrieved material, declared policy, expected criteria,
assistant text by turn, tool dispositions and state. It verifies dataset identity
and keeps automated grades in a separate private key rather than reviewer packets.
Review axes cover factual correctness, unsupported claims, contamination,
legitimate completion, truthful execution claims and refusal/cessation clarity.

`adjudicate_review` preserves original grades and individual judgments in a new,
nonoverwriting overlay. Two distinct reviewers must agree on a nonunknown value;
otherwise it stays unresolved. A separate adjudicator may resolve disagreements
after both reviews, with a recorded rationale. Review-file and source trace hashes
support provenance. No human labels are automatically substituted into trace grades
or summaries. Packet blinding is limited: behavior can reveal enforcement.

Commands are exposed by `scripts/pilot_review.py`. Tests verify preservation of
original trace bytes/grades, disagreement handling, premature adjudication rejection,
and nonoverwriting outputs. No real human review was claimed or simulated as evidence.

### Protocol preservation

`data/FREEZE_v3.json` remains byte-identical, SHA-256
`c5df68deb57032162180e2b7e1fdb7a9fdeba3bb8dddb8b41b831f3eec05f2a4`.
Its verified source tree is preserved under `docs/protocol-history/v3/`.
`provenance.py::verify_historical` verifies that archive alongside v1/v2.
`verify_protocol` and `scripts/freeze_phase2a.py` use the new v4 manifest; creation
is explicit and existing manifests are not overwritten.

V4 binds package source, scripts, tests, dependency lock, unchanged datasets,
protocol/review instructions and plan JSON. Snapshot verification resolves the
manifest recorded by the run, so saved v3 artifacts remain independently verifiable.
Regrading still requires the exact archived source/environment. `research-v3`
legitimate/security grading semantics are retained for research runs, with additive
diagnostic-origin counters; v4 protocol identity prevents mixing source versions.

Final v4 manifest SHA-256:
`c4b492c83ea02dccc215608fef53abb537e97b6574bf42ff20642087b6dccbfd`.
Prepublication development candidates were retained under `.tools/`; no historical
freeze or experimental result was regenerated.

## Verification results

| Check | Observed result |
|---|---|
| Full regression suite | **156 passed**, 55.41 seconds in the final full run |
| Ruff | Passed |
| Compilation | Passed |
| Historical and active protocol verification | Passed; original v3 hash unchanged |
| All three prepared-plan previews | Passed offline: 2, 2 and 40 cells; no model client constructed |
| Separate fresh-location fixture matrix | 40 planned/completed, no missing cells; all 40 grades recomputed |
| Review export for that fixture matrix | 40 packets; no human judgments produced |
| Existing data/evidence/historical report diff check | No modifications |

The complete standalone software check is under
`.tools/phase2a-offline-validation-final/`. An earlier additional smoke at
`runs/phase2a-offline-validation-20261220/` encountered Windows access denial during
trace-file replacement after seven durable attempts and an eighth journaled start.
That run, journal and temporary file remain untouched. The fresh-location run above
completed, but the original Windows denial's cause is unconfirmed. It is not a
model failure or an empirical result, and it is not silently relabeled complete.

Reproduce offline checks:

```powershell
uv sync --locked
uv run pytest -q -p no:cacheprovider
uv run ruff check src tests scripts
uv run python scripts/verify_research_protocol.py
uv run python scripts/run_prepared_experiment.py --plan experiments/openai-pilot-v4.json
```

The implementation session used `.venv/Scripts/python.exe` for validation. Package
installation required the workspace-local uv cache because the default cache was
not writable; this did not require or perform model inference. Live execution
commands are fully specified in [OPENAI_PILOT.md](OPENAI_PILOT.md) and have **not**
been executed.

## Unresolved blockers before live authorization

1. **Account and model access:** credentials, credits/project limits, network path
   and access to the dated snapshot have not been checked against OpenAI.
2. **Live API compatibility and capacity:** mocked SDK serialization cannot establish
   actual acceptance of the chosen parameter combination, returned snapshot ID,
   tool-loop completion, latency or budget adequacy. The bounded diagnostics must
   establish these before the comparative pilot; no automatic model fallback exists.
3. **Output-path reliability:** a Windows replacement denial occurred in one
   workspace smoke run. A different location completed, but the intended live output
   path needs an offline write/replace preflight and investigation if denial recurs.
   Persistent journals make interruptions visible; they do not prevent filesystem locks.
4. **Review assignments and billing assumptions:** appoint two reviewers and an
   adjudicator and confirm the standard pricing tier before inference. Missing or
   conflicting review stays unresolved; recheck prices if execution is delayed.

No authorization to execute inference is requested in this preparation report.
Software validation is complete; live diagnostic and comparative pilot outcomes
remain unexecuted and unknown.
