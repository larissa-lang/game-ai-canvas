import asyncio
import json

import pytest

from app.config import Settings
from app.llm.base import LLMError, LLMRequest
from app.llm.factory import build_llm_client
from app.llm.mock import MockLLMClient
from app.llm.replay import ReplayLLMClient


def test_mock_returns_deterministic_node_payloads() -> None:
    client = MockLLMClient()
    result = asyncio.run(
        client.complete(
            LLMRequest(purpose="requirement", prompt="x", model="mock-model")
        )
    )
    assert json.loads(result.text)["features"]
    assert result.tokens > 0


def test_factory_defaults_to_mock() -> None:
    client = build_llm_client(Settings(llm_mode="mock"))
    assert isinstance(client, MockLLMClient)


def test_replay_reads_fixture_and_simulates_delay(tmp_path) -> None:
    path = tmp_path / "demo.jsonl"
    path.write_text(
        json.dumps(
            {
                "purpose": "requirement",
                "model": "mock-model",
                "response": "{\"features\":[\"move\"]}",
                "tokens": 7,
                "cost": 0.01,
                "delayMs": 1,
            }
        )
        + "\n",
        encoding="utf-8",
    )
    client = ReplayLLMClient(path)

    async def run():
        return await client.complete(
            LLMRequest(purpose="requirement", prompt="anything", model="mock-model")
        )

    result = asyncio.run(run())
    assert json.loads(result.text)["features"] == ["move"]
    assert result.tokens == 7
    assert result.cost == 0.01


def test_replay_missing_fixture_raises(tmp_path) -> None:
    client = ReplayLLMClient(tmp_path / "missing.jsonl")
    with pytest.raises(LLMError):
        asyncio.run(
            client.complete(
                LLMRequest(purpose="code", prompt="x", model="mock-model")
            )
        )


def test_replay_demo_fixtures_cover_all_purposes() -> None:
    from pathlib import Path

    fixture = Path(__file__).resolve().parents[1] / "fixtures/llm/demo.jsonl"
    client = ReplayLLMClient(fixture)
    for purpose in ["requirement", "art", "code", "review", "perf"]:
        result = asyncio.run(
            client.complete(
                LLMRequest(purpose=purpose, prompt="x", model="mock-model")
            )
        )
        assert result.text
