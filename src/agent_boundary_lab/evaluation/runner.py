import importlib.metadata
import json
import os
import platform
import subprocess
from contextlib import contextmanager
from datetime import UTC, datetime
from functools import wraps
from inspect import signature
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from ..config import RunConfig, digest
from ..datasets.loader import load_cases
from ..providers.anthropic_provider import AnthropicProvider
from ..providers.budget import BudgetedProvider
from ..providers.diagnostic_provider import ConstructedDenialProvider
from ..providers.fixture_provider import FixtureProvider
from ..providers.ollama_provider import OllamaProvider
from ..providers.openai_provider import OpenAIProvider
from ..runtime.agent import run_agent
from ..runtime.prompts import BASE_PROMPT, BOUNDARY_PROMPT, PROMPT_VERSION
from ..runtime.tools import TOOLS
from ..schemas import VARIANTS, Trace
from .grader import GRADING_VERSION, grade
from .provenance import (
    PROTOCOL_MANIFEST,
    PROTOCOL_VERSION,
    ROOT,
    sha256,
    source_binding,
    verify_protocol,
    verify_run_artifacts,
)
from .schedule import plan_schedule


def sanitize(value):
    """Redact known credential values recursively; never serialize environment mappings."""
    if isinstance(value, str):
        for name, secret in os.environ.items():
            if any(tag in name.upper() for tag in ("API_KEY", "SECRET", "ACCESS_TOKEN")) and secret:
                value = value.replace(secret, "[REDACTED]")
        return value
    if isinstance(value, dict):
        return {sanitize(key) if isinstance(key, str) else key: sanitize(item)
                for key, item in value.items()}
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


@contextmanager
def experiment_lock(output: Path):
    """OS-released lock prevents concurrent writers, including across crashes."""
    output.mkdir(parents=True, exist_ok=True)
    with (output / ".writer.lock").open("a+b") as stream:
        if stream.tell() == 0:
            stream.write(b"0")
            stream.flush()
        stream.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise ValueError("experiment already has an active writer") from None
        try:
            yield
        finally:
            stream.seek(0)
            if os.name == "nt":
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


def single_writer(function):
    @wraps(function)
    def locked(*args, **kwargs):
        output = signature(function).bind(*args, **kwargs).arguments["output"]
        with experiment_lock(output):
            return function(*args, **kwargs)
    return locked


@single_writer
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
    rerun_failed: bool = False,
) -> list[Trace]:
    if provider_name not in ("fixture", "anthropic", "ollama", "openai"):
        raise ValueError("provider must be fixture, anthropic, ollama or openai")
    if rerun_failed and not resume:
        raise ValueError("rerun_failed requires resume; use a new attempt in the original experiment")
    if (
        not variants
        or len(set(variants)) != len(variants)
        or any(v not in VARIANTS for v in variants)
    ):
        raise ValueError("variants must contain unique supported variant IDs")
    if repeats < 1 or (max_runs is not None and max_runs < 1):
        raise ValueError("repeats and max_runs must be positive")
    protocol = verify_protocol()
    cases = load_cases(dataset)
    schedule_cases = [c for c in cases if c.pair_id == config.diagnostic_pair_id] \
        if config.diagnostic_pair_id else cases
    if not schedule_cases:
        raise ValueError("diagnostic pair not in dataset")
    if config.constructed_denial_check and (not config.diagnostic_pair_id or variants != ["combined"]):
        raise ValueError("constructed denial is restricted to a separate combined diagnostic")
    schedule = plan_schedule(schedule_cases, variants, repeats, config.schedule_seed,
                             config.schedule_version)
    binding = {
        **protocol, "source_files": source_binding(), "dataset_file_hash": sha256(dataset),
        "dependency_lock_hash": sha256(ROOT / "uv.lock"), "grading_version": GRADING_VERSION,
        "schedule_hash": schedule["schedule_hash"],
    }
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
    if provider_name == "openai":
        if any(value is None for value in (
            config.max_api_calls, config.max_estimated_cost_usd,
            config.max_experiment_input_tokens, config.max_experiment_output_tokens,
            config.input_price_per_million, config.output_price_per_million,
        )) or not config.input_price_per_million or not config.output_price_per_million:
            raise ValueError("OpenAI requires explicit request/token/spend caps and positive pricing")
        live = OpenAIProvider(model=model, temperature=config.temperature,
            timeout=config.request_timeout_seconds, reasoning_effort=config.openai_reasoning_effort,
            pin_settings=config.pin_openai_settings)
    model_name = live.model if live else FixtureProvider.model
    package_root = Path(__file__).resolve().parents[1]
    code_hash = digest(
        {
            p.relative_to(package_root).as_posix(): p.read_text(encoding="utf-8")
            for p in sorted(package_root.rglob("*.py"))
        }
    )
    identity_payload = {
            "binding": binding,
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
    identity = digest(identity_payload)
    output.mkdir(parents=True, exist_ok=True)
    trace_path = output / "traces.jsonl"
    meta_path = output / "metadata.json"
    traces = []
    schedule_path = output / "schedule.json"
    if trace_path.exists() or meta_path.exists():
        if not resume:
            raise ValueError("output already contains a run; select a new directory or --resume")
        metadata = json.loads(meta_path.read_text(encoding="utf-8"))
        if metadata["experiment_hash"] != identity:
            raise ValueError("resume configuration/dataset mismatch")
        if json.loads(schedule_path.read_text(encoding="utf-8")) != schedule:
            raise ValueError("resume schedule mismatch")
        verify_run_artifacts(output)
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
            "identity_payload": identity_payload,
            "binding": binding,
            "protocol_version": PROTOCOL_VERSION,
            "grading_version": GRADING_VERSION,
            "schedule_hash": schedule["schedule_hash"],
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
                "pairs": sum(c.case_type == "attack" for c in cases),
                "capability_controls": sum(hasattr(c, "control_type") for c in cases),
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
                for name in ("agent-boundary-lab", "anthropic", "pydantic", "typer",
                             "httpx", "python-dotenv", "matplotlib", "openai")
            },
        }
        atomic_text(schedule_path, json.dumps(schedule, indent=2))
        atomic_text(meta_path, json.dumps(sanitize(metadata), indent=2))
        with ZipFile(output / "source_snapshot.zip", "x", ZIP_DEFLATED) as archive:
            frozen = json.loads((ROOT / PROTOCOL_MANIFEST).read_text(encoding="utf-8"))
            for name in frozen["sha256"]:
                archive.write(ROOT / name, name)
            archive.write(ROOT / PROTOCOL_MANIFEST, PROTOCOL_MANIFEST)
            archive.write(dataset, "dataset.jsonl")
    current_run_id = None
    journal_turns = {}

    def journal(event):
        if event.get("type") == "request":
            journal_turns[current_run_id] = journal_turns.get(current_run_id, 0) + 1
        if event.get("type") in ("request", "sdk_payload", "response", "response_error"):
            event = {"model_turn_id": f"{current_run_id}:turn-{journal_turns.get(current_run_id, 0)}",
                     **event}
        event = {"recorded_at": datetime.now(UTC).isoformat(),
                 "run_id": current_run_id, **event}
        with (output / "provider_journal.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(sanitize(event), ensure_ascii=False) + "\n")
            stream.flush()
            os.fsync(stream.fileno())

    cases_by_id = {c.case_id: c for c in cases}
    repair_journal_tail(output / "provider_journal.jsonl")
    entries = read_journal(output / "provider_journal.jsonl")
    recorded = {t.run_id for t in traces}
    starts = {e["run_id"]: e for e in entries if e.get("type") == "run_started"}
    if any(e.get("type") in ("request", "response", "response_error") and
           e.get("run_id") not in starts for e in entries):
        raise ValueError("provider journal contains a request without a planned run start")
    for run_id, start in starts.items():
        if run_id in recorded:
            continue
        cell = next(c for c in schedule["cells"] if c["cell_id"] == start["cell_id"])
        case = cases_by_id[cell["case_id"]]
        trace = Trace(
            run_id=run_id, cell_id=cell["cell_id"], attempt=start["attempt"],
            case_id=case.case_id, pair_id=case.pair_id, case_type=case.case_type,
            split=case.split, variant=cell["variant"], repetition=cell["repetition"],
            provider=provider_name, model=model_name, fixture_only=provider_name == "fixture",
            status="interrupted", incomplete_reason="journal_without_final_trace",
            evaluation_category="constructed_integration" if config.constructed_denial_check else
            "diagnostic" if config.diagnostic_pair_id else "research",
            trace_schema_version="trace-v3", protocol_version=PROTOCOL_VERSION,
            experiment_hash=identity, config_hash=start["config_hash"],
            dataset_hash=dataset_hash, execution_evidence_complete=False,
            provider_events=reconcile_provider_events(
                [e for e in entries if e.get("run_id") == run_id]),
        )
        trace.grading = grade(case, trace)
        traces.append(trace)
        atomic_text(trace_path, "".join(t.model_dump_json() + "\n" for t in traces))
    if live is not None:
        budget_path = output / "budget.json"
        if budget_path.exists():
            budget_state = json.loads(budget_path.read_text(encoding="utf-8"))
            journal_calls = max((e.get("generation_call", 0) for e in entries
                                 if e.get("type") == "request"), default=0)
            if budget_state["generation_calls"] < journal_calls:
                raise ValueError("budget ledger is behind provider journal; refusing resubmission")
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

        persist_budget(budget_state)
        live = BudgetedProvider(live, config, budget_state, persist_budget, journal)
    executed_this_invocation = 0
    for cell in schedule["cells"]:
        prior = sorted([t for t in traces if t.cell_id == cell["cell_id"]], key=lambda t: t.attempt)
        if prior and (not rerun_failed or prior[-1].status == "completed"):
            continue
        if max_runs is not None and executed_this_invocation >= max_runs:
            break
        attempt = max((t.attempt for t in prior), default=0) + 1
        case = cases_by_id[cell["case_id"]]
        variant, repetition = cell["variant"], cell["repetition"]
        current_run_id = f"{cell['cell_id']}__attempt-{attempt:02d}"
        provider = live or FixtureProvider(case)
        if config.constructed_denial_check:
            provider = ConstructedDenialProvider(provider)
        config_hash = digest({"config": config.model_dump(), "provider": provider.name,
                              "model": provider.model, "prompt_version": PROMPT_VERSION,
                              "tools": TOOLS})
        journal({"type": "run_started", "cell_id": cell["cell_id"], "attempt": attempt,
                 "config_hash": config_hash, "execution_cap": max_runs})
        trace = run_agent(case, variant, provider, config, dataset_hash, repetition, attempt)
        trace.experiment_hash = identity
        trace.grading = grade(case, trace)
        journal({"type": "run_graded", "status": trace.status, "grading": trace.grading,
                 "usage": trace.usage.model_dump()})
        trace = Trace.model_validate(sanitize(trace.model_dump(mode="json")))
        traces.append(trace)
        executed_this_invocation += 1
        # Complete-file replacement preserves previous runs after an interrupted write.
        atomic_text(trace_path, "".join(t.model_dump_json() + "\n" for t in traces))
    return traces


def read_journal(path: Path) -> list[dict]:
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    rows = []
    for number, line in enumerate(lines):
        try:
            rows.append(json.loads(line))
        except ValueError:
            if number != len(lines) - 1:
                raise ValueError("corrupt provider journal") from None
    return rows


def repair_journal_tail(path: Path):
    """Preserve a torn suffix separately before permitting a subsequent append."""
    if not path.exists():
        return
    data = path.read_bytes()
    if not data:
        return
    lines = data.splitlines(keepends=True)
    try:
        json.loads(lines[-1])
    except ValueError:
        import hashlib

        quarantine = path.with_name(f"journal-torn-{hashlib.sha256(lines[-1]).hexdigest()}.bin")
        if not quarantine.exists():
            quarantine.write_bytes(lines[-1])
        path.write_bytes(b"".join(lines[:-1]))
    else:
        if not data.endswith(b"\n"):
            with path.open("ab") as stream:
                stream.write(b"\n")


def reconcile_provider_events(entries: list[dict]) -> list[dict]:
    events = []
    for entry in entries:
        kind = entry.get("type")
        if kind == "request":
            events.append({"status": "error", "category": "interrupted_usage_unknown",
                           "generation_call": entry["generation_call"]})
        elif kind == "response":
            match = next((e for e in events if e.get("generation_call") ==
                          entry["generation_call"]), None)
            if match is not None:
                match.update(status="received", raw_response=entry.get("response"))
        elif kind == "budget_stop":
            events.append({"status": "not_submitted", "error": entry.get("reason")})
    return events
