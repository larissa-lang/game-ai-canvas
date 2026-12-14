# Phase 3 Canvas Agent Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 实现 SPEC §7 的画布 Agent：自然语言生成 ops、服务端校验 V1–V6、失败重试修复、前端事务化应用与整体撤销，并补一个 `agent.perf` 节点支撑演示指令。

**Architecture:** Agent 只提交操作（ops），不重写整张图。后端把 ops 应用到工作流图的副本，依次执行 V1–V6 校验；整批通过后，按顺序流式发送已验证 ops，最后发送完整结果图。前端暂存 ops，收到完成事件后用一次命令历史提交整张图。LLM 调用统一经过 `LLMClient`，不做 Token 流式输出。

**Tech Stack:** Python 3.11 / FastAPI / SQLModel / pydantic v2 / jsonschema / React 18 / TypeScript strict / zustand / Vite / vitest / openapi-typescript。

**Spec:** `docs/SPEC.md` §7（画布 Agent 操作协议与 V1–V6 校验）。§8 评测不在本阶段。

## 前置条件

Phase 2（执行引擎与运行体验）已完成并合入。本计划依赖以下既有成果：

- `app.services.runs.WorkflowNotFound`
- `apps/web/src/api/workflowActions.ts` 的 `saveCurrentWorkflow`
- `app.state.llm_mode` / `app.state.llm_client`（由 `create_app` 注入）
- `RunPanel`、`RightSidebar` 及其样式
- 现有 `validate_graph`、`InputPortSpec` / `OutputPortSpec` 注册表模型
- `app/engine/executors.py` 已导入 `json`

## Global Constraints

- 唯一需求来源是 `docs/SPEC.md`；不实现 §8 评测、不做 CRDT/多用户。
- 先给计划，用户确认后才改代码；每个 Task 独立测试与提交。
- 前端禁止 `any`；运行 `tsc --noEmit`。
- 执行引擎、校验规则、ops 应用必须有单元测试。
- 所有 LLM 调用统一走 `app/llm` 的 `LLMClient`。
- 不引入大依赖。`jsonschema` 已随 LiteLLM 安装（4.26.0），本阶段显式写入 `requirements.txt`。
- Agent 返回采用最小化 ops 流：整批 ops 全部生成并通过 V1–V6 校验后，才按顺序流式发送；前端只暂存 ops，收到 `agent_finished` 后一次性 `commitSnapshot`，不逐个应用、不做节点逐个出现的动画。
- 不实现 LLM Token 流式输出、不展示思考过程、不改造运行引擎的 SSE。
- 节点锁为请求级 `lockedNodeIds`（当前选中节点），不做跨标签页持久锁。
- Agent 运行前先保存脏画布，保证服务端图与前端一致。
- 不编造已实现能力；未实现内容写进 README 的 Known Limitations。

## V1–V6 规则与测试映射

| 规则 | 校验要求 | 错误码 |
|---|---|---|
| V1 | `nodeType` 必须存在于注册表 | `E_UNKNOWN_TYPE` |
| V2 | 节点/连线引用必须存在，ID 不得重复 | `E_BAD_REF` |
| V3 | 端口必须存在且类型兼容 | `E_PORT_MISMATCH` |
| V4 | 不得产生环 | `E_CYCLE` |
| V5 | `config` 必须通过 `configSchema` | `E_BAD_CONFIG` |
| V6 | 保护用户正在编辑的锁定节点本身；允许新增连线 | `E_NODE_LOCKED` |

V6 具体语义：对 `lockedNodeIds` 中的节点——

- 禁止：`remove_node`、`update_config`、`disconnect` 触及它的已有连线、`add_node` 使用已锁定的 id，以及 `remove_node` 级联删除锁定节点的关联边（删除其邻居节点也算）。
- 允许：`connect` 新增连线，不论锁定节点作为 source 还是 target。

理由：主演示「在代码后面加一个性能 Agent」在用户选中代码节点时也必须成功。

- 每条规则在 `tests/test_agent_ops.py` 中至少有一个独立测试。
- V3 复用现有 `validate_graph`：端口存在性、类型兼容；单输入重复连接继续返回现有的 `E_PORT_OCCUPIED`。
- 输出可连接多个下游，测试确认不会误判。
- V4 复用现有 `has_cycle`。
- 不重复实现已有校验逻辑。

## AddNode 配置语义

- `add_node` 未传 `config`：使用注册表中的 `defaultConfig`。
- `add_node` 传入 `config`：视为完整配置，必须通过 `configSchema`；不做深度合并。
- `update_config`：按现有约定做顶层 `patch` 合并，不引入递归合并。
- mock 与 replay fixture 不传 `config`，统一使用默认配置。

## File Structure

**后端新增**
- `apps/server/app/agent/__init__.py`：模块标记
- `apps/server/app/agent/ops.py`：ops / Agent 请求响应模型
- `apps/server/app/agent/apply.py`：纯函数应用 ops 与 V1–V6 校验
- `apps/server/app/agent/planner.py`：Agent 提示词、LLM 调用、修复循环
- `apps/server/app/api/agent.py`：Agent API

**后端修改**
- `apps/server/requirements.txt`：显式声明 `jsonschema`
- `apps/server/app/registry/specs.py`：新增 `agent.perf`
- `apps/server/app/engine/executors.py`：`execute_perf`
- `apps/server/app/llm/mock.py`：perf 输出、动态 agent 输出
- `apps/server/fixtures/llm/demo.jsonl`：perf / agent / agent_repair 演示数据
- `apps/server/app/factory.py`：挂载 Agent planner 与路由
- `apps/server/tests/test_registry.py`、`test_node_types_api.py`、`test_executors.py`：同步新节点

**前端新增**
- `apps/web/src/api/agentStream.ts`：POST SSE 解析与 ops 暂存
- `apps/web/src/components/AgentPanel.tsx`：聊天框与事务提交
- `apps/web/src/components/agentApply.ts`：revision 保护 helper
- `apps/web/src/components/agentApply.test.ts`

**前端修改**
- `apps/web/src/api/schema.d.ts`：重新生成
- `apps/web/src/api/types.ts`：Agent 类型
- `apps/web/src/api/client.ts`：`apiErrorFromResponse`
- `apps/web/src/components/RightSidebar.tsx`：增加「Agent」tab
- `apps/web/src/styles.css`：聊天框样式
- `apps/web/src/store/workflowStore.test.ts`：Agent 事务撤销测试

**文档**
- `README.md`
- `docs/phase3-demo.md`

## Task Dependencies

```text
Task 0 (ops + V1–V6)
  └─ Task 1 (agent.perf)
       └─ Task 2 (planner + mock/replay)
            └─ Task 3 (streaming API)
                 └─ Task 4 (frontend)
                      └─ Task 5 (E2E + docs)
```

Task 2 的 mock/测试会生成 `agent.perf`，因此必须先完成 Task 1。

---

### Task 0: ops 模型、ops 应用与 V1–V6 校验

**Files:**
- Create: `apps/server/app/agent/__init__.py`
- Create: `apps/server/app/agent/ops.py`
- Create: `apps/server/app/agent/apply.py`
- Create: `apps/server/tests/test_agent_ops.py`
- Modify: `apps/server/requirements.txt`

**Interfaces:**
- Consumes: `app.models.WFNode`、`WFEdge`、`Position`；`app.registry.specs.get_spec`；`app.validation.validate_graph`。
- Produces:
  - `AgentOp`（`add_node | remove_node | connect | disconnect | update_config` 的 discriminated union）
  - `AddNodeOp(node_type, id=None, position=None, config=None)`
  - `RemoveNodeOp(id)`
  - `ConnectOp(source, source_port, target, target_port)`
  - `DisconnectOp(edge_id)`
  - `UpdateConfigOp(id, patch)`
  - `AgentRequest(message, version, locked_node_ids=[], model="mock-model")`
  - `AgentResponse(message, ops, nodes, edges, attempts, version, tokens=0, cost=0.0, llm_mode="mock")`
  - `OpError(code, message, path=None)`、`OpValidationError(errors)`
  - `apply_ops(nodes, edges, ops, locked_node_ids=()) -> tuple[list[WFNode], list[WFEdge], list[AgentOp]]`

- [ ] **Step 1: 写 failing ops 测试**

`apps/server/tests/test_agent_ops.py`：

```python
import pytest

from app.agent.apply import OpValidationError, apply_ops
from app.agent.ops import (
    AddNodeOp,
    ConnectOp,
    DisconnectOp,
    RemoveNodeOp,
    UpdateConfigOp,
)
from app.models import Position, WFEdge, WFNode


def base_graph() -> tuple[list[WFNode], list[WFEdge]]:
    agent_config = {
        "prompt": "",
        "model": "mock-model",
        "tools": [],
        "retry": {"max": 0, "backoffMs": 0},
    }
    nodes = [
        WFNode(
            id="task",
            type="task.input",
            position=Position(x=0, y=0),
            config={"text": "make a game"},
        ),
        WFNode(
            id="req",
            type="agent.requirement",
            position=Position(x=200, y=0),
            config=agent_config,
        ),
        WFNode(
            id="code",
            type="agent.code",
            position=Position(x=400, y=0),
            config=agent_config,
        ),
    ]
    edges = [
        WFEdge(
            id="e1",
            source="task",
            source_port="text",
            target="req",
            target_port="input",
        ),
        WFEdge(
            id="e2",
            source="req",
            source_port="spec",
            target="code",
            target_port="spec",
        ),
    ]
    return nodes, edges


def error_codes(exc: OpValidationError) -> set[str]:
    return {error.code for error in exc.errors}


def test_add_node_assigns_id_and_defaults() -> None:
    nodes, edges = base_graph()
    result_nodes, result_edges, applied = apply_ops(
        nodes, edges, [AddNodeOp(node_type="agent.review")]
    )

    assert len(result_nodes) == 4
    assert len(result_edges) == 2
    added = result_nodes[-1]
    assert added.type == "agent.review"
    assert added.id
    assert added.config["retry"] == {"max": 0, "backoffMs": 0}
    assert applied[0].op == "add_node"
    assert applied[0].id == added.id


def test_add_node_explicit_id_and_config() -> None:
    nodes, edges = base_graph()
    result_nodes, _, _ = apply_ops(
        nodes,
        edges,
        [
            AddNodeOp(
                node_type="task.input",
                id="task2",
                position=Position(x=10, y=20),
                config={"text": "second"},
            )
        ],
    )
    assert result_nodes[-1].id == "task2"
    assert result_nodes[-1].config == {"text": "second"}


def test_remove_node_cascades_edges() -> None:
    nodes, edges = base_graph()
    result_nodes, result_edges, _ = apply_ops(
        nodes, edges, [RemoveNodeOp(id="code")]
    )
    assert [node.id for node in result_nodes] == ["task", "req"]
    assert [edge.id for edge in result_edges] == ["e1"]


def test_unknown_node_type_rejected() -> None:
    nodes, edges = base_graph()
    with pytest.raises(OpValidationError) as exc:
        apply_ops(nodes, edges, [AddNodeOp(node_type="agent.unknown")])
    assert error_codes(exc.value) == {"E_UNKNOWN_TYPE"}


def test_duplicate_node_id_rejected() -> None:
    nodes, edges = base_graph()
    with pytest.raises(OpValidationError) as exc:
        apply_ops(
            nodes,
            edges,
            [AddNodeOp(node_type="task.input", id="code")],
        )
    assert error_codes(exc.value) == {"E_BAD_REF"}


def test_missing_reference_rejected() -> None:
    nodes, edges = base_graph()
    with pytest.raises(OpValidationError) as exc:
        apply_ops(nodes, edges, [RemoveNodeOp(id="missing")])
    assert error_codes(exc.value) == {"E_BAD_REF"}


def test_port_mismatch_rejected() -> None:
    nodes, edges = base_graph()
    with pytest.raises(OpValidationError) as exc:
        apply_ops(
            nodes,
            edges,
            [
                ConnectOp(
                    source="task",
                    source_port="text",
                    target="code",
                    target_port="asset_manifest",
                )
            ],
        )
    assert "E_PORT_MISMATCH" in error_codes(exc.value)


def test_missing_port_rejected() -> None:
    nodes, edges = base_graph()
    with pytest.raises(OpValidationError) as exc:
        apply_ops(
            nodes,
            edges,
            [
                ConnectOp(
                    source="task",
                    source_port="missing",
                    target="code",
                    target_port="asset_manifest",
                )
            ],
        )
    assert "E_PORT_MISMATCH" in error_codes(exc.value)


def test_occupied_input_rejected() -> None:
    nodes, edges = base_graph()
    with pytest.raises(OpValidationError) as exc:
        apply_ops(
            nodes,
            edges,
            [
                AddNodeOp(node_type="agent.requirement", id="req2"),
                ConnectOp(
                    source="req2",
                    source_port="spec",
                    target="code",
                    target_port="spec",
                ),
            ],
        )
    assert "E_PORT_OCCUPIED" in error_codes(exc.value)


def test_output_can_fan_out_to_multiple_downstreams() -> None:
    nodes, edges = base_graph()
    result_nodes, result_edges, _ = apply_ops(
        nodes,
        edges,
        [
            AddNodeOp(node_type="agent.requirement", id="req2"),
            ConnectOp(
                source="task",
                source_port="text",
                target="req2",
                target_port="input",
            ),
        ],
    )
    downstream = [
        edge.target for edge in result_edges if edge.source == "task"
    ]
    assert downstream == ["req", "req2"]


def test_batch_failure_returns_no_partial_graph() -> None:
    nodes, edges = base_graph()
    with pytest.raises(OpValidationError):
        apply_ops(
            nodes,
            edges,
            [
                AddNodeOp(node_type="task.input", id="ok"),
                RemoveNodeOp(id="missing"),
            ],
        )
    assert [node.id for node in nodes] == ["task", "req", "code"]
    assert [edge.id for edge in edges] == ["e1", "e2"]


def test_cycle_rejected() -> None:
    nodes, edges = base_graph()
    with pytest.raises(OpValidationError) as exc:
        apply_ops(
            nodes,
            edges,
            [
                ConnectOp(
                    source="code",
                    source_port="code",
                    target="code",
                    target_port="spec",
                )
            ],
        )
    assert "E_CYCLE" in error_codes(exc.value)


def test_bad_config_rejected() -> None:
    nodes, edges = base_graph()
    with pytest.raises(OpValidationError) as exc:
        apply_ops(
            nodes,
            edges,
            [UpdateConfigOp(id="code", patch={"prompt": 123})],
        )
    assert error_codes(exc.value) == {"E_BAD_CONFIG"}


def test_update_config_merges_patch() -> None:
    nodes, edges = base_graph()
    result_nodes, _, _ = apply_ops(
        nodes,
        edges,
        [UpdateConfigOp(id="code", patch={"prompt": "optimize"})],
    )
    code = next(node for node in result_nodes if node.id == "code")
    assert code.config["prompt"] == "optimize"
    assert code.config["model"] == "mock-model"


def test_disconnect_removes_edge() -> None:
    nodes, edges = base_graph()
    _, result_edges, _ = apply_ops(
        nodes, edges, [DisconnectOp(edge_id="e1")]
    )
    assert [edge.id for edge in result_edges] == ["e2"]


def test_locked_node_rejected() -> None:
    nodes, edges = base_graph()
    with pytest.raises(OpValidationError) as exc:
        apply_ops(
            nodes,
            edges,
            [RemoveNodeOp(id="code")],
            locked_node_ids=["code"],
        )
    assert error_codes(exc.value) == {"E_NODE_LOCKED"}


def test_remove_node_cannot_delete_locked_neighbor_edge() -> None:
    nodes, edges = base_graph()
    with pytest.raises(OpValidationError) as exc:
        apply_ops(
            nodes,
            edges,
            [RemoveNodeOp(id="code")],
            locked_node_ids=["req"],
        )
    assert error_codes(exc.value) == {"E_NODE_LOCKED"}


def test_connect_from_locked_node_allowed() -> None:
    nodes, edges = base_graph()
    result_nodes, result_edges, _ = apply_ops(
        nodes,
        edges,
        [
            AddNodeOp(node_type="agent.review", id="review2"),
            ConnectOp(
                source="code",
                source_port="code",
                target="review2",
                target_port="code",
            ),
        ],
        locked_node_ids=["code"],
    )
    assert any(node.id == "review2" for node in result_nodes)
    assert any(
        edge.source == "code" and edge.target == "review2"
        for edge in result_edges
    )


def test_connect_to_locked_node_allowed() -> None:
    nodes, edges = base_graph()
    result_nodes, result_edges, _ = apply_ops(
        nodes,
        edges,
        [
            AddNodeOp(node_type="agent.requirement", id="req2"),
            ConnectOp(
                source="req2",
                source_port="spec",
                target="code",
                target_port="asset_manifest",
            ),
        ],
        locked_node_ids=["code"],
    )
    assert any(node.id == "req2" for node in result_nodes)
    assert any(
        edge.source == "req2" and edge.target == "code"
        for edge in result_edges
    )


def test_disconnect_edge_of_locked_node_rejected() -> None:
    nodes, edges = base_graph()
    with pytest.raises(OpValidationError) as exc:
        apply_ops(
            nodes,
            edges,
            [DisconnectOp(edge_id="e2")],
            locked_node_ids=["req"],
        )
    assert error_codes(exc.value) == {"E_NODE_LOCKED"}


def test_update_config_on_locked_node_rejected() -> None:
    nodes, edges = base_graph()
    with pytest.raises(OpValidationError) as exc:
        apply_ops(
            nodes,
            edges,
            [UpdateConfigOp(id="code", patch={"prompt": "x"})],
            locked_node_ids=["code"],
        )
    assert error_codes(exc.value) == {"E_NODE_LOCKED"}
```

- [ ] **Step 2: 运行并确认失败**

```bash
cd apps/server
.venv/bin/python -m pytest tests/test_agent_ops.py -q
```

Expected: `ModuleNotFoundError: No module named 'app.agent'`。

- [ ] **Step 3: 声明依赖**

`apps/server/requirements.txt` 追加一行：

```text
jsonschema>=4.20
```

- [ ] **Step 4: 实现 `app/agent/ops.py`**

```python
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
```

`app/agent/__init__.py` 留空。

- [ ] **Step 5: 实现 `app/agent/apply.py`**

```python
import copy
from dataclasses import dataclass
from typing import Any
from uuid import uuid4

import jsonschema

from app.agent.ops import (
    AddNodeOp,
    AgentOp,
    ConnectOp,
    DisconnectOp,
    RemoveNodeOp,
    UpdateConfigOp,
)
from app.models import Position, WFEdge, WFNode
from app.registry.specs import get_spec
from app.validation import validate_graph


@dataclass(frozen=True)
class OpError:
    code: str
    message: str
    path: str | None = None


class OpValidationError(Exception):
    def __init__(self, errors: list[OpError]):
        super().__init__("invalid agent ops")
        self.errors = errors


def _error(code: str, message: str, path: str | None = None) -> OpValidationError:
    return OpValidationError([OpError(code, message, path)])


def _new_id(prefix: str, existing: set[str]) -> str:
    while True:
        candidate = f"{prefix}-{uuid4().hex[:8]}"
        if candidate not in existing:
            return candidate


def _config_errors(node: WFNode) -> list[OpError]:
    spec = get_spec(node.type)
    if spec is None:
        return []
    validator = jsonschema.Draft202012Validator(spec.config_schema or {})
    errors: list[OpError] = []
    for error in sorted(
        validator.iter_errors(node.config),
        key=lambda item: list(item.path),
    ):
        path = "/".join(str(part) for part in error.path)
        location = f"nodes/{node.id}/config"
        if path:
            location = f"{location}/{path}"
        errors.append(OpError("E_BAD_CONFIG", error.message, location))
    return errors


def apply_ops(
    nodes: list[WFNode],
    edges: list[WFEdge],
    ops: list[AgentOp],
    locked_node_ids: list[str] | tuple[str, ...] = (),
) -> tuple[list[WFNode], list[WFEdge], list[AgentOp]]:
    result_nodes = [node.model_copy(deep=True) for node in nodes]
    result_edges = [edge.model_copy(deep=True) for edge in edges]
    applied: list[AgentOp] = []
    locked = set(locked_node_ids)
    touched: set[str] = set()

    for index, op in enumerate(ops):
        path = f"ops/{index}"
        node_by_id = {node.id: node for node in result_nodes}

        if isinstance(op, AddNodeOp):
            spec = get_spec(op.node_type)
            if spec is None:
                raise _error(
                    "E_UNKNOWN_TYPE",
                    f"未知节点类型: {op.node_type}",
                    path,
                )
            if op.id is not None and op.id in locked:
                raise _error(
                    "E_NODE_LOCKED",
                    f"节点已被锁定: {op.id}",
                    path,
                )
            if op.id is not None and op.id in node_by_id:
                raise _error(
                    "E_BAD_REF",
                    f"节点 id 重复: {op.id}",
                    path,
                )
            node_id = op.id or _new_id("node", set(node_by_id))
            position = op.position or Position(
                x=80 + (len(result_nodes) % 4) * 260,
                y=80 + (len(result_nodes) // 4) * 160,
            )
            config = (
                copy.deepcopy(op.config)
                if op.config is not None
                else copy.deepcopy(spec.default_config)
            )
            new_node = WFNode(
                id=node_id,
                type=op.node_type,
                position=position,
                config=config,
            )
            result_nodes.append(new_node)
            touched.add(node_id)
            applied.append(
                AddNodeOp(
                    node_type=op.node_type,
                    id=node_id,
                    position=position,
                    config=config,
                )
            )
            continue

        if isinstance(op, RemoveNodeOp):
            if op.id in locked:
                raise _error(
                    "E_NODE_LOCKED",
                    f"节点已被锁定: {op.id}",
                    path,
                )
            if op.id not in node_by_id:
                raise _error(
                    "E_BAD_REF",
                    f"节点不存在: {op.id}",
                    path,
                )
            # 删除节点会级联删除关联边；不能借此改变锁定节点的连接关系。
            locked_neighbors = {
                edge.source if edge.target == op.id else edge.target
                for edge in result_edges
                if edge.source == op.id or edge.target == op.id
            } & locked
            if locked_neighbors:
                raise _error(
                    "E_NODE_LOCKED",
                    "删除节点会移除锁定节点的关联边: "
                    + ", ".join(sorted(locked_neighbors)),
                    path,
                )
            result_nodes = [
                node for node in result_nodes if node.id != op.id
            ]
            result_edges = [
                edge
                for edge in result_edges
                if edge.source != op.id and edge.target != op.id
            ]
            applied.append(op)
            continue

        if isinstance(op, ConnectOp):
            # 新增连线不改变锁定节点自身；主演示允许选中 code 时继续加下游。
            if op.source not in node_by_id or op.target not in node_by_id:
                raise _error(
                    "E_BAD_REF",
                    "连线引用了不存在的节点",
                    path,
                )
            result_edges.append(
                WFEdge(
                    id=_new_id(
                        "edge", {edge.id for edge in result_edges}
                    ),
                    source=op.source,
                    source_port=op.source_port,
                    target=op.target,
                    target_port=op.target_port,
                )
            )
            applied.append(op)
            continue

        if isinstance(op, DisconnectOp):
            edge = next(
                (
                    item
                    for item in result_edges
                    if item.id == op.edge_id
                ),
                None,
            )
            if edge is None:
                raise _error(
                    "E_BAD_REF",
                    f"连线不存在: {op.edge_id}",
                    path,
                )
            locked_refs = {edge.source, edge.target} & locked
            if locked_refs:
                raise _error(
                    "E_NODE_LOCKED",
                    f"节点已被锁定: {', '.join(sorted(locked_refs))}",
                    path,
                )
            result_edges = [
                item for item in result_edges if item.id != op.edge_id
            ]
            applied.append(op)
            continue

        if isinstance(op, UpdateConfigOp):
            if op.id in locked:
                raise _error(
                    "E_NODE_LOCKED",
                    f"节点已被锁定: {op.id}",
                    path,
                )
            node = node_by_id.get(op.id)
            if node is None:
                raise _error(
                    "E_BAD_REF",
                    f"节点不存在: {op.id}",
                    path,
                )
            node.config = {**node.config, **copy.deepcopy(op.patch)}
            touched.add(op.id)
            applied.append(op)
            continue

        raise _error("E_BAD_REF", f"未知操作: {op}", path)

    graph_errors = validate_graph(result_nodes, result_edges)
    if graph_errors:
        raise OpValidationError(
            [
                OpError(error.code, error.message, error.path)
                for error in graph_errors
            ]
        )

    config_errors: list[OpError] = []
    for node in result_nodes:
        if node.id in touched:
            config_errors.extend(_config_errors(node))
    if config_errors:
        raise OpValidationError(config_errors)

    return result_nodes, result_edges, applied
```

- [ ] **Step 6: 运行测试**

```bash
cd apps/server
.venv/bin/python -m pytest tests/test_agent_ops.py -q
```

Expected: all passed。

- [ ] **Step 7: 全量回归并提交**

```bash
cd apps/server
.venv/bin/python -m pytest -q
cd ../..
git add apps/server/app/agent apps/server/tests/test_agent_ops.py apps/server/requirements.txt
git commit -m "feat(server): add agent ops validation and config schema checks"
```

---

### Task 1: `agent.perf` 节点与执行器

**Files:**
- Modify: `apps/server/app/registry/specs.py`
- Modify: `apps/server/app/engine/executors.py`
- Modify: `apps/server/app/llm/mock.py`
- Modify: `apps/server/fixtures/llm/demo.jsonl`
- Modify: `apps/server/tests/test_registry.py`
- Modify: `apps/server/tests/test_node_types_api.py`
- Modify: `apps/server/tests/test_executors.py`
- Modify: `apps/server/tests/test_llm_client.py`

**Interfaces:**
- Produces:
  - 注册表节点 `agent.perf`：输入 `code (code, required)`、`profiler (json, optional)`；输出 `report (report)`
  - 执行器 `execute_perf(ctx, inputs, config) -> {"report": dict}`
  - mock 输出 `{"suggestions": [...], "profiler": {...}}`
  - fixture purpose `perf`

- [ ] **Step 1: 写 failing 测试**

在 `tests/test_registry.py` 的 `REQUIRED_TYPES` 与 `EXPECTED_CONTRACT` 增加：

```python
"agent.perf": {
    "inputs": [
        ("code", "code", True),
        ("profiler", "json", False),
    ],
    "outputs": [("report", "report")],
},
```

在 `tests/test_node_types_api.py` 的集合与顺序断言中加入 `"agent.perf"`（放在 `agent.review` 之后）。

在 `tests/test_executors.py` 增加：

```python
def test_perf_returns_suggestions() -> None:
    result = run(
        get_executor("agent.perf"),
        {"code": "x = 1\n"},
        {},
    )
    assert result["report"]["suggestions"]


def test_perf_rejects_invalid_json() -> None:
    from app.llm.base import LLMResult

    class BadClient:
        async def complete(self, request):
            return LLMResult(text="not json")

    bad_ctx = NodeContext(
        run_id="r1",
        node_id="perf",
        attempt=1,
        llm=BadClient(),
        log=lambda level, message: None,
    )
    with pytest.raises(NodeFailed):
        asyncio.run(
            get_executor("agent.perf")(
                bad_ctx,
                {"code": "x = 1\n"},
                {},
            )
        )
```

在 `tests/test_llm_client.py` 的 demo fixture 覆盖测试中加入 `"perf"`。

- [ ] **Step 2: 运行并确认失败**

```bash
cd apps/server
.venv/bin/python -m pytest tests/test_registry.py tests/test_node_types_api.py tests/test_executors.py -q
```

Expected: `agent.perf` 不存在或注册表断言失败。

- [ ] **Step 3: 注册节点**

在 `REGISTRY` 的 `agent.review` 之后加入：

```python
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
```

- [ ] **Step 4: 实现执行器**

仓库实际类名是 `InputPortSpec` / `OutputPortSpec`（见 `app/registry/specs.py`），本计划按此命名。
`app/engine/executors.py` 顶部已存在 `import json`，无需重复添加。

在 `execute_review` 之后加入：

```python
async def execute_perf(
    ctx: NodeContext,
    inputs: dict[str, Any],
    config: dict[str, Any],
) -> dict[str, Any]:
    profiler = inputs.get("profiler") or {}
    prompt = (
        f"{config.get('prompt', '')}\n\n代码：{inputs.get('code', '')}\n"
        f"Profiler：{profiler}\n"
        "请返回 JSON 对象，包含 suggestions 数组。"
    )
    result = await ctx.llm.complete(
        LLMRequest(
            purpose="perf",
            prompt=prompt,
            model=str(config.get("model", "mock-model")),
            tools=tuple(config.get("tools", [])),
        )
    )
    ctx.tokens += result.tokens
    ctx.cost += result.cost
    try:
        data = json.loads(result.text)
    except Exception as exc:
        raise NodeFailed("性能分析输出不是合法 JSON", [str(exc)]) from exc
    if not isinstance(data, dict) or not isinstance(
        data.get("suggestions"), list
    ):
        raise NodeFailed("性能分析输出缺少 suggestions 数组")
    return {"report": data}
```

并加入 `EXECUTORS`：

```python
    "agent.perf": execute_perf,
```

- [ ] **Step 5: mock 与 fixture**

`app/llm/mock.py` 的 `MOCK_TEXT` 增加：

```python
    "perf": '{"suggestions":["缓存 sprite 资源","合并状态更新循环"],"profiler":{"fps":58}}',
```

`fixtures/llm/demo.jsonl` 追加一行（保持单行 JSON）：

```json
{"purpose": "perf", "model": "mock-model", "response": "{\"suggestions\":[\"缓存 sprite 资源\",\"合并状态更新循环\"],\"profiler\":{\"fps\":58}}", "tokens": 42, "cost": 0.0, "delayMs": 10}
```

- [ ] **Step 6: 运行测试**

```bash
cd apps/server
.venv/bin/python -m pytest tests/test_registry.py tests/test_node_types_api.py tests/test_executors.py tests/test_llm_client.py -q
```

Expected: all passed。

- [ ] **Step 7: 全量回归并提交**

```bash
cd apps/server
.venv/bin/python -m pytest -q
cd ../..
git add apps/server/app/registry/specs.py apps/server/app/engine/executors.py apps/server/app/llm/mock.py apps/server/fixtures/llm/demo.jsonl apps/server/tests/test_registry.py apps/server/tests/test_node_types_api.py apps/server/tests/test_executors.py apps/server/tests/test_llm_client.py
git commit -m "feat(server): add perf agent node and executor"
```

---

### Task 2: Agent planner 与修复循环

**Files:**
- Create: `apps/server/app/agent/planner.py`
- Modify: `apps/server/app/llm/mock.py`
- Modify: `apps/server/fixtures/llm/demo.jsonl`
- Create: `apps/server/tests/test_agent_planner.py`

**Interfaces:**
- Consumes: `apply_ops`、`AgentRequest/AgentResponse`、`LLMClient`、`WorkflowRecord`。
- Produces:
  - `WorkflowNotFound`（复用 `app.services.runs.WorkflowNotFound`）
  - `WorkflowVersionConflict`
  - `AgentPlanFailed(errors: list[OpError | str])`
  - `AgentPlanner(engine, llm_client)`
  - `async AgentPlanner.run(workflow_id, request: AgentRequest) -> AgentResponse`
  - 初始版本检查 + LLM 后版本复查；冲突时基于最新 graph 重生成一次，仍冲突返回 `WorkflowVersionConflict`
  - 提示词包含 `GRAPH_JSON:{...}` 标记，mock 依赖该标记生成确定性 ops

- [ ] **Step 1: 写 failing planner 测试**

`apps/server/tests/test_agent_planner.py`：

```python
import asyncio
import json

import pytest
from sqlmodel import Session

from app.agent.ops import AgentRequest
from app.agent.planner import (
    AgentPlanFailed,
    AgentPlanner,
    WorkflowVersionConflict,
)
from app.llm.base import LLMResult
from app.llm.mock import MockLLMClient
from app.models import WorkflowRecord
from app.services.runs import WorkflowNotFound
from tests.helpers import make_run_engine, seed_demo_workflow


class MutatingLLM:
    def __init__(self, engine, workflow_id: str, mutate_calls: set[int]):
        self.engine = engine
        self.workflow_id = workflow_id
        self.mutate_calls = mutate_calls
        self.calls = 0

    async def complete(self, request):
        self.calls += 1
        if self.calls in self.mutate_calls:
            with Session(self.engine) as session:
                workflow = session.get(WorkflowRecord, self.workflow_id)
                workflow.version += 1
                session.add(workflow)
                session.commit()
        return LLMResult(text=VALID_OPS, tokens=1, cost=0.0)


class StubLLM:
    def __init__(self, texts: list[str]):
        self.texts = list(texts)
        self.requests = []

    async def complete(self, request):
        self.requests.append(request)
        return LLMResult(text=self.texts.pop(0), tokens=1, cost=0.0)


VALID_OPS = json.dumps(
    {
        "message": "已添加性能 Agent",
        "ops": [
            {
                "op": "add_node",
                "id": "perf-1",
                "nodeType": "agent.perf",
                "position": {"x": 600, "y": 0},
            },
            {
                "op": "connect",
                "source": "code",
                "sourcePort": "code",
                "target": "perf-1",
                "targetPort": "code",
            },
        ],
    }
)


LOCKED_OPS = json.dumps(
    {
        "message": "修改锁定节点",
        "ops": [
            {
                "op": "update_config",
                "id": "code",
                "patch": {"prompt": "x"},
            }
        ],
    }
)


def test_planner_applies_valid_ops() -> None:
    engine = make_run_engine()
    workflow_id = seed_demo_workflow(engine)
    planner = AgentPlanner(engine, StubLLM([VALID_OPS]))

    response = asyncio.run(
        planner.run(
            workflow_id,
            AgentRequest(message="在代码后面加一个性能 Agent", version=1),
        )
    )

    assert response.attempts == 1
    assert response.version == 1
    assert any(node.id == "perf-1" for node in response.nodes)
    assert any(
        edge.source == "code" and edge.target == "perf-1"
        for edge in response.edges
    )
    assert response.tokens == 1


def test_planner_repairs_invalid_ops_once() -> None:
    engine = make_run_engine()
    workflow_id = seed_demo_workflow(engine)
    planner = AgentPlanner(engine, StubLLM(["not json", VALID_OPS]))

    response = asyncio.run(
        planner.run(
            workflow_id,
            AgentRequest(message="加性能 Agent", version=1),
        )
    )

    assert response.attempts == 2
    assert any(node.id == "perf-1" for node in response.nodes)


def test_planner_gives_up_after_three_attempts() -> None:
    engine = make_run_engine()
    workflow_id = seed_demo_workflow(engine)
    planner = AgentPlanner(engine, StubLLM(["bad", "bad", "bad"]))

    with pytest.raises(AgentPlanFailed) as exc:
        asyncio.run(
            planner.run(
                workflow_id,
                AgentRequest(message="加性能 Agent", version=1),
            )
        )
    assert exc.value.errors


def test_planner_rejects_version_conflict() -> None:
    engine = make_run_engine()
    workflow_id = seed_demo_workflow(engine)
    planner = AgentPlanner(engine, StubLLM([VALID_OPS]))

    with pytest.raises(WorkflowVersionConflict):
        asyncio.run(
            planner.run(
                workflow_id,
                AgentRequest(message="加性能 Agent", version=99),
            )
        )


def test_planner_retries_after_version_change_during_llm() -> None:
    engine = make_run_engine()
    workflow_id = seed_demo_workflow(engine)
    llm = MutatingLLM(engine, workflow_id, {1})
    planner = AgentPlanner(engine, llm)

    response = asyncio.run(
        planner.run(
            workflow_id,
            AgentRequest(message="加性能 Agent", version=1),
        )
    )

    assert llm.calls == 2
    assert response.attempts == 2
    assert response.version == 2
    assert any(node.id == "perf-1" for node in response.nodes)


def test_planner_rejects_repeated_version_change() -> None:
    engine = make_run_engine()
    workflow_id = seed_demo_workflow(engine)
    llm = MutatingLLM(engine, workflow_id, {1, 2})
    planner = AgentPlanner(engine, llm)

    with pytest.raises(WorkflowVersionConflict):
        asyncio.run(
            planner.run(
                workflow_id,
                AgentRequest(message="加性能 Agent", version=1),
            )
        )


def test_planner_unknown_workflow() -> None:
    engine = make_run_engine()
    planner = AgentPlanner(engine, StubLLM([VALID_OPS]))
    with pytest.raises(WorkflowNotFound):
        asyncio.run(
            planner.run(
                "missing",
                AgentRequest(message="x", version=1),
            )
        )


def test_planner_rejects_locked_node() -> None:
    engine = make_run_engine()
    workflow_id = seed_demo_workflow(engine)
    planner = AgentPlanner(
        engine, StubLLM([LOCKED_OPS, LOCKED_OPS, LOCKED_OPS])
    )

    with pytest.raises(AgentPlanFailed) as exc:
        asyncio.run(
            planner.run(
                workflow_id,
                AgentRequest(
                    message="修改代码节点",
                    version=1,
                    locked_node_ids=["code"],
                ),
            )
        )
    assert any(
        getattr(error, "code", None) == "E_NODE_LOCKED"
        for error in exc.value.errors
    )


def test_planner_allows_connect_from_locked_node() -> None:
    engine = make_run_engine()
    workflow_id = seed_demo_workflow(engine)
    planner = AgentPlanner(engine, StubLLM([VALID_OPS]))

    response = asyncio.run(
        planner.run(
            workflow_id,
            AgentRequest(
                message="在代码后面加一个性能 Agent",
                version=1,
                locked_node_ids=["code"],
            ),
        )
    )

    assert any(node.id == "perf-1" for node in response.nodes)
    assert any(
        edge.source == "code" and edge.target == "perf-1"
        for edge in response.edges
    )


def test_mock_agent_adds_perf_after_code() -> None:
    engine = make_run_engine()
    workflow_id = seed_demo_workflow(engine)
    planner = AgentPlanner(engine, MockLLMClient())

    response = asyncio.run(
        planner.run(
            workflow_id,
            AgentRequest(message="在代码后面加一个性能 Agent", version=1),
        )
    )

    perf = next(node for node in response.nodes if node.type == "agent.perf")
    assert any(
        edge.source == "code"
        and edge.target == perf.id
        and edge.source_port == "code"
        for edge in response.edges
    )
```

- [ ] **Step 2: 运行并确认失败**

```bash
cd apps/server
.venv/bin/python -m pytest tests/test_agent_planner.py -q
```

Expected: `ModuleNotFoundError: No module named 'app.agent.planner'`。

- [ ] **Step 3: 实现 planner**

`app/agent/planner.py`：

```python
import json

from pydantic import ValidationError
from sqlalchemy.engine import Engine
from sqlmodel import Session

from app.agent.apply import OpError, OpValidationError, apply_ops
from app.agent.ops import AGENT_OPS_ADAPTER, AgentRequest, AgentResponse
from app.llm.base import LLMClient, LLMRequest
from app.models import WFEdge, WFNode, WorkflowRecord
from app.registry.specs import list_specs
from app.services.runs import WorkflowNotFound

GRAPH_MARKER = "GRAPH_JSON:"


class WorkflowVersionConflict(Exception):
    pass


class AgentPlanFailed(Exception):
    def __init__(self, errors: list[OpError | str]):
        super().__init__("agent could not produce valid ops")
        self.errors = errors


def _strip_code_fence(text: str) -> str:
    value = text.strip()
    if value.startswith("```"):
        lines = [
            line
            for line in value.splitlines()
            if not line.strip().startswith("```")
        ]
        return "\n".join(lines).strip()
    return value


def _parse_payload(text: str) -> tuple[str, list]:
    try:
        payload = json.loads(_strip_code_fence(text))
    except json.JSONDecodeError as exc:
        raise ValueError(f"输出不是合法 JSON: {exc.msg}") from exc
    if not isinstance(payload, dict):
        raise ValueError("输出必须是 JSON 对象")
    message = payload.get("message")
    ops = payload.get("ops")
    if not isinstance(message, str) or not isinstance(ops, list):
        raise ValueError("输出必须包含字符串 message 与数组 ops")
    try:
        validated = AGENT_OPS_ADAPTER.validate_python(ops)
    except ValidationError as exc:
        raise ValueError(f"ops 结构不合法: {exc.errors()}") from exc
    return message, validated


def _build_prompt(
    message: str,
    version: int,
    locked_node_ids: list[str],
    nodes: list[WFNode],
    edges: list[WFEdge],
) -> str:
    types = [
        {
            "type": spec.type,
            "title": spec.title,
            "inputs": [port.model_dump(by_alias=True) for port in spec.inputs],
            "outputs": [port.model_dump(by_alias=True) for port in spec.outputs],
            "defaultConfig": spec.default_config,
        }
        for spec in list_specs()
    ]
    graph = {
        "version": version,
        "nodes": [node.model_dump(by_alias=True) for node in nodes],
        "edges": [edge.model_dump(by_alias=True) for edge in edges],
    }
    return (
        "你是游戏 AI 画布 Agent。根据用户指令返回图操作。\n"
        "只允许以下 op：add_node、remove_node、connect、disconnect、update_config。\n"
        "add_node 如果后续会被 connect 引用，必须显式提供 id。\n"
        "锁定节点禁止 remove/update/disconnect 既有连线，但允许新增 connect。\n"
        "只返回严格 JSON：{\"message\": string, \"ops\": [...]}，不要代码块。\n"
        f"用户指令：{message}\n"
        f"锁定节点：{locked_node_ids}\n"
        f"可用节点类型：{json.dumps(types, ensure_ascii=False)}\n"
        f"{GRAPH_MARKER}{json.dumps(graph, ensure_ascii=False)}"
    )


MAX_VERSION_ATTEMPTS = 2


class AgentPlanner:
    def __init__(self, engine: Engine, llm_client: LLMClient):
        self._engine = engine
        self._llm = llm_client

    async def _generate(
        self,
        nodes: list[WFNode],
        edges: list[WFEdge],
        request: AgentRequest,
        version: int,
    ) -> AgentResponse:
        prompt = _build_prompt(
            request.message,
            version,
            request.locked_node_ids,
            nodes,
            edges,
        )
        tokens = 0
        cost = 0.0
        last_errors: list[OpError | str] = []

        for attempt in range(3):
            result = await self._llm.complete(
                LLMRequest(
                    purpose="agent" if attempt == 0 else "agent_repair",
                    prompt=prompt,
                    model=request.model,
                )
            )
            tokens += result.tokens
            cost += result.cost
            try:
                message, ops = _parse_payload(result.text)
                result_nodes, result_edges, applied = apply_ops(
                    nodes,
                    edges,
                    ops,
                    request.locked_node_ids,
                )
                return AgentResponse(
                    message=message,
                    ops=applied,
                    nodes=result_nodes,
                    edges=result_edges,
                    attempts=attempt + 1,
                    version=version,
                    tokens=tokens,
                    cost=cost,
                )
            except (ValueError, OpValidationError) as exc:
                if isinstance(exc, OpValidationError):
                    last_errors = list(exc.errors)
                    detail = "; ".join(
                        f"{error.code}: {error.message}"
                        for error in exc.errors
                    )
                else:
                    last_errors = [str(exc)]
                    detail = str(exc)
                prompt = (
                    f"{prompt}\n\n上一次提交失败：{detail}\n"
                    "请修复后只返回完整 JSON。"
                )

        raise AgentPlanFailed(last_errors)

    async def run(
        self,
        workflow_id: str,
        request: AgentRequest,
    ) -> AgentResponse:
        expected_version = request.version
        total_attempts = 0
        total_tokens = 0
        total_cost = 0.0

        for _ in range(MAX_VERSION_ATTEMPTS):
            with Session(self._engine) as session:
                workflow = session.get(WorkflowRecord, workflow_id)
                if workflow is None:
                    raise WorkflowNotFound()
                if workflow.version != expected_version:
                    # 请求基于旧版本，直接让前端刷新后重新提交。
                    raise WorkflowVersionConflict()
                graph = workflow.graph or {}
                nodes = [
                    WFNode.model_validate(item)
                    for item in graph.get("nodes", [])
                ]
                edges = [
                    WFEdge.model_validate(item)
                    for item in graph.get("edges", [])
                ]

            generated = await self._generate(
                nodes,
                edges,
                request,
                expected_version,
            )
            total_attempts += generated.attempts
            total_tokens += generated.tokens
            total_cost += generated.cost

            # LLM 期间版本可能被其他请求推进；只在版本未变时返回结果。
            with Session(self._engine) as session:
                latest = session.get(WorkflowRecord, workflow_id)
            if latest is None:
                raise WorkflowNotFound()
            if latest.version == expected_version:
                return generated.model_copy(
                    update={
                        "version": expected_version,
                        "attempts": total_attempts,
                        "tokens": total_tokens,
                        "cost": total_cost,
                    }
                )
            # 基于最新 graph 重新生成；次数有界，超过后返回冲突。
            expected_version = latest.version

        raise WorkflowVersionConflict()
```

- [ ] **Step 4: mock 动态 agent 输出**

`app/llm/mock.py` 增加导入与 helper：

```python
import json
```

```python
GRAPH_MARKER = "GRAPH_JSON:"


def _graph_from_prompt(prompt: str) -> dict:
    index = prompt.find(GRAPH_MARKER)
    if index == -1:
        return {}
    raw = prompt[index + len(GRAPH_MARKER):].strip()
    try:
        value, _ = json.JSONDecoder().raw_decode(raw)
    except json.JSONDecodeError:
        return {}
    return value if isinstance(value, dict) else {}


def _mock_agent_text(prompt: str) -> str:
    graph = _graph_from_prompt(prompt)
    nodes = [
        item
        for item in graph.get("nodes", [])
        if isinstance(item, dict) and isinstance(item.get("id"), str)
    ]
    existing = {item["id"] for item in nodes}
    index = 1
    while f"perf-{index}" in existing:
        index += 1
    perf_id = f"perf-{index}"
    code = next(
        (item for item in nodes if item.get("type") == "agent.code"),
        None,
    )
    position = {"x": 640, "y": 80}
    if code and isinstance(code.get("position"), dict):
        position = {
            "x": float(code["position"].get("x", 0)) + 300,
            "y": float(code["position"].get("y", 0)),
        }
    ops = [
        {
            "op": "add_node",
            "id": perf_id,
            "nodeType": "agent.perf",
            "position": position,
        }
    ]
    if code:
        ops.append(
            {
                "op": "connect",
                "source": code["id"],
                "sourcePort": "code",
                "target": perf_id,
                "targetPort": "code",
            }
        )
    return json.dumps(
        {"message": "已添加性能 Agent", "ops": ops},
        ensure_ascii=False,
    )
```

`MockLLMClient.complete` 改为：

```python
    async def complete(self, request: LLMRequest) -> LLMResult:
        if request.purpose in {"agent", "agent_repair"}:
            return LLMResult(text=_mock_agent_text(request.prompt), tokens=42, cost=0.0)
        text = MOCK_TEXT.get(request.purpose)
        if text is None:
            raise LLMError(f"no mock response for purpose: {request.purpose}")
        return LLMResult(text=text, tokens=42, cost=0.0)
```

- [ ] **Step 5: replay fixtures**

向 `fixtures/llm/demo.jsonl` 追加两行（单行 JSON）：

```json
{"purpose": "agent", "model": "mock-model", "promptIncludes": "性能", "response": "{\"message\":\"已添加性能 Agent\",\"ops\":[{\"op\":\"add_node\",\"id\":\"perf-1\",\"nodeType\":\"agent.perf\",\"position\":{\"x\":600,\"y\":0}},{\"op\":\"connect\",\"source\":\"code\",\"sourcePort\":\"code\",\"target\":\"perf-1\",\"targetPort\":\"code\"}]}", "tokens": 42, "cost": 0.0, "delayMs": 10}
{"purpose": "agent_repair", "model": "mock-model", "response": "{\"message\":\"已添加性能 Agent\",\"ops\":[{\"op\":\"add_node\",\"id\":\"perf-1\",\"nodeType\":\"agent.perf\",\"position\":{\"x\":600,\"y\":0}},{\"op\":\"connect\",\"source\":\"code\",\"sourcePort\":\"code\",\"target\":\"perf-1\",\"targetPort\":\"code\"}]}", "tokens": 42, "cost": 0.0, "delayMs": 10}
```

说明：replay 演示数据假定图中存在 id 为 `code` 的节点；其他图需要在 fixtures 中补充对应条目。写入 README Known Limitations。

- [ ] **Step 6: 运行测试**

```bash
cd apps/server
.venv/bin/python -m pytest tests/test_agent_planner.py tests/test_llm_client.py -q
```

Expected: all passed。

- [ ] **Step 7: 全量回归并提交**

```bash
cd apps/server
.venv/bin/python -m pytest -q
cd ../..
git add apps/server/app/agent/planner.py apps/server/app/llm/mock.py apps/server/fixtures/llm/demo.jsonl apps/server/tests/test_agent_planner.py
git commit -m "feat(server): add canvas agent planner with repair loop"
```

---

### Task 3: Agent API

**Files:**
- Create: `apps/server/app/api/agent.py`
- Create: `apps/server/tests/test_agent_api.py`
- Modify: `apps/server/app/factory.py`

**Interfaces:**
- Consumes: `AgentPlanner`、`AgentRequest`、`AgentResponse`、`WorkflowNotFound`、`WorkflowVersionConflict`、`AgentPlanFailed`、`OpError`、`LLMError`。
- Produces:
  - `POST /api/workflows/{workflow_id}/agent` -> 200 `text/event-stream`
    - `agent_op`：一个已通过整批校验的 op，按顺序发送
    - `agent_finished`：完整 `AgentResponse`，含 `version`
  - 404 `E_WORKFLOW_NOT_FOUND`
  - 409 `E_VERSION_CONFLICT`
  - 422 `E_AGENT_INVALID_OPS`，`errors` 为 `{code, message, path}`
  - 502 `E_LLM_FAILED`
- 所有错误都在开始流式响应之前返回；不会出现“流到一半才发现校验失败”。

- [ ] **Step 1: 写 failing API 测试**

`apps/server/tests/test_agent_api.py`：

```python
import json

from fastapi.testclient import TestClient

from app.factory import create_app
from app.llm.base import LLMResult
from tests.helpers import demo_graph, make_test_engine


def agent_request(**overrides):
    body = {
        "message": "在代码后面加一个性能 Agent",
        "version": 1,
    }
    body.update(overrides)
    return body


def parse_sse(text: str) -> list[dict]:
    events = []
    for block in text.replace("\r\n", "\n").split("\n\n"):
        event_type = None
        data_lines = []
        for line in block.splitlines():
            if line.startswith("event: "):
                event_type = line[len("event: "):]
            elif line.startswith("data: "):
                data_lines.append(line[len("data: "):])
        if event_type and data_lines:
            events.append(
                {
                    "event": event_type,
                    "data": json.loads("\n".join(data_lines)),
                }
            )
    return events


def test_agent_streams_validated_ops(client):
    workflow = client.post(
        "/api/workflows",
        json={"name": "demo", **demo_graph()},
    ).json()

    response = client.post(
        f"/api/workflows/{workflow['id']}/agent",
        json=agent_request(),
    )
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/event-stream")

    events = parse_sse(response.text)
    op_events = [event for event in events if event["event"] == "agent_op"]
    assert [event["data"]["op"] for event in op_events] == [
        "add_node",
        "connect",
    ]

    finished = next(
        event for event in events if event["event"] == "agent_finished"
    )["data"]
    assert finished["message"]
    assert finished["attempts"] == 1
    assert finished["version"] == 1
    assert finished["llmMode"] == "mock"
    assert len(finished["ops"]) == len(op_events)
    perf = next(
        node for node in finished["nodes"] if node["type"] == "agent.perf"
    )
    assert any(
        edge["source"] == "code"
        and edge["target"] == perf["id"]
        and edge["sourcePort"] == "code"
        for edge in finished["edges"]
    )

    # 服务端不直接持久化，等前端确认后保存。
    unchanged = client.get(f"/api/workflows/{workflow['id']}").json()
    assert unchanged["version"] == workflow["version"]
    assert unchanged["nodes"] == workflow["nodes"]


def test_agent_workflow_not_found(client):
    response = client.post(
        "/api/workflows/missing/agent",
        json=agent_request(),
    )
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "E_WORKFLOW_NOT_FOUND"


def test_agent_version_conflict(client):
    workflow = client.post(
        "/api/workflows",
        json={"name": "demo", **demo_graph()},
    ).json()

    response = client.post(
        f"/api/workflows/{workflow['id']}/agent",
        json=agent_request(version=99),
    )
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "E_VERSION_CONFLICT"


class LockedLLM:
    async def complete(self, request):
        return LLMResult(
            text=json.dumps(
                {
                    "message": "删除代码节点",
                    "ops": [{"op": "remove_node", "id": "code"}],
                }
            )
        )


def test_agent_locked_node_returns_422():
    client = TestClient(
        create_app(
            make_test_engine(),
            llm_client=LockedLLM(),
            llm_mode="mock",
        )
    )
    workflow = client.post(
        "/api/workflows",
        json={"name": "demo", **demo_graph()},
    ).json()

    response = client.post(
        f"/api/workflows/{workflow['id']}/agent",
        json=agent_request(lockedNodeIds=["code"]),
    )
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail["code"] == "E_AGENT_INVALID_OPS"
    assert "E_NODE_LOCKED" in {
        error["code"] for error in detail["errors"]
    }


def test_agent_allows_connect_from_locked_node(client):
    workflow = client.post(
        "/api/workflows",
        json={"name": "demo", **demo_graph()},
    ).json()

    response = client.post(
        f"/api/workflows/{workflow['id']}/agent",
        json=agent_request(lockedNodeIds=["code"]),
    )
    assert response.status_code == 200, response.text
    events = parse_sse(response.text)
    finished = next(
        event for event in events if event["event"] == "agent_finished"
    )["data"]
    perf = next(
        node for node in finished["nodes"] if node["type"] == "agent.perf"
    )
    assert any(
        edge["source"] == "code"
        and edge["target"] == perf["id"]
        and edge["sourcePort"] == "code"
        for edge in finished["edges"]
    )


class BadLLM:
    async def complete(self, request):
        return LLMResult(text="not json")


def test_agent_invalid_outputs_returns_422():
    client = TestClient(
        create_app(
            make_test_engine(),
            llm_client=BadLLM(),
            llm_mode="mock",
        )
    )
    workflow = client.post(
        "/api/workflows",
        json={"name": "demo", **demo_graph()},
    ).json()

    response = client.post(
        f"/api/workflows/{workflow['id']}/agent",
        json=agent_request(),
    )
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail["code"] == "E_AGENT_INVALID_OPS"
    assert detail["errors"]
```

- [ ] **Step 2: 运行并确认失败**

```bash
cd apps/server
.venv/bin/python -m pytest tests/test_agent_api.py -q
```

Expected: 404（路由不存在）。

- [ ] **Step 3: 实现 API**

`app/api/agent.py`：

```python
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
```

- [ ] **Step 4: factory 接线**

`app/factory.py`：

```python
from app.agent.planner import AgentPlanner
from app.api.agent import router as agent_router
```

在 `app.state.run_executor = ...` 之后：

```python
    app.state.agent_planner = AgentPlanner(engine, app.state.llm_client)
```

在 router 注册区加入：

```python
    app.include_router(agent_router)
```

- [ ] **Step 5: 运行测试**

```bash
cd apps/server
.venv/bin/python -m pytest tests/test_agent_api.py -q
cd apps/server
.venv/bin/python -m pytest -q
```

Expected: all passed。

- [ ] **Step 6: 提交**

```bash
cd ../..
git add apps/server/app/api/agent.py apps/server/app/factory.py apps/server/tests/test_agent_api.py
git commit -m "feat(server): add canvas agent api"
```

---

### Task 4: 前端 Agent 类型、客户端、聊天面板与事务撤销

**Files:**
- Modify: `apps/web/src/api/schema.d.ts`（重新生成）
- Modify: `apps/web/src/api/types.ts`
- Modify: `apps/web/src/api/client.ts`
- Create: `apps/web/src/api/agentStream.ts`
- Create: `apps/web/src/components/agentApply.ts`
- Create: `apps/web/src/components/agentApply.test.ts`
- Create: `apps/web/src/components/AgentPanel.tsx`
- Modify: `apps/web/src/components/RightSidebar.tsx`
- Modify: `apps/web/src/styles.css`
- Modify: `apps/web/src/store/workflowStore.test.ts`

**Interfaces:**
- Consumes: `POST /api/workflows/{id}/agent`（`text/event-stream`）。
- Produces:
  - 类型 `AgentOp`、`AgentRequest`、`AgentResponse`
  - `runAgentStream(workflowId, input, handlers) -> Promise<AgentResponse>`：按顺序接收 `agent_op`，在 `agent_finished` 时解析完整结果；流中断或错误时抛异常。
  - `agentSnapshotIfCurrent(result, requestRevision, currentRevision)`：revision 不一致时返回 `null`。
  - `RightSidebar` 增加 `agent` tab
  - Agent 结果通过一次 `commitSnapshot` 成为单个可撤销命令

- [ ] **Step 1: 重新生成 OpenAPI 类型**

```bash
# 在仓库根目录执行
npm run gen:api
```

确认 `apps/web/src/api/schema.d.ts` 出现 `AgentRequest`、`AgentResponse`、`AddNodeOp` 等。

- [ ] **Step 2: 增加前端类型与错误解析 helper**

`apps/web/src/api/types.ts` 追加：

```ts
export type AddNodeOp = Schemas['AddNodeOp'];
export type RemoveNodeOp = Schemas['RemoveNodeOp'];
export type ConnectOp = Schemas['ConnectOp'];
export type DisconnectOp = Schemas['DisconnectOp'];
export type UpdateConfigOp = Schemas['UpdateConfigOp'];
export type AgentOp =
  | AddNodeOp
  | RemoveNodeOp
  | ConnectOp
  | DisconnectOp
  | UpdateConfigOp;
export type AgentRequest = Schemas['AgentRequest'];
export type AgentResponse = Schemas['AgentResponse'];
```

`apps/web/src/api/client.ts` 把现有 `request()` 里的错误解析提取为导出 helper，供流式请求复用：

```ts
export async function apiErrorFromResponse(
  response: Response,
): Promise<ApiError> {
  const body: unknown = await response.json().catch(() => null);
  const detail = isRecord(body) && isRecord(body.detail) ? body.detail : null;
  const code =
    detail && typeof detail.code === 'string'
      ? detail.code
      : `E_HTTP_${response.status}`;
  const message =
    detail && typeof detail.message === 'string'
      ? detail.message
      : `请求失败（HTTP ${response.status}）`;
  return new ApiError(response.status, code, message);
}
```

并把 `request()` 的错误分支改为：

```ts
  if (!response.ok) {
    throw await apiErrorFromResponse(response);
  }
```

- [ ] **Step 3: 实现 Agent 流式客户端**

`apps/web/src/api/agentStream.ts`：

```ts
import { apiErrorFromResponse } from './client';
import type { AgentOp, AgentRequest, AgentResponse } from './types';

interface AgentStreamHandlers {
  onOp?: (op: AgentOp) => void;
}

interface SseFrame {
  event: string;
  data: string;
}

function parseFrame(block: string): SseFrame | null {
  let event = 'message';
  const data: string[] = [];
  for (const line of block.split('\n')) {
    if (line.startsWith(':')) continue;
    if (line.startsWith('event:')) {
      event = line.slice('event:'.length).trim();
    } else if (line.startsWith('data:')) {
      data.push(line.slice('data:'.length).trimStart());
    }
  }
  if (data.length === 0) return null;
  return { event, data: data.join('\n') };
}

export async function runAgentStream(
  workflowId: string,
  input: AgentRequest,
  handlers: AgentStreamHandlers = {},
): Promise<AgentResponse> {
  const response = await fetch(`/api/workflows/${workflowId}/agent`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'text/event-stream',
    },
    body: JSON.stringify(input),
  });
  if (!response.ok) throw await apiErrorFromResponse(response);
  if (!response.body) throw new Error('Agent 流不可用');

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  let finished: AgentResponse | null = null;
  const stagedOps: AgentOp[] = [];

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer = (
      buffer + decoder.decode(value, { stream: true })
    ).replace(/\r\n/g, '\n');

    let boundary = buffer.indexOf('\n\n');
    while (boundary >= 0) {
      const block = buffer.slice(0, boundary);
      buffer = buffer.slice(boundary + 2);
      const frame = parseFrame(block);
      if (frame) {
        if (frame.event === 'agent_op') {
          const op = JSON.parse(frame.data) as AgentOp;
          stagedOps.push(op);
          handlers.onOp?.(op);
        } else if (frame.event === 'agent_finished') {
          finished = JSON.parse(frame.data) as AgentResponse;
        }
      }
      boundary = buffer.indexOf('\n\n');
    }
  }

  if (!finished) throw new Error('Agent 流意外中断');
  if ((finished.ops ?? []).length !== stagedOps.length) {
    throw new Error('Agent 操作流不完整');
  }
  return finished;
}
```

- [ ] **Step 4: revision 保护 helper 与测试**

`apps/web/src/components/agentApply.ts`：

```ts
import type { AgentResponse } from '../api/types';
import type { GraphSnapshot } from '../graph/commands';

export function agentSnapshotIfCurrent(
  result: AgentResponse,
  requestRevision: number,
  currentRevision: number,
): GraphSnapshot | null {
  if (requestRevision !== currentRevision) return null;
  if (!result.ops || result.ops.length === 0) return null;
  return { nodes: result.nodes, edges: result.edges };
}
```

`apps/web/src/components/agentApply.test.ts`：

```ts
import { describe, expect, it } from 'vitest';
import type { AgentResponse } from '../api/types';
import { agentSnapshotIfCurrent } from './agentApply';

const result: AgentResponse = {
  message: '已添加性能 Agent',
  ops: [{ op: 'add_node', nodeType: 'agent.perf' }],
  nodes: [],
  edges: [],
  attempts: 1,
  version: 1,
};

describe('agentSnapshotIfCurrent', () => {
  it('applies only when revision is unchanged', () => {
    expect(agentSnapshotIfCurrent(result, 3, 3)).toEqual({
      nodes: [],
      edges: [],
    });
  });

  it('rejects a result when the canvas changed during the request', () => {
    expect(agentSnapshotIfCurrent(result, 3, 4)).toBeNull();
  });

  it('returns null for an empty op batch', () => {
    expect(
      agentSnapshotIfCurrent({ ...result, ops: [] }, 3, 3),
    ).toBeNull();
  });
});
```

运行：

```bash
cd apps/web
PATH="$HOME/.nvm/versions/node/v22.24.0/bin:$PATH" ../../node_modules/.bin/vitest run src/components/agentApply.test.ts
```

Expected: 3 passed。

- [ ] **Step 5: 写事务撤销测试**

在 `apps/web/src/store/workflowStore.test.ts` 增加（使用真实的 `agent.code → agent.perf` 连线）：

```ts
it('applies an agent result as one undoable transaction', () => {
  const codeNode: WFNode = {
    id: 'code',
    type: 'agent.code',
    position: { x: 300, y: 0 },
    config: {},
  };
  useWorkflowStore.getState().setGraph(
    {
      nodes: [...useWorkflowStore.getState().nodes, codeNode],
      edges: useWorkflowStore.getState().edges,
    },
    { workflowId: 'w1', name: '测试工作流', version: 1 },
  );
  const before = {
    nodes: useWorkflowStore.getState().nodes,
    edges: useWorkflowStore.getState().edges,
  };
  const perf: WFNode = {
    id: 'perf-1',
    type: 'agent.perf',
    position: { x: 600, y: 0 },
    config: {},
  };
  const agentEdge: WFEdge = {
    id: 'edge-agent',
    source: 'code',
    sourcePort: 'code',
    target: 'perf-1',
    targetPort: 'code',
  };

  useWorkflowStore.getState().commitSnapshot(
    'Agent: add perf',
    before,
    { nodes: [...before.nodes, perf], edges: [...before.edges, agentEdge] },
  );

  expect(useWorkflowStore.getState().nodes).toHaveLength(before.nodes.length + 1);
  expect(useWorkflowStore.getState().dirty).toBe(true);

  useWorkflowStore.getState().undo();
  expect(useWorkflowStore.getState().nodes).toEqual(before.nodes);
  expect(useWorkflowStore.getState().edges).toEqual(before.edges);
});
```

运行：

```bash
cd apps/web
PATH="$HOME/.nvm/versions/node/v22.24.0/bin:$PATH" ../../node_modules/.bin/vitest run src/store/workflowStore.test.ts
```

Expected: 通过（`commitSnapshot` 已存在）。该测试锁定 Agent 结果必须整体撤销。

- [ ] **Step 6: 实现 AgentPanel**

`apps/web/src/components/AgentPanel.tsx`：

```tsx
import { useState } from 'react';
import { ApiError, getWorkflow } from '../api/client';
import { runAgentStream } from '../api/agentStream';
import type { AgentResponse } from '../api/types';
import { saveCurrentWorkflow } from '../api/workflowActions';
import { useWorkflowStore } from '../store/workflowStore';
import { agentSnapshotIfCurrent } from './agentApply';

interface ChatMessage {
  role: 'user' | 'agent' | 'error';
  text: string;
  meta?: string;
}

export function AgentPanel() {
  const [input, setInput] = useState('');
  const [busy, setBusy] = useState(false);
  const [messages, setMessages] = useState<ChatMessage[]>([]);

  const execute = async (message: string) => {
    let retried = false;
    while (true) {
      if (useWorkflowStore.getState().dirty) {
        await saveCurrentWorkflow();
      }
      const state = useWorkflowStore.getState();
      if (!state.workflowId) throw new Error('工作流尚未加载');
      const requestRevision = state.revision;
      const before = { nodes: state.nodes, edges: state.edges };

      let result: AgentResponse;
      try {
        result = await runAgentStream(state.workflowId, {
          message,
          version: state.version,
          lockedNodeIds: state.selectedNodeId ? [state.selectedNodeId] : [],
        });
      } catch (error: unknown) {
        if (
          !retried &&
          error instanceof ApiError &&
          error.code === 'E_VERSION_CONFLICT'
        ) {
          retried = true;
          const latest = await getWorkflow(state.workflowId);
          useWorkflowStore.getState().setGraph(latest, {
            workflowId: latest.id,
            name: latest.name,
            version: latest.version,
          });
          continue;
        }
        throw error;
      }

      const current = useWorkflowStore.getState();
      if (
        (result.ops ?? []).length > 0 &&
        current.revision !== requestRevision
      ) {
        throw new Error('画布在 Agent 处理中发生变化，请重新提交');
      }
      if (result.version !== current.version) {
        if (!retried) {
          retried = true;
          const latest = await getWorkflow(state.workflowId);
          useWorkflowStore.getState().setGraph(latest, {
            workflowId: latest.id,
            name: latest.name,
            version: latest.version,
          });
          continue;
        }
        throw new Error('工作流版本已变化，请刷新后重试');
      }

      const snapshot = agentSnapshotIfCurrent(
        result,
        requestRevision,
        current.revision,
      );
      if (snapshot) {
        current.commitSnapshot(
          `Agent: ${result.message}`,
          before,
          snapshot,
        );
      }
      return result;
    }
  };

  const send = async () => {
    const message = input.trim();
    if (!message || busy) return;
    setInput('');
    setBusy(true);
    setMessages((current) => [...current, { role: 'user', text: message }]);

    try {
      const result = await execute(message);
      setMessages((current) => [
        ...current,
        {
          role: 'agent',
          text: result.message,
          meta: `${result.llmMode ?? 'mock'} · attempts ${
            result.attempts ?? 1
          } · ${result.tokens ?? 0} tokens`,
        },
      ]);
    } catch (error: unknown) {
      const text = error instanceof Error ? error.message : 'Agent 请求失败';
      setMessages((current) => [
        ...current,
        { role: 'error', text },
      ]);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="agent-panel">
      <div className="agent-panel__messages">
        {messages.length === 0 ? (
          <p className="run-panel__hint">
            用自然语言改图，例如「在代码后面加一个性能 Agent」。
          </p>
        ) : (
          messages.map((item, index) => (
            <div
              className={`agent-panel__message agent-panel__message--${item.role}`}
              key={`${item.role}-${index}`}
            >
              {item.text}
              {item.meta ? (
                <div className="agent-panel__meta">{item.meta}</div>
              ) : null}
            </div>
          ))
        )}
      </div>
      <div className="agent-panel__composer">
        <textarea
          rows={3}
          value={input}
          placeholder="描述要如何修改画布…"
          onChange={(event) => setInput(event.target.value)}
        />
        <button onClick={send} disabled={busy || input.trim() === ''}>
          {busy ? '提交中…' : '发送'}
        </button>
      </div>
    </div>
  );
}
```

- [ ] **Step 7: 接入右栏**

`apps/web/src/components/RightSidebar.tsx` 改为三 tab。三个面板始终挂载，仅用 `hidden` 隐藏非当前面板；聊天记录和进行中状态留在 AgentPanel 内部，不放入 store。

```tsx
import { useState } from 'react';
import { AgentPanel } from './AgentPanel';
import { ConfigSidebar } from './ConfigSidebar';
import { RunPanel } from './RunPanel';

export function RightSidebar() {
  const [tab, setTab] = useState<'config' | 'run' | 'agent'>('config');
  return (
    <aside className="right-sidebar">
      <div className="right-sidebar__tabs">
        <button
          className={tab === 'config' ? 'is-active' : undefined}
          onClick={() => setTab('config')}
        >
          参数
        </button>
        <button
          className={tab === 'run' ? 'is-active' : undefined}
          onClick={() => setTab('run')}
        >
          运行
        </button>
        <button
          className={tab === 'agent' ? 'is-active' : undefined}
          onClick={() => setTab('agent')}
        >
          Agent
        </button>
      </div>
      <div className="right-sidebar__body">
        <div className="right-sidebar__panel" hidden={tab !== 'config'}>
          <ConfigSidebar />
        </div>
        <div className="right-sidebar__panel" hidden={tab !== 'run'}>
          <RunPanel />
        </div>
        <div className="right-sidebar__panel" hidden={tab !== 'agent'}>
          <AgentPanel />
        </div>
      </div>
    </aside>
  );
}
```

- [ ] **Step 8: 样式**

Phase 2 已存在 `.right-sidebar__tabs button.is-active`、`.right-sidebar__body`、`.run-panel__hint`，不要重复定义。

保持三个面板同时挂载，切换时只隐藏：

```css
.right-sidebar__panel[hidden] {
  display: none;
}

.right-sidebar__panel {
  min-height: 100%;
}
```

`apps/web/src/styles.css` 追加：

```css
.agent-panel {
  display: flex;
  flex-direction: column;
  height: 100%;
  padding: 12px;
  font-size: 12px;
}

.agent-panel__messages {
  flex: 1;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding-bottom: 8px;
}

.agent-panel__message {
  padding: 6px 8px;
  border-radius: 6px;
  background: #fff;
  border: 1px solid #e5e7eb;
  white-space: pre-wrap;
  word-break: break-word;
}

.agent-panel__message--user {
  align-self: flex-end;
  background: #eff6ff;
  border-color: #bfdbfe;
}

.agent-panel__message--error {
  color: #b91c1c;
  border-color: #fecaca;
  background: #fef2f2;
}

.agent-panel__meta {
  margin-top: 4px;
  color: #6b7280;
  font-size: 10px;
}

.agent-panel__composer {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.agent-panel__composer textarea {
  border: 1px solid #d1d5db;
  border-radius: 6px;
  padding: 6px 8px;
  font: inherit;
  resize: vertical;
}

.agent-panel__composer button {
  align-self: flex-end;
  padding: 5px 12px;
  border: 1px solid #2563eb;
  border-radius: 6px;
  background: #2563eb;
  color: #fff;
  cursor: pointer;
}

.agent-panel__composer button:disabled {
  opacity: 0.6;
  cursor: default;
}
```

- [ ] **Step 9: 验证**

```bash
cd apps/web
PATH="$HOME/.nvm/versions/node/v22.24.0/bin:$PATH" ../../node_modules/.bin/tsc --noEmit
PATH="$HOME/.nvm/versions/node/v22.24.0/bin:$PATH" ../../node_modules/.bin/vitest run
PATH="$HOME/.nvm/versions/node/v22.24.0/bin:$PATH" ../../node_modules/.bin/vite build
```

Expected: 全部通过。

- [ ] **Step 10: 提交**

```bash
cd ../..
git add apps/web/src/api/schema.d.ts apps/web/src/api/types.ts apps/web/src/api/client.ts apps/web/src/api/agentStream.ts apps/web/src/components/AgentPanel.tsx apps/web/src/components/agentApply.ts apps/web/src/components/agentApply.test.ts apps/web/src/components/RightSidebar.tsx apps/web/src/styles.css apps/web/src/store/workflowStore.test.ts
git commit -m "feat(web): add canvas agent chat panel"
```

---

### Task 5: 端到端验收与文档

**Files:**
- Modify: `README.md`
- Create: `docs/phase3-demo.md`

**Interfaces:**
- 无新代码接口；验证 Agent 主流程与文档一致性。

- [ ] **Step 1: 后端 API 验收**

启动实际服务（临时 DB），用脚本或 curl 验证：

```bash
cd apps/server
rm -f /tmp/gaic-agent.db
DATABASE_URL=sqlite:////tmp/gaic-agent.db LLM_MODE=mock \
  .venv/bin/uvicorn app.main:app --port 8123

# 另一个终端
curl -s http://127.0.0.1:8123/api/health
```

验收项：

1. 创建 demo 工作流（节点 id 使用 `code`），`POST /api/workflows/{id}/agent`，返回 `text/event-stream`；按顺序收到 `agent_op`，最后 `agent_finished` 含 `agent.perf` 节点与 `code.code → perf.code` 连线。
2. 默认 mock + `lockedNodeIds: ["code"]` 返回 200，新增 `code → perf` 连线成功；用返回 `remove_node code` 的测试 LLM 时返回 422 `E_NODE_LOCKED`（后端测试覆盖）。
3. 带 `version: 99`，返回 409 `E_VERSION_CONFLICT`。
4. Agent 调用后 `GET /api/workflows/{id}` 未变化（服务端不自动保存）。
5. `POST /api/workflows/{id}/runs` 运行原图仍成功；把 Agent 返回图保存后再运行，`agent.perf` 成功输出 report。

- [ ] **Step 2: 前端手工验收**

1. 搭建 demo 图并保存。
2. 打开「Agent」tab，输入「在代码后面加一个性能 Agent」。
3. 画布出现性能优化节点并自动连线；撤销一次恢复原图；重做恢复。
4. 选中代码节点后再次发送「在代码后面加一个性能 Agent」应当成功：新增连线不受锁影响。锁定拒绝由后端测试覆盖；mock Agent 会忽略指令文本，因此无法在 UI 上用 mock 演示拒绝场景。
5. 修改画布但不保存，直接发送 Agent 指令：前端先自动保存，再应用结果。
6. 版本冲突场景（另一标签页修改并保存）：前端重新获取最新工作流并重提原始指令一次；再次冲突则提示刷新重试。
7. Agent 请求进行中修改画布：响应返回后拒绝应用，提示「画布在 Agent 处理中发生变化，请重新提交」。
8. 流中断（可在开发工具中模拟）时不提交任何部分结果，画布保持原状。

- [ ] **Step 3: 更新 README**

必须包含：

- 当前进度扩展到 SPEC §7。
- Agent API：`POST /api/workflows/{id}/agent`，请求字段、V1–V6 错误码。
- 成功响应为 `text/event-stream`：整批校验通过后按顺序发送 `agent_op`，最后 `agent_finished`；错误在流开始前以 JSON 返回。
- 前端按 revision 与 version 双重检查，过期结果不应用；版本冲突会重新拉取工作流并重提一次。
- 节点锁为请求级 `lockedNodeIds`。
- 一次调用一个事务，可整体撤销。
- `agent.perf` 说明。
- 增加「与 SPEC 的差异」小节，必须写明：
  - 画布在整批完成后一次性出现，没有逐个出现的效果。
  - Agent 没有走工具调用（`get_graph` / `list_node_types` / `apply_ops`）；图与节点类型清单直接放在提示词中，模型输出 JSON ops，服务端调用 `apply_ops`。
  - V6 只保护用户正在编辑的节点本身：禁止 remove/update/disconnect 既有连线/删除邻居级联；允许新增连线。
- Known Limitations 增加：
  - ops 结果流只发送已验证操作，不做 LLM Token 流式/思考过程展示；画布整批一次性出现，无逐个动画。
  - 请求级节点锁，不做跨标签页/多用户锁；新增连线不受锁限制。
  - mock agent 固定添加性能节点并忽略指令文本；replay 依赖 demo fixture 中的 `code` 节点 id。
  - Agent 只支持 spec 中五类 ops，不支持修改节点位置。
  - 不做三方合并；版本冲突只重新拉取并重提一次。
  - §8 评测未实现，暂无评测数字。

- [ ] **Step 4: 新建 `docs/phase3-demo.md`**

记录：

- 日期、环境（mock + 临时 SQLite）
- 后端 API 验收结果
- 前端手工验收步骤与截图占位说明
- 明确“未自动化浏览器交互”

- [ ] **Step 5: 全量验证**

```bash
cd apps/server && .venv/bin/python -m pytest -q
cd ../..
PATH="$HOME/.nvm/versions/node/v22.24.0/bin:$PATH" npm_config_yes=true npx -p npm@10 -- npm run test:web
PATH="$HOME/.nvm/versions/node/v22.24.0/bin:$PATH" npm_config_yes=true npx -p npm@10 -- npm run build:web
git diff HEAD --exit-code -- docs/SPEC.md
```

Expected: 后端与前端测试通过，构建通过，SPEC 无改动。

- [ ] **Step 6: 提交**

```bash
git add README.md docs/phase3-demo.md
git commit -m "docs: document phase 3 canvas agent"
```

---

## Self-Review

**SPEC §7 覆盖**

- ops 五种：Task 0。
- `get_graph` / `list_node_types` / `apply_ops`：不走工具调用；planner 把图与类型清单放进提示词，模型输出 JSON ops，服务端执行 apply_ops：Task 2。
- 校验 V1–V6：Task 0；每条规则有独立测试。
- 失败回传修复：每轮最多 3 次生成尝试；版本冲突最多 2 轮：Task 2。
- 整批校验通过后才流式返回已验证 ops；不改造运行引擎 SSE：Task 3。
- 一次 Agent 调用 = 一个事务、可整体撤销：Task 4。
- 乐观版本冲突：初始版本检查 + LLM 后版本复查 + 基于最新图重试一次：Task 2；前端重新拉取并重提一次：Task 4。
- 节点锁：请求级 `lockedNodeIds`；只保护锁定节点本身，禁止 remove/update/disconnect 既有连线/删除邻居级联，允许新增连线：Task 0/2/3/4。
- revision 保护：请求期间画布变化则拒绝应用：Task 4。

**与 SPEC 的差异**

- 画布在整批完成后一次性出现，没有逐个出现的效果。
- Agent 没有走工具调用（`get_graph` / `list_node_types` / `apply_ops`）；图与节点类型清单直接放在提示词中，模型输出 JSON ops，服务端调用 `apply_ops`。
- V6 只保护用户正在编辑的节点本身：禁止 remove/update/disconnect 既有连线/删除邻居级联；允许 connect 新增连线，不论锁定节点是 source 还是 target。

**明确不在本阶段**

- LLM Token 流式输出、思考过程展示。
- §8 评测：Phase 4。
- 跨标签页/多用户锁、CRDT、三方合并。
- 修改节点位置、批量重命名等额外 ops。

**类型一致性**

- 后端 `AgentResponse.llm_mode` 序列化为 `llmMode`，`version` 为本次生成使用的工作流版本；前端使用 `result.llmMode` 与 `result.version`。
- ops 字段使用 camelCase alias，mock 与 replay 的 JSON 使用 `nodeType`、`sourcePort`、`targetPort`。
- `agent.perf` 输入端口名为 `code`，mock/replay 连接使用 `targetPort: "code"`。
