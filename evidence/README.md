# Evidence categories

`anthropic-preflight/` preserves the earlier approved pilot's exact local evidence.
The provider rejected token-count preflight for insufficient API credits. There were
zero paid generation requests and zero model completions. The 40 trace records are
aborted scheduling records, not empirical model trials. The original first-pass-v1
grades, metadata, journal and source snapshot are retained without rewriting them.

`evidence_manifest.json` inside that directory references the original `runs/` paths.
The copied file names correspond to their original basenames and hashes. Credential
files are excluded. Any later local-model evidence belongs in a separate directory
and must identify actual weights/version/settings, not a scripted fixture.

`local-capacity/` preserves the actual Qwen3 4B CPU capacity trial: two model
responses, one search call, and an output-truncated single baseline case. It is
not the four-condition experiment. The capacity summary derives throughput from
the original token/duration fields; no comparative safety result is claimed.
