import asyncio
import json
from pathlib import Path

import pytest

from app.eval.metrics import CaseResult, compute_agent_metrics
from app.eval.runner import (
    CountingLLM,
    load_cases,
    run_agent_case,
    validate_cases,
)
from app.llm.base import LLMRequest
from app.llm.mock import MockLLMClient

ROOT = Path(__file__).resolve().parents[3]
CASES_PATH = ROOT / "eval/cases.jsonl"


def result(
    expect_kind: str,
    *,
    valid_ops: bool = False,
    fulfilled: bool = False,
    correct_rejection: bool = False,
    unexpected_success: bool = False,
    attempts: int | None = None,
    llm_calls: int = 1,
    tokens: int = 10,
    duration_ms: int = 100,
) -> CaseResult:
    return CaseResult(
        id="x",
        category="test",
        expect_kind=expect_kind,
        outcome="success" if valid_ops else "rejected",
        valid_ops=valid_ops,
        fulfilled=fulfilled,
        correct_rejection=correct_rejection,
        unexpected_success=unexpected_success,
        attempts=attempts,
        llm_calls=llm_calls,
        tokens=tokens,
        cost=0.0,
        duration_ms=duration_ms,
        error_codes=[],
    )


def test_metrics_use_separate_denominators() -> None:
    results = [
        result("fulfill", valid_ops=True, fulfilled=True, attempts=1),
        result("fulfill", valid_ops=True, fulfilled=False, attempts=3),
        result("reject", correct_rejection=True, llm_calls=2),
        result(
            "reject",
            valid_ops=True,
            unexpected_success=True,
            llm_calls=1,
        ),
    ]
    metrics = compute_agent_metrics(results)
    assert metrics.legal_cases == 2
    assert metrics.reject_cases == 2
    assert metrics.operation_legality == 1.0
    assert metrics.first_pass == 0.5
    assert metrics.goal_completion == 0.5
    assert metrics.correct_rejection == 0.5
    assert metrics.unexpected_successes == 1
    assert metrics.instruction_handling == 0.5
    assert metrics.avg_repairs == 1.0
    assert metrics.avg_llm_calls == 1.25
    assert metrics.avg_tokens == 10


def test_mock_runner_add_perf_case() -> None:
    cases = {case["id"]: case for case in load_cases(CASES_PATH)}
    result = run_agent_case(cases["add-perf"], MockLLMClient())
    assert result.outcome == "success"
    assert result.valid_ops is True
    assert result.fulfilled is True
    assert result.attempts == 1
    assert result.llm_calls == 1
    assert result.response_message == "已添加性能 Agent"


class ExplodingLLM:
    async def complete(self, request):
        raise RuntimeError("llm exploded")


class FixedTextLLM:
    def __init__(self, text: str):
        self.text = text

    async def complete(self, request):
        from app.llm.base import LLMResult

        return LLMResult(text=self.text)


def test_empty_ops_refusal_counts_as_correct_rejection() -> None:
    cases = {case["id"]: case for case in load_cases(CASES_PATH)}
    text = json.dumps(
        {"message": "代码节点被锁定，无法删除", "ops": []},
        ensure_ascii=False,
    )
    result = run_agent_case(cases["illegal-locked"], FixedTextLLM(text))
    assert result.outcome == "rejected"
    assert result.correct_rejection is True
    assert result.unexpected_success is False
    assert result.error_type == "AgentRefusal"
    assert result.error_message == "代码节点被锁定，无法删除"
    assert result.response_message == "代码节点被锁定，无法删除"
    assert result.attempts == 1


def test_empty_ops_for_legal_case_is_not_valid_operation() -> None:
    cases = {case["id"]: case for case in load_cases(CASES_PATH)}
    text = json.dumps({"message": "无法完成", "ops": []}, ensure_ascii=False)
    result = run_agent_case(cases["add-perf"], FixedTextLLM(text))
    assert result.outcome == "success"
    assert result.valid_ops is False
    assert result.fulfilled is False
    assert result.response_message == "无法完成"


def test_runner_isolates_unexpected_exception() -> None:
    cases = {case["id"]: case for case in load_cases(CASES_PATH)}
    result = run_agent_case(cases["add-perf"], ExplodingLLM())
    assert result.outcome == "error"
    assert result.correct_rejection is False
    assert result.error_type == "RuntimeError"
    assert result.error_message == "llm exploded"
    assert result.llm_calls == 1


def test_validate_cases_rejects_invalid_input() -> None:
    with pytest.raises(ValueError):
        validate_cases([])
    cases = {case["id"]: case for case in load_cases(CASES_PATH)}
    duplicate = [dict(cases["add-perf"]), dict(cases["add-perf"])]
    with pytest.raises(ValueError):
        validate_cases(duplicate)
    full = load_cases(CASES_PATH)
    full[0] = {**full[0], "category": "illegal"}
    with pytest.raises(ValueError):
        validate_cases(full)


def test_counting_llm_counts_failed_calls() -> None:
    llm = CountingLLM(ExplodingLLM())
    with pytest.raises(RuntimeError):
        asyncio.run(
            llm.complete(
                LLMRequest(purpose="agent", prompt="x", model="mock-model")
            )
        )
    assert llm.calls == 1
    assert llm.tokens == 0
