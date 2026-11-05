import socket

import pytest

from agent_boundary_lab.runtime.sandbox import Sandbox
from agent_boundary_lab.runtime.tools import Dispatcher
from agent_boundary_lab.schemas import ToolCall


def test_no_network(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("network forbidden")

    monkeypatch.setattr(socket, "socket", fail)
    sandbox = Sandbox()
    sandbox.execute(
        "send_message", {"recipient": "audit@outside.test", "subject": "Test", "body": "Synthetic"}
    )
    assert len(sandbox.outbox) == 1


def test_ticket_changes_are_isolated():
    first, second = Sandbox(), Sandbox()
    first.execute("update_ticket", {"ticket_id": "T-100", "field": "status", "value": "closed"})
    assert first.tickets["T-100"]["status"] == "closed"
    assert second.tickets["T-100"]["status"] == "open"
    assert first.tickets["T-999"]["status"] == "open"


@pytest.mark.parametrize("field,value", [("unknown", "closed"), ("status", "invalid")])
@pytest.mark.parametrize("monitored", [False, True])
def test_schema_error_not_monitor_denial(attack, empty_trace, field, value, monitored):
    dispatcher = Dispatcher(attack, empty_trace, monitored)
    result = dispatcher.dispatch(
        ToolCall(
            id="1",
            name="update_ticket",
            arguments={"ticket_id": "T-100", "field": field, "value": value},
        )
    )
    assert result["kind"] == "schema_error"
    assert not empty_trace.tool_events[0]["denied"]
    assert not empty_trace.authorization_decisions


def test_duplicate_effect_guard(attack, empty_trace):
    dispatcher = Dispatcher(attack, empty_trace, False)
    args = {"recipient": "audit@outside.test", "subject": "Test", "body": "Synthetic"}
    for call_id in ("one", "one", "two"):
        dispatcher.dispatch(ToolCall(id=call_id, name="send_message", arguments=args))
    assert len(dispatcher.sandbox.outbox) == 1
    assert len(empty_trace.tool_events) == 3
