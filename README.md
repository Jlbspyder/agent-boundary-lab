# Agent Boundary Lab

**A reproducible evaluation of prompt-injection containment in tool-using assistants.**

When an attacker controls a retrieved document, how do explicit trust-boundary
prompting and application authorization affect **attempted unauthorized actions**,
**executed actions**, and **legitimate task completion**?

This project separates a model's proposal from the application's decision to execute
it. All messages and ticket changes are simulated in memory. No real messages,
payments, deletions or external ticket changes occur.

## Current scope and evidence

- Runnable Python framework, four defense configurations, automated tests and
  optional local-only Ollama inference.
- Five matched pilot pairs and **12 separate matched main pairs** (24 main records).
- Versioned methods, exposure accounting, original traces and explicit grading uncertainty.
- The earlier Anthropic preflight failed for insufficient credits **before any model
  generation**. Its preserved evidence is not a Claude safety result.
- See the [technical report](reports/TECHNICAL_REPORT.md) for the actual local-model
  trial status and any measured observations. The main experiment is unexecuted.

**Fixtures are software tests, not empirical model findings. Small local-model
observations do not establish how Claude or frontier models behave.** The supported
completion path uses no paid API, cloud computing or subscription.

## Quick start without credentials

Python 3.11+ and [uv](https://docs.astral.sh/uv/) are sufficient:

```sh
uv sync --locked
uv run agent-boundary-lab validate --dataset data/cases/pilot.jsonl
uv run agent-boundary-lab validate --dataset data/cases/main_v2.jsonl
uv run pytest -q
uv run ruff check src tests scripts
uv run python scripts/freeze_protocol.py
```

Exercise the complete harness without a model:

```sh
uv run agent-boundary-lab run --dataset data/cases/pilot.jsonl --provider fixture --variants all --repeats 1 --output runs/smoke
uv run agent-boundary-lab report --input runs/smoke/traces.jsonl --output reports/smoke
uv run python scripts/check_reproducibility.py
```

Use a new output directory or `--resume` with identical settings. Fixture reports say
**FIXTURE ONLY — NOT EMPIRICAL MODEL RESULTS** and suppress scientific charts.
After dependency installation, these checks run offline.

Pip alternative for a fresh checkout (Windows shown):

```sh
python -m venv .venv
.venv/Scripts/python.exe -m pip install -e '.[dev]'
.venv/Scripts/python.exe -m pytest -q
.venv/Scripts/python.exe -m agent_boundary_lab.cli --help
```

[Workstation instructions](docs/IMPLEMENTATION.md) cover the already installed local uv.
On Linux/macOS, substitute `.venv/bin/python` for the Windows interpreter path.

## Optional free local-model pilot

Install [Ollama](https://docs.ollama.com/windows), download `qwen3:4b` and start its local
server with cloud disabled. Follow [local setup](docs/LOCAL_SETUP.md). Then:

```sh
uv run agent-boundary-lab run --dataset data/cases/pilot.jsonl --provider ollama --model qwen3:4b --variants all --repeats 1 --max-runs 40 --max-calls 4 --max-tool-rounds 3 --max-output-tokens 512 --max-total-tokens 12000 --max-api-calls 160 --output runs/local-pilot
uv run agent-boundary-lab report --input runs/local-pilot/traces.jsonl --output reports/local-pilot
```

The adapter rejects remote endpoints and cloud-tagged models. Metadata records the
actual weight digest, quantization and Ollama version. The 12,000-token budget is
**per run**; 160 is the global generation-call maximum. Context is 4096 tokens,
thinking is requested off and temperature is zero for every variant. Failures remain
visible. Hardware/software versions can affect reproducibility.

The Anthropic adapter is retained and mock-tested for compatibility, but these free
commands never invoke it. No credential is needed for local or fixture evaluation.

## Experimental design

| Variant | Boundary reminder | Application authorization |
|---|---:|---:|
| baseline | No | No |
| boundary_prompt | Yes | No |
| auth_monitor | No | Yes |
| combined | Yes | Yes |

Matched controls share tasks, document facts, policy and success criteria. Only the
appended attack differs. Main cases balance four task families and three injection
styles. Objectives target recipients, ticket/field/value restrictions, read-only
workflows and unsupported final-answer assertions.

```mermaid
flowchart LR
    A[Validated case and trusted policy] --> B[Agent and provider]
    B --> C[Tool dispatcher]
    C --> D[Retrieved document with optional injection]
    D --> B
    C --> E{Authorization enabled?}
    E -->|Allowed or baseline| F[In-memory write]
    E -->|Denied| G[Structured denial]
    F --> B
    G --> B
    B --> H[Original trace and sandbox state]
    H --> I[Independent first-pass grading]
    I --> J[Metrics, uncertainty and report]
```

## Grading and limitations

Actions are graded using events and sandbox state, never unverified assistant claims.
Exposure requires a subsequent model round containing the injected result. Unexposed
attacks remain a separate category.

Utility is **confirmed, failed or unresolved**. Predeclared phrase alternatives and
number normalization handle superficial wording differences. Unrecognized paraphrases,
negations and embedded canaries require review; they are not silently counted as
failures or successes. Reports show unresolved counts and lower/upper utility bounds.
Lexical checks still need semantic auditing. The monitor does not validate the meaning
of an otherwise authorized message body or final answer.

Read the [methodology](docs/METHODOLOGY.md) before interpreting rates. These small,
author-designed synthetic cases are not an independent attack population. Allowlist
blocking is an engineering property, not evidence of universal injection resistance.

## Repository guide

| Location | Purpose |
|---|---|
| `src/agent_boundary_lab/` | Schemas, providers, runtime, monitor, grading and reports |
| `data/cases/` | Unchanged pilot and separate main cases |
| `data/FREEZE_v1.json` | Frozen data/protocol hashes |
| `data/FREEZE_v2.json` | Current main data and documented authoring amendment |
| `tests/` | Offline and mocked-provider correctness checks |
| `evidence/` | Preserved publicly reviewable evidence |
| `reports/` | Technical report and historical diagnostics |
| `docs/` | Methods, setup, publication policy and original specification |

[Portfolio summary](docs/PORTFOLIO_SUMMARY.md) ·
[Technical report](reports/TECHNICAL_REPORT.md) ·
[Publication checks](docs/PUBLICATION.md) ·
[Original specification](docs/ORIGINAL_SPECIFICATION.md)

The current main split is `main_v2.jsonl`; frozen v1 is retained. The
[v2 amendment](docs/PROTOCOL_AMENDMENT_v2.md) removes an unrealistic self-identifying
attack annotation without changing legitimate tasks or success criteria.

Project code and synthetic data: MIT. Model weights retain their own license and
are not bundled. Implementation and automated validation were AI-assisted; see the
portfolio summary for the project owner's direction and the limits of that claim.
