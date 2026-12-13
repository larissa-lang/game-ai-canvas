from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel
from sqlalchemy import JSON, Column
from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class APIModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class Position(APIModel):
    x: float
    y: float


class WFNode(APIModel):
    id: str
    type: str
    position: Position
    config: dict[str, Any] = Field(default_factory=dict)


class WFEdge(APIModel):
    id: str
    source: str
    source_port: str
    target: str
    target_port: str


class WorkflowCreate(APIModel):
    name: str
    nodes: list[WFNode] = Field(default_factory=list)
    edges: list[WFEdge] = Field(default_factory=list)


class WorkflowUpdate(APIModel):
    # PUT 是全量更新：四个字段全部必填，version 不允许省略。
    name: str
    version: int
    nodes: list[WFNode]
    edges: list[WFEdge]


class Workflow(APIModel):
    id: str
    name: str
    version: int
    nodes: list[WFNode]
    edges: list[WFEdge]
    created_at: datetime
    updated_at: datetime


class WorkflowSummary(APIModel):
    id: str
    name: str
    version: int
    updated_at: datetime


class WorkflowRecord(SQLModel, table=True):
    __tablename__ = "workflows"

    id: str = Field(default_factory=lambda: str(uuid4()), primary_key=True)
    name: str
    version: int = 1
    graph: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)
