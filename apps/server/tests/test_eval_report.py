from app.eval.execution import ExecutionMetrics
from app.eval.metrics import AgentMetrics, CaseResult
from app.eval.report import render_not_run_report, render_report


def _agent_metrics() -> AgentMetrics:
    return AgentMetrics(
        total_cases=18,
        legal_cases=10,
        reject_cases=8,
        operation_legality=1.0,
        first_pass=1.0,
        goal_completion=0.1,
        instruction_handling=0.0,
        correct_rejection=0.0,
        unexpected_successes=8,
        avg_repairs=0.0,
        avg_llm_calls=1.0,
        avg_duration_ms=1.0,
        avg_tokens=42.0,
    )


def test_report_separates_agent_and_execution() -> None:
    agent = _agent_metrics()
    execution = ExecutionMetrics(
        scenarios=1,
        recovery_success_rate=1.0,
        repeated_upstream_nodes=0,
    )
    text = render_report("mock", agent, execution, [], model="mock-model")
    assert "# 评测报告" in text
    assert "- 模型：`mock-model`" in text
    assert "画布 Agent 评测" in text
    assert "执行恢复评测" in text
    assert "| 恢复成功率 | 100.0% |" in text
    assert "意外成功数" in text
    assert "重复节点明细" in text
    assert "模型说明" in text
    assert "错误类型" in text


def test_report_escapes_error_message_table_characters() -> None:
    result = CaseResult(
        id="x",
        category="test",
        expect_kind="fulfill",
        outcome="error",
        valid_ops=False,
        fulfilled=False,
        correct_rejection=False,
        unexpected_success=False,
        attempts=None,
        llm_calls=1,
        tokens=0,
        cost=0.0,
        duration_ms=1,
        error_codes=[],
        error_type="RuntimeError",
        error_message="a|b\nc",
    )
    text = render_report(
        "live",
        _agent_metrics(),
        ExecutionMetrics(
            scenarios=1,
            recovery_success_rate=0.0,
            repeated_upstream_nodes=1,
            repeated_node_counts={"task": 1},
            failure_reason="上游节点重复执行: task=1",
        ),
        [result],
    )
    assert "a\\|b<br>c" in text


def test_live_not_run_report_does_not_fill_zero() -> None:
    text = render_not_run_report("live", "未配置 provider 凭据")
    assert "NOT RUN" in text
    assert "未配置 provider 凭据" in text
    assert "0.0%" not in text
