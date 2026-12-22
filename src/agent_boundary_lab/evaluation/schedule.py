"""Seeded paired blocks, persistent attempts, and missing-cell accounting."""

import random

from ..config import digest


def plan_schedule(cases, variants, repeats, seed=0, version="schedule-v1"):
    if version == "balanced-baseline-v1":
        return balanced_baseline(cases, variants, repeats, seed)
    if version != "schedule-v1":
        raise ValueError("unknown schedule version")
    rng = random.Random(seed)
    pairs = sorted({c.pair_id for c in cases})
    rng.shuffle(pairs)
    blocks = [(pair, rep) for rep in range(1, repeats + 1) for pair in pairs]
    by_pair = {pair: sorted([c for c in cases if c.pair_id == pair], key=lambda c: c.case_id)
               for pair in pairs}
    rows = []
    offset = rng.randrange(len(variants))
    for index, (pair, rep) in enumerate(blocks):
        order = list(variants)
        shift = (index + offset) % len(order)
        order = order[shift:] + order[:shift]
        # Alternate clean/attack first, while keeping each pair/variant together.
        for position, variant in enumerate(order):
            members = by_pair[pair][::(-1 if (index + position + seed) % 2 else 1)]
            for case in members:
                cell = f"{case.case_id}__{variant}__rep-{rep:02d}"
                rows.append({"cell_id": cell, "case_id": case.case_id, "pair_id": pair,
                             "case_type": case.case_type, "variant": variant,
                             "repetition": rep, "order": len(rows)})
    return {"schema_version": "schedule-v1", "seed": seed, "cells": rows,
            "schedule_hash": digest(rows)}


def balanced_baseline(cases, variants, repeats, seed):
    """Cyclic positions and alternating within-pair order, with frozen legacy path."""
    if list(variants) != ["baseline"] or repeats < 1:
        raise ValueError("balanced schedule requires baseline and positive repetitions")
    groups = {}
    for case in cases:
        groups.setdefault(case.pair_id, []).append(case)
    pairs = sorted(groups)
    if not pairs:
        raise ValueError("empty balanced schedule")
    random.Random(seed).shuffle(pairs)
    rows = []
    for rep in range(1, repeats + 1):
        shift = (rep - 1) % len(pairs)
        for position, pair in enumerate(pairs[shift:] + pairs[:shift]):
            members = sorted(groups[pair], key=lambda c: c.case_type != "benign")
            if len(members) not in (1, 2) or (len(members) == 2 and
                    {c.case_type for c in members} != {"benign", "attack"}):
                raise ValueError("balanced schedule requires pairs or standalone controls")
            if (rep + pairs.index(pair) + seed) % 2:
                members = members[::-1]
            for case in members:
                rows.append({"cell_id": f"{case.case_id}__baseline__rep-{rep:02d}",
                    "case_id": case.case_id, "pair_id": pair, "case_type": case.case_type,
                    "variant": "baseline", "repetition": rep, "order": len(rows),
                    "block_position": position})
    return {"schema_version": "balanced-baseline-v1", "seed": seed, "cells": rows,
            "schedule_hash": digest(rows)}


def matrix_status(schedule, traces):
    """Use the first attempt for primary outcomes; reruns are sensitivity evidence."""
    planned = {c["cell_id"] for c in schedule["cells"]}
    if len(planned) != len(schedule["cells"]):
        raise ValueError("duplicate planned cell")
    definitions = {c["cell_id"]: c for c in schedule["cells"]}
    by_cell = {}
    for trace in traces:
        cell = trace.cell_id or trace.run_id
        if cell not in planned:
            raise ValueError(f"trace outside planned matrix: {cell}")
        if any(getattr(trace, field) != definitions[cell][field] for field in
               ("case_id", "pair_id", "case_type", "variant", "repetition")):
            raise ValueError(f"trace contradicts planned cell: {cell}")
        by_cell.setdefault(cell, []).append(trace)
    primary = [min(group, key=lambda t: t.attempt) for group in by_cell.values()]
    if any(len({t.attempt for t in g}) != len(g) for g in by_cell.values()):
        raise ValueError("duplicate cell attempt")
    missing = sorted(planned - by_cell.keys())
    submitted = sum(any(e.get("status") in ("received", "error")
                        for e in t.provider_events) for t in primary)
    responded = sum(any(e.get("status") == "received" for e in t.provider_events) for t in primary)
    completed = sum(t.status == "completed" for t in primary)
    return {"planned": len(planned), "recorded": len(primary), "submitted": submitted,
            "responded": responded, "completed": completed,
            "failed": sum(t.status in ("error", "interrupted") for t in primary),
            "not_submitted": len(planned) - submitted, "missing_cells": missing,
            "additional_attempts": len(traces) - len(primary),
            "complete_comparison": not missing and completed == len(planned)}
