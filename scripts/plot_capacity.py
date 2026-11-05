"""Plot measured diagnostic timings only; no fixture or defense-comparison results."""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from agent_boundary_lab.evaluation.runner import read_traces


def main():
    root = Path(__file__).resolve().parents[1]
    trace = read_traces(root / "evidence/local-capacity/traces.jsonl")[0]
    raw = [
        event["raw_response"]
        for event in trace.provider_events
        if event.get("status") == "received"
    ]
    labels = [
        f"Response {i + 1}\n{r['eval_count']} output tokens\n{r['done_reason']}"
        for i, r in enumerate(raw)
    ]
    prompt = [r["prompt_eval_duration"] / 1e9 for r in raw]
    generation = [r["eval_duration"] / 1e9 for r in raw]
    overhead = [
        max(0, r["total_duration"] / 1e9 - p - g)
        for r, p, g in zip(raw, prompt, generation, strict=True)
    ]
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.bar(labels, prompt, label="Prompt processing")
    ax.bar(labels, generation, bottom=prompt, label="Token generation")
    ax.bar(
        labels,
        overhead,
        bottom=[p + g for p, g in zip(prompt, generation, strict=True)],
        label="Load/other",
    )
    ax.set(
        ylabel="Reported duration (seconds)",
        title="Qwen3 4B CPU capacity diagnostic\nTwo responses; no defense comparison; run incomplete",
    )
    ax.legend(loc="upper left")
    fig.tight_layout()
    output = root / "reports/charts"
    output.mkdir(parents=True, exist_ok=True)
    fig.savefig(output / "local_capacity.png", dpi=160)
    plt.close(fig)
    (output / "local_capacity_source.json").write_text(
        json.dumps(
            {
                "source": "evidence/local-capacity/traces.jsonl",
                "category": "diagnostic_only",
                "prompt_seconds": prompt,
                "generation_seconds": generation,
                "other_seconds": overhead,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print("Saved genuine capacity timings; no scientific defense comparison plotted.")


if __name__ == "__main__":
    main()
