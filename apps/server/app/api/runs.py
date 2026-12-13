from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    Request,
    status,
)
from sqlmodel import Session

from app.db import get_session
from app.models import RunCreate, RunDetail, RunSummary, WorkflowRecord
from app.services.runs import (
    InvalidRunGraph,
    WorkflowNotFound,
    create_run,
    get_run_detail,
    list_run_summaries,
    to_summary,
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
) -> list[RunSummary]:
    if session.get(WorkflowRecord, workflow_id) is None:
        raise _not_found("E_WORKFLOW_NOT_FOUND", "工作流不存在")
    return list_run_summaries(session, workflow_id)


@router.get("/runs/{run_id}", response_model=RunDetail)
def get_run(
    run_id: str,
    session: Session = Depends(get_session),
) -> RunDetail:
    detail = get_run_detail(session, run_id)
    if detail is None:
        raise _not_found("E_RUN_NOT_FOUND", "运行不存在")
    return detail
