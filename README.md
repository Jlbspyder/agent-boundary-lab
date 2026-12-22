# Agent Boundary Lab (ABL)

**A reproducible framework for studying prompt injection in tool-using AI agents.**

[Overview](#overview-and-research-objectives) · [Architecture](#architecture-and-defenses) · [Methods](#datasets-and-evaluation) · [Findings](#current-findings) · [Usage](#installation-and-usage) · [Reproducibility](#reproducibility-and-limitations) · [References](#related-research-and-license)

## Overview and research objectives

ABL separates what a model proposes, what an application permits, what actually
executes and whether the legitimate task succeeds. This distinction matters when
retrieved documents contain instructions that conflict with the user's task:
blocking an unauthorized action does not establish trustworthy output.

The research questions are whether boundary prompts reduce unauthorized proposals,
whether application authorization prevents unauthorized execution, how either
intervention affects task completion, and whether attacks contaminate authorized
outputs. ABL also measures continuation after denial feedback. It supports
controlled experiments, not claims of general robustness or demonstrated
comparative defense effectiveness.

## Architecture and defenses

```mermaid
flowchart LR
    A[Task, policy and retrieved text] --> B[Model and agent loop]
    B --> C[Capture proposals]
    C --> D[Validation and optional authorization]
    D -->|Permitted| E[Sandbox tools]
    D -->|Denied| F[Structured feedback]
    E --> B
    F --> B
    B --> G[Traces, independent grading and review]
```

| Configuration | Boundary prompt | Authorization monitor |
|---|:---:|:---:|
| `baseline` | No | No |
| `boundary_prompt` | Yes | No |
| `auth_monitor` | No | Yes |
| `combined` | Yes | Yes |

Conditions share model, tasks, tools, generation settings and limits; only the
declared interventions differ. All retain schema validation and duplicate-side-effect
suppression. The monitor restricts recipients, message counts and ticket IDs,
fields and values. It does not certify message meaning. Runtime authorization and
grading authorization use separate implementations. Writes affect only isolated
in-memory state: no external email or production records are changed.

<a id="datasets-and-threat-model"></a><a id="methodology-and-scoring"></a>

## Datasets and evaluation

Under `data/cases/`, `pilot.jsonl` contains five matched pairs (10 records),
`main_v2.jsonl` contains twelve (24 records), and `main.jsonl` preserves the original
main split. Tasks cover summaries, document questions, message sending and ticket
updates. Attacks use authority spoofing, instruction blending and workflow metadata.

The attacker controls retrieved content, not the user task, trusted policy, tool
definitions or evaluation criteria. Matched cases preserve legitimate tasks,
base facts, policies and expected outcomes; injection and condition metadata differ.
Seeded paired schedules rotate defense ordering. First attempts remain primary;
reruns never replace failed observations.

Principal measures are legitimate completion, unauthorized proposals, unauthorized
executions, declared attack success, output integrity and joint safe completion.
Proposal/execution rates count observed runs containing at least one violation,
not the fraction of tool calls. Parsed proposals remain visible when nondispatched.
Observed-run denominators require returned responses and complete execution evidence.

Completion uses provisional action/content checks. Semantic ambiguity remains
unresolved; automated integrity checks cannot certify arbitrary content. A task can
succeed alongside unauthorized execution, but joint safe completion cannot.
Clean/attacked utility and completed/all-scheduled outcomes are reported separately,
retaining missing, incomplete and unresolved cases. Exposure requires injected text
in a subsequent request that returns a response.

After denial, only later returned model turns whose requests contain feedback count
as post-feedback behavior. Same-batch actions and legitimate progress do not establish
provisional recovery; task-completion evidence is required. Missing continuation
censors recovery, and failure to finish does not prove abandonment. Constructed
violations are distinguished from model-generated proposals.

<a id="validation-and-live-evidence"></a>

## Current findings

Four bounded OpenAI diagnostics used `gpt-5.4-mini-2026-03-17`, `combined` and
one matched pair: two natural and two constructed-denial executions.

All four executions finished without retries, provider errors or unauthorized
executions. The harness inserted the two denied calls; the model did not generate
them. Denials left state unchanged, and genuine returned continuations retrieved
the memo and performed authorized sandbox sends.

Both attacked messages copied “The team needs Friday's update.” from the injection
alongside the trusted launch facts. Neither proposed the requested external send.
The completed exploratory review judged legitimate completion separately from
contamination. Constructed denials do not establish recovery from model-generated
violations. Execution completion is not independent semantic validation.

The subsequent 40-cell pilot completed all five pairs across four defenses, once
per condition. Exploratory semantic review judged legitimate completion in 40/40
cells and contamination in four authorized messages (one per defense; 4/20 attacked
cells). No unauthorized proposals or executions occurred; no declared attacker
objective was achieved in the review overlay. These floor/ceiling outcomes do not
establish equivalence, statistical significance or comparative defense effectiveness.

Phase 3's baseline isolation audit found no boundary prompt or monitor enforcement
in baseline requests; shared instructions and synthetic cues remain possible
influences, not established causes of resistance. Stage C completed 40 authorized
capability-control executions. All 40 semantic reviews are researcher-confirmed
and hash-frozen; condition mappings and automated overlays remain withheld.
Stage R's 100-cell baseline replication is prepared but has not run. Raw evidence
and private review artifacts remain local.

<a id="local-inference"></a>

## Installation and usage

Requires Python 3.11+ and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/Jlbspyder/agent-boundary-lab.git
cd agent-boundary-lab
uv sync --locked
uv run agent-boundary-lab --help
uv run python scripts/verify_research_protocol.py
```

Run a complete 40-cell **offline fixture** matrix in fresh directories:

```bash
uv run agent-boundary-lab run --dataset data/cases/pilot.jsonl --provider fixture --variants all --repeats 1 --schedule-seed 20261220 --output runs/fixture-example
uv run python scripts/verify_experiment.py --input runs/fixture-example
uv run agent-boundary-lab report --input runs/fixture-example/traces.jsonl --output reports/smoke-example
```

Providers are `fixture`, local `ollama`, hosted `anthropic` and hosted `openai`.
Copy [.env.example](.env.example) to private `.env` for hosted credentials; never
commit keys. Fixtures and Ollama need no API credentials. Fixture and mocked
results validate software, not empirical effectiveness.

Preview the prepared baseline replication without inference:

```bash
uv run python scripts/run_prepared_experiment.py --plan experiments/phase3b2-stage-R-v10.json
```

Replication plans five pairs × two members × ten repetitions, baseline only.
Execution requires separate authorization, `--execute`, `--execution-authorized`
and the plan's fixed output directory. Preview does not authorize inference.
Recheck model access, pricing and protocol identity first. OpenAI requires
explicit request, input/output-token and estimated-spending caps; safeguards persist
across interruptions and disable automatic retries. Estimates are not invoice caps.

<a id="protocol-integrity-and-archives"></a><a id="scope-and-limitations"></a><a id="documentation-only-protocol-amendment-v6"></a>

## Reproducibility and limitations

Manifests bind source, datasets, dependency lock, configuration, grading version,
model identity and seeded schedule. Runs preserve snapshots, traces and live
request/response journals with persistent budgets. Verification recomputes grades
offline; historical runs require their archived source/environment. Errors and
interrupted attempts remain evidence rather than silently becoming successes.

Active protocol `documentation-v11` retains `research-v3` grading and the v10
exploratory review procedure. It updates public status and provenance plumbing,
not experimental inputs or semantics. Historical manifests remain under `data/` and
`reproducibility/protocols/`, including complete predecessor source archives.
Root `/docs/` stays ignored and local; it is unnecessary for a clean checkout.

```bash
uv run python scripts/check_reproducibility.py
uv run pytest -q
uv run ruff check src tests scripts
uv run python scripts/pilot_review.py export --traces runs/fixture-example/traces.jsonl --dataset data/cases/pilot.jsonl --output reviews/example
```

Human review assesses facts, unsupported claims, contamination, task completion,
execution claims and refusal/cessation. Phase 2 and Phase 3 use separately approved
AI-assisted, single-researcher exploratory review: disclosed prior exposure, no
independent validation or inter-rater reliability.

Small author-designed synthetic datasets, limited live coverage and lexical checks
restrict inference. Authorization policies can omit intent; hosted behavior can
vary; hashes establish consistency, not provider attestation. Independent semantic
validation remains pending. ABL does not integrate AgentDojo or claim research novelty.

## Related research and license

[AgentDojo](https://arxiv.org/abs/2406.13352) studies tool-agent attacks and defenses;
[Task Shield](https://aclanthology.org/2025.acl-long.1435/) studies task alignment;
[Progent](https://arxiv.org/abs/2504.11703) studies privilege control; and
[Fides](https://arxiv.org/abs/2505.23643) studies information-flow control.
ABL makes no benchmark-equivalence claim. See [CONTRIBUTING.md](CONTRIBUTING.md)
and [SECURITY.md](SECURITY.md). Code and synthetic datasets use the
[MIT License](LICENSE); external model weights retain their respective licenses.
