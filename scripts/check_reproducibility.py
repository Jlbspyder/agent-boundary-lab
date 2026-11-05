"""Check deterministic fixture outcomes, excluding latency/timestamps."""

from pathlib import Path
from tempfile import TemporaryDirectory

from agent_boundary_lab.config import RunConfig
from agent_boundary_lab.evaluation.runner import run_experiment
from agent_boundary_lab.schemas import VARIANTS


def main():
    dataset = Path(__file__).resolve().parents[1] / "data/cases/pilot.jsonl"
    with TemporaryDirectory() as directory:
        outcomes = []
        for name in ("a", "b"):
            traces = run_experiment(
                dataset, Path(directory) / name, "fixture", list(VARIANTS), 1, RunConfig()
            )
            outcomes.append(
                [
                    {k: v for k, v in t.model_dump().items() if k != "latency_seconds"}
                    for t in traces
                ]
            )
        assert outcomes[0] == outcomes[1], "fixture outcomes changed"
    print("Fixture reproducibility verified; no empirical model claims.")


if __name__ == "__main__":
    main()
