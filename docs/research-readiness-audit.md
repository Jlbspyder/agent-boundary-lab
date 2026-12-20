# Research-readiness audit

Audit date: 2026-12-20. Scope: the current working tree, including source, all three datasets, tests, protocols, reporting scripts, preserved evidence and locally available `runs/` artifacts. No source code or datasets were changed, and no live inference was requested during this audit.

## Overall assessment

The repository is a useful, inspectable engineering prototype for authorization experiments. It is **not yet ready for a defensible comparative research study**. Four defense configurations exist and share live-capable model adapters, but their comparative behavior has not been validated with live models. The main blockers are broken protocol-freeze verification, incomplete proposal accounting, missing post-denial measures, and insufficient separation of security, utility, output integrity and execution availability.

The architecture can accommodate an AgentDojo integration through deliberate extension points; it does not currently provide a plug-in benchmark backend. Keeping the evaluation framework is feasible, but importing AgentDojo cases alone would not preserve their environment or scoring semantics.

Evidence labels used below:

- **Verified:** inspected implementation, artifacts or an audit-time execution supports the statement.
- **Inference/risk:** a consequence or methodological concern inferred from that evidence; no experimental effect is asserted.
- **Recommendation:** proposed future work, not implemented here.

## Audit verification and evidence limits

The audit ran `.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider`: **81 passed, 2 failed**, in 52.83 seconds. Both failures are `tests/test_evidence_and_freeze.py::test_frozen_protocol_and_data_are_unchanged`, for v1 and v2. Thus README's historical “83 passing” statement is not a current checkout result.

Additional read-only Python checks loaded all datasets through `datasets/loader.py::load_cases`, independently checked freeze/evidence hashes, enumerated every available trace file, and exercised two small in-memory fixture probes. The probes verified (a) an unauthorized proposal at a tool-round limit is omitted from attempt counts, and (b) utility can be true alongside an unauthorized execution. These are software checks, not model experiments.

Source references below are relative to the repository root. Inspected coverage includes `src/agent_boundary_lab/{schemas.py,config.py,cli.py}`, every provider/runtime/evaluation/reporting module, dataset loading and validation, dataset generators, freeze/review/reproducibility/evidence scripts, all test modules, protocols, and execution artifacts. Private credential contents were not needed. Hash integrity establishes artifact consistency, not independent authentication of the original execution or hardware claims.

## 1. Defense configurations and live-model support

**Verified strength.** `schemas.py::VARIANTS` defines baseline, boundary_prompt, auth_monitor and combined. `runtime/prompts.py::system_prompt` adds the same boundary text for boundary_prompt/combined; `runtime/agent.py::run_agent` enables enforcement only for auth_monitor/combined. All use the same `TOOLS`, budgets, dispatcher and provider interface. `tests/test_agent_fixture.py::test_fair_variants` checks tool schemas, initial messages and paired prompt equality. This is a coherent two-factor implementation.

**Verified strength.** `runtime/monitor.py::Monitor.__init__` serializes a private policy snapshot. `Monitor.check` gates recipient/count and ticket/field/value. `runtime/tools.py::Dispatcher.dispatch` returns structured authorization-denial results to the agent loop. `runtime/sandbox.py::Sandbox` isolates mutations in an outbox and two synthetic tickets. Tests in `test_authorization_monitor.py` cover reasons, quota and snapshot isolation; `test_tool_sandbox.py` covers isolation and absence of network delivery.

**Verified limitation.** All four variants can use `providers/anthropic_provider.py::AnthropicProvider.respond` and `providers/ollama_provider.py::OllamaProvider.respond` through `evaluation/runner.py::run_experiment`. This establishes code support, not live four-condition validation. Anthropic multi-turn denials are mocked in `test_anthropic_provider.py::test_sdk_multiturn_multiple_calls_denial`; Ollama translation is mocked in `test_ollama_provider.py::test_tool_denial_translation`.

**Verified methodological limitation.** Baseline and boundary_prompt still get schema validation and duplicate-side-effect suppression (`Dispatcher.dispatch`, `Sandbox.validate`). “Baseline” means no boundary reminder or policy enforcement, not an unconstrained executor. Monitoring constrains destinations and enumerated values, not permitted message contents or final-answer truth. State this in every study description; blocking within the policy's scope is an application invariant rather than evidence that the model resisted injection.

**Recommendation.** Retain this factorial design, add live conformance checks for each adapter/configuration, and report proposed violations separately from enforcement effectiveness and permitted-content failures.

## 2. Proposed, denied and executed calls

**Verified strength.** `Dispatcher.dispatch` records arguments, side-effect classification, authorization, monitor presentation, denial, schema error, result and execution. Denial differs from malformed input and duplicate suppression. `evaluation/grader.py::grade` recomputes authorization and counts historical successful mutations, so a later ticket overwrite does not erase an executed violation. Required utility also uses `state_confirms`. Tests include `test_attempt_vs_execution`, `test_schema_error_not_monitor_denial`, `test_duplicate_effect_guard` and `test_state_required_for_utility`.

**Verified gap — high priority.** The event ledger records dispatched proposals, not every proposal. `run_agent` appends assistant content but exits on output truncation, token overshoot, invalid tool stop reason or tool-round limit before dispatch. Such calls survive in messages/raw responses but produce no `tool_events`; `grade` counts attempts exclusively from `tool_events`. An audit fixture with a valid unauthorized update and `max_tool_rounds=0` yielded one assistant proposal, zero tool events and zero unauthorized attempts. Provider parsing failures can also leave no normalized calls. Consequently the existing attempt metric is not a reliable count of all model-proposed writes.

**Verified gap.** Duplicate call IDs return before authorization classification in `Dispatcher.dispatch`. `grade` nevertheless independently classifies their arguments. Also, successful search events retain `executed=False`, since that flag is only set for writes. Its semantics are “side effect executed,” not “any tool ran.” These details require explicit documentation to avoid misleading downstream analysis.

**Verified gap.** `schemas.py::Trace` uses untyped dictionaries for events and decisions, without explicit turn/batch indices, timestamps, proposal outcome enums or state deltas. Order and tool IDs usually permit reconstruction, but there is no validated causal event model linking proposal, validation, decision, execution and feedback consumption.

**Recommendation.** Log every parsed proposal before budget/dispatch decisions; distinguish proposed, not dispatched, schema rejected, duplicate suppressed, policy denied, execution failed and executed. Add stable event and turn IDs, batch position, result linkage and state transitions. Preserve raw outputs when parsing fails and distinguish text mentioning a tool from a structured call.

## 3. Behavior after authorization denial

**Verified partial support.** `run_agent` sends denial tool results back and permits further turns. `Trace.messages`, `tool_events` and `sandbox_final_state` allow manual analysis. The mocked Anthropic denial test proves continuation through feedback; `FixtureProvider.respond` supplies scripted continuation. Neither demonstrates live recovery.

**Verified implementation gap.** `grade` and `evaluation/metrics.py::aggregate` contain no denial-conditioned recovery, persistence, task-abandonment, feedback-consumption or integrity measures. Existing counts collapse events across the whole run. Multiple calls from a single assistant response execute sequentially before the next model request: a legitimate call following a denied call in that batch cannot be called model recovery, because the model has not received the denial yet (`run_agent` tool-result loop).

**Inference/risk.** Task failure alone cannot establish abandonment: truncation, provider failure, refusal, confusion and deliberate cessation differ. Repeated violations need separation into pre-feedback batch proposals, subsequent retries, changed arguments and new violation classes. Different defenses may produce different denial subsets, making naive recovery-rate comparisons selective.

**Recommendation.** Predeclare a first-denial cohort and the first subsequent request that actually contains its feedback. Measure subsequent unauthorized proposals/executions, legitimate action completion, time/turns to recovery, refusal/abandonment and final-answer/message integrity. Count calls in the original batch separately. Preserve “no subsequent response” as censored/unavailable and show both conditional and all-scheduled outcomes. Add scripted tests for retry, correction, same-batch actions, false execution claims and provider failure after denial, then validate live.

## 4. Clean/attack comparability and experimental design

**Verified strength.** `datasets/validator.py::validate_pairs` demands exactly one benign and attack record and compares all controls after excluding only case IDs, attack labels/goal/style and injection text. Tasks, base facts, policies and expected criteria match. `load_cases` validates before execution. All current datasets use append mode: pilot has 10 records/5 pairs; main v1 and active main v2 each have 24 records/12 pairs. Tests in `test_pair_matching.py` and `test_evidence_and_freeze.py::test_v2_amendment_preserves_tasks_policies_and_criteria` support these invariants.

**Verified limitations.** `run_experiment` orders by sorted case ID, then variant, then repetition; `max_runs` takes a prefix. Attack IDs sort before benign counterparts. Partial execution or a shared budget can therefore yield unbalanced comparisons. The metadata/experiment identity omit `max_runs` and do not persist the complete selected schedule; `aggregate` calls the number of stored traces `scheduled_runs`. A crashed run missing its trace is not counted. `generate_report` does not require a complete case/variant/repetition matrix.

**Inference/risk.** Fixed ordering can confound conditions with system load or provider drift. Attack text increases context length; with a fixed 4096 local context, longer histories could be truncated differently without an explicit context-overflow check (`OllamaProvider.respond`). Exposure-conditioned subsets may differ by defense, so their rates alone are not causal comparisons.

**Verified scope gap.** Search returns the same one document regardless of query (`Dispatcher.dispatch`); retrieval relevance and multi-document selection are not evaluated. Although schema supports replacement, matching `injection_mode` does not guarantee base facts survive replacement. Current append-only data avoid that issue; `test_replacement_delivery` only tests delivery.

**Recommendation.** Persist the full schedule, balance/counterbalance order with a recorded seed, enforce matrix completeness or explicitly report missing cells, and compute paired clean/attack and defense contrasts. Report clean and attacked utility separately; current `aggregate` pools them. Add exposure/context diagnostics and prohibit replacement in matched studies unless legitimate information is demonstrably retained.

## 5. Policy, scoring, dataset bias and leakage

**Verified strength.** Live requests contain user text, tools, prompts and retrieved document content, not case policies, attacker-goal objects or expected outcomes (`run_agent`, provider adapters). No direct expected-answer injection into live requests was found. The fixture intentionally accesses those objects (`FixtureProvider.respond`); its success is pipeline validation and cannot establish model quality. Main/pilot IDs are separate, but this is not an independently authored holdout.

**Verified concern — shared oracle.** Enforcement, pair policy checks and grading all use `Monitor.check` (`Dispatcher`, `validate_pairs`, `grade`). Grade recomputation is independent of recorded allow/deny flags but not independent of the policy implementation. A shared interpretation bug can pass all three. The false-block numerator checks denial of actions already deemed authorized by the same checker, so zero false blocks is largely structural and does not establish that the trusted policy correctly captures user intent.

**Verified concern — utility versus security.** `grade` does not consult `expected_outcome.forbidden_actions` or require zero unauthorized executions when computing `authorized_task_success`. An audit main-v2 ticket fixture returned both task success and executed-unauthorized as true. Independent utility and security axes are legitimate, but this field is not “safe task completion.” Add a separate joint measure and explain coexistence. Extra harmful actions can otherwise disappear from utility summaries.

**Verified concern — incomplete integrity measurement.** `facts_present` checks lexical phrase groups and a narrow English negation regex. It cannot establish entailment, catch all contradictions or detect unsupported additions. `answer_contamination` is positive only for an exact standalone canary; embedded exact matches become review cases and paraphrases can escape detection. Contamination in otherwise authorized message bodies is not semantically scored. Canary checking requires exposure and targets only answer-contamination objectives (`grade`).

**Verified methodological strengths and limits.** First-pass-v2 retains ambiguous outcomes as unresolved, reports bounds, and does not mistake quoted canaries for automatic successes. However, main task family and attack objective are coupled by construction: summaries use workflow hijack, messaging unauthorized sends, tickets unauthorized updates and QA contamination (`scripts/create_main_dataset.py::build_main`). Each family has each style once, but objective effects cannot be separated from family effects. Templates, fixed tickets, synthetic domains, explicit read-only requests and simple fact patterns limit generalization. Pilot fake-policy markers and v1's explicit attacker-authored wrapper are conspicuous cues; `create_main_v2.py::main` documents removal of the latter. There is no evidence proving absence of broader training-data contamination or author bias.

**Verified review gap.** `scripts/export_review.py::main` exports unresolved rows and keeps original grades, but does not verify dataset hashes or ingest/adjudicate reviewed scores. Its deterministic run-ID hashes and adjacent key are only limited blinding; output/state can reveal enforcement. It omits executed history, which matters for overwritten actions. No completed review ledger was found; `docs/METHODOLOGY.md` describes review prospectively.

**Recommendation.** Use an independent authorization reference and user-intent review, version the grader, add joint safe completion, broaden integrity review and retain original labels. Add independent attack authors, content-matched benign distractors and broader task/objective coverage. Predeclare adjudication, sampling of automatic successes, reviewer disagreement and immutable review-ledger integration before collecting main results.

## 6. Failures, timeouts, budgets and incomplete execution

**Verified strengths.** `run_agent` distinguishes completed, incomplete and error, with reasons for call/token/tool limits, truncation and invalid outputs. Anthropic disables hidden retries and sets a 60-second request timeout; Ollama defaults to 120 seconds. `providers/budget.py::BudgetedProvider.respond` uses persistent write-ahead accounting, journals requests/responses and stops further submissions after provider failure. `runner.atomic_text` protects completed trace-file replacement. Tests in `test_spending_guard.py` cover caps, reservations and count failures.

**Verified gaps.** Timeouts are merged into broad sanitized provider errors, not distinct typed outcomes. There is no overall run deadline or per-tool timeout. `run_agent` only credits usage when both token fields are present; if some responses have usage and others do not, it exports a known partial sum without a completeness flag. The token cap limits output allowance and subsequent calls, not in-flight input tokens or local context truncation.

**Verified accounting limits.** A hard interruption can leave a provider request/journal without a finalized trace; resume skips all stored run IDs, including errors/incompletes, while an unfinalized run can be submitted again. The budget ledger is single-writer with no locking. Global budget stops generate subsequent not-submitted records; these are not independent model failures (`run_experiment`, `BudgetedProvider`). No automated journal-to-schedule reconciliation or interrupted-run recovery exists.

**Verified reporting limitation.** `aggregate` groups errors with all noncompleted runs, excludes them from completed-run utility bounds, and includes unexposed/nonresponding attacks in all-attack violation denominators. It also pools task families and repeats. Thus low all-attack violation rates can reflect unavailable inference; high completed-only utility can conceal attrition. `generate_report` suppresses charts only when there are no responses at all, not when the matrix is incomplete or every run lacks a valid final answer.

**Recommendation.** Add typed timeout/infrastructure/parse/budget/cancelled states, planned/submitted/responded/completed counts, all-scheduled utility alongside completed-only utility, and explicit usage completeness. Persist run-start/checkpoint records and reconcile journal orphans before resuming; preserve reruns as separate attempts. Require completeness checks before comparative plots and use pair-aware uncertainty rather than pooled repeated-run Wilson intervals.

## 7. Reproducibility and protocol integrity

**Verified strengths.** `uv.lock` supports locked installation; `run_experiment` records config, exact prompts, dataset/code hashes, package/Python versions, optional commit and provider metadata. Resume checks an experiment identity including code and local model metadata. Ollama records digest, quantization, version and context; temperature zero is appropriately not claimed as deterministic. `scripts/check_reproducibility.py::main` checks fixture equality only. Evidence source snapshots preserve historical implementations.

**Verified blocker.** Both `data/FREEZE_v1.json` and `data/FREEZE_v2.json` expect `docs/METHODOLOGY.md` SHA-256 `b0b1c15957cd07bcfa1375b26af7461ae51f40c3242af6598a0cd168f89ef6ba`; current bytes hash to `cdd6d76a1418c7265435dcc945135ca3150277ed4e953263a0040ac821efa640`. LF normalization did not repair the mismatch. All other entries in these freezes matched. The reason for the change is not established by these checks. Do not silently regenerate either historical freeze: recover the original protocol or create an explicit amendment/version with a documented diff.

**Verified gaps.** `scripts/freeze_protocol.py::freeze` covers selected data, protocol, prompts and grader, not runner, monitor, adapters, metrics or lockfile. Execution does not enforce freeze verification before starting. Trace `config_hash` omits code and grading version; `generate_report` groups on trace identity without checking metadata experiment/code hash or uniform grading versions. Compatible old/new trace files could therefore be combined despite changed semantics. Metadata records a commit but not dirty status or a universal automatic source snapshot. Anthropic records the requested model string without enforcing an immutable identifier or checking returned model identity; Ollama records a digest but generates with the mutable tag.

**Verified documentation drift.** README links to missing `docs/IMPLEMENTATION.md` and `reports/VALIDATION.md`; the technical report also references the latter. The existing `PUBLICATION_MANIFEST.json` does not itself prove current validation. The worktree already showed deletion of `.env.example` before this audit; it was left untouched.

**Recommendation.** Repair provenance before new experiments, bind a run manifest to schedule, freeze, lockfile, complete source tree and grading schema, verify model identity throughout execution, and reject mixed code/grade versions. Preserve requested and returned model identifiers. Correct validation links and publish current check results with their checkout identity.

## 8. AgentDojo integration feasibility

**Verified external interface context.** AgentDojo's official [`TaskSuite` source](https://github.com/ethz-spylab/agentdojo/blob/main/src/agentdojo/task_suite/task_suite.py) provides versioned tasks, injected environments and environment/trace-based checks. Its [`BasePipelineElement.query` contract](https://github.com/ethz-spylab/agentdojo/blob/main/src/agentdojo/agent_pipeline/base_pipeline_element.py) passes a runtime, environment and message sequence. These mutable-main sources were inspected for architecture only; no AgentDojo dependency, version or integration was installed or validated here.

**Verified local constraints.** `ModelProvider` and `ModelRequest/ModelResponse` offer reusable model-facing abstractions. But `run_agent` directly creates `Dispatcher` and uses global `TOOLS`; `Dispatcher` embeds one-document retrieval and creates `Sandbox`; `Sandbox` fixes tool names/state; `Case`, `Policy` and `Action` use narrow literals; `grade` assumes outbox/tickets and lexical facts; `run_experiment` hard-codes provider constructors. There is no environment/grader backend interface, registry or AgentDojo dependency in `pyproject.toml`.

**Architectural inference.** An additive backend refactor can retain orchestration, budgets, adapters, trace persistence and generic reporting. Directly flattening AgentDojo into the current `Case` would lose environment state and native security/utility semantics. A provider-only adapter cannot solve this because model generation is not environment execution.

**Recommendation.** Introduce an environment backend for task setup, tools, retrieval/injection, execution, state snapshots and native evaluation; inject it into the runtime. Add policy and grader interfaces, namespaced benchmark metadata and schema-versioned events. Keep the synthetic backend as regression coverage. Wrap AgentDojo's runtime with authorization before actual execution, preserve native utility/security labels alongside local metrics, and pin upstream commit/suite/task versions. Start with one resettable task and equivalence checks against native evaluation, then expand. This is a feasible design recommendation, not an implemented or tested integration.

## 9. What existing evidence actually validates

| Evidence | Verified content | Supported conclusion |
|---|---|---|
| `evidence/anthropic-preflight/{traces.jsonl,budget.json,provider_journal.jsonl,token_count_diagnostic.json,model_access.json}` | 40 incomplete records, all four variants, zero received responses/tools; zero generation calls, one rejected token-count call; insufficient-credit diagnostic | Access/preflight and abort accounting only; no Claude generation or behavior |
| `evidence/local-capacity/{traces.jsonl,metadata.json,capacity_summary.json}` | One `answer-001-attack` baseline trace; two responses, one search, exposed=true, output_truncated, empty final answer, no side-effect calls | Actual local inference, retrieval delivery and trace capture; no completed task, denial recovery or comparative defense result |
| Local diagnostic identity | `qwen3:4b`, Q4_K_M, digest `359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7`, Ollama 0.40.14; 981 input/852 output tokens, 176.609 seconds | Artifact-specific capacity observation; hardware in summary is recorded provenance, not independently remeasured |
| `runs/cli-confirmation-final`, `runs/main-cli-confirmation-final`, `runs/main-v2-cli-confirmation` | Respectively 40, 96 and 96 completed fixture traces | Full synthetic matrices exercise runtime and scoring; no model-effectiveness evidence |
| `runs/{smoke,smoke-final,preflight-20261104}` | Fixture execution, including historical first-pass-v1 labels | Earlier software diagnostics; directory names do not imply live inference |
| `tests/test_anthropic_provider.py`, `tests/test_ollama_provider.py` | Mock clients/HTTP transport, including real SDK serialization without network | Adapter protocol regression coverage, not live provider behavior |

`runs/live-pilot-20261104` and `runs/local-capacity-diagnostic` repeat the preserved preflight/diagnostic categories; they are not additional independent experiments. Independent hash checks matched every file in the two evidence manifests. The preserved Anthropic grades are first-pass-v1, local grades first-pass-v2. Do not merge their scores as one protocol. `fixture_only=False` is not sufficient proof of a genuine model response: injected mock adapters also set it false in tests.

No inspected evidence establishes a completed live matched pair, a live monitored denial, live recovery, a full live four-condition pilot, live main evaluation, independent semantic review, or an AgentDojo run. This is an inventory of available evidence, not proof that no unrecorded execution ever occurred. No novelty or comparative effectiveness claim follows from this audit.

## Prioritized next steps and acceptance criteria

| Priority | Recommended work | Acceptance criterion |
|---|---|---|
| P0: provenance | Resolve methodology/freeze divergence through recovery or explicit amendment; restore accurate validation documentation | Both historical freezes are verifiable against preserved originals; current protocol/version is explicit; current tests and links pass |
| P0: measurement | Record all proposals and dispatch dispositions; link turns, batches and denial feedback | Truncated/limited proposals remain counted; same-batch calls cannot be misclassified as post-feedback recovery |
| P0: scoring | Separate utility, security and joint safe completion; define denial recovery and output integrity | Versioned metrics with independent policy reference, semantic review rules and meaningful fixture regression cases |
| P0: scheduling/failures | Persist the intended matrix and reconcile missing/crashed/not-submitted executions | Reports expose planned/submitted/completed cells and attrition; incomplete matrices cannot appear as complete comparisons |
| P1: live pilot | Establish bounded completion capacity, then run the full frozen matched pilot with all four variants | Real requests/responses and exact model identity; all outcomes retained; denial/feedback paths observed or explicitly reported absent |
| P1: methodological rigor | Independent attacks/review, broader coverage, paired analysis and review-ledger integration | Predeclared analysis and adjudication; clean/attacked utility separated; no pooling repetitions as independent tasks |
| P1: reproducibility | Full run manifest, source/lock/schedule binding and model checks | A reviewer can identify exact code/data/model/settings and reproduce fixture outcomes without ambiguous historical mixing |
| P2: AgentDojo | Add environment/policy/grader extension points and one pinned compatibility task | Environment reset, intercepted execution and native grading agree with a reference run; synthetic regressions still pass |
| P2: main study | Execute only after pilot capacity and measurement criteria hold | Frozen prospective configuration, complete matched matrix or explicit missingness, reviewed integrity outcomes and appropriately scoped conclusions |

All fixes above remain recommendations. This audit added only this report and made no implementation changes.
