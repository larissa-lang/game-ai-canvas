from pathlib import Path

from fastapi import FastAPI
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlmodel import SQLModel

from app import models  # noqa: F401  # 确保 SQLModel 表注册
from app.api.health import router as health_router
from app.api.node_types import router as node_types_router
from app.api.workflows import router as workflows_router
from app.config import settings


def create_app(engine: Engine | None = None) -> FastAPI:
    if engine is None:
        if settings.database_url.startswith("sqlite:///./"):
            Path("data").mkdir(exist_ok=True)
        engine = create_engine(
            settings.database_url,
            connect_args={"check_same_thread": False},
        )
    SQLModel.metadata.create_all(engine)

    app = FastAPI(title="Game AI Canvas", version="0.1.0")
    app.state.engine = engine
    app.include_router(health_router)
    app.include_router(node_types_router)
    app.include_router(workflows_router)
    return app
