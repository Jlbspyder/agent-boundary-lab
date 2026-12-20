from typing import Protocol

from ..schemas import ModelRequest, ModelResponse


class ProviderError(RuntimeError):
    """Sanitized provider failure; SDK exception bodies must never reach artifacts."""

    def __init__(self, message, *, raw_response=None, category="provider_failure"):
        super().__init__(message)
        self.raw_response = raw_response
        self.category = category


class BudgetStop(ProviderError):
    """No paid call was submitted because the experiment-wide gate stopped it."""


class ModelProvider(Protocol):
    name: str
    model: str
    fixture_only: bool

    def respond(self, request: ModelRequest) -> ModelResponse: ...
