from sqlalchemy import update
from sqlalchemy.engine import Engine
from sqlmodel import Session, func, select

from app.engine.events import RunEventWriter
from app.engine.runner import (
    NodeNotFound,
    ResumeUpstreamNotSuccess,
    RunNotFound,
    RunNotResumable,
    latest_node_runs,
)
from app.models import (
    FaultSpec,
    NodeRun,
    NodeRunRecord,
    RunDetail,
    RunEventRecord,
    RunRecord,
    RunSummary,
    WFEdge,
    WFNode,
    WorkflowRecord,
    utcnow,
)
from app.validation import ValidationError, validate_for_run


class WorkflowNotFound(Exception):
    pass


class InvalidRunGraph(Exception):
    def __init__(self, errors: list[ValidationError]):
        super().__init__("invalid run graph")
        self.errors = errors


def create_run(
    engine: Engine,
    workflow_id: str,
    faults: list[FaultSpec],
    llm_mode: str = "mock",
) -> RunRecord:
    with Session(engine) as session:
        workflow = session.get(WorkflowRecord, workflow_id)
        if workflow is None:
            raise WorkflowNotFound()
        graph = workflow.graph or {}
        nodes = [WFNode.model_validate(item) for item in graph.get("nodes", [])]
        edges = [WFEdge.model_validate(item) for item in graph.get("edges", [])]
        if not nodes:
            raise InvalidRunGraph(
                [ValidationError("E_EMPTY_WORKFLOW", "工作流没有节点", "nodes")]
            )
        node_ids = {node.id for node in nodes}
        bad_faults = [fault for fault in faults if fault.node_id not in node_ids]
        if bad_faults:
            raise InvalidRunGraph(
                [
                    ValidationError(
                        "E_BAD_REF",
                        f"故障注入节点不存在: {fault.node_id}",
                        "faults",
                    )
                    for fault in bad_faults
                ]
            )
        errors = validate_for_run(nodes, edges)
        if errors:
            raise InvalidRunGraph(errors)
        run = RunRecord(
            workflow_id=workflow_id,
            workflow_snapshot={
                "name": workflow.name,
                "version": workflow.version,
                "nodes": [node.model_dump(by_alias=True) for node in nodes],
                "edges": [edge.model_dump(by_alias=True) for edge in edges],
            },
            status="queued",
            llm_mode=llm_mode,
            faults=[fault.model_dump(by_alias=True) for fault in faults],
        )
        session.add(run)
        session.commit()
        session.refresh(run)
        return run


def to_summary(run: RunRecord) -> RunSummary:
    return RunSummary(
        id=run.id,
        workflow_id=run.workflow_id,
        status=run.status,
        llm_mode=run.llm_mode,
        started_at=run.started_at,
        ended_at=run.ended_at,
    )


def get_run_detail(session: Session, run_id: str) -> RunDetail | None:
    run = session.get(RunRecord, run_id)
    if run is None:
        return None
    # 先读 seq 再读节点：若两者间有新事件，last_event_seq 偏旧，SSE 会多回放一次，
    # 前端 applyRunEvent 按 seq 幂等去重，不会重复追加日志。
    last_seq = session.exec(
        select(func.max(RunEventRecord.seq)).where(
            RunEventRecord.run_id == run_id
        )
    ).one()
    node_runs = session.exec(
        select(NodeRunRecord)
        .where(NodeRunRecord.run_id == run_id)
        .order_by(NodeRunRecord.node_id, NodeRunRecord.attempt)
    ).all()
    return RunDetail(
        id=run.id,
        workflow_id=run.workflow_id,
        status=run.status,
        llm_mode=run.llm_mode,
        faults=[FaultSpec.model_validate(item) for item in run.faults],
        started_at=run.started_at,
        ended_at=run.ended_at,
        node_runs=[
            NodeRun.model_validate(item, from_attributes=True)
            for item in node_runs
        ],
        last_event_seq=int(last_seq or 0),
    )


def list_run_summaries(
    session: Session,
    workflow_id: str,
    limit: int = 20,
) -> list[RunSummary]:
    records = session.exec(
        select(RunRecord)
        .where(RunRecord.workflow_id == workflow_id)
        .order_by(RunRecord.started_at.desc())
        .limit(limit)
    ).all()
    return [to_summary(record) for record in records]


def validate_resume(engine: Engine, run_id: str, from_node_id: str) -> None:
    with Session(engine) as session:
        run = session.get(RunRecord, run_id)
        if run is None:
            raise RunNotFound(run_id)
        if run.status != "failed":
            raise RunNotResumable(run_id)
        nodes = [
            WFNode.model_validate(item)
            for item in run.workflow_snapshot.get("nodes", [])
        ]
        edges = [
            WFEdge.model_validate(item)
            for item in run.workflow_snapshot.get("edges", [])
        ]
        if from_node_id not in {node.id for node in nodes}:
            raise NodeNotFound(from_node_id)
        latest = latest_node_runs(session, run_id)
        for upstream in {
            edge.source for edge in edges if edge.target == from_node_id
        }:
            record = latest.get(upstream)
            if record is None or record.status != "success":
                raise ResumeUpstreamNotSuccess(upstream)


def mark_orphan_runs_failed(engine: Engine) -> None:
    with Session(engine) as session:
        runs = session.exec(
            select(RunRecord).where(
                RunRecord.status.in_(["running", "queued"])
            )
        ).all()
        run_ids = [run.id for run in runs]

    for run_id in run_ids:
        now = utcnow()
        with Session(engine) as session:
            run = session.get(RunRecord, run_id)
            if run is None:
                continue
            run.status = "failed"
            run.ended_at = now
            # 被中断的节点行也要置为 failed，否则前端找不到“失败节点”，无法恢复。
            session.execute(
                update(NodeRunRecord)
                .where(
                    NodeRunRecord.run_id == run_id,
                    NodeRunRecord.status.in_(["running", "queued"]),
                )
                .values(
                    status="failed",
                    error={"message": "服务重启或任务被中断", "reasons": []},
                    ended_at=now,
                )
                .execution_options(synchronize_session=False)
            )
            session.add(run)
            session.commit()
        # 补一条 run_finished，SSE/刷新后能看到明确结束状态。
        RunEventWriter(engine, run_id).emit(
            "run_finished",
            data={"status": "failed", "durationMs": 0},
        )
