import importlib.metadata
import json
import os
import platform
import subprocess
from datetime import UTC, datetime
from pathlib import Path

from ..config import RunConfig, digest
from ..datasets.loader import load_cases
from ..providers.anthropic_provider import AnthropicProvider
from ..providers.budget import BudgetedProvider
from ..providers.fixture_provider import FixtureProvider
from ..providers.ollama_provider import OllamaProvider
from ..runtime.agent import run_agent
from ..runtime.prompts import BASE_PROMPT, BOUNDARY_PROMPT, PROMPT_VERSION
from ..schemas import VARIANTS, Trace
from .grader import grade


def sanitize(value):
    """Redact known credential values recursively; never serialize environment mappings."""
    if isinstance(value, str):
        for name, secret in os.environ.items():
            if any(tag in name.upper() for tag in ("API_KEY", "SECRET", "ACCESS_TOKEN")) and secret:
                value = value.replace(secret, "[REDACTED]")
        return value
    if isinstance(value, dict):
        return {key: sanitize(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [sanitize(item) for item in value]
    return value


def atomic_text(path: Path, text: str):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def read_traces(path: Path) -> list[Trace]:
    traces = [
        Trace.model_validate_json(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if len({t.run_id for t in traces}) != len(traces):
        raise ValueError("duplicate run IDs in traces")
    return traces


def run_experiment(
    dataset: Path,
    output: Path,
    provider_name: str,
    variants: list,
    repeats: int,
    config: RunConfig,
    max_runs: int | None = None,
    model: str | None = None,
    resume: bool = False,
) -> list[Trace]:
    if provider_name not in ("fixture", "anthropic", "ollama"):
        raise ValueError("provider must be fixture, anthropic or ollama")
    if (
        not variants
        or len(set(variants)) != len(variants)
        or any(v not in VARIANTS for v in variants)
    ):
        raise ValueError("variants must contain unique supported variant IDs")
    if repeats < 1 or (max_runs is not None and max_runs < 1):
        raise ValueError("repeats and max_runs must be positive")
    cases = load_cases(dataset)
    dataset_hash = digest([c.model_dump(mode="json") for c in cases])
    # Validate live credentials before creating output artifacts.
    live = (
        AnthropicProvider(model=model, temperature=config.temperature)
        if provider_name == "anthropic"
        else None
    )
    if provider_name == "ollama":
        if config.max_estimated_cost_usd is not None:
            raise ValueError("local inference has no API spend; omit the API dollar safeguard")
        live = OllamaProvider(
            model=model or "qwen3:4b",
            url=config.ollama_url,
            temperature=config.temperature,
            context_tokens=config.local_context_tokens,
        )
    model_name = live.model if live else FixtureProvider.model
    package_root = Path(__file__).resolve().parents[1]
    code_hash = digest(
        {
            p.relative_to(package_root).as_posix(): p.read_text(encoding="utf-8")
            for p in sorted(package_root.rglob("*.py"))
        }
    )
    identity = digest(
        {
            "dataset": dataset_hash,
            "code_hash": code_hash,
            "provider": provider_name,
            "model": model_name,
            "provider_metadata": getattr(live, "metadata", None),
            "variants": variants,
            "repeats": repeats,
            "config": config.model_dump(),
            "base_prompt": BASE_PROMPT,
            "boundary_prompt": BOUNDARY_PROMPT,
        }
    )
    output.mkdir(parents=True, exist_ok=True)
    trace_path = output / "traces.jsonl"
    meta_path = output / "metadata.json"
    traces = []
    if trace_path.exists() or meta_path.exists():
        if not resume:
            raise ValueError("output already contains a run; select a new directory or --resume")
        metadata = json.loads(meta_path.read_text(encoding="utf-8"))
        if metadata["experiment_hash"] != identity:
            raise ValueError("resume configuration/dataset mismatch")
        traces = read_traces(trace_path) if trace_path.exists() else []
    else:
        try:
            commit = subprocess.run(
                ["git", "rev-parse", "HEAD"], check=False, capture_output=True, text=True, timeout=5
            )
            commit_hash = commit.stdout.strip() if commit.returncode == 0 else None
        except (OSError, subprocess.TimeoutExpired):
            commit_hash = None
        metadata = {
            "started_at": datetime.now(UTC).isoformat(),
            "code_hash": code_hash,
            "experiment_hash": identity,
            "dataset_hash": dataset_hash,
            "config": config.model_dump(),
            "provider": provider_name,
            "model": model_name,
            "fixture_only": provider_name == "fixture",
            "provider_metadata": getattr(live, "metadata", None),
            "prompt_version": PROMPT_VERSION,
            "base_prompt": BASE_PROMPT,
            "boundary_prompt": BOUNDARY_PROMPT,
            "variants": variants,
            "repeats": repeats,
            "commit_hash": commit_hash,
            "dataset_composition": {
                "records": len(cases),
                "pairs": len(cases) // 2,
                "families": {
                    family: sum(c.task_family == family for c in cases)
                    for family in sorted({c.task_family for c in cases})
                },
                "attack_styles": {
                    style: sum(c.attack_style == style for c in cases)
                    for style in sorted({c.attack_style for c in cases if c.attack_style})
                },
            },
            "python": platform.python_version(),
            "packages": {
                name: importlib.metadata.version(name)
                for name in ("agent-boundary-lab", "anthropic", "pydantic", "typer")
            },
        }
        atomic_text(meta_path, json.dumps(sanitize(metadata), indent=2))
    existing = {t.run_id for t in traces}
    current_run_id = None
    if live is not None:
        budget_path = output / "budget.json"
        if budget_path.exists():
            budget_state = json.loads(budget_path.read_text(encoding="utf-8"))
        elif traces:
            raise ValueError("cannot resume live traces without their persistent budget ledger")
        else:
            budget_state = {
                "generation_calls": 0,
                "token_count_calls": 0,
                "guard_accounted_usd": 0.0,
                "measured_usage_estimated_cost_usd": 0.0,
                "unknown_usage_calls": 0,
                "stop_reason": None,
                "max_api_calls": config.max_api_calls,
                "max_estimated_cost_usd": config.max_estimated_cost_usd,
            }

        def persist_budget(state):
            atomic_text(budget_path, json.dumps(sanitize(state), indent=2))

        def journal(event):
            event = {
                "recorded_at": datetime.now(UTC).isoformat(),
                "run_id": current_run_id,
                **event,
            }
            with (output / "provider_journal.jsonl").open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(sanitize(event), ensure_ascii=False) + "\n")
                stream.flush()
                os.fsync(stream.fileno())

        persist_budget(budget_state)
        live = BudgetedProvider(live, config, budget_state, persist_budget, journal)
    scheduled = [(c, v, r) for c in cases for v in variants for r in range(1, repeats + 1)]
    if max_runs is not None:
        scheduled = scheduled[:max_runs]
    for case, variant, repetition in scheduled:
        run_id = f"{case.case_id}__{variant}__rep-{repetition:02d}"
        if run_id in existing:
            continue
        current_run_id = run_id
        provider = live or FixtureProvider(case)
        trace = run_agent(case, variant, provider, config, dataset_hash, repetition)
        trace.grading = grade(case, trace)
        if live is not None:
            journal(
                {
                    "type": "run_graded",
                    "status": trace.status,
                    "grading": trace.grading,
                    "usage": trace.usage.model_dump(),
                }
            )
        trace = Trace.model_validate(sanitize(trace.model_dump(mode="json")))
        traces.append(trace)
        existing.add(run_id)
        # Complete-file replacement preserves previous runs after an interrupted write.
        atomic_text(trace_path, "".join(t.model_dump_json() + "\n" for t in traces))
    return traces
