from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class APIModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class PortType(str, Enum):
    text = "text"
    json = "json"
    image = "image"
    code = "code"
    model3d = "model3d"
    report = "report"


NodeCategory = Literal["task", "agent", "preview"]


class PortSpec(APIModel):
    name: str
    type: PortType
    required: bool = False


class NodeSpec(APIModel):
    type: str
    title: str
    category: NodeCategory
    inputs: list[PortSpec]
    outputs: list[PortSpec]
    config_schema: dict[str, Any]
    default_config: dict[str, Any]


def _agent_defaults() -> dict[str, Any]:
    return {
        "prompt": "",
        "model": "mock-model",
        "tools": [],
        "retry": {"max": 0, "backoffMs": 0},
    }


def _agent_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "prompt": {"type": "string"},
            "model": {"type": "string"},
            "tools": {"type": "array", "items": {"type": "string"}},
            "retry": {
                "type": "object",
                "properties": {
                    "max": {"type": "integer", "minimum": 0},
                    "backoffMs": {"type": "integer", "minimum": 0},
                },
            },
        },
    }


REGISTRY: dict[str, NodeSpec] = {
    "task.input": NodeSpec(
        type="task.input",
        title="任务输入",
        category="task",
        inputs=[],
        outputs=[PortSpec(name="text", type="text")],
        config_schema={"type": "object", "properties": {"text": {"type": "string"}}},
        default_config={"text": ""},
    ),
    "agent.requirement": NodeSpec(
        type="agent.requirement",
        title="需求分析",
        category="agent",
        inputs=[PortSpec(name="input", type="text", required=True)],
        outputs=[PortSpec(name="spec", type="json")],
        config_schema=_agent_schema(),
        default_config=_agent_defaults(),
    ),
    "agent.art": NodeSpec(
        type="agent.art",
        title="美术",
        category="agent",
        inputs=[PortSpec(name="spec", type="json", required=True)],
        outputs=[
            PortSpec(name="image", type="image"),
            PortSpec(name="asset_manifest", type="json"),
        ],
        config_schema=_agent_schema(),
        default_config=_agent_defaults(),
    ),
    "agent.code": NodeSpec(
        type="agent.code",
        title="代码",
        category="agent",
        inputs=[
            PortSpec(name="spec", type="json", required=True),
            PortSpec(name="asset_manifest", type="json", required=True),
        ],
        outputs=[PortSpec(name="code", type="code")],
        config_schema=_agent_schema(),
        default_config=_agent_defaults(),
    ),
    "agent.review": NodeSpec(
        type="agent.review",
        title="Review",
        category="agent",
        inputs=[
            PortSpec(name="spec", type="json", required=True),
            PortSpec(name="image", type="image"),
            PortSpec(name="code", type="code", required=True),
        ],
        outputs=[PortSpec(name="report", type="report")],
        config_schema=_agent_schema(),
        default_config=_agent_defaults(),
    ),
}


def get_spec(node_type: str) -> NodeSpec | None:
    return REGISTRY.get(node_type)


def list_specs() -> list[NodeSpec]:
    return list(REGISTRY.values())
