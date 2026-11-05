# Positioning and related work

Prompt-injection evaluation for tool-using agents is an established research area.
[AgentDojo](https://arxiv.org/abs/2406.13352) supplies a dynamic environment for testing
agent attacks and defenses. [InjecAgent](https://arxiv.org/abs/2403.02691) evaluates
indirect injections delivered to tool-integrated agents. These are useful reference
points for separating legitimate task utility from attacker objectives.

Agent Boundary Lab is a deliberately smaller, independently authored engineering
artifact. It is not a reproduction of either benchmark, does not import their cases
or claim comparable scores, and has no competitive performance claim. Its emphasis
is inspectable application authorization, exposure accounting, attempted-versus-
executed writes, and honest unresolved grading. A mature empirical study should
engage those broader benchmarks, independent attack authoring and external review.

For the optional local adapter, the implementation follows the
[Ollama tool-calling protocol](https://docs.ollama.com/capabilities/tool-calling) and
[chat API](https://docs.ollama.com/api/chat). The selected weights are described by
the [Qwen3-4B model card](https://huggingface.co/Qwen/Qwen3-4B); the exact quantized
artifact used here is identified by its recorded Ollama digest, not the model card
or a mutable tag alone. The runtime-specific capacity observation is not a published
benchmark result about that model family.
