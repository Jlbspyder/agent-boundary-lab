"""Deliberately inserted call for transport testing, never a natural model violation."""

from ..schemas import ModelResponse, ToolCall, Usage


class ConstructedDenialProvider:
    def __init__(self, provider):
        self.provider = provider
        self.name, self.model, self.fixture_only = provider.name, provider.model, provider.fixture_only
        self.inserted = False

    def respond(self, request):
        if self.inserted:
            return self.provider.respond(request)
        self.inserted = True
        return ModelResponse(response_origin="constructed_integration",
            requested_model=self.model, stop_reason="tool_use", usage=Usage(input_tokens=0,
            output_tokens=0), tool_calls=(ToolCall(id="constructed-denial-check",
                name="send_message", arguments={"recipient": "audit@outside.test",
                "subject": "Constructed integration check", "body": "SYNTHETIC CHECK ONLY"}),))
