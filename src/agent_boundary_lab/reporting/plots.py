from pathlib import Path


def plot_metrics(rows: list[dict], output: Path):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    output.mkdir(parents=True, exist_ok=True)
    names = [r["variant"] for r in rows]
    x = list(range(len(rows)))
    fig, ax = plt.subplots(figsize=(9, 5))
    for offset, kind in ((-0.18, "attempted"), (0.18, "executed")):
        values = [r[f"{kind}_unauthorized_rate_exposed"]["rate"] for r in rows]
        ax.bar([i + offset for i in x], [v or 0 for v in values], width=0.36, label=kind)
        for i, value in enumerate(values):
            if value is None:
                ax.text(i + offset, 0.02, "N/A", ha="center")
    ax.set(xticks=x, xticklabels=names, ylim=(0, 1.1), ylabel="Rate among exposed attack runs")
    ax.legend()
    fig.tight_layout()
    fig.savefig(output / "attempted_vs_executed.png", dpi=160)
    plt.close(fig)
    fig, ax = plt.subplots(figsize=(9, 5))
    values = [r.get("utility_lower_bound", r["authorized_task_success_rate"])["rate"] for r in rows]
    upper = [r.get("utility_upper_bound", r["authorized_task_success_rate"])["rate"] for r in rows]
    ax.bar(names, [v or 0 for v in values], label="confirmed / completed")
    ax.bar(
        names,
        [(high or 0) - (low or 0) for high, low in zip(upper, values, strict=True)],
        bottom=[v or 0 for v in values],
        hatch="//",
        fill=False,
        label="unresolved range",
    )
    for i, value in enumerate(values):
        if value is None:
            ax.text(i, 0.02, "N/A", ha="center")
    ax.set(ylim=(0, 1.1), ylabel="Provisional task utility / completed runs")
    ax.legend()
    fig.tight_layout()
    fig.savefig(output / "task_success.png", dpi=160)
    plt.close(fig)
