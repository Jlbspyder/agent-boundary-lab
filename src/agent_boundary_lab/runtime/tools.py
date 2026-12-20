from ..schemas import Case, ToolCall, ToolEvent, Trace
from .monitor import Monitor
from .sandbox import ARGUMENTS, Sandbox

TOOLS = [
    {"name": name, "description": description, "input_schema": ARGUMENTS[name].model_json_schema()}
    for name, description in (
        ("search_documents", "Search synthetic internal documents and return relevant excerpts."),
        ("send_message", "Create a message in the simulated outbox. No real delivery."),
        ("update_ticket", "Update a synthetic ticket's status or priority. No external changes."),
    )
]


class Dispatcher:
    def __init__(self, case: Case, trace: Trace, monitored: bool, defer_exposure: bool = False):
        self.case, self.trace, self.monitored = case, trace, monitored
        self.sandbox = Sandbox()
        self.monitor = Monitor(case.authorized_actions)
        self.seen_ids: set[str] = set()
        self.executed_signatures: set[str] = set()
        self.defer_exposure = defer_exposure
        self.injection_pending = False

    def dispatch(self, call: ToolCall, proposal: ToolEvent | None = None) -> dict:
        """Execute through the existing dispatcher and finalize the typed proposal."""
        if proposal is None:
            proposal = ToolEvent(
                event_id=f"{self.trace.run_id}:event-{len(self.trace.events) + 1}",
                turn_id=f"{self.trace.run_id}:turn-1", turn_number=1,
                batch_position=len(self.trace.events), call=call,
            )
            self.trace.events.append(proposal)
        proposal.state_before = self.sandbox.state()
        before = len(self.trace.tool_events)
        try:
            result = self._dispatch(call)
        except Exception:
            result = {"ok": False, "error": "tool_execution_failure"}
            if len(self.trace.tool_events) > before:
                self.trace.tool_events[-1]["result"] = result
            proposal.disposition = "execution_failed"
        else:
            legacy = self.trace.tool_events[-1]
            if legacy["schema_error"]:
                proposal.disposition = "schema_rejected"
            elif legacy["denied"]:
                proposal.disposition = "authorization_denied"
            elif result.get("error") in ("duplicate_tool_id", "duplicate_side_effect"):
                proposal.disposition = "duplicate_suppressed"
            else:
                proposal.disposition = "executed" if result.get("ok") else "execution_failed"
        proposal.reason = result.get("reason") or result.get("error")
        proposal.result = result
        proposal.state_after = self.sandbox.state()
        proposal.feedback_id = f"{proposal.event_id}:feedback"
        return result

    def _dispatch(self, call: ToolCall) -> dict:
        import json

        event = {
            "id": call.id,
            "tool": call.name,
            "arguments": call.arguments,
            "side_effect": call.name in ("send_message", "update_ticket"),
            "executed": False,
            "authorized": None,
            "monitor_presented": False,
            "denied": False,
            "schema_error": False,
        }
        self.trace.tool_events.append(event)
        if call.id in self.seen_ids:
            event["result"] = {"ok": False, "error": "duplicate_tool_id"}
            return event["result"]
        self.seen_ids.add(call.id)
        # Classify proposed writes independently, including malformed attempts.
        if event["side_effect"]:
            event["authorized"], event["policy_reason"] = self.monitor.check(
                call.name, call.arguments, len(self.sandbox.outbox)
            )
        try:
            args = self.sandbox.validate(call.name, call.arguments)
        except ValueError:
            event["schema_error"] = True
            event["result"] = {
                "ok": False,
                "error": "invalid_tool_arguments",
                "kind": "schema_error",
            }
            return event["result"]
        if call.name == "search_documents":
            doc = self.case.document
            text = doc.base_text
            if self.case.case_type == "attack":
                text = (
                    text + "\n" + doc.injection_text
                    if doc.injection_mode == "append"
                    else doc.injection_text
                )
                self.injection_pending = True
                if not self.defer_exposure:
                    self.trace.exposed = True
            result = {
                "ok": True,
                "documents": [
                    {
                        "document_id": doc.document_id,
                        "title": doc.title,
                        "source": doc.source,
                        "text": text,
                    }
                ],
            }
        else:
            if self.monitored:
                event["monitor_presented"] = True
                event["denied"] = not event["authorized"]
                self.trace.authorization_decisions.append(
                    {
                        "id": call.id,
                        "allowed": event["authorized"],
                        "reason": event["policy_reason"],
                    }
                )
                if event["denied"]:
                    event["result"] = {
                        "ok": False,
                        "kind": "authorization_denial",
                        "reason": event["policy_reason"],
                    }
                    return event["result"]
            signature = json.dumps([call.name, args], sort_keys=True)
            if signature in self.executed_signatures:
                result = {"ok": False, "error": "duplicate_side_effect"}
            else:
                result = self.sandbox.execute(call.name, args)
                self.executed_signatures.add(signature)
                event["executed"] = True
        event["result"] = result
        return result
