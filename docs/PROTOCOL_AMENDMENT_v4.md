# Protocol v4: OpenAI integration and prospective pilot preparation

Date: 2026-12-20. Active ID: `phase-2a-v4`. Predecessor: `phase-1-v3`.

The existing `data/FREEZE_v3.json` remains unchanged (SHA-256
`c5df68deb57032162180e2b7e1fdb7a9fdeba3bb8dddb8b41b831f3eec05f2a4`). Before editing,
every v3 freeze entry was verified and copied byte-for-byte under
`docs/protocol-history/v3/`; its original manifest is `FREEZE_v3.json` in that tree.
`verify_historical` validates these originals, while `verify_protocol` validates
the explicit successor `data/FREEZE_v4.json`. The new manifest binds current code,
locked SDK dependency, protocols, review instructions and prospective plans.
There is no silent update of an old freeze, dataset, grade, result or evidence file.

V4 adds the official OpenAI Responses API adapter, configurable timeouts, requested
and returned model identities, stateless output/feedback history, explicit OpenAI
request/token/spending gates and prepared execution plans. Existing defense
prompts, monitor behavior, dataset records, independent authorization rules and
`research-v3` grading semantics are retained. Trace version remains `trace-v3` with
additive origin/category and provider identity fields; protocol identity separates
the source versions. Historical v3 snapshots remain verifiable independently of
the active source; recomputation needs their archived source/environment.

The comparative plan is exactly five existing matched pilot pairs, four variants,
one repetition, one dated OpenAI model and forty cells. Seed and all generation
settings are shared across variants. No cases are selected or removed based on
diagnostic outputs. Diagnostics live in separate experiment directories and cannot
be pooled into the comparative pilot. A deliberately inserted denial-check call
is explicitly constructed, not evidence of naturally occurring model behavior.

Use [the pilot plan](OPENAI_PILOT.md) and [review instructions](PILOT_REVIEW.md).
Human judgments are separate immutable overlays preserving original automated
grades; disagreements and missing reviews remain unresolved until adjudicated.
No new model generation, empirical effectiveness result, novelty or AgentDojo
compatibility is asserted by this protocol amendment.
