from pathlib import Path

from fastapi import FastAPI
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlmodel import SQLModel

from app import models  # noqa: F401  # 确保 SQLModel 表注册
from app.agent.planner import AgentPlanner
from app.api.agent import router as agent_router
from app.api.health import router as health_router
from app.api.node_types import router as node_types_router
from app.api.run_events import router as run_events_router
from app.api.runs import router as runs_router
from app.api.workflows import router as workflows_router
from app.config import settings
from app.engine.runner import RunExecutor
from app.llm.base import LLMClient
from app.llm.factory import build_llm_client
from app.services.runs import mark_orphan_runs_failed


def create_app(
    engine: Engine | None = None,
    llm_client: LLMClient | None = None,
    llm_mode: str | None = None,
) -> FastAPI:
    if engine is None:
        if settings.database_url.startswith("sqlite:///./"):
            Path("data").mkdir(exist_ok=True)
        engine = create_engine(
            settings.database_url,
            connect_args={"check_same_thread": False},
        )
    SQLModel.metadata.create_all(engine)
    # 单用户本地应用：启动时把上次进程遗留的 running/queued 运行标记失败。
    mark_orphan_runs_failed(engine)

    app = FastAPI(title="Game AI Canvas", version="0.1.0")
    app.state.engine = engine
    app.state.llm_mode = llm_mode or settings.llm_mode
    app.state.llm_client = llm_client or build_llm_client(settings)
    app.state.run_executor = RunExecutor(engine, app.state.llm_client)
    app.state.agent_planner = AgentPlanner(engine, app.state.llm_client)
    app.include_router(health_router)
    app.include_router(node_types_router)
    app.include_router(workflows_router)
    app.include_router(runs_router)
    app.include_router(run_events_router)
    app.include_router(agent_router)
    return app
