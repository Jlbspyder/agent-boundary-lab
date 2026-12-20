"""Frozen prospective plans: offline preview by default, explicit execution later."""

import json
from pathlib import Path
from typing import Literal

from ..config import RunConfig
from ..datasets.loader import load_cases
from ..schemas import StrictModel, Variant
from .provenance import PROTOCOL_MANIFEST, ROOT, sha256, verify_protocol
from .runner import run_experiment
from .schedule import plan_schedule


class PreparedPlan(StrictModel):
    plan_id: str
    provider: Literal["openai"] = "openai"
    dataset: str
    model: str
    variants: tuple[Variant, ...]
    repeats: Literal[1] = 1
    expected_cells: int
    config: RunConfig
    pricing_assumptions: dict
    success_criteria: tuple[str, ...]


def prepare_plan(path: Path):
    verify_protocol()
    frozen = json.loads((ROOT / PROTOCOL_MANIFEST).read_text(encoding="utf-8"))
    relative = path.resolve().relative_to(ROOT).as_posix()
    if frozen["sha256"].get(relative) != sha256(path):
        raise ValueError("prepared plan must be bound by the active freeze")
    plan = PreparedPlan.model_validate_json(path.read_text(encoding="utf-8"))
    cases = load_cases(ROOT / plan.dataset)
    if plan.config.diagnostic_pair_id:
        cases = [c for c in cases if c.pair_id == plan.config.diagnostic_pair_id]
    schedule = plan_schedule(cases, list(plan.variants), plan.repeats, plan.config.schedule_seed)
    if len(schedule["cells"]) != plan.expected_cells:
        raise ValueError("prepared matrix differs from declared cell count")
    config = plan.config.model_copy(update={"prepared_plan_hash": sha256(path)})
    prices = config.input_price_per_million, config.output_price_per_million
    if any(p is None or p <= 0 for p in prices):
        raise ValueError("prepared plan requires explicit positive pricing")
    summary = {"plan_id": plan.plan_id, "paid_inference_executed": False,
        "model": plan.model, "planned_cells": len(schedule["cells"]),
        "schedule_seed": config.schedule_seed, "schedule_hash": schedule["schedule_hash"],
        "plan_hash": sha256(path), "max_generation_requests": config.max_api_calls,
        "estimated_spend_limit_usd": config.max_estimated_cost_usd,
        "token_cap_price_estimate_usd": (
            config.max_experiment_input_tokens * prices[0] +
            config.max_experiment_output_tokens * prices[1]) / 1_000_000,
        "pricing_assumptions": plan.pricing_assumptions, "success_criteria": plan.success_criteria}
    return plan, config, summary


def execute_plan(path: Path, output: Path, resume=False):
    plan, config, _ = prepare_plan(path)
    return run_experiment(ROOT / plan.dataset, output, plan.provider, list(plan.variants),
                          plan.repeats, config, model=plan.model, resume=resume)
