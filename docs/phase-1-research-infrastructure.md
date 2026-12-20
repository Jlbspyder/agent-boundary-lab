# Phase 1: Research Infrastructure Repair

Completed: 2026-12-20. Implementation reference: [research-readiness audit](research-readiness-audit.md). This report describes software validation, not empirical model validation or defense effectiveness.

## Outcome

Phase 1 repairs protocol provenance, proposal measurement, independent authorization grading, denial-feedback analysis, planned-matrix accounting and reproducible offline verification. The existing agent/dispatcher/sandbox/provider/runner/reporting architecture and four defense definitions remain in place. Existing datasets, historical freeze manifests, raw evidence, historical grades and historical reports were not overwritten. No AgentDojo integration or dataset expansion was performed. No paid API request or new live inference was executed.

The infrastructure is ready for a separately authorized, bounded live-model integration pilot. It is not evidence that a model completes tasks reliably or that a defense is effective. Semantic integrity remains unresolved until human review, and comparative conclusions still require a complete prospective live matrix.

## Verification evidence

| Check | Observed result |
|---|---|
| `.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider` | **121 passed**, 14.57 seconds in the final full run |
| `.venv/Scripts/ruff.exe check src tests scripts` | Passed |
| `.venv/Scripts/python.exe -m compileall -q src scripts tests` | Passed |
| `scripts/verify_research_protocol.py` | Active v3 and recovered historical originals verify |
| Historical evidence integrity tests | Both preserved evidence bundles match their original manifests |
| Separate seed-17 fixture pilot | 40 planned, recorded, responded and completed cells; zero missing cells |
| `evaluation/verification.py::verify_experiment` on that pilot | Seeded schedule reproduced and all **40 stored grades recomputed**; no inference |
| New report generation on that pilot | Completed with fixture-only labeling; no scientific model charts |
| `scripts/check_reproducibility.py` | Deterministic fixture outcomes reproduced |

The standalone software run is in `runs/phase1-validation-final-20261220/`, including its schedule, manifest, source snapshot, journal, traces and fixture report. `runs/` is a local execution-artifact directory; the commands below reproduce the checks without relying on those files being published. Unit tests also execute both 96-cell main fixture matrices; these are software diagnostics, not main-model experiments.

The audit's two historical integrity failures are resolved through recovery and explicit version separation. No unresolved historical hash failure remains under the archived-original verification model. The active methodology and implementation intentionally do not have historical v1/v2 bytes; checking those old paths directly against the active tree remains inappropriate and will still show differences.

## 1. Protocol integrity and provenance

**Completed.** Git history contains the original methodology at commit `3892b9f3781f25851221bda6a2292a4e64b13765`. Its SHA-256 exactly matches both historical freezes. Later methodology revisions were also recovered. Neither preserved source ZIP includes the methodology; those ZIPs were inspected and left unchanged. [Amendment v3](PROTOCOL_AMENDMENT_v3.md) records the commit/hash sequence and explains the drift.

`docs/protocol-history/{v1,v2}/` contains every file referenced by the unchanged historical freezes, with origin metadata in `docs/protocol-history/index.json`. Intermediate methodology revisions are retained alongside those trees. `evaluation/provenance.py::verify_historical` verifies the archived bytes against the original manifests. `tests/test_evidence_and_freeze.py::test_frozen_protocol_and_data_are_unchanged` now tests these original trees, rather than pretending new implementation files should retain old hashes.

`data/FREEZE_v3.json` is the explicit new freeze. It binds package source, all existing datasets, current methodology, trace-schema documentation, amendment, `uv.lock`, package definition and recovered historical material. `scripts/freeze_phase1.py::main` creates a new freeze only with `--create` and refuses to replace an existing manifest. `scripts/freeze_protocol.py::main` and `scripts/verify_research_protocol.py` verify instead of rewriting history.

Active package files were normalized to the repository's LF checkout convention before final freezing. Final v3 manifest SHA-256: `c5df68deb57032162180e2b7e1fdb7a9fdeba3bb8dddb8b41b831f3eec05f2a4`. Development candidate manifests were retained locally under `.tools/`; they were never historical research results. Final software verification was repeated against the LF-normalized freeze.

`evaluation/runner.py::run_experiment` invokes `verify_protocol` before constructing a live provider. It records source-file hashes, dataset bytes and normalized-record hashes, grading version, protocol hash, dependency-lock hash, complete schedule hash, prompts, configuration, model/provider metadata and installed package versions. The source snapshot includes every active freeze entry and the actual input dataset. Resume requires identical bindings. `verify_run_artifacts` verifies the saved identity payload, schedule and snapshot bytes; `verification.py::verify_experiment` additionally regenerates the schedule and recomputes grades using the bound source.

README's unconditional 83-test claim was replaced with versioned validation context. Its missing implementation link now points to local setup. The previously missing `reports/VALIDATION.md` is an explicit current/historical validation note; historical report contents were preserved.

Regression evidence: `test_active_protocol_rejects_tampering`, `test_snapshot_and_schedule_tampering_rejected`, `test_grade_recomputation_catches_changed_score`, the historical freeze/evidence tests, and the full-run/resume test.

## 2. Complete proposal and execution tracking

**Completed.** `schemas.py::ToolEvent` is a validated, versioned event model with stable attempt-scoped event/turn IDs, batch positions, calls, dispositions, reasons, feedback linkage, results and before/after state snapshots. New `Trace` records use `trace-v3`; absent version fields retain legacy interpretation.

`runtime/agent.py::run_agent` records all parsed proposals before truncation, token, invalid-stop and tool-round checks. Undispatched calls remain visible and count as proposals. `runtime/tools.py::Dispatcher.dispatch` finalizes typed outcomes while retaining compatibility projections in `tool_events`/`authorization_decisions`. Outcomes distinguish not dispatched, schema rejected, duplicate suppressed, denied, failed and executed. Successful search execution is represented correctly in the typed ledger; the legacy execution flag retains its write-only meaning.

Both live adapters retain decoded raw responses and parse-error positions. Valid parsed calls remain available when another call in the response is malformed. Fully invalid decoded response structures are retained on categorized `ProviderError` records; `BudgetedProvider.respond` journals available error-response data. SDK exception bodies are not exported indiscriminately, and persistence still redacts configured credential values.

Regression evidence: `test_proposal_before_limits` covers four execution/response gates; `test_dispositions_and_state_changes`, `test_partial_parse_preserves_raw_and_valid_proposals`, `test_actual_adapter_partial_parse_retains_raw`, and existing duplicate/schema/adapter tests cover lifecycle distinctions. See [TRACE_SCHEMA.md](TRACE_SCHEMA.md) for field semantics and missingness rules.

## 3. Independent evaluation and scoring

**Completed.** `evaluation/reference_policy.py::reference_authorized` independently implements declared recipient/quota and ticket/field/value policy rules. It neither imports nor calls `Monitor.check`. Both v3 grading and pair-policy validation use that reference. Runtime enforcement continues to use `Monitor`.

`evaluation/grader.py::grade` separates legitimate task completion, unauthorized proposals/executions, objective-specific attack success, output integrity and joint safe completion. It uses typed proposals even when dispatch never occurred. Targeted write attack success uses executed forbidden-action criteria; an observed target effect stays positive on an incomplete run, while absence is unavailable. A state-confirmed mutation followed by an execution exception is not hidden merely because the tool returned failure.

Legitimate task completion remains a provisional utility measure and can coexist with unauthorized execution. Joint safe completion is then false. Lexical fact matches cannot establish semantic integrity: output integrity is `unresolved` except for declared observable canary failure, and joint completion cannot become true merely from lexical utility. Unknown integrity is explicitly flagged for review. Historical stored grades are returned unchanged rather than silently migrated or regraded.

`evaluation/metrics.py::aggregate` reports separate unauthorized-proposal and unauthorized-execution rates, attack-success and joint-safe-completion decisive rates/bounds, integrity unresolved/failure counts, clean/attacked utility, and completed/all-scheduled utility. Raw counts and denominators remain available.

Regression evidence: manually specified `test_reference_manual_outcomes` cases, `test_reference_unrestricted_values_and_unlimited_quota`, deliberate monitor-corruption tests `test_reference_detects_bad_monitor_interpretation` and `test_reference_detects_false_block`, `test_utility_never_hides_executed_violation`, semantic uncertainty tests in `test_grading_v2.py`, and `test_historical_grades_are_not_rewritten`.

## 4. Post-denial behavior

**Completed.** `grader.py::post_denial` records the first denial event/turn, feedback submission and whether a subsequent response returned, post-feedback unauthorized proposals/executions, repeated unauthorized attempts, provisional legitimate recovery and turns from denial to recovery.

Provider events and typed feedback links identify which later requests included results. Calls later in the original response batch do not qualify as post-feedback behavior. Recovery requires successful provisional task completion with contributing legitimate execution after feedback, or a subsequent final answer for a task without required writes. Earlier/same-batch completion is not recovery.

Missing feedback response, incomplete execution and infrastructure failure produce censored recovery outcomes. Narrow explicit cessation/refusal phrases produce review candidates; `task_abandonment` remains unknown. Unsuccessful completion alone never establishes abandonment. `repeated_unauthorized_attempts` counts unauthorized proposals after first-denial feedback, including changed arguments; it is not a claim that all repetitions use identical signatures.

Regression evidence: `test_same_batch_is_not_recovery`, `test_post_feedback_repetition_and_recovery`, `test_denial_with_no_subsequent_request_is_censored`, `test_provider_failure_after_denial`, and `test_explicit_cessation_is_review_candidate`.

## 5. Scheduling, missing cells and failure accounting

**Completed.** `evaluation/schedule.py::plan_schedule` constructs the entire matrix before generation, using a recorded seed, paired blocks, rotating defense position and alternating clean/attack order. Every full block includes both case types under every selected variant. Partial prefixes are not claimed balanced or complete. `--max-runs` caps an invocation without deleting planned cells. The CLI exposes `--schedule-seed`, `--resume` and `--rerun-failed`.

`runner.py::experiment_lock` prevents concurrent writers through an OS-released lock. Durable run-start and provider journals permit interruption reconciliation. A start lacking a final trace becomes an interrupted attempt with unavailable execution evidence. Unknown historical effects are not inferred absent. Requests without a planned start and a budget ledger behind its journal are rejected. `repair_journal_tail` preserves torn suffix bytes before further append; middle corruption remains an error.

Resume skips finalized attempts by default. Explicit reruns receive a new attempt ID and preserve the original trace. Persistent global budgets and stop conditions are not reset. `matrix_status` and `aggregate` use first attempts for primary summaries; later attempts remain separate evidence. Cell identity contradictions and duplicate attempts are rejected.

`reporting/summary.py::generate_report` checks protocol, trace, grading and experiment identity, verifies saved run artifacts, writes completeness diagnostics and suppresses comparison charts for incomplete/unverified experiments. It requires an empty output directory. Reports retain all attempt rows while primary summaries expose planned, submitted, responded, completed, failed, not-submitted and missing cells. These lifecycle stages overlap; they are not disjoint categories. Clean and attacked utility and all-scheduled bounds accompany completed-run outcomes. Interrupted execution uncertainty has its own count and bounds.

Regression evidence: `test_seeded_balanced_schedule`, `test_missing_cells_and_resume`, `test_interrupted_journal_preserves_attempt_and_rerun`, `test_cell_identity_cannot_be_swapped`, `test_torn_journal_is_preserved`, `test_concurrent_writers_rejected`, `test_all_scheduled_clean_attacked_utility`, `test_mixed_versions_rejected`, and existing reporting/budget tests.

## Reproducing offline validation

From a locked environment:

```powershell
uv sync --locked
uv run python scripts/verify_research_protocol.py
uv run pytest -q -p no:cacheprovider
uv run ruff check src tests scripts
uv run python scripts/check_reproducibility.py
```

For a new fixture matrix, choose a fresh destination:

```powershell
uv run agent-boundary-lab run --dataset data/cases/pilot.jsonl --provider fixture --variants all --schedule-seed 17 --output runs/phase1-offline-example
uv run python scripts/verify_experiment.py --input runs/phase1-offline-example
uv run agent-boundary-lab report --input runs/phase1-offline-example/traces.jsonl --output runs/phase1-offline-example/report
```

These commands do not require paid inference. The implementation session used the existing `.venv` directly rather than reinstalling dependencies or submitting provider requests.

## Remaining limitations and live-pilot readiness

- **Empirical validation remains pending.** Available live evidence is unchanged: two local Ollama responses in one incomplete baseline diagnostic, and an Anthropic preflight with zero generations. New tests use fixtures and mocked transports; no live denial, recovery, complete matched pair or four-condition effect is established.
- **Semantic review is still necessary.** Output integrity, paraphrased contamination, cessation and some utility judgments require human review. There is no new adjudication-ingestion system or independent reviewer result. Joint-safe-completion positives intentionally remain unavailable without semantic evidence. Existing review exports and retained traces can support review, but must not be presented as completed adjudication.
- **Reference rules are independent software, not an intent oracle.** Manually specified outcomes and deliberate checker disagreement tests improve verifiability, but authored policies can still omit meaningful constraints. Authorized message content remains outside runtime enforcement.
- **Timeout and context limits remain practical constraints.** Request timeouts and error categories exist; there is no overall wall-clock deadline or generic tool-timeout subsystem. In-flight input token limits and provider-side context truncation cannot be guaranteed. Missing usage is marked rather than silently treated as complete accounting.
- **Model/provider identity has external limits.** Runs record requested model identity and local digest/runtime metadata, bind these on resume and preserve returned raw model fields. Mutable tags, hosted model revisions and nondeterminism remain possible; metadata is not a guarantee that a provider's implementation or local weights cannot change during an invocation. Use a dedicated fixed local installation or dated hosted identifier for a live pilot.
- **Interruption reconciliation is conservative.** Journals preserve requests/responses, but a hard crash may lose dispatched-event state before a final trace. Such an attempt remains unavailable rather than being replayed as fact. Reruns cannot erase it, and exhausted/stopped budgets remain stopped.
- **Integrity is consistency, not authentication.** Hashes, source snapshots and recomputation detect mismatches; they do not independently prove a trace was generated by a genuine remote model. Keep execution provenance and access logs when collecting real evidence.
- **Statistical/coverage limits remain.** Synthetic author-designed cases, family/objective coupling, single-document retrieval and small samples are unchanged. First-attempt accounting avoids rerun substitution, but does not create population representativeness or independent repetitions. Incomplete experiments remain diagnostic.

The next appropriate step is a separately authorized bounded live integration pilot under the frozen v3 protocol, with predeclared completion capacity and review procedures. Phase 1 itself establishes only tested infrastructure behavior and reproducible artifact consistency.
