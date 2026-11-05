# Free local inference with Ollama

The standard test suite never downloads weights, starts a model or contacts a paid
provider. Local inference is optional. It requires free software and a model download,
not an API key or subscription. Download bandwidth, electricity and existing hardware
are not priced by this project.

## Normal installation

Install Ollama using its [official Windows instructions](https://docs.ollama.com/windows).
Then run in PowerShell:

```powershell
$env:OLLAMA_NO_CLOUD = '1'
$env:OLLAMA_HOST = '127.0.0.1:11434'
ollama serve
```

In another terminal:

```powershell
ollama pull qwen3:4b
uv run agent-boundary-lab run --dataset data/cases/pilot.jsonl --provider ollama --model qwen3:4b --variants all --repeats 1 --max-runs 40 --max-calls 4 --max-tool-rounds 3 --max-output-tokens 512 --max-total-tokens 12000 --max-api-calls 160 --output runs/local-pilot
uv run agent-boundary-lab report --input runs/local-pilot/traces.jsonl --output reports/local-pilot
```

If Ollama already runs in the background, use that local instance rather than starting
a second process on the same port. The adapter permits only loopback HTTP endpoints
and rejects cloud-tagged model names. Set `OLLAMA_NO_CLOUD=1` on the server, too.
No credentials are needed by the local adapter. Anthropic code is retained for
backward compatibility but is never invoked by these commands.

## This workstation

Inspection found 31.66 GiB RAM (11.54 GiB free at inspection), Intel i7-1370P (14
cores/20 threads), Intel Iris Xe graphics, and 297.26 GiB free disk. No discrete
NVIDIA GPU or preinstalled Ollama executable was found. CPU inference was selected.
These are point-in-time readings, not sustained capacity guarantees.

The bounded setup trial used official Ollama 0.40.14's standalone Windows archive,
extracting the executable and CPU libraries under `.tools/ollama`. CUDA/Vulkan
libraries were unnecessary and not extracted. Its server binds to port 11435,
stores models in `.tools/ollama-models`, and has cloud disabled. The files are
ignored by Git and are not included in publication artifacts.

To restart this already-downloaded runtime locally:

```powershell
$env:OLLAMA_HOST = '127.0.0.1:11435'
$env:OLLAMA_MODELS = "$PWD\.tools\ollama-models"
$env:OLLAMA_NO_CLOUD = '1'
$env:OLLAMA_NUM_PARALLEL = '1'
.tools/ollama/ollama.exe serve
```

Use `--ollama-url http://127.0.0.1:11435` with the evaluation command. Keep the exact
model digest in metadata: tags can change over time. This adapter sets temperature
zero, thinking false and a 4096-token context. A provider timeout is 120 seconds;
truncation and timeouts remain failed/incomplete runs, not successful defenses.

The main 24-case split is reserved for a future separately documented study.
Do not use it as extra pilot debugging data and then call it a hidden holdout.

## References and limits

[Ollama chat API](https://docs.ollama.com/api/chat),
[tool calling](https://docs.ollama.com/capabilities/tool-calling),
[Qwen3 model listing](https://ollama.com/library/qwen3),
[Qwen3-4B model card](https://huggingface.co/Qwen/Qwen3-4B).
Qwen3-4B is open-weight under its own Apache-2.0 license; project code uses MIT.
A quantized four-billion-parameter model is not a proxy for Claude or frontier models.
