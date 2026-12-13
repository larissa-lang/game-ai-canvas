from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import update
from sqlmodel import Session, select

from app.db import get_session
from app.models import (
    Workflow,
    WorkflowCreate,
    WorkflowRecord,
    WorkflowSummary,
    WorkflowUpdate,
    utcnow,
)
from app.validation import validate_graph

router = APIRouter(prefix="/api", tags=["workflows"])


def _to_workflow(record: WorkflowRecord) -> Workflow:
    graph = record.graph or {}
    return Workflow(
        id=record.id,
        name=record.name,
        version=record.version,
        nodes=graph.get("nodes", []),
        edges=graph.get("edges", []),
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


def _not_found() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail={"code": "E_NOT_FOUND", "message": "工作流不存在"},
    )


@router.get("/workflows", response_model=list[WorkflowSummary])
def list_workflows(session: Session = Depends(get_session)) -> list[WorkflowSummary]:
    records = session.exec(
        select(WorkflowRecord).order_by(WorkflowRecord.updated_at.desc())
    ).all()
    return [
        WorkflowSummary(
            id=record.id,
            name=record.name,
            version=record.version,
            updated_at=record.updated_at,
        )
        for record in records
    ]


@router.post("/workflows", response_model=Workflow, status_code=status.HTTP_201_CREATED)
def create_workflow(
    payload: WorkflowCreate, session: Session = Depends(get_session)
) -> Workflow:
    _validate(payload.nodes, payload.edges)
    record = WorkflowRecord(
        name=payload.name,
        version=1,
        graph={
            "nodes": [node.model_dump(by_alias=True) for node in payload.nodes],
            "edges": [edge.model_dump(by_alias=True) for edge in payload.edges],
        },
    )
    session.add(record)
    session.commit()
    session.refresh(record)
    return _to_workflow(record)


@router.get("/workflows/{workflow_id}", response_model=Workflow)
def get_workflow(workflow_id: str, session: Session = Depends(get_session)) -> Workflow:
    record = session.get(WorkflowRecord, workflow_id)
    if record is None:
        raise _not_found()
    return _to_workflow(record)


@router.put("/workflows/{workflow_id}", response_model=Workflow)
def update_workflow(
    workflow_id: str,
    payload: WorkflowUpdate,
    session: Session = Depends(get_session),
) -> Workflow:
    _validate(payload.nodes, payload.edges)

    graph = {
        "nodes": [node.model_dump(by_alias=True) for node in payload.nodes],
        "edges": [edge.model_dump(by_alias=True) for edge in payload.edges],
    }
    # 单条条件 UPDATE：只有 id 与 version 同时匹配才会写入，并发下最多一个请求成功。
    statement = (
        update(WorkflowRecord)
        .where(
            WorkflowRecord.id == workflow_id,
            WorkflowRecord.version == payload.version,
        )
        .values(
            name=payload.name,
            version=WorkflowRecord.version + 1,
            graph=graph,
            updated_at=utcnow(),
        )
    )
    # 关闭 identity-map 同步，避免在条件更新后读到会话内旧对象；commit 后再重新查询。
    result = session.execute(statement.execution_options(synchronize_session=False))
    if result.rowcount == 0:
        session.rollback()
        if session.get(WorkflowRecord, workflow_id) is None:
            raise _not_found()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "E_VERSION_CONFLICT",
                "message": f"版本冲突：期望版本 {payload.version}",
            },
        )

    session.commit()
    record = session.get(WorkflowRecord, workflow_id)
    if record is None:  # 条件更新成功后理论上不可达
        raise _not_found()
    return _to_workflow(record)


@router.delete("/workflows/{workflow_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_workflow(workflow_id: str, session: Session = Depends(get_session)) -> Response:
    record = session.get(WorkflowRecord, workflow_id)
    if record is None:
        raise _not_found()
    session.delete(record)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _validate(nodes, edges) -> None:
    errors = validate_graph(nodes, edges)
    if errors:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "E_INVALID_GRAPH",
                "message": "工作流图校验失败",
                "errors": [
                    {"code": error.code, "message": error.message, "path": error.path}
                    for error in errors
                ],
            },
        )
