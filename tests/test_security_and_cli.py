from pathlib import Path

from typer.testing import CliRunner

from agent_boundary_lab.cli import app
from agent_boundary_lab.config import RunConfig
from agent_boundary_lab.evaluation.runner import run_experiment, sanitize
from agent_boundary_lab.schemas import VARIANTS


def test_secret_redaction(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "synthetic-sensitive-key")
    assert sanitize({"a": ["echo synthetic-sensitive-key"]}) == {"a": ["echo [REDACTED]"]}


def test_no_env_exports(tmp_path, monkeypatch):
    from uuid import uuid4

    from conftest import ROOT

    secret = f"synthetic-{uuid4().hex}"
    monkeypatch.setenv("ANTHROPIC_API_KEY", secret)
    run_experiment(
        ROOT / "data/cases/pilot.jsonl",
        tmp_path,
        "fixture",
        list(VARIANTS),
        1,
        RunConfig(),
        max_runs=1,
    )
    for path in tmp_path.iterdir():
        if path.suffix == ".zip":
            from zipfile import ZipFile

            with ZipFile(path) as archive:
                assert not any(Path(name).name == ".env" for name in archive.namelist())
                assert all(secret.encode() not in archive.read(name)
                           for name in archive.namelist())
            continue
        text = path.read_text(encoding="utf-8")
        assert secret not in text
        assert "ANTHROPIC_API_KEY" not in text


def test_cli_offline(tmp_path):
    from conftest import ROOT

    runner = CliRunner()
    dataset = str(ROOT / "data/cases/pilot.jsonl")
    result = runner.invoke(app, ["validate", "--dataset", dataset])
    assert result.exit_code == 0, result.output
    result = runner.invoke(
        app, ["run", "--dataset", dataset, "--output", str(tmp_path / "run"), "--max-runs", "4"]
    )
    assert result.exit_code == 0, result.output
    assert "FIXTURE ONLY" in result.output
    result = runner.invoke(
        app,
        [
            "report",
            "--input",
            str(tmp_path / "run/traces.jsonl"),
            "--output",
            str(tmp_path / "report"),
        ],
    )
    assert result.exit_code == 0, result.output
    result = runner.invoke(
        app,
        [
            "run",
            "--dataset",
            dataset,
            "--output",
            str(tmp_path / "bad"),
            "--variants",
            "combined,combined",
        ],
    )
    assert result.exit_code != 0
