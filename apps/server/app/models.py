from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel
from sqlalchemy import JSON, Column, UniqueConstraint
from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def ensure_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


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


class RunStatus(str, Enum):
    pending = "pending"
    queued = "queued"
    running = "running"
    success = "success"
    failed = "failed"


class NodeRunStatus(str, Enum):
    pending = "pending"
    queued = "queued"
    running = "running"
    success = "success"
    failed = "failed"
    skipped = "skipped"


FaultKind = Literal["error", "timeout", "bad_output"]


class FaultSpec(APIModel):
    node_id: str
    kind: FaultKind
    times: int = 1


class RunCreate(APIModel):
    faults: list[FaultSpec] = Field(default_factory=list)


class NodeRun(APIModel):
    id: str
    run_id: str
    node_id: str
    attempt: int
    status: NodeRunStatus
    input: dict[str, Any] = Field(default_factory=dict)
    output: dict[str, Any] = Field(default_factory=dict)
    logs: list[dict[str, Any]] = Field(default_factory=list)
    error: dict[str, Any] | None = None
    tokens: int = 0
    cost: float = 0.0
    started_at: datetime | None = None
    ended_at: datetime | None = None


class RunSummary(APIModel):
    id: str
    workflow_id: str
    status: RunStatus
    llm_mode: str = "mock"
    started_at: datetime | None = None
    ended_at: datetime | None = None


class RunDetail(APIModel):
    id: str
    workflow_id: str
    status: RunStatus
    llm_mode: str = "mock"
    faults: list[FaultSpec]
    started_at: datetime | None = None
    ended_at: datetime | None = None
    node_runs: list[NodeRun] = Field(default_factory=list)
    last_event_seq: int = 0


class RunEvent(APIModel):
    run_id: str
    node_id: str | None = None
    attempt: int | None = None
    seq: int
    ts: datetime
    type: str
    data: dict[str, Any] = Field(default_factory=dict)


class RunRecord(SQLModel, table=True):
    __tablename__ = "runs"

    id: str = Field(default_factory=lambda: str(uuid4()), primary_key=True)
    workflow_id: str = Field(index=True)
    workflow_snapshot: dict[str, Any] = Field(
        default_factory=dict, sa_column=Column(JSON)
    )
    status: str = "queued"
    llm_mode: str = "mock"
    faults: list[dict[str, Any]] = Field(
        default_factory=list, sa_column=Column(JSON)
    )
    started_at: datetime | None = None
    ended_at: datetime | None = None


class NodeRunRecord(SQLModel, table=True):
    __tablename__ = "node_runs"
    __table_args__ = (
        UniqueConstraint("run_id", "node_id", "attempt", name="uq_node_run_attempt"),
    )

    id: str = Field(default_factory=lambda: str(uuid4()), primary_key=True)
    run_id: str = Field(index=True)
    node_id: str
    attempt: int = 1
    status: str = "pending"
    input: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    output: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    logs: list[dict[str, Any]] = Field(
        default_factory=list, sa_column=Column(JSON)
    )
    error: dict[str, Any] | None = Field(
        default=None, sa_column=Column(JSON, nullable=True)
    )
    tokens: int = 0
    cost: float = 0.0
    started_at: datetime | None = None
    ended_at: datetime | None = None


class RunEventRecord(SQLModel, table=True):
    __tablename__ = "run_events"
    __table_args__ = (UniqueConstraint("run_id", "seq", name="uq_run_event_seq"),)

    id: str = Field(default_factory=lambda: str(uuid4()), primary_key=True)
    run_id: str = Field(index=True)
    seq: int
    type: str
    payload: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    created_at: datetime = Field(default_factory=utcnow)
