from enum import Enum
from typing import Any, Literal

from app.models import APIModel


class PortType(str, Enum):
    text = "text"
    json = "json"
    image = "image"
    code = "code"
    model3d = "model3d"
    report = "report"


NodeCategory = Literal["task", "agent", "preview"]


class InputPortSpec(APIModel):
    name: str
    type: PortType
    required: bool = False


class OutputPortSpec(APIModel):
    name: str
    type: PortType


class NodeSpec(APIModel):
    type: str
    title: str
    category: NodeCategory
    inputs: list[InputPortSpec]
    outputs: list[OutputPortSpec]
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
        outputs=[OutputPortSpec(name="text", type="text")],
        config_schema={"type": "object", "properties": {"text": {"type": "string"}}},
        default_config={"text": ""},
    ),
    "agent.requirement": NodeSpec(
        type="agent.requirement",
        title="需求分析",
        category="agent",
        inputs=[InputPortSpec(name="input", type="text", required=True)],
        outputs=[OutputPortSpec(name="spec", type="json")],
        config_schema=_agent_schema(),
        default_config=_agent_defaults(),
    ),
    "agent.art": NodeSpec(
        type="agent.art",
        title="美术",
        category="agent",
        inputs=[InputPortSpec(name="spec", type="json", required=True)],
        outputs=[
            OutputPortSpec(name="image", type="image"),
            OutputPortSpec(name="asset_manifest", type="json"),
        ],
        config_schema=_agent_schema(),
        default_config=_agent_defaults(),
    ),
    "agent.code": NodeSpec(
        type="agent.code",
        title="代码",
        category="agent",
        inputs=[
            InputPortSpec(name="spec", type="json", required=True),
            InputPortSpec(name="asset_manifest", type="json", required=True),
        ],
        outputs=[OutputPortSpec(name="code", type="code")],
        config_schema=_agent_schema(),
        default_config=_agent_defaults(),
    ),
    "agent.review": NodeSpec(
        type="agent.review",
        title="Review",
        category="agent",
        inputs=[
            InputPortSpec(name="spec", type="json", required=True),
            InputPortSpec(name="image", type="image"),
            InputPortSpec(name="code", type="code", required=True),
        ],
        outputs=[OutputPortSpec(name="report", type="report")],
        config_schema=_agent_schema(),
        default_config=_agent_defaults(),
    ),
    "agent.perf": NodeSpec(
        type="agent.perf",
        title="性能优化",
        category="agent",
        inputs=[
            InputPortSpec(name="code", type="code", required=True),
            InputPortSpec(name="profiler", type="json", required=False),
        ],
        outputs=[OutputPortSpec(name="report", type="report")],
        config_schema=_agent_schema(),
        default_config=_agent_defaults(),
    ),
}


def get_spec(node_type: str) -> NodeSpec | None:
    return REGISTRY.get(node_type)


def list_specs() -> list[NodeSpec]:
    return list(REGISTRY.values())
