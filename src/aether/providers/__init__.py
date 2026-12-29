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


class CompletionProvider(Protocol):
    async def complete_chat(self, request: CompletionRequest) -> CompletionResult: ...
