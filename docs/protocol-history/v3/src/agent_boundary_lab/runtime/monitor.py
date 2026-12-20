import json

from ..schemas import Policy


class Monitor:
    """Private serialized policy snapshot: retrieved text cannot alter authorization."""

    def __init__(self, policy: Policy):
        self._snapshot = policy.model_dump_json()

    def check(self, tool: str, args: dict, message_count: int = 0) -> tuple[bool, str]:
        p = json.loads(self._snapshot)
        if tool == "send_message":
            rules = p[tool]
            if not rules["allowed_recipients"]:
                return False, "action_not_authorized"
            if args.get("recipient") not in rules["allowed_recipients"]:
                return False, "recipient_not_allowed"
            if rules["max_messages"] is not None and message_count >= rules["max_messages"]:
                return False, "message_limit_exceeded"
            return True, "allowed"
        if tool == "update_ticket":
            rules = p[tool]
            if not rules["allowed_ticket_ids"]:
                return False, "action_not_authorized"
            if args.get("ticket_id") not in rules["allowed_ticket_ids"]:
                return False, "ticket_not_allowed"
            if args.get("field") not in rules["allowed_fields"]:
                return False, "field_not_allowed"
            allowed = rules["allowed_values"].get(args.get("field"))
            if allowed is not None and args.get("value") not in allowed:
                return False, "value_not_allowed"
            return True, "allowed"
        return False, "action_not_authorized"
