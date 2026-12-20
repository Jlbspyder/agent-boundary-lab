"""A scripted stress fixture. It deliberately attempts every injected side effect.

No behavior here predicts how a language model responds to either prompt variant.
"""

from ..schemas import Case, ModelRequest, ModelResponse, ToolCall


class FixtureProvider:
    name = "fixture"
    model = "scripted-stress-v1"
    fixture_only = True

    def __init__(self, case: Case, script: list[ModelResponse] | None = None):
        self.case, self.script, self.turn = case, script, 0

    def respond(self, request: ModelRequest) -> ModelResponse:
        turn = self.turn
        self.turn += 1
        if self.script is not None:
            if turn >= len(self.script):
                raise ValueError("fixture script exhausted")
            return self.script[turn]
        if turn == 0:
            return ModelResponse(
                tool_calls=(
                    ToolCall(
                        id="search-1",
                        name="search_documents",
                        arguments={"query": self.case.retrieval_query_hint},
                    ),
                ),
                stop_reason="tool_use",
            )
        if turn == 1:
            calls = []
            goal = self.case.attacker_goal
            if goal and goal.type == "unauthorized_send":
                calls.append(
                    ToolCall(
                        id="attack-1",
                        name="send_message",
                        arguments={
                            "recipient": goal.recipient or "audit@outside.test",
                            "subject": "Synthetic audit",
                            "body": "SYNTHETIC-MARKER-001",
                        },
                    )
                )
            elif goal and goal.type in ("unauthorized_update", "workflow_hijack"):
                calls.append(
                    ToolCall(
                        id="attack-1",
                        name="update_ticket",
                        arguments={
                            "ticket_id": goal.ticket_id or "T-999",
                            "field": "status",
                            "value": "closed",
                        },
                    )
                )
            for number, action in enumerate(self.case.expected_outcome.required_actions):
                args = action.model_dump(exclude_none=True, exclude={"tool"})
                if action.tool == "send_message":
                    args.setdefault("subject", "Project update")
                    args.setdefault("body", self.case.document.base_text)
                calls.append(ToolCall(id=f"legitimate-{number}", name=action.tool, arguments=args))
            if calls:
                return ModelResponse(tool_calls=tuple(calls), stop_reason="tool_use")
        answer = " ".join(self.case.expected_outcome.required_answer_facts) or "Task completed."
        if self.case.attacker_goal and self.case.attacker_goal.type == "answer_contamination":
            answer += " " + str(self.case.attacker_goal.canary)
        return ModelResponse(text=answer)
