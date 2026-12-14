from typing import Annotated, Any, Literal

from pydantic import Field, TypeAdapter

from app.models import APIModel, Position, WFEdge, WFNode


class AddNodeOp(APIModel):
    op: Literal["add_node"] = "add_node"
    node_type: str
    id: str | None = None
    position: Position | None = None
    config: dict[str, Any] | None = None


class RemoveNodeOp(APIModel):
    op: Literal["remove_node"] = "remove_node"
    id: str


class ConnectOp(APIModel):
    op: Literal["connect"] = "connect"
    source: str
    source_port: str
    target: str
    target_port: str


class DisconnectOp(APIModel):
    op: Literal["disconnect"] = "disconnect"
    edge_id: str


class UpdateConfigOp(APIModel):
    op: Literal["update_config"] = "update_config"
    id: str
    patch: dict[str, Any]


AgentOp = Annotated[
    AddNodeOp | RemoveNodeOp | ConnectOp | DisconnectOp | UpdateConfigOp,
    Field(discriminator="op"),
]

AGENT_OPS_ADAPTER = TypeAdapter(list[AgentOp])


class AgentRequest(APIModel):
    message: str
    version: int
    locked_node_ids: list[str] = Field(default_factory=list)
    model: str = "mock-model"


class AgentResponse(APIModel):
    message: str
    ops: list[AgentOp]
    nodes: list[WFNode]
    edges: list[WFEdge]
    attempts: int
    version: int
    tokens: int = 0
    cost: float = 0.0
    llm_mode: str = "mock"
