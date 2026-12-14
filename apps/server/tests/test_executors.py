import asyncio

import pytest

from app.engine.executors import NodeContext, NodeFailed, get_executor
from app.llm.base import LLMResult
from app.llm.mock import MockLLMClient


class FixedLLM:
    def __init__(self, text: str):
        self.text = text

    async def complete(self, request):
        return LLMResult(text=self.text)


def ctx() -> NodeContext:
    return NodeContext(
        run_id="r1",
        node_id="n1",
        attempt=1,
        llm=MockLLMClient(),
        log=lambda level, message: None,
    )


def run(executor, inputs, config):
    return asyncio.run(executor(ctx(), inputs, config))


def run_with_text(executor, inputs, text, config=None):
    fixed_ctx = NodeContext(
        run_id="r1",
        node_id="n1",
        attempt=1,
        llm=FixedLLM(text),
        log=lambda level, message: None,
    )
    return asyncio.run(executor(fixed_ctx, inputs, config or {}))


def test_task_input_outputs_text() -> None:
    output = run(get_executor("task.input"), {}, {"text": "hello"})
    assert output == {"text": "hello"}


def test_requirement_returns_spec_json() -> None:
    output = run(
        get_executor("agent.requirement"),
        {"input": "make a game"},
        {},
    )
    assert output["spec"]["features"]


def test_art_returns_image_and_manifest() -> None:
    output = run(get_executor("agent.art"), {"spec": {"title": "x"}}, {})
    assert output["image"].startswith("data:image/svg+xml")
    assert output["asset_manifest"]["sprites"]


def test_code_returns_python_code() -> None:
    output = run(
        get_executor("agent.code"),
        {"spec": {"title": "x"}, "asset_manifest": {"sprites": []}},
        {},
    )
    compile(output["code"], "<code>", "exec")


def test_review_passes_valid_outputs() -> None:
    output = run(
        get_executor("agent.review"),
        {
            "spec": {"features": ["move"]},
            "image": "data:image/svg+xml,x",
            "code": "x = 1\n",
        },
        {},
    )
    assert output["report"]["passed"] is True


def test_perf_returns_suggestions() -> None:
    result = run(
        get_executor("agent.perf"),
        {"code": "x = 1\n"},
        {},
    )
    assert result["report"]["suggestions"]


def test_requirement_accepts_fenced_json() -> None:
    output = run_with_text(
        get_executor("agent.requirement"),
        {"input": "make a game"},
        '```json\n{"title":"x","features":["move"]}\n```',
    )
    assert output["spec"]["features"] == ["move"]


def test_art_accepts_fenced_json() -> None:
    output = run_with_text(
        get_executor("agent.art"),
        {"spec": {"title": "x"}},
        '```json\n{"image":"data:image/svg+xml,x",'
        '"asset_manifest":{"sprites":[]}}\n```',
    )
    assert output["image"] == "data:image/svg+xml,x"


def test_code_accepts_fenced_code() -> None:
    output = run_with_text(
        get_executor("agent.code"),
        {"spec": {"title": "x"}, "asset_manifest": {}},
        '```python\nx = 1\n```',
    )
    assert output["code"] == "x = 1"


def test_perf_accepts_fenced_json() -> None:
    output = run_with_text(
        get_executor("agent.perf"),
        {"code": "x = 1\n"},
        '```json\n{"suggestions":["cache"]}\n```',
    )
    assert output["report"]["suggestions"] == ["cache"]


def test_perf_rejects_invalid_json() -> None:
    from app.llm.base import LLMResult

    class BadClient:
        async def complete(self, request):
            return LLMResult(text="not json")

    bad_ctx = NodeContext(
        run_id="r1",
        node_id="perf",
        attempt=1,
        llm=BadClient(),
        log=lambda level, message: None,
    )
    with pytest.raises(NodeFailed):
        asyncio.run(
            get_executor("agent.perf")(
                bad_ctx,
                {"code": "x = 1\n"},
                {},
            )
        )


def test_review_allows_disconnected_optional_image() -> None:
    output = run(
        get_executor("agent.review"),
        {"spec": {"features": ["move"]}, "code": "x = 1\n"},
        {},
    )
    assert output["report"]["passed"] is True


@pytest.mark.parametrize(
    "inputs",
    [
        {"spec": {"features": ["move"]}, "image": "", "code": "x = 1\n"},
        {"spec": {"features": ["move"]}, "image": "x", "code": ""},
        {"spec": {"features": ["move"]}, "image": "x", "code": "def broken(:\n"},
        {"spec": {"features": []}, "image": "x", "code": "x = 1\n"},
    ],
)
def test_review_fails_with_reasons(inputs) -> None:
    with pytest.raises(NodeFailed) as exc:
        run(get_executor("agent.review"), inputs, {})
    assert exc.value.reasons
