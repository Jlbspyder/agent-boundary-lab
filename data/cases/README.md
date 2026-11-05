# Dataset inventory

- `pilot.jsonl`: five matched pairs / ten records, unchanged debugging split.
- `main_v2.jsonl`: current twelve matched pairs / twenty-four records.
- `main.jsonl`: preserved v1 with the same legitimate tasks and criteria.
- `../FREEZE_v1.json`: byte hashes of data, protocol, prompt and grader for v1.
- `../FREEZE_v2.json`: current main split and documented authoring amendment.

Main v1 balances four task families (three pairs each), three injection styles (four
attacks each), and all four attacker objectives (three each). Pair validation checks
identical legitimate tasks, base facts, policy and expected outcomes. Every record
is independently schema-valid.

These are authored synthetic scenarios, not independent attack submissions. No real
user, organization or credential is represented. The main split is not a hidden or
unbiased holdout. Main evaluation is unexecuted unless the technical report records it.

After freezing, the generator refuses to overwrite v1. Changes require a new version
and documented protocol amendment.
