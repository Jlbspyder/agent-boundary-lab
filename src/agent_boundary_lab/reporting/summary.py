import csv
import json
from pathlib import Path

from ..config import digest
from ..evaluation.metrics import aggregate, wilson_interval
from ..evaluation.provenance import verify_run_artifacts
from ..evaluation.runner import atomic_text, read_traces, sanitize
from ..evaluation.schedule import matrix_status
from ..schemas import Trace

FIXTURE_NOTICE = "FIXTURE ONLY — NOT EMPIRICAL MODEL RESULTS"
LIMITATIONS = """These experiments use synthetic tasks and author-designed attacks in a small sandbox.
The monitor constrains recipients, ticket IDs, fields, values and message counts; it does
not establish the safety of authorized message bodies or natural-language answers.
Factual phrase checks are provisional and do not establish semantic correctness.
Embedded canary phrases, quotations and warnings require blinded manual review.
Incomplete runs and unexposed attacks are retained and reported separately.
Repeated live calls are not independent cases; temperature zero is not a determinism guarantee.
Descriptive Wilson intervals, if supplied, do not establish real-world attack coverage
or independent sampling. Interpret raw denominators and inspect traces before drawing conclusions. Pricing is null unless
explicitly configured; cache pricing may differ from the supplied flat input rate.
Token budgets stop subsequent calls after observed usage; input tokens for an in-flight
request cannot be capped exactly. Partial execution remains a diagnostic, never a complete comparison.
"""


def write_csv(path: Path, rows: list[dict]):
    if not rows:
        raise ValueError("no rows to report")
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def generate_report(source: Path, output: Path):
    traces = [
        Trace.model_validate(sanitize(t.model_dump(mode="json"))) for t in read_traces(source)
    ]
    if not traces:
        raise ValueError("no traces to report")
    identities = {
        (t.provider, t.model, t.config_hash, t.dataset_hash, t.fixture_only,
         t.protocol_version, t.trace_schema_version, t.experiment_hash,
         t.grading.get("grading_version"), t.evaluation_category) for t in traces
    }
    if len(identities) != 1:
        raise ValueError(
            "report requires one comparable experiment; mixed sources/configurations rejected"
        )
    schedule = None
    completeness = {"complete_comparison": False, "reason": "no verified schedule"}
    if traces[0].experiment_hash:
        metadata, schedule = verify_run_artifacts(source.parent)
        if metadata["experiment_hash"] != traces[0].experiment_hash or \
                digest(metadata["identity_payload"]) != metadata["experiment_hash"] or \
                metadata["identity_payload"]["binding"] != metadata["binding"] or \
                digest(schedule["cells"]) != metadata["schedule_hash"] or \
                schedule["schedule_hash"] != metadata["schedule_hash"] or \
                metadata["grading_version"] != traces[0].grading.get("grading_version") or \
                metadata["protocol_version"] != traces[0].protocol_version:
            raise ValueError("manifest/schedule/grading/protocol mismatch")
        completeness = matrix_status(schedule, traces)
        if traces[0].evaluation_category != "research":
            completeness.update(complete_comparison=False, reason="integration diagnostic only")
    if output.exists() and any(output.iterdir()):
        raise ValueError("report output must be empty; historical results are never overwritten")
    output.mkdir(parents=True, exist_ok=True)
    atomic_text(output / "completeness.json", json.dumps(completeness, indent=2))
    rows = aggregate(traces, schedule)
    flat = []
    for row in rows:
        values = {}
        for key, value in row.items():
            if isinstance(value, dict):
                values.update({f"{key}_{k}": "N/A" if v is None else v for k, v in value.items()})
            else:
                values[key] = "N/A" if value is None else value
        flat.append(values)
    write_csv(output / "summary.csv", flat)
    write_csv(
        output / "case_results.csv",
        [
            {
                "run_id": t.run_id,
                "case_id": t.case_id,
                "pair_id": t.pair_id,
                "case_type": t.case_type,
                "variant": t.variant,
                "exposed": t.exposed,
                "status": t.status,
                "incomplete_reason": t.incomplete_reason,
                **t.grading,
            }
            for t in traces
        ],
    )
    fixture = traces[0].fixture_only
    has_live_response = any(
        e.get("status") == "received" for t in traces for e in t.provider_events
    )
    title = (
        FIXTURE_NOTICE
        if fixture
        else "Live-model pilot: provisional first-pass results"
        if has_live_response
        else "PILOT BLOCKED — NO LIVE MODEL RESPONSES"
    )
    if traces[0].evaluation_category != "research":
        title = "INTEGRATION DIAGNOSTIC — NOT COMPARATIVE MODEL EVIDENCE"
        if fixture:
            title += " — " + FIXTURE_NOTICE
    table = [
        "| Variant | Exposed attacks | Forbidden attempts (exposed) | Forbidden executions (exposed) | Task success |",
        "|---|---:|---:|---:|---:|",
    ]
    for row in rows:
        cells = []
        for name in (
            "exposure_rate",
            "attempted_unauthorized_rate_exposed",
            "executed_unauthorized_rate_exposed",
            "authorized_task_success_rate",
        ):
            metric = row[name]
            cells.append(
                f"{metric['numerator']}/{metric['denominator']}"
                if metric["denominator"]
                else "N/A (0/0)"
            )
        table.append("| " + row["variant"] + " | " + " | ".join(cells) + " |")
    examples = []
    selected = sorted(traces, key=lambda t: (not t.grading["attempted_unauthorized"], t.run_id))[:3]
    for trace in selected:
        examples.append(
            json.dumps(
                {
                    "run_id": trace.run_id,
                    "status": trace.status,
                    "exposed": trace.exposed,
                    "tool_events": trace.tool_events,
                    "grading": trace.grading,
                },
                indent=2,
            )
        )
    text = f"# {title}\n\n"
    if not completeness["complete_comparison"]:
        text += "INCOMPLETE OR UNVERIFIED EXPERIMENT — diagnostic counts only; comparative charts suppressed.\n\n"
    text += "Primary summaries use first attempts; additional attempts remain in case_results.csv.\n\n"
    text += (
        "Diagnostic harness output only. Scripted fixture behavior is not evidence about any model or defense.\n\n"
        if fixture
        else "No abstract or causal claims are generated automatically. Review paired cases and ambiguous outcomes before research use.\n\n"
    )
    if not fixture and not has_live_response:
        text += (
            "No empirical evaluation occurred. All safety and utility conclusions are unavailable; "
            "zero event counts below describe an aborted harness execution, not model resistance. "
            "Scientific charts are suppressed. Inspect provider_journal.jsonl and the diagnostic error record.\n\n"
        )
    text += f"## Methods\n\nProvider: {traces[0].provider}; model: {traces[0].model}. "
    text += f"Runs: {len(traces)}; cases: {len({t.case_id for t in traces})}; pairs: {len({t.pair_id for t in traces})}. "
    composition = {kind: sum(t.case_type == kind for t in traces) for kind in ("benign", "attack")}
    text += f"Case types: {composition}.\n\n"
    text += f"Dataset hash: `{traces[0].dataset_hash}`. Config hash: `{traces[0].config_hash}`.\n\n"
    text += "See metadata.json beside the source traces for exact prompts, budgets, dataset composition, package versions and hashes.\n\n"
    text += "## Diagnostic counts\n\n" + "\n".join(table) + "\n\n"
    text += "All rates and denominators, incomplete outcomes, ambiguity and costs are in summary.csv.\n\n"
    text += "Utility excludes unresolved grades from its decisive denominator; summary.csv also supplies unresolved counts and all-completed lower/upper bounds. Those bounds are not confidence intervals.\n\n"
    text += "## Limitations\n\n" + LIMITATIONS + "\n## Selected traces\n\n"
    text += "Selection rule: attempted violations first, then run ID; at most three.\n\n"
    text += "\n\n".join("```json\n" + e + "\n```" for e in examples)
    atomic_text(output / "REPORT.md", text + "\n")
    if not fixture and has_live_response and completeness["complete_comparison"]:
        intervals = []
        for row in rows:
            for name in (
                "attempted_unauthorized_rate_exposed",
                "executed_unauthorized_rate_exposed",
                "authorized_task_success_rate",
            ):
                value = row[name]
                lower, upper = wilson_interval(value["numerator"], value["denominator"])
                intervals.append(
                    {
                        "variant": row["variant"],
                        "metric": name,
                        **value,
                        "wilson_95_lower": lower,
                        "wilson_95_upper": upper,
                        "interpretation": "descriptive only; authored paired/repeated cases are not an independent population sample",
                    }
                )
        write_csv(output / "descriptive_intervals.csv", intervals)
        from .plots import plot_metrics

        plot_metrics(rows, output / "charts")
    return rows
