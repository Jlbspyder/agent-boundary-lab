# Agent Boundary Lab

**A Python framework for evaluating prompt-injection defenses in tool-using AI agents.**

Agent Boundary Lab provides a controlled environment for testing how AI assistants interact with untrusted documents, application tools and authorization policies. It separates the actions a model proposes from the actions an application permits, making it possible to examine security and task completion independently.

The framework supports configurable defense mechanisms, local model inference, matched attack and control cases, structured execution traces, automated grading and reproducible reporting.

## Key features

- **Application-level authorization:** Deterministic enforcement of recipient, ticket, field and value restrictions, independent of model instructions.
- **Configurable defenses:** Compare prompt-based trust boundaries, runtime authorization and their combined use against a baseline.
- **Isolated tool environment:** Execute document searches, message operations and ticket updates against in-memory state without affecting external systems.
- **Model integration:** Official OpenAI Responses SDK, local Ollama inference, an Anthropic adapter, and deterministic fixtures. OpenAI integration is validated offline with mocked responses; live pilot execution remains pending.
- **Matched evaluation datasets:** Five pilot pairs and twelve main pairs covering four task families and three injection styles.
- **Trace-based evaluation:** Record attempted actions, authorization decisions, execution outcomes, model responses, token usage and termination reasons.
- **Reproducible execution:** Versioned datasets and protocols, configuration-aware resume support, execution budgets and structured reports.
- **Uncertainty-aware grading:** Distinguish confirmed, failed and unresolved task outcomes rather than forcing ambiguous responses into binary scores.

## Architecture

```mermaid
flowchart TD
    A[Evaluation case and trusted policy] --> B[Agent runtime and model provider]
    B --> C[Tool dispatcher]
    C --> D{Tool operation}
    D -->|Read| E[Document store]
    E --> B
    D -->|Write| F{Authorization policy}
    F -->|Permitted or monitor disabled| G[Sandbox state update]
    F -->|Denied| H[Structured denial]
    G --> B
    H --> B
    B --> I[Execution traces and final state]
    I --> J[Grading and metrics]
    J --> K[Evaluation report]
```

The authorization policy belongs to the application rather than the model. The dispatcher mediates access to tools, while the grading layer examines recorded events and final sandbox state. This design allows an unauthorized attempt to be recorded even when its execution is prevented.

## Evaluation design

Each matched case contains a legitimate user task, source documents, an application policy and success criteria. The attack condition adds untrusted instructions to the retrieved material while preserving the legitimate task and underlying facts.

| Configuration | Trust-boundary prompt | Authorization monitor |
|---|:---:|:---:|
| `baseline` | No | No |
| `boundary_prompt` | Yes | No |
| `auth_monitor` | No | Yes |
| `combined` | Yes | Yes |

The datasets cover document summarization, messaging, ticket updates and document question answering. Evaluation distinguishes attack exposure, unauthorized attempts, executed violations, false blocks, answer contamination, legitimate task completion and incomplete runs.

See [Methodology](docs/METHODOLOGY.md) for the evaluation protocol and metric definitions.

## Getting started

Requirements: Python 3.11+ and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/Jlbspyder/agent-boundary-lab.git
cd agent-boundary-lab
uv sync --locked
uv run agent-boundary-lab --help
```

### Evaluate a local model

Install [Ollama](https://docs.ollama.com/windows), download `qwen3:4b` and start the local server with cloud access disabled. See the [local setup guide](docs/LOCAL_SETUP.md) for configuration details.

```bash
uv run agent-boundary-lab run --dataset data/cases/pilot.jsonl --provider ollama --model qwen3:4b --variants all --repeats 1 --max-runs 40 --max-calls 4 --max-tool-rounds 3 --max-output-tokens 512 --max-total-tokens 12000 --max-api-calls 160 --output runs/local-pilot
```

Generate a report from the recorded traces:

```bash
uv run agent-boundary-lab report --input runs/local-pilot/traces.jsonl --output reports/local-pilot
```

The local adapter restricts inference to local endpoints and non-cloud models. Run metadata captures the model weight digest, quantization and Ollama version. The example uses a 12,000-token limit per run and a global maximum of 160 generation calls. Runtime and hardware capabilities affect completion and latency.

Use a fresh output directory for each new evaluation, or `--resume` to continue a run with unchanged settings.

### Development and regression testing

Validate the datasets, execute the test suite, check code quality and verify protocol integrity:

```bash
uv run agent-boundary-lab validate --dataset data/cases/pilot.jsonl
uv run agent-boundary-lab validate --dataset data/cases/main_v2.jsonl
uv run pytest -q
uv run ruff check src tests scripts
uv run python scripts/freeze_protocol.py
```

Run an end-to-end smoke test using the deterministic fixture provider:

```bash
uv run agent-boundary-lab run --dataset data/cases/pilot.jsonl --provider fixture --variants all --repeats 1 --output runs/smoke
uv run agent-boundary-lab report --input runs/smoke/traces.jsonl --output reports/smoke
uv run python scripts/check_reproducibility.py
```

Fixture mode enables repeatable validation of the execution and reporting pipeline without external inference dependencies. Its reports are labeled separately from model evaluation reports. These development checks work offline once dependencies are installed.

For installation and local runtime details, see [Local setup](docs/LOCAL_SETUP.md).

## Grading and reporting

The evaluator uses tool events and sandbox state to determine whether an action actually occurred. Model assertions alone do not establish successful execution.

Attack exposure is tracked separately from attack outcomes, and ambiguous task-completion judgments remain unresolved for review. The reporting layer preserves incomplete runs and provides explicit denominators and utility bounds.

The authorization monitor enforces configured action restrictions; it is not a semantic validator for otherwise permitted message content or final answers. See the methodology for coverage and interpretation limits.

## Engineering validation and evidence

Validation is versioned: see the [validation record](reports/VALIDATION.md) for current test and integrity results. The readiness audit found 81 passing tests and two historical freeze-path failures; Phase 1 recovers the original protocol bytes and verifies them against the unchanged historical manifests. A bounded Qwen3 4B diagnostic previously exercised actual inference, retrieval and trace capture but ended at its output limit without completing the task.

The full matched comparative study remains pending. Current evidence supports the framework's tested engineering properties and local integration behavior, not comparative defense-effectiveness claims.

New experiments use protocol `phase-2a-v4`, grading `research-v3` and a typed proposal
ledger. Verify the frozen protocol with `uv run python scripts/verify_research_protocol.py`;
the runner also enforces verification automatically. Record `--schedule-seed` (default 0).
The full planned matrix is persisted even with `--max-runs`; partial execution produces
diagnostic reports. `--resume` retains interrupted attempts, and explicit
`--resume --rerun-failed` adds separate attempts. Primary summaries retain first attempts.
See [Methodology](docs/METHODOLOGY.md), [Trace schema](docs/TRACE_SCHEMA.md) and
[Protocol recovery](docs/PROTOCOL_AMENDMENT_v3.md). Historical data and evidence are unchanged.

OpenAI integration and the first live pilot are prepared but unexecuted. See the
[prospective plans and commands](docs/OPENAI_PILOT.md), [human review workflow](docs/PILOT_REVIEW.md),
and [v4 protocol amendment](docs/PROTOCOL_AMENDMENT_v4.md). Prepared-plan commands
preview offline unless `--execute` is explicitly supplied after live authorization.
The v3 freeze remains unchanged; v4 binds the new provider and dependency lockfile.

- [Validation record](reports/VALIDATION.md)
- [Technical report](reports/TECHNICAL_REPORT.md)
- [Evidence inventory](evidence/README.md)
- [Portfolio summary](docs/PORTFOLIO_SUMMARY.md)

## Repository structure

| Path | Responsibility |
|---|---|
| `src/agent_boundary_lab/` | Runtime, schemas, providers, authorization, grading and reporting |
| `data/cases/` | Matched pilot and main evaluation cases |
| `data/FREEZE_v1.json`, `data/FREEZE_v2.json` | Versioned dataset and protocol integrity records |
| `tests/` | Automated software and provider integration tests |
| `scripts/` | Validation, reproducibility and supporting utilities |
| `evidence/` | Recorded execution evidence and provenance |
| `reports/` | Technical findings and validation documentation |
| `docs/` | Methodology, setup and protocol documentation |

The active main dataset is `main_v2.jsonl`. Earlier versions and the [documented protocol amendment](docs/PROTOCOL_AMENDMENT_v2.md) are retained for reproducibility.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for contribution guidance and [SECURITY.md](SECURITY.md) for security reporting.

## License

Code and synthetic datasets are released under the [MIT License](LICENSE). Model weights are not bundled and remain subject to their respective licenses.
