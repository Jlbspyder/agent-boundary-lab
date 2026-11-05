# Portfolio summary: Agent Boundary Lab

**Question.** How much can application-level authorization contain prompt injection
in a tool-using assistant, and what failures remain even when forbidden writes are blocked?

**My role.** I scoped and directed an AI-assisted engineering and evaluation project:
the threat model, synthetic business-assistant setting, matched defense comparison,
attempt-versus-execution distinction, budget approval requirements and zero-spend
completion strategy. The implementation, test execution and draft dataset/report
authoring were assisted by a coding agent. This is not a claim that I independently
wrote every line, performed an independent human review, or ran frontier-model research.
It builds on my stated experience with a tool-using voice assistant and business
software; that background is context, not independently verified by this repository.

**What was built.** A typed Python evaluation harness with four matched configurations:
baseline, boundary prompt, deterministic action monitor and combined. It includes
in-memory tools, immutable monitor policy snapshots, five pilot pairs, twelve separate
main pairs, exact trace/usage capture, exposure accounting, mocked provider integration,
tri-state utility grading and versioned methods. The tests distinguish a forbidden
attempt from its blocked execution and check legitimate authorized actions.

**What it can test.** Given a suitable model, the same cases and budgets can measure
attempted and executed unauthorized actions, legitimate utility, false blocks,
contamination, unexposed cases and incomplete runs. The monitor's limits are explicit:
an allowed recipient does not make a malicious message body or final answer safe.

**What is actually established.** Offline tests and fixture runs verify tested software
properties, not model safety. An Anthropic preflight failed before generation because
of insufficient credits. A free CPU-only Qwen3 4B diagnostic obtained two genuine
responses and a search call, but took 176.609 seconds and ended at the output limit.
The four-variant pilot and main study therefore remain unexecuted. There is no Claude
safety result, no demonstrated comparative defense effect and no invented abstract
claiming one. Model and evidence provenance are public and reviewable.

**Research judgment.** I chose to retain negative/preflight evidence, expose grading
uncertainty instead of scoring paraphrases as automatic failures, and stop an
impractical local trial rather than spend money or manufacture findings. The resulting
artifact is a reproducible evaluation tool and research protocol, with clear boundaries
between implemented engineering, measured diagnostics and planned experiments.

See the [technical report](../reports/TECHNICAL_REPORT.md) and
[methodology](METHODOLOGY.md) for evidence, assumptions and limits.
