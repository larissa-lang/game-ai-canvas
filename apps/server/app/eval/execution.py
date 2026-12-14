import asyncio
from dataclasses import dataclass, field

from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, select

from app.engine.runner import RunExecutor
from app.eval.demo import build_demo_graph
from app.llm.mock import MockLLMClient
from app.models import FaultSpec, NodeRunRecord, RunRecord, WorkflowRecord
from app.services.runs import create_run

UPSTREAM = ["task", "req", "art", "code"]


@dataclass
class ExecutionMetrics:
    scenarios: int
    recovery_success_rate: float
    repeated_upstream_nodes: int
    repeated_node_counts: dict[str, int] = field(default_factory=dict)
    failure_reason: str | None = None


def _successful_attempts(engine, run_id: str) -> dict[str, int]:
    with Session(engine) as session:
        return {
            node_id: len(
                session.exec(
                    select(NodeRunRecord).where(
                        NodeRunRecord.run_id == run_id,
                        NodeRunRecord.node_id == node_id,
                        NodeRunRecord.status == "success",
                    )
                ).all()
            )
            for node_id in UPSTREAM
        }


def _successful_node_run_ids(engine, run_id: str) -> set[str]:
    with Session(engine) as session:
        return {
            record.id
            for record in session.exec(
                select(NodeRunRecord).where(
                    NodeRunRecord.run_id == run_id,
                    NodeRunRecord.status == "success",
                )
            ).all()
        }


def _review_fault_matches(engine, run_id: str) -> bool:
    with Session(engine) as session:
        record = session.exec(
            select(NodeRunRecord)
            .where(
                NodeRunRecord.run_id == run_id,
                NodeRunRecord.node_id == "review",
            )
            .order_by(NodeRunRecord.attempt.desc())
        ).first()
    if record is None or record.status != "failed":
        return False
    message = (record.error or {}).get("message", "")
    return "故障注入：error" in message


async def _no_sleep(_: float) -> None:
    return None


def _failure(
    reason: str,
    repeated: dict[str, int] | None = None,
) -> ExecutionMetrics:
    counts = repeated or {}
    return ExecutionMetrics(
        scenarios=1,
        recovery_success_rate=0.0,
        repeated_upstream_nodes=sum(counts.values()),
        repeated_node_counts=counts,
        failure_reason=reason,
    )


def run_execution_eval() -> ExecutionMetrics:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    try:
        SQLModel.metadata.create_all(engine)
        with Session(engine) as session:
            workflow = WorkflowRecord(
                name="execution-eval", graph=build_demo_graph()
            )
            session.add(workflow)
            session.commit()
            session.refresh(workflow)
            workflow_id = workflow.id

        executor = RunExecutor(engine, MockLLMClient(), sleep=_no_sleep)
        run = create_run(
            engine,
            workflow_id,
            [FaultSpec(node_id="review", kind="error", times=1)],
        )
        asyncio.run(executor.execute(run.id))

        with Session(engine) as session:
            current = session.get(RunRecord, run.id)
            if current is None or current.status != "failed":
                return _failure(
                    "首次执行未按预期失败: "
                    f"{current.status if current else 'run missing'}"
                )
            run_count = len(session.exec(select(RunRecord)).all())
        if run_count != 1:
            return _failure(f"首次执行后 run 数量异常: {run_count}")
        if not _review_fault_matches(engine, run.id):
            return _failure("首次失败不是预期的 Review 故障注入")

        before = _successful_attempts(engine, run.id)
        before_ids = _successful_node_run_ids(engine, run.id)
        asyncio.run(executor.resume(run.id, "review"))
        after = _successful_attempts(engine, run.id)
        after_ids = _successful_node_run_ids(engine, run.id)
        repeated = {
            node: max(after[node] - before[node], 0) for node in UPSTREAM
        }
        repeated_total = sum(repeated.values())

        with Session(engine) as session:
            current = session.get(RunRecord, run.id)
            run_count = len(session.exec(select(RunRecord)).all())
            if current is None or current.status != "success":
                return _failure(
                    "恢复后 run 未成功: "
                    f"{current.status if current else 'run missing'}",
                    repeated,
                )
        if run_count != 1:
            return _failure(f"resume 后 run 数量异常: {run_count}", repeated)
        if not before_ids <= after_ids:
            return _failure(
                "恢复重置了原有成功 NodeRunRecord", repeated
            )
        if repeated_total > 0:
            detail = ", ".join(
                f"{node}={count}"
                for node, count in repeated.items()
                if count > 0
            )
            return _failure(f"上游节点重复执行: {detail}", repeated)

        return ExecutionMetrics(
            scenarios=1,
            recovery_success_rate=1.0,
            repeated_upstream_nodes=0,
            repeated_node_counts={},
        )
    except Exception as exc:
        return _failure(f"{type(exc).__name__}: {exc}")
    finally:
        engine.dispose()
