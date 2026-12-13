import asyncio

from fastapi import APIRouter, HTTPException, Request, status
from sqlmodel import Session
from sse_starlette.sse import EventSourceResponse, ServerSentEvent

from app.engine.events import list_events
from app.models import RunEvent, RunRecord

router = APIRouter(prefix="/api", tags=["runs"])


def _not_found(code: str, message: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail={"code": code, "message": message},
    )


@router.get(
    "/runs/{run_id}/events",
    response_class=EventSourceResponse,
    responses={
        200: {
            "model": RunEvent,
            "description": "SSE 事件流；id 为 seq，event 为事件类型",
            "content": {"text/event-stream": {}},
        }
    },
)
async def run_events(run_id: str, request: Request) -> EventSourceResponse:
    with Session(request.app.state.engine) as session:
        if session.get(RunRecord, run_id) is None:
            raise _not_found("E_RUN_NOT_FOUND", "运行不存在")
    return EventSourceResponse(event_stream(request, run_id))


async def event_stream(request: Request, run_id: str):
    last_raw = (
        request.headers.get("Last-Event-ID")
        or request.query_params.get("lastEventId")
        or "0"
    )
    try:
        last = max(int(last_raw), 0)
    except ValueError:
        last = 0

    while True:
        with Session(request.app.state.engine) as session:
            events = list_events(session, run_id, after_seq=last)
            run = session.get(RunRecord, run_id)
        for event in events:
            last = event.seq
            yield ServerSentEvent(
                id=str(event.seq),
                event=event.type,
                data=event.model_dump_json(by_alias=True),
            )
        if run is None:
            return
        if run.status in {"success", "failed"}:
            # 执行器先写 run_finished 再提交状态。这里再确认一次，
            # 防御旧数据中“状态已结束但最终事件尚未读出”的窗口。
            for _ in range(10):
                with Session(request.app.state.engine) as session:
                    extra = list_events(session, run_id, after_seq=last)
                if not extra:
                    break
                for event in extra:
                    last = event.seq
                    yield ServerSentEvent(
                        id=str(event.seq),
                        event=event.type,
                        data=event.model_dump_json(by_alias=True),
                    )
                if any(event.type == "run_finished" for event in extra):
                    break
            return
        if await request.is_disconnected():
            return
        await asyncio.sleep(0.1)
