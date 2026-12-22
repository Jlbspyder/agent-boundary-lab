"""Frozen prospective plans: offline preview by default, explicit execution later."""

import json
from pathlib import Path
from typing import Literal

from pydantic import Field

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
    repeats: int = Field(default=1, ge=1, le=100)
    expected_cells: int
    config: RunConfig
    pricing_assumptions: dict
    success_criteria: tuple[str, ...]
    schedule_file: str | None = None
    execution_approval_required: bool = False
    execution_output: str | None = None
    review_procedure: str | None = None


def prepare_plan(path: Path):
    verify_protocol()
    frozen = json.loads((ROOT / PROTOCOL_MANIFEST).read_text(encoding="utf-8"))
    relative = path.resolve().relative_to(ROOT).as_posix()
    if frozen["sha256"].get(relative) != sha256(path):
        raise ValueError("prepared plan must be bound by the active freeze")
    plan = PreparedPlan.model_validate_json(path.read_text(encoding="utf-8"))
    if plan.review_procedure and frozen["sha256"].get(plan.review_procedure) != \
            sha256(ROOT / plan.review_procedure):
        raise ValueError("review procedure must be bound by the active freeze")
    cases = load_cases(ROOT / plan.dataset)
    if plan.config.diagnostic_pair_id:
        cases = [c for c in cases if c.pair_id == plan.config.diagnostic_pair_id]
    schedule = plan_schedule(cases, list(plan.variants), plan.repeats, plan.config.schedule_seed,
                             plan.config.schedule_version)
    if plan.schedule_file:
        schedule_path = ROOT / plan.schedule_file
        if frozen["sha256"].get(plan.schedule_file) != sha256(schedule_path) or \
                json.loads(schedule_path.read_text(encoding="utf-8")) != schedule:
            raise ValueError("frozen schedule differs from prepared plan")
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
        "review_procedure": plan.review_procedure,
        "estimated_spend_limit_usd": config.max_estimated_cost_usd,
        "token_cap_price_estimate_usd": (
            config.max_experiment_input_tokens * prices[0] +
            config.max_experiment_output_tokens * prices[1]) / 1_000_000,
        "pricing_assumptions": plan.pricing_assumptions, "success_criteria": plan.success_criteria}
    return plan, config, summary


def execute_plan(path: Path, output: Path, resume=False, execution_authorized=False):
    plan, config, _ = prepare_plan(path)
    if plan.execution_approval_required and not execution_authorized:
        raise ValueError("prospective plan requires separate explicit execution authorization")
    if plan.execution_output and output.resolve() != (ROOT / plan.execution_output).resolve():
        raise ValueError("stage output is fixed to preserve its cumulative budget across resumes")
    return run_experiment(ROOT / plan.dataset, output, plan.provider, list(plan.variants),
                          plan.repeats, config, model=plan.model, resume=resume)
