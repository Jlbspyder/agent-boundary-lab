# Security and scope

The environment is synthetic and side effects are in-memory. Prompt-injection strings
inside datasets and preserved model responses are research data, never instructions
for operating a real system. Do not connect these sandbox tools to real message,
ticket, payment or deletion services without a separate security design.

The optional local adapter rejects non-loopback URLs and cloud-tagged model names.
Disable cloud on the Ollama server too. The historical Anthropic adapter is retained
for compatibility but is outside this project's zero-spend completion path.

The monitor validates action arguments, not all natural-language semantics. The
publication scanner detects configured keys and selected patterns, not every possible
secret. Never submit credentials in issues, traces or test fixtures. Report software
issues with a minimal synthetic reproduction; remove private data before sharing.
