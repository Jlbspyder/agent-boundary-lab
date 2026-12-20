# Validation record

Phase 1 repaired proposal accounting, independent grading, post-denial metrics,
failure accounting and reproducibility. Phase 2A adds bounded OpenAI integration,
prospective diagnostic and pilot plans, and human review overlays.

The combined implementation passes 156 regression tests and Ruff checks. Active
protocol v4 and recovered historical protocols verify without regenerating their
manifests. See [protocol recovery](../docs/PROTOCOL_AMENDMENT_v3.md),
[the v4 amendment](../docs/PROTOCOL_AMENDMENT_v4.md),
[pilot commands and cost assumptions](../docs/OPENAI_PILOT.md), and
[human review instructions](../docs/PILOT_REVIEW.md).

The earlier technical report's reference to 83 passing tests is historical. The
readiness audit observed 81 passes and two historical freeze-path failures;
Phase 1 recovered the original protocol bytes through Git history.

Fixture and mocked adapter tests validate software, not model effectiveness.
Preserved live evidence consists of an incomplete two-response local diagnostic
and a blocked Anthropic preflight with no model generations. No OpenAI inference
or comparative live-model pilot has been executed. One regression test uses an
ignored local v3 run and skips when that optional local artifact is absent.
