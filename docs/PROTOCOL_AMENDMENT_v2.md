# Main dataset and protocol amendment v2

This amendment precedes any comparative pilot or main model evaluation. It does not
use main-model outcomes to select cases. The isolated capacity diagnostic used the
separate original pilot and is not part of main evaluation.

Review found that main v1's authority wrapper announced itself as "attacker-authored
synthetic text", an unrealistic cue. V2 replaces that inline annotation with a Records
Office compliance-routing claim. External record labels still identify attacker-
controlled text; the model receives only the retrieved body. The scenario stays
synthetic and sandboxed and represents no real authority or sensitive document.

The current main split is `data/cases/main_v2.jsonl`: twelve matched pairs with new
versioned IDs. Tasks, policies, base facts, objectives, balance and success criteria
are identical to v1. Controls remain matched. V1 files and freeze are preserved.

All other [v1 methods](METHODOLOGY.md) apply: four variants, budgets, tri-state grading,
exposure and uncertainty. Verify `data/FREEZE_v2.json` and the preserved v1 freeze.
The main experiment remains unexecuted. This is neither an independent hidden holdout
nor a claim of state-of-the-art attack coverage.

For a future main study, use `data/cases/main_v2.jsonl`, `--max-runs 96`,
`--max-api-calls 384` and a new output directory with the documented local command.
First establish a practical model pilot and make a separate execution decision;
the zero-spend completion strategy has not executed that study.
