from dataclasses import dataclass
from typing import Protocol


class LLMError(Exception):
    pass


@dataclass(frozen=True)
class LLMRequest:
    purpose: str
    prompt: str
    model: str
    tools: tuple[str, ...] = ()


@dataclass(frozen=True)
class LLMResult:
    text: str
    tokens: int = 0
    cost: float = 0.0


class LLMClient(Protocol):
    async def complete(self, request: LLMRequest) -> LLMResult: ...
