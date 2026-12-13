from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    Query,
    Request,
    status,
)
from sqlalchemy import update
from sqlmodel import Session

from app.db import get_session
from app.engine.runner import (
    NodeNotFound,
    ResumeUpstreamNotSuccess,
    RunNotFound,
    RunNotResumable,
)
from app.models import (
    RunCreate,
    RunDetail,
    RunRecord,
    RunSummary,
    WorkflowRecord,
)
from app.services.runs import (
    InvalidRunGraph,
    WorkflowNotFound,
    create_run,
    get_run_detail,
    list_run_summaries,
    to_summary,
    validate_resume,
)

router = APIRouter(prefix="/api", tags=["runs"])


def _not_found(code: str, message: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail={"code": code, "message": message},
    )


@router.post(
    "/workflows/{workflow_id}/runs",
    response_model=RunSummary,
    status_code=status.HTTP_201_CREATED,
)
def start_run(
    workflow_id: str,
    payload: RunCreate,
    background: BackgroundTasks,
    request: Request,
) -> RunSummary:
    try:
        run = create_run(
            request.app.state.engine,
            workflow_id,
            payload.faults,
            request.app.state.llm_mode,
        )
    except WorkflowNotFound:
        raise _not_found("E_WORKFLOW_NOT_FOUND", "工作流不存在")
    except InvalidRunGraph as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "E_INVALID_RUN_GRAPH",
                "message": "运行前校验失败",
                "errors": [
                    {
                        "code": error.code,
                        "message": error.message,
                        "path": error.path,
                    }
                    for error in exc.errors
                ],
            },
        )
    background.add_task(request.app.state.run_executor.execute, run.id)
    return to_summary(run)


@router.get(
    "/workflows/{workflow_id}/runs",
    response_model=list[RunSummary],
)
def list_runs(
    workflow_id: str,
    session: Session = Depends(get_session),
    limit: int = Query(default=20, ge=1, le=100),
) -> list[RunSummary]:
    if session.get(WorkflowRecord, workflow_id) is None:
        raise _not_found("E_WORKFLOW_NOT_FOUND", "工作流不存在")
    return list_run_summaries(session, workflow_id, limit)


@router.get("/runs/{run_id}", response_model=RunDetail)
def get_run(
    run_id: str,
    session: Session = Depends(get_session),
) -> RunDetail:
    detail = get_run_detail(session, run_id)
    if detail is None:
        raise _not_found("E_RUN_NOT_FOUND", "运行不存在")
    return detail


@router.post(
    "/runs/{run_id}/resume",
    response_model=RunSummary,
    status_code=status.HTTP_202_ACCEPTED,
)
def resume_run(
    run_id: str,
    background: BackgroundTasks,
    request: Request,
    from_node_id: str = Query(alias="from"),
) -> RunSummary:
    try:
        validate_resume(request.app.state.engine, run_id, from_node_id)
    except RunNotFound:
        raise _not_found("E_RUN_NOT_FOUND", "运行不存在")
    except NodeNotFound:
        raise _not_found("E_NODE_NOT_FOUND", "恢复起点节点不存在")
    except RunNotResumable:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "E_RUN_NOT_RESUMABLE",
                "message": "运行不可恢复",
            },
        )
    except ResumeUpstreamNotSuccess as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "E_RESUME_UPSTREAM_NOT_SUCCESS",
                "message": f"上游节点未成功: {exc}",
            },
        )

    with Session(request.app.state.engine) as session:
        # 条件 UPDATE 保证并发恢复只有一个请求成功。
        result = session.execute(
            update(RunRecord)
            .where(
                RunRecord.id == run_id,
                RunRecord.status == "failed",
            )
            .values(status="queued")
            .execution_options(synchronize_session=False)
        )
        if result.rowcount == 0:
            session.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "E_RUN_NOT_RESUMABLE",
                    "message": "运行不可恢复或已被其他请求恢复",
                },
            )
        session.commit()
        run = session.get(RunRecord, run_id)
        if run is None:  # 条件更新成功后理论上不可达
            raise _not_found("E_RUN_NOT_FOUND", "运行不存在")
        summary = to_summary(run)

    background.add_task(
        request.app.state.run_executor.resume,
        run_id,
        from_node_id,
    )
    return summary
