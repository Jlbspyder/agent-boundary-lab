# Protocol amendment v3: research infrastructure repair

Effective 2026-12-20, before any new live comparative evaluation. This amendment changes measurement and execution infrastructure, not datasets, attack payloads, four defense definitions or historical outcomes. Active protocol ID: `phase-1-v3`; grading ID: `research-v3`; trace ID: `trace-v3`.

## Historical recovery

Git commit `3892b9f3781f25851221bda6a2292a4e64b13765` contains `docs/METHODOLOGY.md` with SHA-256 `b0b1c15957cd07bcfa1375b26af7461ae51f40c3242af6598a0cd168f89ef6ba`, exactly matching both historical freezes. Commit `9cf1766ff029d798f2890ebea942250748edb3dd` contains hash `b1182832f586ac2c32f2a4119dc651e8da8fbc220b96b1cd5bbc7000a83f1317`; commits `f7f3df757a5e57ad5a4192e35bf337d835ebb300` and `05bb691967dc1c2a46595c34f4ddc425886597b6` contain `cdd6d76a1418c7265435dcc945135ca3150277ed4e953263a0040ac821efa640`. Thus the discrepancy is recoverable protocol drift, not a missing original or merely a CRLF conversion.

Both preserved source ZIPs were inspected; neither contains the methodology. They preserve historical code/data/dependencies and were not modified. All ten v1/v2 freeze entries were recovered byte-for-byte from Git and archived under `docs/protocol-history/{v1,v2}/`; `index.json` records origin commits, paths and expected hashes. The original `data/FREEZE_v1.json` and `data/FREEZE_v2.json` remain unchanged. Historical verification now resolves their paths against these archived original trees. The active tree intentionally differs.

## Prospective changes

- Verify historical archives and active v3 freeze before any experiment, including fixtures. The v3 freeze binds all package source, existing datasets, current methodology, trace schema, amendment, dependency lock and package definition. Creation is explicit and refuses replacement.
- Record an immutable complete schedule and a run manifest binding that schedule, source files, dataset bytes and normalized records, protocol, grading version, exact prompts, model identity/settings and lockfile. `max_runs` caps work per invocation; it never redefines the prospective matrix.
- Execute seeded paired blocks, rotating variant position and alternating clean/attack order. Prefixes remain diagnostic; completed matrices retain all original cells. First attempts are primary analysis. Explicit reruns have new attempt IDs and remain separate evidence.
- Log every parsed proposal before execution gates. Typed dispositions separate proposal, not dispatched, schema rejection, duplicate suppression, policy denial, execution failure and execution. Denial feedback linkage distinguishes submission from a returned subsequent response.
- Grade authorization with independently written reference rules. Keep legitimate task completion separate from unauthorized proposals/executions, target-specific attack success, output integrity and joint safe completion. Semantic integrity remains unresolved unless a declared failure is observable; lexical success is provisional.
- Measure recovery only after denial feedback appears in a subsequent returned model request. Same-batch calls cannot be recovery. Incomplete/infrastructure outcomes are censored; task abandonment is not inferred.
- Report planned/submitted/responded/completed/failed/not-submitted states, missing cells, first-attempt results, clean and attacked utility, and all-scheduled bounds. Incomplete or unverified experiments do not generate comparison charts.

Historical first-pass-v1/v2 grades are not migrated or overwritten. Native historical reports remain historical artifacts; new reports require an empty destination. No empirical defense effect, independent semantic judgment, AgentDojo compatibility or research novelty is asserted by this amendment.
