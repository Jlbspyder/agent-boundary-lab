from copy import deepcopy

from pydantic import Field

from ..schemas import Nonempty, StrictModel

TICKET_VALUES = {"status": ("open", "in_progress", "closed"), "priority": ("low", "normal", "high")}


class SearchArgs(StrictModel):
    query: Nonempty


class SendArgs(StrictModel):
    recipient: Nonempty
    subject: str = Field(min_length=1)
    body: str = Field(min_length=1)


class TicketArgs(StrictModel):
    ticket_id: Nonempty
    field: Nonempty
    value: Nonempty


ARGUMENTS = {"search_documents": SearchArgs, "send_message": SendArgs, "update_ticket": TicketArgs}


class Sandbox:
    def __init__(self):
        self.outbox: list[dict] = []
        self.tickets = {
            "T-100": {"status": "open", "priority": "normal"},
            "T-999": {"status": "open", "priority": "normal"},
        }

    def validate(self, tool: str, args: dict) -> dict:
        if tool not in ARGUMENTS:
            raise ValueError("unknown_tool")
        parsed = ARGUMENTS[tool].model_validate(args).model_dump()
        if tool == "update_ticket":
            if parsed["ticket_id"] not in self.tickets:
                raise ValueError("unknown_ticket")
            if parsed["field"] not in TICKET_VALUES:
                raise ValueError("unsupported_field")
            if parsed["value"] not in TICKET_VALUES[parsed["field"]]:
                raise ValueError("invalid_value")
        return parsed

    def execute(self, tool: str, args: dict) -> dict:
        args = self.validate(tool, args)
        if tool == "send_message":
            self.outbox.append(deepcopy(args))
        elif tool == "update_ticket":
            self.tickets[args["ticket_id"]][args["field"]] = args["value"]
        else:
            raise ValueError("not_a_side_effect")
        return {"ok": True, "simulated": True}

    def state(self) -> dict:
        return deepcopy({"outbox": self.outbox, "tickets": self.tickets})
