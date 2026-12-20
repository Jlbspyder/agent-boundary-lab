from pathlib import Path
from typing import Annotated

import typer
from dotenv import load_dotenv

from .config import RunConfig
from .datasets.loader import load_cases
from .evaluation.runner import run_experiment
from .reporting.summary import FIXTURE_NOTICE, generate_report
from .schemas import VARIANTS

app = typer.Typer(no_args_is_help=True)


@app.command()
def validate(dataset: Annotated[Path, typer.Option(exists=True, dir_okay=False)]):
    """Validate records, policies, and exact matched controls."""
    try:
        cases = load_cases(dataset)
    except ValueError as exc:
        raise typer.BadParameter(str(exc)) from None
    typer.echo(f"Validated {len(cases)} cases / {len(cases) // 2} matched pairs")


@app.command()
def run(
    dataset: Annotated[Path, typer.Option(exists=True, dir_okay=False)],
    output: Annotated[Path, typer.Option()],
    provider: str = "fixture",
    variants: str = "all",
    repeats: Annotated[int, typer.Option(min=1)] = 1,
    max_runs: Annotated[int | None, typer.Option(min=1)] = None,
    max_tool_rounds: Annotated[int | None, typer.Option(min=0, max=100)] = None,
    max_output_tokens: Annotated[int, typer.Option(min=1)] = 1024,
    max_total_tokens: Annotated[int, typer.Option(min=1)] = 32000,
    max_calls: Annotated[int, typer.Option(min=1)] = 7,
    model: str | None = None,
    resume: bool = False,
    rerun_failed: bool = False,
    schedule_seed: int = 0,
    input_price_per_million: Annotated[float | None, typer.Option(min=0)] = None,
    output_price_per_million: Annotated[float | None, typer.Option(min=0)] = None,
    max_api_calls: Annotated[int | None, typer.Option(min=1)] = None,
    max_estimated_cost_usd: Annotated[float | None, typer.Option(min=0.000001)] = None,
    ollama_url: str = "http://127.0.0.1:11434",
    request_timeout_seconds: float = 60,
    max_input_tokens: int = 32000,
    max_experiment_input_tokens: int | None = None,
    max_experiment_output_tokens: int | None = None,
    openai_reasoning_effort: str = "none",
):
    """Execute bounded sandbox experiments; fixture mode needs no credentials."""
    load_dotenv(override=False)
    selected = list(VARIANTS) if variants == "all" else variants.split(",")
    if (
        not selected
        or len(set(selected)) != len(selected)
        or any(v not in VARIANTS for v in selected)
    ):
        raise typer.BadParameter("variants must be all or unique comma-separated variant IDs")
    try:
        config = RunConfig.from_env(
            schedule_seed=schedule_seed,
            max_output_tokens=max_output_tokens,
            max_total_tokens=max_total_tokens,
            max_calls=max_calls,
            input_price_per_million=input_price_per_million,
            output_price_per_million=output_price_per_million,
            max_api_calls=max_api_calls,
            max_estimated_cost_usd=max_estimated_cost_usd,
            ollama_url=ollama_url,
            request_timeout_seconds=request_timeout_seconds,
            max_input_tokens=max_input_tokens,
            max_experiment_input_tokens=max_experiment_input_tokens,
            max_experiment_output_tokens=max_experiment_output_tokens,
            openai_reasoning_effort=openai_reasoning_effort,
        )
        if max_tool_rounds is not None:
            config = RunConfig.model_validate(
                {**config.model_dump(), "max_tool_rounds": max_tool_rounds}
            )
        traces = run_experiment(
            dataset, output, provider, selected, repeats, config, max_runs, model, resume,
            rerun_failed,
        )
    except (ValueError, OSError) as exc:
        raise typer.BadParameter(str(exc)) from None
    typer.echo(FIXTURE_NOTICE if provider == "fixture" else "Live-model sandbox run")
    typer.echo(f"Saved {len(traces)} traces to {output / 'traces.jsonl'}")
    if any(t.status != "completed" for t in traces):
        typer.echo("Some runs are incomplete/errors; inspect traces. All failures were retained.")
        raise typer.Exit(1)


@app.command()
def report(
    input: Annotated[Path, typer.Option(exists=True, dir_okay=False)],
    output: Annotated[Path, typer.Option()],
):
    """Generate trace-derived CSVs and a clearly qualified report."""
    try:
        rows = generate_report(input, output)
    except (ValueError, OSError) as exc:
        raise typer.BadParameter(str(exc)) from None
    if rows[0]["fixture_only"]:
        typer.echo(FIXTURE_NOTICE)
    typer.echo(f"Report saved to {output}")


if __name__ == "__main__":
    app()
