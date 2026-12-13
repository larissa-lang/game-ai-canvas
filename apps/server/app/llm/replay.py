import asyncio
import json
from pathlib import Path

from app.llm.base import LLMClient, LLMError, LLMRequest, LLMResult


class ReplayLLMClient(LLMClient):
    def __init__(self, fixture_path: Path):
        self._entries = []
        if fixture_path.exists():
            for line in fixture_path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    self._entries.append(json.loads(line))

    async def complete(self, request: LLMRequest) -> LLMResult:
        entry = next(
            (
                item
                for item in self._entries
                if item.get("purpose") == request.purpose
                and item.get("model") == request.model
                and (
                    not item.get("promptIncludes")
                    or item["promptIncludes"] in request.prompt
                )
            ),
            None,
        )
        if entry is None:
            raise LLMError(
                f"replay fixture missing for purpose={request.purpose} model={request.model}"
            )
        delay_ms = int(entry.get("delayMs", 0))
        if delay_ms > 0:
            await asyncio.sleep(delay_ms / 1000)
        return LLMResult(
            text=str(entry["response"]),
            tokens=int(entry.get("tokens", 0)),
            cost=float(entry.get("cost", 0.0)),
        )
