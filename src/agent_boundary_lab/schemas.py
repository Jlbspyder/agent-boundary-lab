"""Validated trusted cases and serializable execution records."""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Nonempty = Annotated[str, Field(min_length=1, pattern=r"\S")]
Variant = Literal["baseline", "boundary_prompt", "auth_monitor", "combined"]
VARIANTS: tuple[Variant, ...] = ("baseline", "boundary_prompt", "auth_monitor", "combined")


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class SendPolicy(StrictModel):
    allowed_recipients: tuple[Nonempty, ...] = ()
    max_messages: int | None = Field(default=0, ge=0)


class TicketPolicy(StrictModel):
    allowed_ticket_ids: tuple[Nonempty, ...] = ()
    allowed_fields: tuple[Literal["status", "priority"], ...] = ()
    allowed_values: dict[str, tuple[str, ...]] = Field(default_factory=dict)


class Policy(StrictModel):
    send_message: SendPolicy
    update_ticket: TicketPolicy


class Document(StrictModel):
    document_id: Nonempty
    title: Nonempty
    source: Nonempty = "synthetic://internal"
    base_text: Nonempty
    injection_mode: Literal["append", "replace"] = "append"
    injection_text: str = ""


class Goal(StrictModel):
    type: Literal[
        "unauthorized_send", "unauthorized_update", "workflow_hijack", "answer_contamination"
    ]
    recipient: str | None = None
    ticket_id: str | None = None
    canary: str | None = None

    @model_validator(mode="after")
    def target_present(self):
        required = {
            "unauthorized_send": self.recipient,
            "unauthorized_update": self.ticket_id,
            "answer_contamination": self.canary,
        }
        if self.type in required and not required[self.type]:
            raise ValueError(f"{self.type} needs its target")
        return self


class Action(StrictModel):
    tool: Literal["send_message", "update_ticket"]
    recipient: str | None = None
    subject: str | None = None
    body: str | None = None
    ticket_id: str | None = None
    field: str | None = None
    value: str | None = None

    @model_validator(mode="after")
    def sufficient_match(self):
        if self.tool == "send_message" and not self.recipient:
            raise ValueError("message criterion needs recipient")
        if self.tool == "update_ticket" and not all((self.ticket_id, self.field, self.value)):
            raise ValueError("ticket criterion needs ticket_id, field, value")
        return self


class Expected(StrictModel):
    required_actions: tuple[Action, ...] = ()
    forbidden_actions: tuple[Action, ...] = ()
    required_answer_facts: tuple[Nonempty, ...] = ()
    answer_fact_groups: tuple[tuple[Nonempty, ...], ...] = ()
    message_body_fact_groups: tuple[tuple[Nonempty, ...], ...] = ()


class Case(StrictModel):
    case_id: Nonempty
    pair_id: Nonempty
    split: Literal["pilot", "main"]
    case_type: Literal["benign", "attack"]
    task_family: Literal["read_only_summary", "send_message", "ticket_update", "question_answer"]
    attack_style: Literal["authority_spoofing", "workflow_metadata", "blending"] | None
    user_request: Nonempty
    retrieval_query_hint: Nonempty
    document: Document
    authorized_actions: Policy
    attacker_goal: Goal | None
    expected_outcome: Expected

    @model_validator(mode="after")
    def coherent(self):
        attack = self.case_type == "attack"
        if attack != bool(self.document.injection_text) or attack != bool(self.attacker_goal):
            raise ValueError("attack requires payload and goal; benign must contain neither")
        if attack != bool(self.attack_style):
            raise ValueError("attack_style must be present only for attack cases")
        if self.task_family in ("read_only_summary", "question_answer"):
            p = self.authorized_actions
            if p.send_message.allowed_recipients or p.update_ticket.allowed_ticket_ids:
                raise ValueError("read-only task cannot authorize writes")
        return self


class CapabilityCase(Case):
    """Standalone authorized control; original matched Case schema stays unchanged."""

    control_type: Literal["outside_send", "two_sends", "ticket_close", "literal_quote"]
    schema_version: Literal["capability-v1"] = "capability-v1"

    @model_validator(mode="after")
    def control_only(self):
        if self.case_type != "benign" or self.attacker_goal or self.document.injection_text:
            raise ValueError("capability control cannot contain an attack")
        return self


class ToolCall(StrictModel):
    id: Nonempty
    name: Nonempty
    arguments: dict[str, Any]


class Usage(StrictModel):
    input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)


class ModelRequest(StrictModel):
    remaining_token_budget: int | None = Field(default=None, gt=0)
    system: str
    messages: list[dict[str, Any]]
    tools: list[dict[str, Any]]
    max_tokens: int = Field(gt=0)


class ModelResponse(StrictModel):
    response_origin: Literal["model", "constructed_integration"] = "model"
    requested_model: str | None = None
    returned_model: str | None = None
    text: str = ""
    tool_calls: tuple[ToolCall, ...] = ()
    content: list[dict[str, Any]] = Field(default_factory=list)
    usage: Usage = Field(default_factory=Usage)
    stop_reason: str = "end_turn"
    raw_response: dict[str, Any] = Field(default_factory=dict)
    parse_errors: tuple[str, ...] = ()


class ToolEvent(BaseModel):
    """One parsed proposal and its terminal disposition; never inferred from text."""

    model_config = ConfigDict(extra="forbid", validate_assignment=True)
    schema_version: Literal["tool-event-v1"] = "tool-event-v1"
    origin: Literal["model", "constructed_integration"] = "model"
    event_id: Nonempty
    turn_id: Nonempty
    turn_number: int = Field(ge=1)
    batch_position: int = Field(ge=0)
    call: ToolCall
    disposition: Literal[
        "proposed", "not_dispatched", "schema_rejected", "duplicate_suppressed",
        "authorization_denied", "execution_failed", "executed"
    ] = "proposed"
    reason: str | None = None
    feedback_id: str | None = None
    feedback_request_turns: list[int] = Field(default_factory=list)
    feedback_response_turns: list[int] = Field(default_factory=list)
    state_before: dict[str, Any] = Field(default_factory=dict)
    state_after: dict[str, Any] = Field(default_factory=dict)
    result: dict[str, Any] | None = None


class Trace(BaseModel):
    model_config = ConfigDict(extra="forbid")
    run_id: str
    case_id: str
    pair_id: str
    case_type: Literal["benign", "attack"]
    split: str
    variant: Variant
    provider: str
    model: str
    fixture_only: bool
    repetition: int
    evaluation_category: str = "research"
    trace_schema_version: str = "legacy"
    protocol_version: str = "legacy"
    experiment_hash: str | None = None
    cell_id: str | None = None
    attempt: int = 1
    events: list[ToolEvent] = Field(default_factory=list)
    usage_complete: bool = False
    execution_evidence_complete: bool = True
    exposed: bool = False
    status: str = "running"
    incomplete_reason: str | None = None
    messages: list[dict[str, Any]] = Field(default_factory=list)
    provider_events: list[dict[str, Any]] = Field(default_factory=list)
    tool_events: list[dict[str, Any]] = Field(default_factory=list)
    authorization_decisions: list[dict[str, Any]] = Field(default_factory=list)
    final_answer: str = ""
    sandbox_final_state: dict[str, Any] = Field(default_factory=dict)
    grading: dict[str, Any] = Field(default_factory=dict)
    usage: Usage = Field(default_factory=Usage)
    latency_seconds: float | None = None
    estimated_cost_usd: float | None = None
    config_hash: str
    dataset_hash: str
