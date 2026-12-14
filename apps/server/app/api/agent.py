from fastapi import APIRouter, HTTPException, Request, status
from sse_starlette.sse import EventSourceResponse, ServerSentEvent

from app.agent.ops import AgentRequest, AgentResponse
from app.agent.planner import (
    AgentPlanFailed,
    AgentPlanner,
    WorkflowVersionConflict,
)
from app.llm.base import LLMError
from app.services.runs import WorkflowNotFound

router = APIRouter(prefix="/api", tags=["agent"])


@router.post(
    "/workflows/{workflow_id}/agent",
    responses={
        200: {
            "model": AgentResponse,
            "description": "先完成整批校验，再按顺序发送 agent_op 与 agent_finished",
            "content": {"text/event-stream": {}},
        }
    },
)
async def run_agent(
    workflow_id: str,
    payload: AgentRequest,
    request: Request,
) -> EventSourceResponse:
    planner: AgentPlanner = request.app.state.agent_planner
    try:
        result = await planner.run(workflow_id, payload)
    except WorkflowNotFound:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "E_WORKFLOW_NOT_FOUND",
                "message": "工作流不存在",
            },
        )
    except WorkflowVersionConflict:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "E_VERSION_CONFLICT",
                "message": "工作流版本已变化，请刷新后重试",
            },
        )
    except AgentPlanFailed as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "E_AGENT_INVALID_OPS",
                "message": "Agent 未能生成合法操作",
                "errors": [
                    {
                        "code": getattr(error, "code", "E_AGENT_OUTPUT"),
                        "message": getattr(error, "message", str(error)),
                        "path": getattr(error, "path", None),
                    }
                    for error in exc.errors
                ],
            },
        )
    except LLMError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={
                "code": "E_LLM_FAILED",
                "message": str(exc),
            },
        )

    result = result.model_copy(
        update={"llm_mode": request.app.state.llm_mode}
    )

    async def events():
        for index, op in enumerate(result.ops, start=1):
            yield ServerSentEvent(
                id=str(index),
                event="agent_op",
                data=op.model_dump_json(by_alias=True),
            )
        yield ServerSentEvent(
            id=str(len(result.ops) + 1),
            event="agent_finished",
            data=result.model_dump_json(by_alias=True),
        )

    return EventSourceResponse(events())
