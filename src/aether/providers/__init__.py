"""Typed boundary between gateway policy and a completion provider."""
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class CompletionRequest:
    version: str
    system: str | None
    question: str
    temperature: float
    max_tokens: int


@dataclass(frozen=True)
class CompletionResult:
    text: str
    finish_reason: str
    prompt_tokens: int
    completion_tokens: int
    evidence_ids: tuple[str, ...] = ()


class UnknownQuestion(Exception):
    """The synthetic fixture has no answer for this question."""


class ProviderUnavailable(Exception):
    """A configured completion provider cannot currently serve requests."""


class CompletionProvider(Protocol):
    model_name: str

    @property
    def ready(self) -> bool: ...

    @property
    def readiness_error(self) -> str | None: ...

    async def complete_chat(self, request: CompletionRequest) -> CompletionResult: ...
