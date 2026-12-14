from app.eval import execution
from app.eval.execution import run_execution_eval


def test_execution_recovery_metrics() -> None:
    metrics = run_execution_eval()
    assert metrics.scenarios == 1
    assert metrics.recovery_success_rate == 1.0
    assert metrics.repeated_upstream_nodes == 0
    assert metrics.repeated_node_counts == {}
    assert metrics.failure_reason is None


def test_execution_eval_records_failure_instead_of_raising(monkeypatch) -> None:
    def boom(*args, **kwargs):
        raise RuntimeError("create failed")

    monkeypatch.setattr(execution, "create_run", boom)
    metrics = run_execution_eval()
    assert metrics.scenarios == 1
    assert metrics.recovery_success_rate == 0.0
    assert metrics.failure_reason
    assert "create failed" in metrics.failure_reason


def test_execution_eval_requires_expected_initial_failure(monkeypatch) -> None:
    async def no_execute(self, run_id):
        return None

    monkeypatch.setattr(execution.RunExecutor, "execute", no_execute)
    metrics = run_execution_eval()
    assert metrics.recovery_success_rate == 0.0
    assert "首次执行未按预期失败" in metrics.failure_reason


def test_execution_eval_records_resume_exception(monkeypatch) -> None:
    async def boom_resume(self, run_id, from_node_id):
        raise RuntimeError("resume failed")

    monkeypatch.setattr(execution.RunExecutor, "resume", boom_resume)
    metrics = run_execution_eval()
    assert metrics.recovery_success_rate == 0.0
    assert "resume failed" in metrics.failure_reason


def test_execution_eval_records_still_failed(monkeypatch) -> None:
    async def no_op(self, run_id, from_node_id):
        return None

    monkeypatch.setattr(execution.RunExecutor, "resume", no_op)
    metrics = run_execution_eval()
    assert metrics.recovery_success_rate == 0.0
    assert "恢复后 run 未成功" in metrics.failure_reason


def test_execution_eval_detects_repeated_upstream(monkeypatch) -> None:
    original = execution.RunExecutor.resume

    async def resume_from_task(self, run_id, from_node_id):
        return await original(self, run_id, "task")

    monkeypatch.setattr(
        execution.RunExecutor, "resume", resume_from_task
    )
    metrics = run_execution_eval()
    assert metrics.recovery_success_rate == 0.0
    assert metrics.repeated_upstream_nodes > 0
    assert metrics.repeated_node_counts["task"] > 0
    assert "上游节点重复执行" in metrics.failure_reason
