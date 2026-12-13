# Game AI Canvas MVP（SPEC §3–5）实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 搭建可运行的 monorepo，实现节点注册表、工作流 CRUD + SQLite 持久化，以及基于 React Flow 的可视化画布（自定义节点、参数侧栏、连线校验、保存/加载、命令模式撤销重做）。

**Architecture:** 后端以 Python 字典 + Pydantic 模型维护节点注册表，FastAPI 暴露注册表与工作流 API，SQLModel 将 `nodes/edges` 以 JSON 存入 `workflows.graph`；前端从注册表动态渲染节点与端口，页面状态用 zustand 管理，所有图变更通过可逆命令对象进入历史栈，保存时把当前图整体 PUT 到后端。

**Tech Stack:** Python 3.11+ / FastAPI / SQLModel(SQLAlchemy) / SQLite / pytest；React 18 + TypeScript + Vite / @xyflow/react / zustand / vitest / openapi-typescript。

**Spec:** `docs/SPEC.md` 第 3–5 节；验收参考第 9 节第 4、6 条。

## Global Constraints

- 后端 Python 3.11+，FastAPI，SQLite；本轮不引入 sse-starlette、LiteLLM（执行引擎阶段再装）。
- 前端 React + TypeScript + Vite，画布使用 `@xyflow/react`，状态使用 `zustand`；**手写代码禁止使用 `any`**，外部数据以 `unknown` 收窄（`openapi-typescript` 生成的 `schema.d.ts` 不计）。
- 先写测试再实现；执行引擎、校验规则、ops 应用必须有单元测试——本轮覆盖「图校验规则」与「命令应用」，执行引擎/ops 本轮不在范围内。
- 所有 LLM 调用统一走 llm 客户端——本轮不调用 LLM，不创建 llm 客户端。
- 不编造功能；未实现内容写入 README 的 Known Limitations。
- 小步提交，每个任务结束后仓库可运行、测试可过。
- 数据契约统一使用 camelCase（`sourcePort`、`targetPort`、`configSchema`、`createdAt`），后端 Pydantic 用 snake_case 字段 + alias 生成。

## 本轮范围

**做：**
- monorepo 目录与 git 初始化。
- 节点注册表：`task.input`、`agent.requirement`、`agent.art`、`agent.code`、`agent.review`。
- `workflows` 表与工作流 CRUD（含 `version` 乐观并发）。
- 图校验：未知类型、坏引用/重复 id、端口类型、单输入约束、环检测。
- React Flow 画布、自定义节点、节点面板、参数侧栏、连线校验、保存/加载、撤销重做。
- 刷新后从后端恢复最后一次保存的工作流。

**不做（写入 Known Limitations）：**
- 执行引擎、节点状态机、SSE、重试、断点恢复、故障注入。
- LLM 客户端与 mock/replay/live、fixtures。
- 画布 Agent / ops 协议（V5 配置 schema 校验也随 ops 阶段实现）。
- `runs`、`node_runs`、`run_events` 表与运行快照。
- 评测脚本、性能/项管 Agent、3D 预览、ComfyUI 导入导出。
- 多用户、权限、CRDT。

## 目录结构

```text
game-ai-canvas/                  # 仓库根目录（当前目录）
├── apps/
│   ├── server/
│   │   ├── app/
│   │   │   ├── __init__.py
│   │   │   ├── factory.py        # create_app(engine) 工厂、路由挂载（无导入副作用）
│   │   │   ├── main.py           # uvicorn 入口：app = create_app()
│   │   │   ├── config.py         # DATABASE_URL 等环境配置
│   │   │   ├── db.py             # engine/session 依赖
│   │   │   ├── models.py         # Pydantic 契约 + WorkflowRecord 表
│   │   │   ├── validation.py     # 图校验（纯函数）
│   │   │   ├── registry/
│   │   │   │   ├── __init__.py
│   │   │   │   └── specs.py      # NodeSpec 定义与 REGISTRY
│   │   │   └── api/
│   │   │       ├── __init__.py
│   │   │       ├── health.py
│   │   │       ├── node_types.py
│   │   │       └── workflows.py
│   │   ├── scripts/
│   │   │   ├── __init__.py
│   │   │   └── export_openapi.py # 导出 openapi.json（前端类型生成用）
│   │   ├── tests/
│   │   │   ├── conftest.py
│   │   │   ├── helpers.py
│   │   │   ├── test_registry.py
│   │   │   ├── test_validation.py
│   │   │   └── test_workflows_api.py
│   │   ├── pyproject.toml
│   │   └── requirements.txt
│   └── web/
│       ├── src/
│       │   ├── api/
│       │   │   ├── client.ts
│       │   │   ├── schema.d.ts   # openapi-typescript 生成并提交
│       │   │   └── types.ts
│       │   ├── components/
│       │   │   ├── Canvas.tsx
│       │   │   ├── ConfigSidebar.tsx
│       │   │   ├── configValue.ts
│       │   │   ├── configValue.test.ts
│       │   │   ├── NodePalette.tsx
│       │   │   ├── Toolbar.tsx
│       │   │   └── nodes/AgentNode.tsx
│       │   ├── graph/
│       │   │   ├── commands.ts
│       │   │   ├── commands.test.ts
│       │   │   ├── validation.ts
│       │   │   └── validation.test.ts
│       │   ├── store/
│       │   │   ├── workflowStore.ts
│       │   │   └── workflowStore.test.ts
│       │   ├── App.tsx
│       │   ├── main.tsx
│       │   └── styles.css
│       ├── index.html
│       ├── package.json
│       ├── tsconfig.json
│       └── vite.config.ts
├── docs/
│   ├── SPEC.md
│   └── superpowers/plans/2026-12-13-mvp-canvas.md
├── .gitignore
├── package.json                  # npm workspaces 根
└── README.md
```

## 数据契约

### 节点注册表

```python
from enum import Enum
from typing import Any, Literal


class PortType(str, Enum):
    text = "text"
    json = "json"
    image = "image"
    code = "code"
    model3d = "model3d"
    report = "report"

class PortSpec(APIModel):
    name: str
    type: PortType
    required: bool = False

class NodeSpec(APIModel):
    type: str
    title: str
    category: Literal["task", "agent", "preview"]
    inputs: list[PortSpec]
    outputs: list[PortSpec]
    config_schema: dict[str, Any]   # 序列化为 configSchema
    default_config: dict[str, Any]  # 序列化为 defaultConfig
```

首批节点定义（端口名可直接作为 React Flow Handle id）：

| type | title | category | inputs | outputs | defaultConfig |
|---|---|---|---|---|---|
| `task.input` | 任务输入 | task | — | `text: text` | `{"text": ""}` |
| `agent.requirement` | 需求分析 | agent | `input: text(required)` | `spec: json` | `{"prompt": "", "model": "mock-model", "tools": [], "retry": {"max": 0, "backoffMs": 0}}` |
| `agent.art` | 美术 | agent | `spec: json(required)` | `image: image`, `asset_manifest: json` | 同上 |
| `agent.code` | 代码 | agent | `spec: json(required)`, `asset_manifest: json(required)` | `code: code` | 同上 |
| `agent.review` | Review | agent | `spec: json(required)`, `image: image`, `code: code(required)` | `report: report` | 同上 |

> 演示链路：`task.input.text → requirement.input`；`requirement.spec → art.spec`；`art.asset_manifest → code.asset_manifest`；`code.code → review.code`。同一输出可接多个下游：`requirement.spec → review.spec`、`art.image → review.image`。这样「需求分析→美术→代码→Review」在同类型端口规则下可连通，且需求与美术产物都能进入 Review。

### 工作流

```json
{
  "id": "uuid",
  "name": "制作游戏角色",
  "version": 1,
  "nodes": [
    { "id": "n1", "type": "agent.requirement", "position": { "x": 100, "y": 100 }, "config": {} }
  ],
  "edges": [
    { "id": "e1", "source": "n1", "sourcePort": "spec", "target": "n2", "targetPort": "spec" }
  ],
  "createdAt": "2026-12-13T00:00:00Z",
  "updatedAt": "2026-12-13T00:00:00Z"
}
```

### HTTP API

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/health` | `{"status":"ok"}` |
| GET | `/api/node-types` | `NodeSpec[]` |
| GET | `/api/workflows` | `WorkflowSummary[]`（按 updatedAt 倒序） |
| POST | `/api/workflows` | 创建，body `{name, nodes, edges}`，201 |
| GET | `/api/workflows/{id}` | 读取完整工作流 |
| PUT | `/api/workflows/{id}` | 全量更新，body `{name, version, nodes, edges}` 四个字段全部必填；`version` 不可省略 |
| DELETE | `/api/workflows/{id}` | 204 |

错误统一为：

```json
{ "detail": { "code": "E_CYCLE", "message": "图中存在环", "errors": [ { "code": "E_CYCLE", "message": "图中存在环", "path": "edges" } ] } }
```

校验错误码：`E_UNKNOWN_TYPE`、`E_BAD_REF`、`E_PORT_MISMATCH`、`E_PORT_OCCUPIED`、`E_CYCLE`。API 层：`E_INVALID_GRAPH`（422）、`E_VERSION_CONFLICT`（409）、`E_NOT_FOUND`（404）。

> 预留但本轮不返回：`E_REQUIRED_INPUT_MISSING`（运行前必填输入校验，属于执行引擎阶段）。

### 校验规则（本轮实现）

1. 节点 `type` 必须在注册表 → `E_UNKNOWN_TYPE`。
2. 节点 id、边 id 不得重复；边的 source/target 必须存在 → `E_BAD_REF`。
3. `sourcePort` 必须是 source 节点的输出端口，`targetPort` 必须是 target 节点的输入端口，且两者 `PortType` 相同 → `E_PORT_MISMATCH`。
4. 同一个 `(target, targetPort)` 至多一条入边 → `E_PORT_OCCUPIED`。
5. 图不得有环（含自环，Kahn 拓扑排序检测）→ `E_CYCLE`。

### 校验分层（重要）

- **编辑期结构校验（本轮实现）**：上面 1–5 条只检查图结构是否合法（类型、引用、端口类型、单输入、环）。它**不要求**所有 `required: true` 的输入端口都已连接，允许保存未完成的工作流；也不检查 `config` 是否满足 `configSchema`。
- **运行前必填输入校验（执行引擎阶段，本轮不实现）**：启动运行前，必须检查每个节点所有 `required: true` 的输入端口恰好有一条入边，缺失则拒绝运行（预留错误码 `E_REQUIRED_INPUT_MISSING`）。该检查属于 SPEC §6 执行引擎，本轮只在 README 的 Known Limitations 中说明，不写代码、不增加测试。

---

## Task 0：monorepo 与 git 初始化

**Files:**
- Create: `.gitignore`
- Create: `package.json`
- Create: `README.md`
- Create: `apps/server/.gitkeep`（目录占位，Task 1 删除）

**Interfaces:**
- Produces: npm workspaces 根配置，后续 `npm install` 在根目录执行。

- [ ] **Step 1: 确认 SPEC 存在，初始化 git 与目录**

```bash
test -f docs/SPEC.md
git init -b main
mkdir -p apps/server apps/web
```

> `docs/SPEC.md` 是唯一需求来源：本轮只读，不修改；后续所有任务都不得编辑该文件。

- [ ] **Step 2: 写 `.gitignore`**

```gitignore
node_modules/
dist/
.venv/
__pycache__/
*.py[cod]
.pytest_cache/
apps/server/data/*.db
.env
.DS_Store
```

- [ ] **Step 3: 写根 `package.json`**

```json
{
  "name": "game-ai-canvas",
  "private": true,
  "workspaces": ["apps/web"],
  "scripts": {
    "dev:web": "npm --workspace apps/web run dev",
    "build:web": "npm --workspace apps/web run build",
    "test:web": "npm --workspace apps/web run test",
    "gen:api": "cd apps/server && .venv/bin/python -m scripts.export_openapi > ../web/openapi.json && cd ../web && npx openapi-typescript openapi.json -o src/api/schema.d.ts && rm openapi.json"
  }
}
```

- [ ] **Step 4: 写 README 骨架**

```markdown
# Game AI Canvas

游戏研发 Agent 可视化工作台。需求来源：`docs/SPEC.md`。

## 当前进度

MVP 第一阶段：节点注册表、工作流 CRUD、画布编辑、保存/加载、撤销重做。

## 快速开始

（后续任务补齐）

## Known Limitations

（后续任务补齐）
```

- [ ] **Step 5: 提交**

```bash
git add .gitignore package.json README.md docs
git commit -m "chore: initialize monorepo"
```

---

## Task 1：后端骨架与健康检查

**Files:**
- Create: `apps/server/requirements.txt`
- Create: `apps/server/pyproject.toml`
- Create: `apps/server/app/__init__.py`
- Create: `apps/server/app/factory.py`
- Create: `apps/server/app/main.py`
- Create: `apps/server/app/config.py`
- Create: `apps/server/app/db.py`
- Create: `apps/server/app/api/__init__.py`
- Create: `apps/server/app/api/health.py`
- Create: `apps/server/tests/__init__.py`
- Create: `apps/server/tests/test_health.py`
- Create: `apps/server/tests/helpers.py`
- Delete: `apps/server/.gitkeep`

**Interfaces:**
- Produces: `app.factory.create_app(engine: Engine | None = None) -> FastAPI`；`app.main.app` 默认实例；`app.db.get_session(request: Request) -> Iterator[Session]`；`tests.helpers.make_test_engine() -> Engine`。
- 约束：`app.factory` 导入时**不创建**默认 engine/DB；只有 `app.main` 在 uvicorn 启动时才实例化默认 app。OpenAPI 导出脚本只导入 `app.factory`，避免产生 `data/app.db` 副作用。

- [ ] **Step 1: 写依赖与 pytest 配置**

`requirements.txt`：

```text
fastapi>=0.115
uvicorn[standard]>=0.30
sqlmodel>=0.0.22
pytest>=8.0
httpx>=0.27
```

`pyproject.toml`：

```toml
[tool.pytest.ini_options]
pythonpath = ["."]
testpaths = ["tests"]
```

- [ ] **Step 2: 写 failing test**

`tests/helpers.py`：

```python
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.pool import StaticPool


def make_test_engine() -> Engine:
    return create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
```

`tests/test_health.py`：

```python
from fastapi.testclient import TestClient

from app.factory import create_app
from tests.helpers import make_test_engine


def test_health() -> None:
    client = TestClient(create_app(make_test_engine()))
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
```

- [ ] **Step 3: 运行并确认失败**

```bash
cd apps/server
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m pytest -q
```

Expected: 导入失败或 404。

- [ ] **Step 4: 写最小实现**

`app/config.py`：

```python
import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./data/app.db")


settings = Settings()
```

`app/db.py`：

```python
from collections.abc import Iterator

from fastapi import Request
from sqlalchemy.engine import Engine
from sqlmodel import Session


def get_session(request: Request) -> Iterator[Session]:
    engine: Engine = request.app.state.engine
    with Session(engine) as session:
        yield session
```

`app/api/health.py`：

```python
from fastapi import APIRouter

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
```

`app/factory.py`：

```python
from pathlib import Path

from fastapi import FastAPI
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlmodel import SQLModel

from app.api.health import router as health_router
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
    return app
```

`app/main.py`：

```python
from app.factory import create_app

app = create_app()
```

> `app/main.py` 只给 uvicorn 使用；测试和 OpenAPI 导出都从 `app.factory` 导入，避免导入时创建默认 SQLite 文件。

- [ ] **Step 5: 运行测试**

```bash
.venv/bin/python -m pytest -q
```

Expected: `1 passed`。

- [ ] **Step 6: 提交**

```bash
cd ../..
git add apps/server
git commit -m "feat(server): add FastAPI skeleton and health endpoint"
```

---

## Task 2：节点注册表与 `GET /api/node-types`

**Files:**
- Create: `apps/server/app/registry/__init__.py`
- Create: `apps/server/app/registry/specs.py`
- Create: `apps/server/app/api/node_types.py`
- Modify: `apps/server/app/factory.py`（挂载 router）
- Create: `apps/server/tests/test_registry.py`
- Create: `apps/server/tests/test_node_types_api.py`

**Interfaces:**
- Produces:
  - `app.registry.specs: PortSpec`, `NodeSpec`, `PortType`, `REGISTRY: dict[str, NodeSpec]`, `get_spec(node_type: str) -> NodeSpec | None`, `list_specs() -> list[NodeSpec]`。
  - `GET /api/node-types -> list[NodeSpec]`。

- [ ] **Step 1: 写 failing tests**

`tests/test_registry.py`：

```python
from app.registry.specs import REGISTRY, list_specs


REQUIRED_TYPES = {
    "task.input",
    "agent.requirement",
    "agent.art",
    "agent.code",
    "agent.review",
}


def test_required_node_types_registered() -> None:
    assert REQUIRED_TYPES <= set(REGISTRY)


def test_spec_is_well_formed() -> None:
    for spec in list_specs():
        assert spec.type
        assert spec.title
        assert spec.category in {"task", "agent", "preview"}
        input_names = [p.name for p in spec.inputs]
        output_names = [p.name for p in spec.outputs]
        assert len(input_names) == len(set(input_names))
        assert len(output_names) == len(set(output_names))
        assert set(input_names).isdisjoint(output_names)


def test_demo_chain_ports_are_connectable() -> None:
    task = REGISTRY["task.input"]
    requirement = REGISTRY["agent.requirement"]
    art = REGISTRY["agent.art"]
    code = REGISTRY["agent.code"]
    review = REGISTRY["agent.review"]

    assert _port(task.outputs, "text").type == _port(requirement.inputs, "input").type
    assert _port(requirement.outputs, "spec").type == _port(art.inputs, "spec").type
    assert _port(art.outputs, "asset_manifest").type == _port(code.inputs, "asset_manifest").type
    assert _port(code.outputs, "code").type == _port(review.inputs, "code").type
    assert _port(requirement.outputs, "spec").type == _port(review.inputs, "spec").type
    assert _port(art.outputs, "image").type == _port(review.inputs, "image").type


def test_port_types_match_spec_contract() -> None:
    requirement = REGISTRY["agent.requirement"]
    art = REGISTRY["agent.art"]
    code = REGISTRY["agent.code"]
    review = REGISTRY["agent.review"]

    assert _port(requirement.outputs, "spec").type == "json"
    assert _port(art.inputs, "spec").type == "json"
    assert _port(art.outputs, "image").type == "image"
    assert _port(art.outputs, "asset_manifest").type == "json"
    assert _port(code.inputs, "spec").type == "json"
    assert _port(code.inputs, "asset_manifest").type == "json"
    assert _port(code.outputs, "code").type == "code"
    assert _port(review.inputs, "spec").type == "json"
    assert _port(review.inputs, "image").type == "image"
    assert _port(review.inputs, "code").type == "code"


def _port(ports: list, name: str):
    return next(p for p in ports if p.name == name)
```

`tests/test_node_types_api.py`：

```python
from fastapi.testclient import TestClient

from app.factory import create_app
from tests.helpers import make_test_engine


def test_list_node_types() -> None:
    client = TestClient(create_app(make_test_engine()))
    response = client.get("/api/node-types")
    assert response.status_code == 200
    body = response.json()
    assert {item["type"] for item in body} >= {"agent.requirement", "agent.art", "agent.code", "agent.review"}
    assert "configSchema" in body[0]
    assert "defaultConfig" in body[0]
```

- [ ] **Step 2: 运行并确认失败**

```bash
cd apps/server && .venv/bin/python -m pytest tests/test_registry.py tests/test_node_types_api.py -q
```

- [ ] **Step 3: 实现注册表**

`app/registry/specs.py`：

```python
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
```

`app/registry/__init__.py`：

```python
from app.registry.specs import (
    NodeSpec,
    PortSpec,
    REGISTRY,
    get_spec,
    list_specs,
)

__all__ = ["NodeSpec", "PortSpec", "REGISTRY", "get_spec", "list_specs"]
```

`app/api/node_types.py`：

```python
from fastapi import APIRouter

from app.registry.specs import NodeSpec, list_specs

router = APIRouter(prefix="/api", tags=["node-types"])


@router.get("/node-types", response_model=list[NodeSpec])
def node_types() -> list[NodeSpec]:
    return list_specs()
```

在 `app/factory.py` 中挂载：

```python
from app.api.node_types import router as node_types_router

# create_app 内
app.include_router(node_types_router)
```

- [ ] **Step 4: 运行测试**

```bash
.venv/bin/python -m pytest -q
```

Expected: 全部通过。

- [ ] **Step 5: 提交**

```bash
git add apps/server
git commit -m "feat(server): add node registry and node-types endpoint"
```

---

## Task 3：工作流模型、SQLite 表与图校验

**Files:**
- Create: `apps/server/app/models.py`
- Create: `apps/server/app/validation.py`
- Create: `apps/server/tests/test_validation.py`
- Modify: `apps/server/app/factory.py`（`SQLModel.metadata.create_all` 前导入 models）

**Interfaces:**
- Produces:
  - `app.models`: `Position`, `WFNode`, `WFEdge`, `Workflow`, `WorkflowCreate`, `WorkflowUpdate`, `WorkflowSummary`, `WorkflowRecord`。
  - `app.validation`: `ValidationError` dataclass、`validate_graph(nodes, edges) -> list[ValidationError]`、`has_cycle(nodes, edges) -> bool`。

- [ ] **Step 1: 写 failing 校验测试**

`tests/test_validation.py`：

```python
from app.models import Position, WFEdge, WFNode
from app.validation import validate_graph


def node(node_id: str, node_type: str) -> WFNode:
    return WFNode(id=node_id, type=node_type, position=Position(x=0, y=0), config={})


def edge(edge_id: str, source: str, source_port: str, target: str, target_port: str) -> WFEdge:
    return WFEdge(
        id=edge_id,
        source=source,
        source_port=source_port,
        target=target,
        target_port=target_port,
    )


def codes(errors) -> set[str]:
    return {error.code for error in errors}


def test_valid_demo_graph_has_no_errors() -> None:
    nodes = [
        node("req", "agent.requirement"),
        node("art", "agent.art"),
        node("code", "agent.code"),
        node("review", "agent.review"),
    ]
    edges = [
        edge("e1", "req", "spec", "art", "spec"),
        edge("e2", "art", "asset_manifest", "code", "asset_manifest"),
        edge("e3", "req", "spec", "code", "spec"),
        edge("e4", "code", "code", "review", "code"),
        edge("e5", "req", "spec", "review", "spec"),
        edge("e6", "art", "image", "review", "image"),
    ]
    assert validate_graph(nodes, edges) == []


def test_required_inputs_are_not_enforced_at_edit_time() -> None:
    # 编辑期只做结构校验；required 输入未连接仍可保存。
    assert validate_graph([node("req", "agent.requirement")], []) == []
    assert validate_graph([node("code", "agent.code")], []) == []


def test_unknown_type() -> None:
    errors = validate_graph([node("x", "agent.nope")], [])
    assert "E_UNKNOWN_TYPE" in codes(errors)


def test_dangling_edge_reference() -> None:
    nodes = [node("req", "agent.requirement")]
    errors = validate_graph(nodes, [edge("e1", "req", "spec", "missing", "input")])
    assert "E_BAD_REF" in codes(errors)


def test_duplicate_node_id() -> None:
    errors = validate_graph([node("a", "task.input"), node("a", "task.input")], [])
    assert "E_BAD_REF" in codes(errors)


def test_port_type_mismatch() -> None:
    nodes = [node("art", "agent.art"), node("code", "agent.code")]
    errors = validate_graph(nodes, [edge("e1", "art", "image", "code", "spec")])
    assert "E_PORT_MISMATCH" in codes(errors)


def test_missing_port() -> None:
    nodes = [node("req", "agent.requirement"), node("art", "agent.art")]
    errors = validate_graph(nodes, [edge("e1", "req", "nope", "art", "spec")])
    assert "E_PORT_MISMATCH" in codes(errors)


def test_single_input_rule() -> None:
    nodes = [
        node("a", "agent.requirement"),
        node("b", "agent.requirement"),
        node("c", "agent.art"),
    ]
    edges = [
        edge("e1", "a", "spec", "c", "spec"),
        edge("e2", "b", "spec", "c", "spec"),
    ]
    assert "E_PORT_OCCUPIED" in codes(validate_graph(nodes, edges))


def test_self_loop_is_cycle() -> None:
    nodes = [node("art", "agent.art")]
    errors = validate_graph(nodes, [edge("e1", "art", "asset_manifest", "art", "spec")])
    assert "E_CYCLE" in codes(errors)


def test_multi_node_cycle() -> None:
    nodes = [node("a1", "agent.art"), node("a2", "agent.art")]
    edges = [
        edge("e1", "a1", "asset_manifest", "a2", "spec"),
        edge("e2", "a2", "asset_manifest", "a1", "spec"),
    ]
    assert "E_CYCLE" in codes(validate_graph(nodes, edges))


def test_diamond_is_not_cycle() -> None:
    nodes = [
        node("r", "agent.requirement"),
        node("r2", "agent.requirement"),
        node("a", "agent.art"),
        node("c", "agent.code"),
        node("v", "agent.review"),
    ]
    edges = [
        edge("e1", "r", "spec", "a", "spec"),
        edge("e2", "r", "spec", "c", "spec"),
        edge("e3", "r2", "spec", "c", "spec"),
        edge("e4", "a", "asset_manifest", "c", "asset_manifest"),
        edge("e5", "c", "code", "v", "code"),
    ]
    # 同一个输入端口被两条边占用，但不存在环
    assert "E_CYCLE" not in codes(validate_graph(nodes, edges))
```

- [ ] **Step 2: 运行并确认失败**

```bash
.venv/bin/python -m pytest tests/test_validation.py -q
```

- [ ] **Step 3: 实现模型**

`app/models.py`：

```python
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel
from sqlalchemy import JSON, Column
from sqlmodel import SQLModel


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
    source_port: str = Field(alias="sourcePort")
    target: str
    target_port: str = Field(alias="targetPort")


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
```

> 注意：`WFEdge` 的 `source_port`/`target_port` 必须使用 camelCase alias，保证 `model_dump(by_alias=True)` 与 API/前端契约一致。

- [ ] **Step 4: 实现校验**

`app/validation.py`：

```python
from collections import deque
from dataclasses import dataclass

from app.models import WFEdge, WFNode
from app.registry.specs import get_spec


@dataclass(frozen=True)
class ValidationError:
    code: str
    message: str
    path: str | None = None


def validate_graph(nodes: list[WFNode], edges: list[WFEdge]) -> list[ValidationError]:
    errors: list[ValidationError] = []
    node_by_id: dict[str, WFNode] = {}

    for node in nodes:
        if node.id in node_by_id:
            errors.append(ValidationError("E_BAD_REF", f"节点 id 重复: {node.id}", "nodes"))
        node_by_id[node.id] = node

    seen_edge_ids: set[str] = set()
    inbound: dict[tuple[str, str], int] = {}

    for edge in edges:
        if edge.id in seen_edge_ids:
            errors.append(ValidationError("E_BAD_REF", f"连线 id 重复: {edge.id}", "edges"))
        seen_edge_ids.add(edge.id)

        source = node_by_id.get(edge.source)
        target = node_by_id.get(edge.target)
        if source is None or target is None:
            errors.append(
                ValidationError("E_BAD_REF", f"连线 {edge.id} 引用了不存在的节点", "edges")
            )
            continue

        source_spec = get_spec(source.type)
        target_spec = get_spec(target.type)
        source_port = (
            next((p for p in source_spec.outputs if p.name == edge.source_port), None)
            if source_spec
            else None
        )
        target_port = (
            next((p for p in target_spec.inputs if p.name == edge.target_port), None)
            if target_spec
            else None
        )
        if source_port is None or target_port is None:
            errors.append(
                ValidationError(
                    "E_PORT_MISMATCH",
                    f"连线 {edge.id} 的端口不存在",
                    "edges",
                )
            )
            continue
        if source_port.type != target_port.type:
            errors.append(
                ValidationError(
                    "E_PORT_MISMATCH",
                    f"端口类型不兼容: {source_port.type} -> {target_port.type}",
                    "edges",
                )
            )
        key = (edge.target, edge.target_port)
        inbound[key] = inbound.get(key, 0) + 1
        if inbound[key] > 1:
            errors.append(
                ValidationError(
                    "E_PORT_OCCUPIED",
                    f"输入端口 {edge.target}.{edge.target_port} 只能连接一条线",
                    "edges",
                )
            )

    for node in nodes:
        if get_spec(node.type) is None:
            errors.append(
                ValidationError("E_UNKNOWN_TYPE", f"未知节点类型: {node.type}", f"nodes/{node.id}")
            )

    if has_cycle(node_by_id.keys(), edges):
        errors.append(ValidationError("E_CYCLE", "图中存在环", "edges"))

    return errors


def has_cycle(node_ids, edges: list[WFEdge]) -> bool:
    ids = list(node_ids)
    indegree = {node_id: 0 for node_id in ids}
    adjacency: dict[str, list[str]] = {node_id: [] for node_id in ids}

    for edge in edges:
        if edge.source in adjacency and edge.target in indegree:
            adjacency[edge.source].append(edge.target)
            indegree[edge.target] += 1

    queue = deque(node_id for node_id, degree in indegree.items() if degree == 0)
    visited = 0
    while queue:
        current = queue.popleft()
        visited += 1
        for neighbor in adjacency[current]:
            indegree[neighbor] -= 1
            if indegree[neighbor] == 0:
                queue.append(neighbor)

    return visited != len(ids)
```

- [ ] **Step 5: 在 `factory.py` 导入模型并运行测试**

在 `app/factory.py` 的 `SQLModel.metadata.create_all` 前加入：

```python
from app import models  # noqa: F401  # 确保表注册
```

```bash
.venv/bin/python -m pytest -q
```

Expected: 全部通过。

- [ ] **Step 6: 提交**

```bash
git add apps/server
git commit -m "feat(server): add workflow models, SQLite table and graph validation"
```

---

## Task 4：工作流 CRUD API

**Files:**
- Create: `apps/server/app/api/workflows.py`
- Modify: `apps/server/app/factory.py`（挂载 router）
- Create: `apps/server/tests/conftest.py`
- Create: `apps/server/tests/test_workflows_api.py`

**Interfaces:**
- Consumes: `validate_graph`、`WorkflowRecord`、`get_session`。
- Produces: `GET/POST /api/workflows`、`GET/PUT/DELETE /api/workflows/{id}`。

- [ ] **Step 1: 写 failing API 测试**

`tests/conftest.py`：

```python
import pytest
from fastapi.testclient import TestClient

from app.factory import create_app
from tests.helpers import make_test_engine


@pytest.fixture()
def client() -> TestClient:
    return TestClient(create_app(make_test_engine()))
```

`tests/test_workflows_api.py`：

```python
import pytest


def create_workflow(client):
    response = client.post(
        "/api/workflows",
        json={
            "name": "制作游戏角色",
            "nodes": [
                {
                    "id": "req",
                    "type": "agent.requirement",
                    "position": {"x": 0, "y": 0},
                    "config": {"prompt": "分析需求"},
                },
                {
                    "id": "art",
                    "type": "agent.art",
                    "position": {"x": 200, "y": 0},
                    "config": {},
                },
            ],
            "edges": [
                {
                    "id": "e1",
                    "source": "req",
                    "sourcePort": "spec",
                    "target": "art",
                    "targetPort": "spec",
                }
            ],
        },
    )
    assert response.status_code == 201
    return response.json()


def test_create_list_get(client):
    created = create_workflow(client)
    assert created["version"] == 1
    assert created["name"] == "制作游戏角色"
    assert created["edges"][0]["sourcePort"] == "spec"

    listed = client.get("/api/workflows").json()
    assert [item["id"] for item in listed] == [created["id"]]

    fetched = client.get(f"/api/workflows/{created['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["nodes"][0]["config"]["prompt"] == "分析需求"


def test_update_increments_version(client):
    created = create_workflow(client)
    response = client.put(
        f"/api/workflows/{created['id']}",
        json={
            "name": "改名",
            "version": created["version"],
            "nodes": created["nodes"],
            "edges": created["edges"],
        },
    )
    assert response.status_code == 200
    updated = response.json()
    assert updated["version"] == 2
    assert updated["name"] == "改名"


def test_stale_version_conflicts(client):
    created = create_workflow(client)
    response = client.put(
        f"/api/workflows/{created['id']}",
        json={"name": "x", "version": 999, "nodes": [], "edges": []},
    )
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "E_VERSION_CONFLICT"


@pytest.mark.parametrize("missing", ["name", "version", "nodes", "edges"])
def test_update_requires_all_fields(client, missing):
    created = create_workflow(client)
    body = {
        "name": "改名",
        "version": created["version"],
        "nodes": created["nodes"],
        "edges": created["edges"],
    }
    body.pop(missing)
    response = client.put(f"/api/workflows/{created['id']}", json=body)
    assert response.status_code == 422


def test_version_cannot_be_omitted(client):
    created = create_workflow(client)
    response = client.put(
        f"/api/workflows/{created['id']}",
        json={"name": "改名", "nodes": created["nodes"], "edges": created["edges"]},
    )
    assert response.status_code == 422


def test_only_one_concurrent_update_wins(client):
    created = create_workflow(client)
    body = {
        "name": "第一次更新",
        "version": created["version"],
        "nodes": created["nodes"],
        "edges": created["edges"],
    }
    first = client.put(f"/api/workflows/{created['id']}", json=body)
    assert first.status_code == 200

    second = client.put(
        f"/api/workflows/{created['id']}",
        json={**body, "name": "第二次更新"},
    )
    assert second.status_code == 409
    assert second.json()["detail"]["code"] == "E_VERSION_CONFLICT"


def test_invalid_graph_is_rejected_and_not_persisted(client):
    created = create_workflow(client)
    response = client.put(
        f"/api/workflows/{created['id']}",
        json={
            "name": "bad",
            "version": created["version"],
            "nodes": [
                {
                    "id": "a",
                    "type": "agent.art",
                    "position": {"x": 0, "y": 0},
                    "config": {},
                },
                {
                    "id": "b",
                    "type": "agent.code",
                    "position": {"x": 1, "y": 1},
                    "config": {},
                },
            ],
            "edges": [
                {
                    "id": "e1",
                    "source": "a",
                    "sourcePort": "image",
                    "target": "b",
                    "targetPort": "spec",
                }
            ],
        },
    )
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "E_INVALID_GRAPH"

    unchanged = client.get(f"/api/workflows/{created['id']}").json()
    assert unchanged["version"] == 1
    assert unchanged["name"] == "制作游戏角色"


def test_delete(client):
    created = create_workflow(client)
    assert client.delete(f"/api/workflows/{created['id']}").status_code == 204
    assert client.get(f"/api/workflows/{created['id']}").status_code == 404
```

- [ ] **Step 2: 运行并确认失败**

```bash
.venv/bin/python -m pytest tests/test_workflows_api.py -q
```

- [ ] **Step 3: 实现路由**

`app/api/workflows.py`：

```python
from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import update
from sqlmodel import Session, select

from app.db import get_session
from app.models import (
    Workflow,
    WorkflowCreate,
    WorkflowRecord,
    WorkflowSummary,
    WorkflowUpdate,
    utcnow,
)
from app.validation import validate_graph

router = APIRouter(prefix="/api", tags=["workflows"])


def _to_workflow(record: WorkflowRecord) -> Workflow:
    graph = record.graph or {}
    return Workflow(
        id=record.id,
        name=record.name,
        version=record.version,
        nodes=graph.get("nodes", []),
        edges=graph.get("edges", []),
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


def _not_found() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail={"code": "E_NOT_FOUND", "message": "工作流不存在"},
    )


@router.get("/workflows", response_model=list[WorkflowSummary])
def list_workflows(session: Session = Depends(get_session)) -> list[WorkflowSummary]:
    records = session.exec(select(WorkflowRecord).order_by(WorkflowRecord.updated_at.desc())).all()
    return [
        WorkflowSummary(
            id=record.id,
            name=record.name,
            version=record.version,
            updated_at=record.updated_at,
        )
        for record in records
    ]


@router.post("/workflows", response_model=Workflow, status_code=status.HTTP_201_CREATED)
def create_workflow(
    payload: WorkflowCreate, session: Session = Depends(get_session)
) -> Workflow:
    _validate(payload.nodes, payload.edges)
    record = WorkflowRecord(
        name=payload.name,
        version=1,
        graph={
            "nodes": [node.model_dump(by_alias=True) for node in payload.nodes],
            "edges": [edge.model_dump(by_alias=True) for edge in payload.edges],
        },
    )
    session.add(record)
    session.commit()
    session.refresh(record)
    return _to_workflow(record)


@router.get("/workflows/{workflow_id}", response_model=Workflow)
def get_workflow(workflow_id: str, session: Session = Depends(get_session)) -> Workflow:
    record = session.get(WorkflowRecord, workflow_id)
    if record is None:
        raise _not_found()
    return _to_workflow(record)


@router.put("/workflows/{workflow_id}", response_model=Workflow)
def update_workflow(
    workflow_id: str,
    payload: WorkflowUpdate,
    session: Session = Depends(get_session),
) -> Workflow:
    _validate(payload.nodes, payload.edges)

    graph = {
        "nodes": [node.model_dump(by_alias=True) for node in payload.nodes],
        "edges": [edge.model_dump(by_alias=True) for edge in payload.edges],
    }
    # 单条条件 UPDATE：只有 id 与 version 同时匹配才会写入，并发下最多一个请求成功。
    statement = (
        update(WorkflowRecord)
        .where(
            WorkflowRecord.id == workflow_id,
            WorkflowRecord.version == payload.version,
        )
        .values(
            name=payload.name,
            version=WorkflowRecord.version + 1,
            graph=graph,
            updated_at=utcnow(),
        )
    )
    # 关闭 identity-map 同步，避免在条件更新后读到会话内旧对象；commit 后再重新查询。
    result = session.execute(statement.execution_options(synchronize_session=False))
    if result.rowcount == 0:
        session.rollback()
        if session.get(WorkflowRecord, workflow_id) is None:
            raise _not_found()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "E_VERSION_CONFLICT",
                "message": f"版本冲突：期望版本 {payload.version}",
            },
        )

    session.commit()
    record = session.get(WorkflowRecord, workflow_id)
    if record is None:  # 条件更新成功后理论上不可达
        raise _not_found()
    return _to_workflow(record)


@router.delete("/workflows/{workflow_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_workflow(workflow_id: str, session: Session = Depends(get_session)) -> Response:
    record = session.get(WorkflowRecord, workflow_id)
    if record is None:
        raise _not_found()
    session.delete(record)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _validate(nodes, edges) -> None:
    errors = validate_graph(nodes, edges)
    if errors:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "E_INVALID_GRAPH",
                "message": "工作流图校验失败",
                "errors": [
                    {"code": error.code, "message": error.message, "path": error.path}
                    for error in errors
                ],
            },
        )
```

> 乐观锁说明：`WorkflowUpdate` 的 `name/version/nodes/edges` 全部必填，Pydantic 会拒绝缺少 `version` 的请求（422）。更新使用单条 `UPDATE ... WHERE id = ? AND version = ?`，并用 `rowcount` 判断结果：0 行时再查记录是否存在，存在返回 409，不存在返回 404。这样即使两个请求同时携带同一 `version`，数据库也只会让其中一个命中。

在 `app/factory.py` 中挂载：

```python
from app.api.workflows import router as workflows_router

# create_app 内
app.include_router(workflows_router)
```

- [ ] **Step 4: 运行全部后端测试**

```bash
.venv/bin/python -m pytest -q
```

Expected: 全部通过。

- [ ] **Step 5: API 冒烟**

```bash
.venv/bin/uvicorn app.main:app --port 8000 &
curl -s http://127.0.0.1:8000/api/node-types | head -c 300
curl -s -X POST http://127.0.0.1:8000/api/workflows \
  -H 'Content-Type: application/json' \
  -d '{"name":"smoke","nodes":[],"edges":[]}'
kill %1
```

- [ ] **Step 6: 提交**

```bash
git add apps/server
git commit -m "feat(server): add workflow CRUD API with validation and optimistic locking"
```

---

## Task 5：前端脚手架与 API 类型生成

**Files:**
- Create: `apps/web/package.json`
- Create: `apps/web/tsconfig.json`
- Create: `apps/web/vite.config.ts`
- Create: `apps/web/index.html`
- Create: `apps/web/src/main.tsx`
- Create: `apps/web/src/App.tsx`
- Create: `apps/web/src/styles.css`
- Create: `apps/web/src/api/types.ts`
- Create: `apps/server/scripts/__init__.py`
- Create: `apps/server/scripts/export_openapi.py`

**Interfaces:**
- Produces: `src/api/types.ts` 中的 `PortType`、`PortSpec`、`NodeSpec`、`WFNode`、`WFEdge`、`Workflow`、`WorkflowSummary`（来自生成的 OpenAPI schema）。
- Produces: `npm run dev:web`、`npm run build:web`、`npm run test:web`、`npm run gen:api`。

- [ ] **Step 1: 写前端配置**

`apps/web/package.json`：

```json
{
  "name": "@game-ai-canvas/web",
  "private": true,
  "type": "module",
  "scripts": {
    "dev": "vite",
    "build": "tsc --noEmit && vite build",
    "test": "vitest run --passWithNoTests",
    "gen:api": "openapi-typescript openapi.json -o src/api/schema.d.ts"
  },
  "dependencies": {
    "@xyflow/react": "^12.3.0",
    "react": "^18.3.1",
    "react-dom": "^18.3.1",
    "zustand": "^5.0.0"
  },
  "devDependencies": {
    "@types/react": "^18.3.0",
    "@types/react-dom": "^18.3.0",
    "@vitejs/plugin-react": "^4.3.0",
    "openapi-typescript": "^7.4.0",
    "typescript": "^5.6.0",
    "vite": "^6.0.0",
    "vitest": "^2.1.0"
  }
}
```

`apps/web/tsconfig.json`：

```json
{
  "compilerOptions": {
    "target": "ES2022",
    "lib": ["ES2022", "DOM", "DOM.Iterable"],
    "module": "ESNext",
    "moduleResolution": "bundler",
    "jsx": "react-jsx",
    "strict": true,
    "noImplicitAny": true,
    "noUnusedLocals": true,
    "noUnusedParameters": true,
    "noFallthroughCasesInSwitch": true,
    "resolveJsonModule": true,
    "isolatedModules": true,
    "skipLibCheck": true,
    "noEmit": true,
    "types": ["vite/client"]
  },
  "include": ["src"]
}
```

`apps/web/vite.config.ts`：

```ts
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vitest/config';

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': 'http://127.0.0.1:8000',
    },
  },
  test: {
    environment: 'node',
    include: ['src/**/*.test.ts'],
  },
});
```

`apps/web/index.html`：

```html
<!doctype html>
<html lang="zh-CN">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>Game AI Canvas</title>
  </head>
  <body>
    <div id="root"></div>
    <script type="module" src="/src/main.tsx"></script>
  </body>
</html>
```

- [ ] **Step 2: 写 OpenAPI 导出脚本**

`apps/server/scripts/export_openapi.py`：

```python
import json

from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from app.factory import create_app


def main() -> None:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    app = create_app(engine)
    print(json.dumps(app.openapi(), ensure_ascii=False))


if __name__ == "__main__":
    main()
```

`apps/server/scripts/__init__.py` 为空文件。

> 这里只导入 `app.factory`，不导入 `app.main`，因此导出 OpenAPI 不会实例化默认 app，也不会创建 `data/app.db`。`create_app` 的建表动作只作用于传入的内存 engine。

- [ ] **Step 3: 安装并生成类型**

```bash
npm install
cd apps/server && .venv/bin/python -m scripts.export_openapi > ../web/openapi.json
cd ../web && npx openapi-typescript openapi.json -o src/api/schema.d.ts && rm openapi.json
```

检查 `src/api/schema.d.ts` 包含 `NodeSpec`、`WFNode`、`WFEdge`、`Workflow`、`WorkflowSummary`。

- [ ] **Step 4: 写类型别名**

`apps/web/src/api/types.ts`：

```ts
import type { components } from './schema';

type Schemas = components['schemas'];

export type PortType = Schemas['PortType'];
export type PortSpec = Schemas['PortSpec'];
export type NodeSpec = Schemas['NodeSpec'];
export type WFNode = Schemas['WFNode'];
export type WFEdge = Schemas['WFEdge'];
export type Workflow = Schemas['Workflow'];
export type WorkflowSummary = Schemas['WorkflowSummary'];
```

如果生成的 `PortType` 不是联合字面量（而是 enum 对象），在 `types.ts` 中改为：

```ts
export type PortType = 'text' | 'json' | 'image' | 'code' | 'model3d' | 'report';
```

并保留其余 schema 类型。

- [ ] **Step 5: 写最小 App**

`src/main.tsx`：

```tsx
import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import App from './App';
import './styles.css';

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
```

`src/App.tsx`：

```tsx
export default function App() {
  return <main className="app-shell">Game AI Canvas</main>;
}
```

`src/styles.css`：

```css
:root {
  color-scheme: light;
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
}

body {
  margin: 0;
}

.app-shell {
  height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
}
```

- [ ] **Step 6: 验证构建与测试**

```bash
cd apps/web
npx tsc --noEmit
npm run test
npm run build
```

Expected: 构建通过（暂无测试时 vitest 以 0 个测试退出，后续任务补测试）。

- [ ] **Step 7: 提交**

```bash
cd ../..
git add apps/web apps/server/scripts
git commit -m "feat(web): scaffold Vite React app and generate API types"
```

---

## Task 6：前端图校验纯函数（TDD）

**Files:**
- Create: `apps/web/src/graph/validation.ts`
- Create: `apps/web/src/graph/validation.test.ts`

**Interfaces:**
- Produces:
  - `type SpecMap = Map<string, NodeSpec>`
  - `type ConnectionInput = { source: string; sourcePort: string; target: string; targetPort: string }`
  - `canConnect(nodes: WFNode[], edges: WFEdge[], specs: SpecMap, input: ConnectionInput): ConnectResult`
  - `wouldCreateCycle(edges: WFEdge[], source: string, target: string): boolean`
  - `type ConnectResult = { ok: true } | { ok: false; code: string; message: string }`

- [ ] **Step 1: 写 failing tests**

`src/graph/validation.test.ts`：

```ts
import { describe, expect, it } from 'vitest';
import type { NodeSpec, WFEdge, WFNode } from '../api/types';
import { canConnect, wouldCreateCycle } from './validation';

const specs = new Map<string, NodeSpec>([
  [
    'agent.requirement',
    {
      type: 'agent.requirement',
      title: '需求分析',
      category: 'agent',
      inputs: [{ name: 'input', type: 'text', required: true }],
      outputs: [{ name: 'spec', type: 'json', required: false }],
      configSchema: {},
      defaultConfig: {},
    },
  ],
  [
    'agent.art',
    {
      type: 'agent.art',
      title: '美术',
      category: 'agent',
      inputs: [{ name: 'spec', type: 'json', required: true }],
      outputs: [
        { name: 'image', type: 'image', required: false },
        { name: 'asset_manifest', type: 'json', required: false },
      ],
      configSchema: {},
      defaultConfig: {},
    },
  ],
  [
    'agent.code',
    {
      type: 'agent.code',
      title: '代码',
      category: 'agent',
      inputs: [
        { name: 'spec', type: 'json', required: true },
        { name: 'asset_manifest', type: 'json', required: true },
      ],
      outputs: [{ name: 'code', type: 'code', required: false }],
      configSchema: {},
      defaultConfig: {},
    },
  ],
]);

function node(id: string, type: string): WFNode {
  return { id, type, position: { x: 0, y: 0 }, config: {} };
}

function edge(id: string, source: string, sourcePort: string, target: string, targetPort: string): WFEdge {
  return { id, source, sourcePort, target, targetPort };
}

describe('canConnect', () => {
  it('allows same-type ports', () => {
    const nodes = [node('r', 'agent.requirement'), node('a', 'agent.art')];
    const result = canConnect(nodes, [], specs, {
      source: 'r',
      sourcePort: 'spec',
      target: 'a',
      targetPort: 'spec',
    });
    expect(result.ok).toBe(true);
  });

  it('rejects type mismatch', () => {
    const nodes = [node('a', 'agent.art'), node('c', 'agent.code')];
    const result = canConnect(nodes, [], specs, {
      source: 'a',
      sourcePort: 'image',
      target: 'c',
      targetPort: 'spec',
    });
    expect(result).toEqual({ ok: false, code: 'E_PORT_MISMATCH', message: expect.any(String) });
  });

  it('rejects occupied input', () => {
    const nodes = [node('r', 'agent.requirement'), node('a', 'agent.art')];
    const edges = [edge('e1', 'r', 'spec', 'a', 'spec')];
    const result = canConnect(nodes, edges, specs, {
      source: 'r',
      sourcePort: 'spec',
      target: 'a',
      targetPort: 'spec',
    });
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.code).toBe('E_PORT_OCCUPIED');
  });

  it('rejects cycle', () => {
    const nodes = [node('a1', 'agent.art'), node('a2', 'agent.art')];
    const edges = [edge('e1', 'a1', 'asset_manifest', 'a2', 'spec')];
    const result = canConnect(nodes, edges, specs, {
      source: 'a2',
      sourcePort: 'asset_manifest',
      target: 'a1',
      targetPort: 'spec',
    });
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.code).toBe('E_CYCLE');
  });

  it('rejects self loop', () => {
    const nodes = [node('a', 'agent.art')];
    const result = canConnect(nodes, [], specs, {
      source: 'a',
      sourcePort: 'asset_manifest',
      target: 'a',
      targetPort: 'spec',
    });
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.code).toBe('E_CYCLE');
  });
});

describe('wouldCreateCycle', () => {
  it('detects reachability back to source', () => {
    const edges = [edge('e1', 'a', 'out', 'b', 'in')];
    expect(wouldCreateCycle(edges, 'b', 'a')).toBe(true);
    expect(wouldCreateCycle(edges, 'a', 'b')).toBe(false);
  });
});
```

- [ ] **Step 2: 运行并确认失败**

```bash
npm --workspace apps/web run test
```

- [ ] **Step 3: 实现**

`src/graph/validation.ts`：

```ts
import type { NodeSpec, PortSpec, WFEdge, WFNode } from '../api/types';

export type SpecMap = Map<string, NodeSpec>;

export interface ConnectionInput {
  source: string;
  sourcePort: string;
  target: string;
  targetPort: string;
}

export type ConnectResult =
  | { ok: true }
  | { ok: false; code: string; message: string };

function fail(code: string, message: string): ConnectResult {
  return { ok: false, code, message };
}

function findPort(ports: PortSpec[], name: string): PortSpec | undefined {
  return ports.find((port) => port.name === name);
}

export function wouldCreateCycle(edges: WFEdge[], source: string, target: string): boolean {
  if (source === target) return true;
  const adjacency = new Map<string, string[]>();
  for (const edge of edges) {
    const next = adjacency.get(edge.source) ?? [];
    next.push(edge.target);
    adjacency.set(edge.source, next);
  }
  const stack = [target];
  const seen = new Set<string>();
  while (stack.length > 0) {
    const current = stack.pop();
    if (current === undefined) break;
    if (current === source) return true;
    if (seen.has(current)) continue;
    seen.add(current);
    for (const next of adjacency.get(current) ?? []) stack.push(next);
  }
  return false;
}

export function canConnect(
  nodes: WFNode[],
  edges: WFEdge[],
  specs: SpecMap,
  input: ConnectionInput,
): ConnectResult {
  const sourceNode = nodes.find((node) => node.id === input.source);
  const targetNode = nodes.find((node) => node.id === input.target);
  if (!sourceNode || !targetNode) {
    return fail('E_BAD_REF', '连线引用了不存在的节点');
  }

  const sourceSpec = specs.get(sourceNode.type);
  const targetSpec = specs.get(targetNode.type);
  if (!sourceSpec || !targetSpec) {
    return fail('E_UNKNOWN_TYPE', '节点类型未注册');
  }

  const sourcePort = findPort(sourceSpec.outputs, input.sourcePort);
  const targetPort = findPort(targetSpec.inputs, input.targetPort);
  if (!sourcePort || !targetPort) {
    return fail('E_PORT_MISMATCH', '端口不存在');
  }
  if (sourcePort.type !== targetPort.type) {
    return fail('E_PORT_MISMATCH', `端口类型不兼容：${sourcePort.type} → ${targetPort.type}`);
  }

  const occupied = edges.some(
    (edge) => edge.target === input.target && edge.targetPort === input.targetPort,
  );
  if (occupied) {
    return fail('E_PORT_OCCUPIED', `输入端口 ${input.target}.${input.targetPort} 已有连线`);
  }

  if (wouldCreateCycle(edges, input.source, input.target)) {
    return fail('E_CYCLE', '该连线会形成环');
  }

  return { ok: true };
}
```

- [ ] **Step 4: 运行测试**

```bash
npm --workspace apps/web run test
```

Expected: 全部通过。

- [ ] **Step 5: 提交**

```bash
git add apps/web/src/graph
git commit -m "feat(web): add graph connection validation with cycle detection"
```

---

## Task 7：命令模式与撤销重做（TDD）

**Files:**
- Create: `apps/web/src/graph/commands.ts`
- Create: `apps/web/src/graph/commands.test.ts`

**Interfaces:**
- Produces:
  - `type GraphSnapshot = { nodes: WFNode[]; edges: WFEdge[] }`
  - `interface GraphCommand { label: string; before: GraphSnapshot; after: GraphSnapshot }`
  - `type XY = { x: number; y: number }`
  - `applyCommand(command: GraphCommand, direction: 1 | -1): GraphSnapshot`
- 语义：命令保存完整的 before/after 快照，撤销直接恢复 `before`，重做直接恢复 `after`，从而保证节点/连线的原始数组顺序不变。

- [ ] **Step 1: 写 failing tests**

`src/graph/commands.test.ts`：

```ts
import { describe, expect, it } from 'vitest';
import type { WFEdge, WFNode } from '../api/types';
import { applyCommand, type GraphCommand, type GraphSnapshot } from './commands';

const n1: WFNode = { id: 'n1', type: 'task.input', position: { x: 0, y: 0 }, config: { text: '' } };
const n2: WFNode = { id: 'n2', type: 'agent.requirement', position: { x: 10, y: 10 }, config: {} };
const n3: WFNode = { id: 'n3', type: 'agent.art', position: { x: 20, y: 20 }, config: {} };
const e1: WFEdge = { id: 'e1', source: 'n1', sourcePort: 'text', target: 'n2', targetPort: 'input' };
const e2: WFEdge = { id: 'e2', source: 'n2', sourcePort: 'spec', target: 'n3', targetPort: 'spec' };

function snapshot(nodes: WFNode[], edges: WFEdge[]): GraphSnapshot {
  return { nodes, edges };
}

function command(label: string, before: GraphSnapshot, after: GraphSnapshot): GraphCommand {
  return { label, before, after };
}

describe('applyCommand (before/after snapshots)', () => {
  it('returns after on redo and before on undo', () => {
    const before = snapshot([n1], []);
    const after = snapshot([n1, n2], []);
    const add = command('添加节点', before, after);

    expect(applyCommand(add, 1)).toBe(after);
    expect(applyCommand(add, -1)).toBe(before);
  });

  it('restores exact node order after deleting a middle node', () => {
    const before = snapshot([n1, n2, n3], [e1, e2]);
    const after = snapshot([n1, n3], []);
    const remove = command('删除节点', before, after);

    const undone = applyCommand(remove, -1);
    expect(undone).toBe(before);
    expect(undone.nodes.map((node) => node.id)).toEqual(['n1', 'n2', 'n3']);
    expect(undone.edges.map((edge) => edge.id)).toEqual(['e1', 'e2']);
  });

  it('restores exact edge order after deleting a middle edge', () => {
    const before = snapshot([n1, n2, n3], [e1, e2]);
    const after = snapshot([n1, n2, n3], [e2]);
    const disconnect = command('删除连线', before, after);

    const undone = applyCommand(disconnect, -1);
    expect(undone).toBe(before);
    expect(undone.edges.map((edge) => edge.id)).toEqual(['e1', 'e2']);
  });

  it('restores the original snapshot after config and position changes', () => {
    const before = snapshot([n2], []);
    const configAfter = snapshot([{ ...n2, config: { prompt: 'hello' } }], []);
    const moveAfter = snapshot([{ ...n2, position: { x: 100, y: 50 } }], []);

    expect(applyCommand(command('改配置', before, configAfter), -1)).toBe(before);
    expect(applyCommand(command('移动节点', before, moveAfter), -1)).toBe(before);
  });
});
```

- [ ] **Step 2: 运行并确认失败**

```bash
npm --workspace apps/web run test
```

- [ ] **Step 3: 实现**

`src/graph/commands.ts`：

```ts
import type { WFEdge, WFNode } from '../api/types';

export interface GraphSnapshot {
  nodes: WFNode[];
  edges: WFEdge[];
}

export interface XY {
  x: number;
  y: number;
}

export interface GraphCommand {
  label: string;
  before: GraphSnapshot;
  after: GraphSnapshot;
}

export function applyCommand(command: GraphCommand, direction: 1 | -1): GraphSnapshot {
  return direction === 1 ? command.after : command.before;
}
```

- [ ] **Step 4: 运行测试**

```bash
npm --workspace apps/web run test
```

Expected: 全部通过。

- [ ] **Step 5: 提交**

```bash
git add apps/web/src/graph
git commit -m "feat(web): add reversible graph commands"
```

---

## Task 8：zustand store、画布、自定义节点与连线

**Files:**
- Create: `apps/web/src/store/workflowStore.ts`
- Create: `apps/web/src/store/workflowStore.test.ts`
- Create: `apps/web/src/components/nodes/AgentNode.tsx`
- Create: `apps/web/src/components/NodePalette.tsx`
- Create: `apps/web/src/components/Canvas.tsx`
- Create: `apps/web/src/components/Toolbar.tsx`
- Modify: `apps/web/src/App.tsx`
- Modify: `apps/web/src/styles.css`

**Interfaces:**
- Consumes: `applyCommand`、`canConnect`、`NodeSpec`。
- Produces:
  - `useWorkflowStore`：`nodes`、`edges`、`specs`、`selectedNodeId`、`selectedEdgeId`、`past`、`future`、`dirty`、`revision`、`saving`、`commit`、`commitSnapshot`、`addNode`、`removeNode`、`disconnect`、`connect`、`updateConfig`、`setNodePosition`、`commitMove`、`undo`、`redo`、`selectNode`、`selectEdge`、`setSpecs`、`setGraph`、`renameWorkflow`、`applySaveResult`。
  - `AgentNodeData extends Record<string, unknown> { spec: NodeSpec; config: Record<string, unknown> }`。
- 命令模型：每次实际图变更把当前 `GraphSnapshot` 作为 `before`、变更后的完整快照作为 `after` 入栈；撤销恢复 `before`、重做恢复 `after`，数组顺序原样保留。

- [ ] **Step 1: 实现 store**

`src/store/workflowStore.ts`：

```ts
import { create } from 'zustand';
import type { NodeSpec, WFEdge, WFNode } from '../api/types';
import { applyCommand, type GraphCommand, type GraphSnapshot, type XY } from '../graph/commands';
import { canConnect, type ConnectionInput } from '../graph/validation';

export interface AgentNodeData extends Record<string, unknown> {
  spec: NodeSpec;
  config: Record<string, unknown>;
}

interface WorkflowState extends GraphSnapshot {
  workflowId: string | null;
  name: string;
  version: number;
  revision: number;
  specs: NodeSpec[];
  selectedNodeId: string | null;
  selectedEdgeId: string | null;
  past: GraphCommand[];
  future: GraphCommand[];
  dirty: boolean;
  saving: boolean;
  setSpecs: (specs: NodeSpec[]) => void;
  setGraph: (graph: GraphSnapshot, meta: { workflowId: string; name: string; version: number }) => void;
  resetGraph: (name: string) => void;
  commit: (label: string, mutate: (graph: GraphSnapshot) => GraphSnapshot) => void;
  commitSnapshot: (label: string, before: GraphSnapshot, after: GraphSnapshot) => void;
  undo: () => void;
  redo: () => void;
  addNode: (nodeType: string) => void;
  removeNode: (nodeId: string) => void;
  connect: (input: ConnectionInput) => { ok: true } | { ok: false; code: string; message: string };
  disconnect: (edgeId: string) => void;
  updateConfig: (nodeId: string, patch: Record<string, unknown>) => void;
  setNodePosition: (nodeId: string, position: XY) => void;
  commitMove: (nodeId: string, before: XY, after: XY) => void;
  selectNode: (nodeId: string | null) => void;
  selectEdge: (edgeId: string | null) => void;
  renameWorkflow: (name: string) => void;
  setSaving: (saving: boolean) => void;
  applySaveResult: (
    saved: { id: string; name: string; version: number },
    revisionAtSave: number,
  ) => void;
}

function specMap(specs: NodeSpec[]): Map<string, NodeSpec> {
  return new Map(specs.map((spec) => [spec.type, spec]));
}

function keepSelection(state: WorkflowState, graph: GraphSnapshot) {
  return {
    selectedNodeId:
      state.selectedNodeId && graph.nodes.some((node) => node.id === state.selectedNodeId)
        ? state.selectedNodeId
        : null,
    selectedEdgeId:
      state.selectedEdgeId && graph.edges.some((edge) => edge.id === state.selectedEdgeId)
        ? state.selectedEdgeId
        : null,
  };
}

export const useWorkflowStore = create<WorkflowState>((set, get) => ({
  workflowId: null,
  name: '未命名工作流',
  version: 0,
  revision: 0,
  specs: [],
  nodes: [],
  edges: [],
  selectedNodeId: null,
  selectedEdgeId: null,
  past: [],
  future: [],
  dirty: false,
  saving: false,

  setSpecs: (specs) => set({ specs }),
  setGraph: (graph, meta) =>
    set({
      nodes: graph.nodes,
      edges: graph.edges,
      workflowId: meta.workflowId,
      name: meta.name,
      version: meta.version,
      revision: 0,
      past: [],
      future: [],
      dirty: false,
      saving: false,
      selectedNodeId: null,
      selectedEdgeId: null,
    }),
  resetGraph: (name) =>
    set({
      workflowId: null,
      name,
      version: 0,
      revision: 0,
      nodes: [],
      edges: [],
      past: [],
      future: [],
      dirty: false,
      saving: false,
      selectedNodeId: null,
      selectedEdgeId: null,
    }),
  renameWorkflow: (name) => {
    const state = get();
    if (state.name === name) return;
    set({ name, dirty: true, revision: state.revision + 1 });
  },
  setSaving: (saving) => set({ saving }),
  applySaveResult: (saved, revisionAtSave) => {
    const state = get();
    if (state.revision === revisionAtSave) {
      set({
        workflowId: saved.id,
        name: saved.name,
        version: saved.version,
        dirty: false,
        saving: false,
      });
      return;
    }
    // 保存期间又发生了编辑：保留 dirty 和当前 name，只同步服务端 id/version。
    set({ workflowId: saved.id, version: saved.version, saving: false });
  },

  commitSnapshot: (label, before, after) => {
    const state = get();
    if (before.nodes === after.nodes && before.edges === after.edges) return;
    set({
      ...after,
      past: [...state.past, { label, before, after }],
      future: [],
      dirty: true,
      revision: state.revision + 1,
      ...keepSelection(state, after),
    });
  },

  commit: (label, mutate) => {
    const state = get();
    const before: GraphSnapshot = { nodes: state.nodes, edges: state.edges };
    const after = mutate(before);
    get().commitSnapshot(label, before, after);
  },

  undo: () => {
    const state = get();
    const command = state.past[state.past.length - 1];
    if (!command) return;
    const next = applyCommand(command, -1);
    set({
      ...next,
      past: state.past.slice(0, -1),
      future: [command, ...state.future],
      dirty: true,
      revision: state.revision + 1,
      ...keepSelection(state, next),
    });
  },

  redo: () => {
    const state = get();
    const command = state.future[0];
    if (!command) return;
    const next = applyCommand(command, 1);
    set({
      ...next,
      past: [...state.past, command],
      future: state.future.slice(1),
      dirty: true,
      revision: state.revision + 1,
      ...keepSelection(state, next),
    });
  },

  addNode: (nodeType) => {
    const state = get();
    const spec = specMap(state.specs).get(nodeType);
    if (!spec) return;
    const offset = state.nodes.length * 36;
    const node: WFNode = {
      id: crypto.randomUUID(),
      type: nodeType,
      position: { x: 80 + offset, y: 80 + offset },
      config: structuredClone(spec.defaultConfig),
    };
    state.commit('添加节点', (graph) => ({
      nodes: [...graph.nodes, node],
      edges: graph.edges,
    }));
    set({ selectedNodeId: node.id });
  },

  removeNode: (nodeId) => {
    const state = get();
    if (!state.nodes.some((node) => node.id === nodeId)) return;
    state.commit('删除节点', (graph) => ({
      nodes: graph.nodes.filter((node) => node.id !== nodeId),
      edges: graph.edges.filter(
        (edge) => edge.source !== nodeId && edge.target !== nodeId,
      ),
    }));
  },

  connect: (input) => {
    const state = get();
    const result = canConnect(state.nodes, state.edges, specMap(state.specs), input);
    if (!result.ok) return result;
    const edge: WFEdge = {
      id: crypto.randomUUID(),
      source: input.source,
      sourcePort: input.sourcePort,
      target: input.target,
      targetPort: input.targetPort,
    };
    state.commit('连接节点', (graph) => ({
      nodes: graph.nodes,
      edges: [...graph.edges, edge],
    }));
    return { ok: true };
  },

  disconnect: (edgeId) => {
    const state = get();
    if (!state.edges.some((edge) => edge.id === edgeId)) return;
    state.commit('删除连线', (graph) => ({
      nodes: graph.nodes,
      edges: graph.edges.filter((edge) => edge.id !== edgeId),
    }));
  },

  updateConfig: (nodeId, patch) => {
    const state = get();
    const node = state.nodes.find((item) => item.id === nodeId);
    if (!node) return;
    const before = structuredClone(node.config);
    const after = { ...before, ...patch };
    if (JSON.stringify(before) === JSON.stringify(after)) return;
    state.commit('修改配置', (graph) => ({
      nodes: graph.nodes.map((item) =>
        item.id === nodeId ? { ...item, config: after } : item,
      ),
      edges: graph.edges,
    }));
  },

  setNodePosition: (nodeId, position) => {
    const state = get();
    const node = state.nodes.find((item) => item.id === nodeId);
    if (!node) return;
    if (node.position.x === position.x && node.position.y === position.y) return;
    set({
      nodes: state.nodes.map((item) =>
        item.id === nodeId ? { ...item, position } : item,
      ),
      dirty: true,
      revision: state.revision + 1,
    });
  },

  commitMove: (nodeId, before, after) => {
    if (before.x === after.x && before.y === after.y) return;
    const state = get();
    const withPosition = (position: XY): GraphSnapshot => ({
      nodes: state.nodes.map((node) =>
        node.id === nodeId ? { ...node, position } : node,
      ),
      edges: state.edges,
    });
    state.commitSnapshot('移动节点', withPosition(before), withPosition(after));
  },

  selectNode: (nodeId) => set({ selectedNodeId: nodeId, selectedEdgeId: null }),
  selectEdge: (edgeId) => set({ selectedEdgeId: edgeId, selectedNodeId: null }),
}));
```

`src/store/workflowStore.test.ts`（覆盖快照撤销顺序与 revision）：

```ts
import { beforeEach, describe, expect, it } from 'vitest';
import type { WFEdge, WFNode } from '../api/types';
import { useWorkflowStore } from './workflowStore';

const n1: WFNode = { id: 'n1', type: 'task.input', position: { x: 0, y: 0 }, config: { text: '' } };
const n2: WFNode = { id: 'n2', type: 'agent.requirement', position: { x: 10, y: 10 }, config: {} };
const n3: WFNode = { id: 'n3', type: 'agent.art', position: { x: 20, y: 20 }, config: {} };
const e1: WFEdge = { id: 'e1', source: 'n1', sourcePort: 'text', target: 'n2', targetPort: 'input' };
const e2: WFEdge = { id: 'e2', source: 'n2', sourcePort: 'spec', target: 'n3', targetPort: 'spec' };

beforeEach(() => {
  useWorkflowStore.getState().setGraph(
    { nodes: [n1, n2, n3], edges: [e1, e2] },
    { workflowId: 'w1', name: '测试工作流', version: 1 },
  );
});

describe('workflowStore snapshots and revision', () => {
  it('undo restores exact node and edge order after deleting a node', () => {
    useWorkflowStore.getState().removeNode('n2');
    expect(useWorkflowStore.getState().nodes.map((node) => node.id)).toEqual(['n1', 'n3']);

    useWorkflowStore.getState().undo();

    expect(useWorkflowStore.getState().nodes.map((node) => node.id)).toEqual(['n1', 'n2', 'n3']);
    expect(useWorkflowStore.getState().edges.map((edge) => edge.id)).toEqual(['e1', 'e2']);
  });

  it('increments revision on graph changes and undo/redo', () => {
    const base = useWorkflowStore.getState().revision;
    useWorkflowStore.getState().removeNode('n2');
    expect(useWorkflowStore.getState().revision).toBe(base + 1);

    useWorkflowStore.getState().undo();
    expect(useWorkflowStore.getState().revision).toBe(base + 2);

    useWorkflowStore.getState().redo();
    expect(useWorkflowStore.getState().revision).toBe(base + 3);
  });

  it('increments revision only when the name actually changes', () => {
    const base = useWorkflowStore.getState().revision;
    useWorkflowStore.getState().renameWorkflow('新名字');
    expect(useWorkflowStore.getState().revision).toBe(base + 1);

    useWorkflowStore.getState().renameWorkflow('新名字');
    expect(useWorkflowStore.getState().revision).toBe(base + 1);
  });

  it('resets revision and dirty when loading a graph', () => {
    useWorkflowStore.getState().renameWorkflow('改过');
    expect(useWorkflowStore.getState().dirty).toBe(true);

    useWorkflowStore.getState().setGraph(
      { nodes: [n1], edges: [] },
      { workflowId: 'w2', name: '已加载', version: 3 },
    );
    expect(useWorkflowStore.getState().revision).toBe(0);
    expect(useWorkflowStore.getState().dirty).toBe(false);
  });
});
```

> 测试直接使用 `setGraph` 注入固定数据，不依赖 `crypto.randomUUID`；`set` 与 `get` 的用法以 zustand v5 类型为准。

- [ ] **Step 2: 实现自定义节点**

`src/components/nodes/AgentNode.tsx`：

```tsx
import { Handle, Position, type Node, type NodeProps } from '@xyflow/react';
import type { AgentNodeData } from '../../store/workflowStore';

const PORT_TOP = 64;
const PORT_GAP = 26;

export function AgentNode({ data, selected }: NodeProps<Node<AgentNodeData>>) {
  const { spec, config } = data;
  const model = typeof config.model === 'string' ? config.model : '';
  const outputsTop = PORT_TOP + spec.inputs.length * PORT_GAP + (spec.inputs.length > 0 ? 8 : 0);

  return (
    <div className={`agent-node agent-node--${spec.category}${selected ? ' is-selected' : ''}`}>
      <div className="agent-node__header">
        <span className="agent-node__title">{spec.title}</span>
        <span className="agent-node__type">{spec.type}</span>
      </div>
      <div className="agent-node__body">
        <div className="agent-node__ports">
          {spec.inputs.map((port, index) => (
            <div className="agent-node__port" key={`in-${port.name}`}>
              <span>{port.name}</span>
            </div>
          ))}
          {spec.outputs.map((port, index) => (
            <div className="agent-node__port agent-node__port--out" key={`out-${port.name}`}>
              <span>{port.name}</span>
            </div>
          ))}
        </div>
        {model ? <div className="agent-node__meta">{model}</div> : null}
      </div>
      {spec.inputs.map((port, index) => (
        <Handle
          key={`handle-in-${port.name}`}
          id={port.name}
          type="target"
          position={Position.Left}
          style={{ top: PORT_TOP + index * PORT_GAP }}
        />
      ))}
      {spec.outputs.map((port, index) => (
        <Handle
          key={`handle-out-${port.name}`}
          id={port.name}
          type="source"
          position={Position.Right}
          style={{ top: outputsTop + index * PORT_GAP }}
        />
      ))}
    </div>
  );
}
```

- [ ] **Step 3: 实现节点面板**

`src/components/NodePalette.tsx`：

```tsx
import { useWorkflowStore } from '../store/workflowStore';

export function NodePalette() {
  const specs = useWorkflowStore((state) => state.specs);
  const addNode = useWorkflowStore((state) => state.addNode);

  return (
    <aside className="palette">
      <h2>节点</h2>
      {specs.map((spec) => (
        <button key={spec.type} className="palette__item" onClick={() => addNode(spec.type)}>
          <span>{spec.title}</span>
          <small>{spec.type}</small>
        </button>
      ))}
    </aside>
  );
}
```

- [ ] **Step 4: 实现画布**

`src/components/Canvas.tsx`：

```tsx
import {
  Background,
  Controls,
  MiniMap,
  ReactFlow,
  type Connection,
  type Node,
  type NodeChange,
  type NodeTypes,
} from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import { useCallback, useMemo, useRef, type MouseEvent as ReactMouseEvent } from 'react';
import type { WFEdge, WFNode } from '../api/types';
import type { XY } from '../graph/commands';
import { canConnect } from '../graph/validation';
import { AgentNode } from './nodes/AgentNode';
import { useWorkflowStore, type AgentNodeData } from '../store/workflowStore';

const nodeTypes = { agentNode: AgentNode } satisfies NodeTypes;

export function Canvas() {
  const nodes = useWorkflowStore((state) => state.nodes);
  const edges = useWorkflowStore((state) => state.edges);
  const specs = useWorkflowStore((state) => state.specs);
  const selectedNodeId = useWorkflowStore((state) => state.selectedNodeId);
  const selectedEdgeId = useWorkflowStore((state) => state.selectedEdgeId);
  const connect = useWorkflowStore((state) => state.connect);
  const disconnect = useWorkflowStore((state) => state.disconnect);
  const selectNode = useWorkflowStore((state) => state.selectNode);
  const selectEdge = useWorkflowStore((state) => state.selectEdge);
  const setNodePosition = useWorkflowStore((state) => state.setNodePosition);
  const commitMove = useWorkflowStore((state) => state.commitMove);
  const dragStart = useRef(new Map<string, XY>());

  const specMap = useMemo(() => new Map(specs.map((spec) => [spec.type, spec])), [specs]);

  const rfNodes = useMemo<Node<AgentNodeData>[]>(() => {
    return nodes.flatMap((node) => {
      const spec = specMap.get(node.type);
      if (!spec) return [];
      return [
        {
          id: node.id,
          type: 'agentNode',
          position: node.position,
          selected: node.id === selectedNodeId,
          data: { spec, config: node.config },
        },
      ];
    });
  }, [nodes, specMap, selectedNodeId]);

  const rfEdges = useMemo(
    () =>
      edges.map((edge) => ({
        id: edge.id,
        source: edge.source,
        target: edge.target,
        sourceHandle: edge.sourcePort,
        targetHandle: edge.targetPort,
        selected: edge.id === selectedEdgeId,
      })),
    [edges, selectedEdgeId],
  );

  const onNodesChange = useCallback(
    (changes: NodeChange<Node<AgentNodeData>>[]) => {
      for (const change of changes) {
        if (change.type === 'position' && change.position) {
          setNodePosition(change.id, change.position);
        }
      }
    },
    [setNodePosition],
  );

  const isValidConnection = useCallback(
    (connection: Connection | { source: string | null; target: string | null; sourceHandle?: string | null; targetHandle?: string | null }) => {
      if (!connection.source || !connection.target) return false;
      if (!connection.sourceHandle || !connection.targetHandle) return false;
      return canConnect(nodes, edges, specMap, {
        source: connection.source,
        sourcePort: connection.sourceHandle,
        target: connection.target,
        targetPort: connection.targetHandle,
      }).ok;
    },
    [nodes, edges, specMap],
  );

  const onConnect = useCallback(
    (connection: Connection) => {
      if (!connection.source || !connection.target) return;
      if (!connection.sourceHandle || !connection.targetHandle) return;
      connect({
        source: connection.source,
        sourcePort: connection.sourceHandle,
        target: connection.target,
        targetPort: connection.targetHandle,
      });
    },
    [connect],
  );

  const onNodeDragStart = useCallback((_: ReactMouseEvent, node: Node<AgentNodeData>) => {
    dragStart.current.set(node.id, node.position);
  }, []);

  const onNodeDragStop = useCallback(
    (_: ReactMouseEvent, node: Node<AgentNodeData>) => {
      const before = dragStart.current.get(node.id);
      dragStart.current.delete(node.id);
      if (before) commitMove(node.id, before, node.position);
    },
    [commitMove],
  );

  const onNodeClick = useCallback(
    (_: ReactMouseEvent, node: Node<AgentNodeData>) => selectNode(node.id),
    [selectNode],
  );

  const onEdgeClick = useCallback(
    (_: ReactMouseEvent, edge: { id: string }) => selectEdge(edge.id),
    [selectEdge],
  );

  const onPaneClick = useCallback(() => {
    selectNode(null);
    selectEdge(null);
  }, [selectNode, selectEdge]);

  return (
    <div className="canvas">
      <ReactFlow
        nodes={rfNodes}
        edges={rfEdges}
        nodeTypes={nodeTypes}
        onNodesChange={onNodesChange}
        onConnect={onConnect}
        isValidConnection={isValidConnection}
        onNodeDragStart={onNodeDragStart}
        onNodeDragStop={onNodeDragStop}
        onNodeClick={onNodeClick}
        onEdgeClick={onEdgeClick}
        onPaneClick={onPaneClick}
        deleteKeyCode={null}
        fitView
      >
        <Background />
        <Controls />
        <MiniMap />
      </ReactFlow>
    </div>
  );
}
```

> `onEdgeClick` 的 `edge` 参数在 React Flow v12 中是 `Edge`；用 `{ id: string }` 兼容即可。若类型不匹配，改为 `Edge` 并导入。删除连线由 Task 9 的键盘处理和工具栏提供。

- [ ] **Step 5: 实现工具栏（先只放撤销/重做/名称/状态）**

`src/components/Toolbar.tsx`：

```tsx
import { useWorkflowStore } from '../store/workflowStore';

export function Toolbar() {
  const name = useWorkflowStore((state) => state.name);
  const version = useWorkflowStore((state) => state.version);
  const dirty = useWorkflowStore((state) => state.dirty);
  const past = useWorkflowStore((state) => state.past);
  const future = useWorkflowStore((state) => state.future);
  const undo = useWorkflowStore((state) => state.undo);
  const redo = useWorkflowStore((state) => state.redo);
  const renameWorkflow = useWorkflowStore((state) => state.renameWorkflow);

  return (
    <header className="toolbar">
      <input
        className="toolbar__name"
        value={name}
        onChange={(event) => renameWorkflow(event.target.value)}
      />
      <span className="toolbar__version">v{version || '-'}</span>
      <span className="toolbar__dirty">{dirty ? '未保存' : '已保存'}</span>
      <button onClick={undo} disabled={past.length === 0}>撤销</button>
      <button onClick={redo} disabled={future.length === 0}>重做</button>
    </header>
  );
}
```

- [ ] **Step 6: 装配 App**

`src/App.tsx`：

```tsx
import { Canvas } from './components/Canvas';
import { NodePalette } from './components/NodePalette';
import { Toolbar } from './components/Toolbar';

export default function App() {
  return (
    <div className="app">
      <Toolbar />
      <NodePalette />
      <Canvas />
    </div>
  );
}
```

`src/styles.css` 追加：

```css
.app {
  display: grid;
  grid-template-columns: 220px 1fr;
  grid-template-rows: 52px 1fr;
  height: 100vh;
}

.toolbar {
  grid-column: 1 / -1;
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 0 16px;
  border-bottom: 1px solid #e5e7eb;
  background: #fff;
}

.toolbar__name {
  font-size: 15px;
  font-weight: 600;
  border: 1px solid transparent;
  padding: 4px 8px;
  border-radius: 6px;
  min-width: 220px;
}

.toolbar__name:focus {
  border-color: #93c5fd;
  outline: none;
}

.toolbar__version,
.toolbar__dirty {
  font-size: 12px;
  color: #6b7280;
}

.palette {
  border-right: 1px solid #e5e7eb;
  padding: 12px;
  overflow-y: auto;
  background: #fafafa;
}

.palette h2 {
  font-size: 13px;
  text-transform: uppercase;
  color: #6b7280;
  margin: 4px 0 12px;
}

.palette__item {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  width: 100%;
  margin-bottom: 8px;
  padding: 8px 10px;
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  background: #fff;
  cursor: pointer;
  text-align: left;
}

.palette__item small {
  color: #9ca3af;
  font-size: 11px;
}

.canvas {
  position: relative;
  height: 100%;
}

.agent-node {
  width: 200px;
  border: 1px solid #d1d5db;
  border-radius: 10px;
  background: #fff;
  box-shadow: 0 1px 2px rgb(15 23 42 / 8%);
  font-size: 12px;
}

.agent-node.is-selected {
  border-color: #2563eb;
  box-shadow: 0 0 0 2px rgb(37 99 235 / 20%);
}

.agent-node--agent {
  border-top: 3px solid #8b5cf6;
}

.agent-node--task {
  border-top: 3px solid #10b981;
}

.agent-node__header {
  padding: 8px 10px 4px;
  display: flex;
  flex-direction: column;
}

.agent-node__title {
  font-weight: 600;
}

.agent-node__type {
  color: #9ca3af;
  font-size: 10px;
}

.agent-node__body {
  padding: 4px 10px 10px;
}

.agent-node__ports {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.agent-node__port {
  min-height: 24px;
  display: flex;
  align-items: center;
  color: #4b5563;
}

.agent-node__port--out {
  justify-content: flex-end;
}

.agent-node__meta {
  margin-top: 6px;
  color: #6b7280;
  font-size: 10px;
}
```

- [ ] **Step 7: 验证**

```bash
npm --workspace apps/web run build
npm --workspace apps/web run test
```

Expected: 构建与测试通过。

- [ ] **Step 8: 提交**

```bash
git add apps/web/src
git commit -m "feat(web): add zustand store, canvas, custom nodes and connection validation"
```

---

## Task 9：参数侧栏、删除与键盘撤销重做

**Files:**
- Create: `apps/web/src/components/ConfigSidebar.tsx`
- Create: `apps/web/src/components/configValue.ts`
- Create: `apps/web/src/components/configValue.test.ts`
- Modify: `apps/web/src/App.tsx`
- Modify: `apps/web/src/components/Canvas.tsx`（Delete 键处理可放在 App 或 Canvas）
- Modify: `apps/web/src/styles.css`
- Modify: `apps/web/src/store/workflowStore.ts`（`deleteSelection`）

**Interfaces:**
- Consumes: `selectedNodeId`、`selectedEdgeId`、`updateConfig`、`removeNode`、`disconnect`、`undo`、`redo`。
- Produces: 参数编辑侧栏；Delete/Backspace 删除选中节点或连线；Cmd/Ctrl+Z、Cmd/Ctrl+Shift+Z 撤销重做。

- [ ] **Step 1: 补 store 方法**

在 `WorkflowState` 增加：

```ts
deleteSelection: () => void;
```

实现：

```ts
deleteSelection: () => {
  const state = get();
  if (state.selectedEdgeId) {
    state.disconnect(state.selectedEdgeId);
    return;
  }
  if (state.selectedNodeId) {
    state.removeNode(state.selectedNodeId);
  }
},
```

（`renameWorkflow`、`saving`、`setSaving`、`revision`、`applySaveResult` 已在 Task 8 加入。）

- [ ] **Step 2: 修复 JSON 对象/数组类型校验（TDD）**

`src/components/configValue.ts`：

```ts
export function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

export type ParsedConfigValue =
  | { ok: true; value: unknown }
  | { ok: false; error: string };

export function parseConfigJson(raw: string, template: unknown): ParsedConfigValue {
  let parsed: unknown;
  try {
    parsed = JSON.parse(raw);
  } catch {
    return { ok: false, error: '不是合法 JSON' };
  }

  if (Array.isArray(template) && !Array.isArray(parsed)) {
    return { ok: false, error: '需要是 JSON 数组' };
  }
  if (isRecord(template) && !isRecord(parsed)) {
    return { ok: false, error: '需要是 JSON 对象' };
  }
  return { ok: true, value: parsed };
}
```

`src/components/configValue.test.ts`：

```ts
import { describe, expect, it } from 'vitest';
import { parseConfigJson } from './configValue';

describe('parseConfigJson', () => {
  it('accepts a JSON object for an object template', () => {
    expect(parseConfigJson('{"max":1}', { max: 0 })).toEqual({
      ok: true,
      value: { max: 1 },
    });
  });

  it('accepts a JSON array for an array template', () => {
    expect(parseConfigJson('["a"]', [])).toEqual({ ok: true, value: ['a'] });
  });

  it('rejects an array for an object template', () => {
    const result = parseConfigJson('[]', { max: 0 });
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.error).toContain('对象');
  });

  it('rejects an object for an array template', () => {
    const result = parseConfigJson('{}', []);
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.error).toContain('数组');
  });

  it('rejects invalid JSON', () => {
    const result = parseConfigJson('{', { max: 0 });
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.error).toContain('JSON');
  });
});
```

- [ ] **Step 3: 实现参数侧栏**

`src/components/ConfigSidebar.tsx`：

```tsx
import { useEffect, useState } from 'react';
import { useWorkflowStore } from '../store/workflowStore';
import { parseConfigJson } from './configValue';

export function ConfigSidebar() {
  const nodes = useWorkflowStore((state) => state.nodes);
  const specs = useWorkflowStore((state) => state.specs);
  const selectedNodeId = useWorkflowStore((state) => state.selectedNodeId);
  const updateConfig = useWorkflowStore((state) => state.updateConfig);
  const node = nodes.find((item) => item.id === selectedNodeId);
  const spec = node ? specs.find((item) => item.type === node.type) : undefined;
  const [draft, setDraft] = useState<Record<string, unknown>>({});
  const [jsonDrafts, setJsonDrafts] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setDraft(node ? structuredClone(node.config) : {});
    setJsonDrafts({});
    setError(null);
  }, [node?.id, node?.config]);

  if (!node || !spec) {
    return (
      <aside className="sidebar">
        <h2>参数</h2>
        <p className="sidebar__hint">选中一个节点后编辑参数。</p>
      </aside>
    );
  }

  const commit = (key: string, value: unknown) => {
    setDraft((current) => ({ ...current, [key]: value }));
    updateConfig(node.id, { [key]: value });
  };

  const renderField = (key: string, value: unknown) => {
    if (typeof value === 'string') {
      const long = key === 'prompt' || key === 'text';
      return (
        <label className="field" key={key}>
          <span>{key}</span>
          {long ? (
            <textarea
              rows={5}
              value={String(draft[key] ?? value)}
              onChange={(event) => setDraft((current) => ({ ...current, [key]: event.target.value }))}
              onBlur={() => commit(key, String(draft[key] ?? ''))}
            />
          ) : (
            <input
              value={String(draft[key] ?? value)}
              onChange={(event) => setDraft((current) => ({ ...current, [key]: event.target.value }))}
              onBlur={() => commit(key, String(draft[key] ?? ''))}
            />
          )}
        </label>
      );
    }

    if (typeof value === 'number') {
      return (
        <label className="field" key={key}>
          <span>{key}</span>
          <input
            type="number"
            value={Number(draft[key] ?? value)}
            onChange={(event) =>
              setDraft((current) => ({ ...current, [key]: Number(event.target.value) }))
            }
            onBlur={() => commit(key, Number(draft[key] ?? 0))}
          />
        </label>
      );
    }

    if (typeof value === 'boolean') {
      return (
        <label className="field field--inline" key={key}>
          <input
            type="checkbox"
            checked={Boolean(draft[key] ?? value)}
            onChange={(event) => commit(key, event.target.checked)}
          />
          <span>{key}</span>
        </label>
      );
    }

    const text = jsonDrafts[key] ?? JSON.stringify(value, null, 2);
    return (
      <label className="field" key={key}>
        <span>{key}（JSON）</span>
        <textarea
          rows={4}
          value={text}
          onChange={(event) => {
            setJsonDrafts((current) => ({ ...current, [key]: event.target.value }));
          }}
          onBlur={() => {
            const result = parseConfigJson(jsonDrafts[key] ?? JSON.stringify(value), value);
            if (!result.ok) {
              setError(`${key} ${result.error}`);
              return;
            }
            setError(null);
            commit(key, result.value);
          }}
        />
      </label>
    );
  };

  return (
    <aside className="sidebar">
      <h2>{spec.title}</h2>
      <p className="sidebar__type">{spec.type}</p>
      {error ? <p className="sidebar__error">{error}</p> : null}
      {Object.entries(spec.defaultConfig).map(([key, value]) => renderField(key, value))}
    </aside>
  );
}
```

- [ ] **Step 4: 键盘快捷键与装配**

在 `App.tsx` 加入：

```tsx
import { useEffect } from 'react';
import { Canvas } from './components/Canvas';
import { ConfigSidebar } from './components/ConfigSidebar';
import { NodePalette } from './components/NodePalette';
import { Toolbar } from './components/Toolbar';
import { useWorkflowStore } from './store/workflowStore';

function isEditableTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  const tag = target.tagName;
  return (
    tag === 'INPUT' ||
    tag === 'TEXTAREA' ||
    tag === 'SELECT' ||
    target.isContentEditable
  );
}

export default function App() {
  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (isEditableTarget(event.target)) return;
      const mod = event.metaKey || event.ctrlKey;
      const state = useWorkflowStore.getState();
      if (mod && event.key.toLowerCase() === 'z') {
        event.preventDefault();
        if (event.shiftKey) state.redo();
        else state.undo();
        return;
      }
      if (event.key === 'Delete' || event.key === 'Backspace') {
        event.preventDefault();
        state.deleteSelection();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, []);

  return (
    <div className="app">
      <Toolbar />
      <NodePalette />
      <Canvas />
      <ConfigSidebar />
    </div>
  );
}
```

> `isEditableTarget` 同时排除 `INPUT`、`TEXTAREA`、`SELECT` 和 `contentEditable`，避免在表单控件里按 Backspace/Delete 时误删节点或连线。

`.app` 网格改为三列：

```css
.app {
  display: grid;
  grid-template-columns: 220px 1fr 300px;
  grid-template-rows: 52px 1fr;
  height: 100vh;
}
```

追加侧栏样式：

```css
.sidebar {
  border-left: 1px solid #e5e7eb;
  padding: 12px 14px;
  overflow-y: auto;
  background: #fafafa;
}

.sidebar h2 {
  font-size: 15px;
  margin: 4px 0 2px;
}

.sidebar__type {
  color: #9ca3af;
  font-size: 11px;
  margin: 0 0 12px;
}

.sidebar__hint {
  color: #6b7280;
  font-size: 12px;
}

.sidebar__error {
  color: #b91c1c;
  font-size: 12px;
}

.field {
  display: flex;
  flex-direction: column;
  gap: 4px;
  margin-bottom: 12px;
  font-size: 12px;
}

.field span {
  color: #4b5563;
}

.field input,
.field textarea {
  border: 1px solid #d1d5db;
  border-radius: 6px;
  padding: 6px 8px;
  font: inherit;
  background: #fff;
}

.field--inline {
  flex-direction: row;
  align-items: center;
}
```

- [ ] **Step 5: 验证**

```bash
npm --workspace apps/web run build
npm --workspace apps/web run test
```

- [ ] **Step 6: 提交**

```bash
git add apps/web/src
git commit -m "feat(web): add config sidebar, deletion and undo/redo shortcuts"
```

---

## Task 10：保存/加载与刷新恢复

**Files:**
- Create: `apps/web/src/api/client.ts`
- Modify: `apps/web/src/App.tsx`（启动加载）
- Modify: `apps/web/src/components/Toolbar.tsx`（保存按钮、错误提示）
- Modify: `apps/web/src/store/workflowStore.test.ts`（追加保存期 dirty 测试）
- Modify: `apps/web/src/styles.css`

**Interfaces:**
- Produces:
  - `listWorkflows(): Promise<WorkflowSummary[]>`
  - `getWorkflow(id: string): Promise<Workflow>`
  - `createWorkflow(input: CreateWorkflowInput): Promise<Workflow>`（创建不传 `version`，后端初始化为 1）
  - `updateWorkflow(id: string, input: UpdateWorkflowInput): Promise<Workflow>`（更新必须传 `version`）
  - `getNodeTypes(): Promise<NodeSpec[]>`
  - `ApiError`（含 `code`、`status`）。
  - store 的 `revision` 与 `applySaveResult(saved, revisionAtSave)`。
- 前端启动流程：`GET /api/node-types` → 用 localStorage 中的 id 加载工作流；只有 404 才清除该 id；没有则取列表第一条；列表为空则创建「制作游戏角色」。初始化用模块级 Promise 去重，加载期间显示 loading。

- [ ] **Step 1: 实现 API 客户端**

`src/api/client.ts`：

```ts
import type {
  NodeSpec,
  WFEdge,
  WFNode,
  Workflow,
  WorkflowSummary,
} from './types';

export interface CreateWorkflowInput {
  name: string;
  nodes: WFNode[];
  edges: WFEdge[];
}

export interface UpdateWorkflowInput {
  name: string;
  version: number;
  nodes: WFNode[];
  edges: WFEdge[];
}

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    public readonly code: string,
    message: string,
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) },
  });

  if (!response.ok) {
    const body: unknown = await response.json().catch(() => null);
    const detail = isRecord(body) && isRecord(body.detail) ? body.detail : null;
    const code = detail && typeof detail.code === 'string' ? detail.code : `E_HTTP_${response.status}`;
    const message =
      detail && typeof detail.message === 'string'
        ? detail.message
        : `请求失败（HTTP ${response.status}）`;
    throw new ApiError(response.status, code, message);
  }

  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export function getNodeTypes(): Promise<NodeSpec[]> {
  return request<NodeSpec[]>('/api/node-types');
}

export function listWorkflows(): Promise<WorkflowSummary[]> {
  return request<WorkflowSummary[]>('/api/workflows');
}

export function getWorkflow(id: string): Promise<Workflow> {
  return request<Workflow>(`/api/workflows/${id}`);
}

export function createWorkflow(input: CreateWorkflowInput): Promise<Workflow> {
  return request<Workflow>('/api/workflows', {
    method: 'POST',
    body: JSON.stringify({ name: input.name, nodes: input.nodes, edges: input.edges }),
  });
}

export function updateWorkflow(id: string, input: UpdateWorkflowInput): Promise<Workflow> {
  return request<Workflow>(`/api/workflows/${id}`, {
    method: 'PUT',
    body: JSON.stringify(input),
  });
}
```

- [ ] **Step 2: 在 App 启动时加载**

把 `App.tsx` 替换为最终版本（包含启动加载与快捷键）：

```tsx
import { useEffect, useState } from 'react';
import {
  ApiError,
  createWorkflow,
  getNodeTypes,
  getWorkflow,
  listWorkflows,
} from './api/client';
import { Canvas } from './components/Canvas';
import { ConfigSidebar } from './components/ConfigSidebar';
import { NodePalette } from './components/NodePalette';
import { Toolbar } from './components/Toolbar';
import { useWorkflowStore } from './store/workflowStore';

const STORAGE_KEY = 'game-ai-canvas:workflowId';

// StrictMode 会重复执行 effect；模块级 Promise 保证初始化只启动一次。
let workspacePromise: Promise<void> | null = null;

function isEditableTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  const tag = target.tagName;
  return (
    tag === 'INPUT' ||
    tag === 'TEXTAREA' ||
    tag === 'SELECT' ||
    target.isContentEditable
  );
}

async function loadWorkspace(): Promise<void> {
  const store = useWorkflowStore.getState();
  const specs = await getNodeTypes();
  store.setSpecs(specs);

  const storedId = localStorage.getItem(STORAGE_KEY);
  if (storedId) {
    try {
      const workflow = await getWorkflow(storedId);
      store.setGraph(workflow, {
        workflowId: workflow.id,
        name: workflow.name,
        version: workflow.version,
      });
      return;
    } catch (error: unknown) {
      // 只有明确的 404 才认为记录不存在；网络/服务端错误不能当作“不存在”。
      if (error instanceof ApiError && error.status === 404) {
        localStorage.removeItem(STORAGE_KEY);
      } else {
        throw error;
      }
    }
  }

  const summaries = await listWorkflows();
  if (summaries.length > 0) {
    const workflow = await getWorkflow(summaries[0].id);
    localStorage.setItem(STORAGE_KEY, workflow.id);
    store.setGraph(workflow, {
      workflowId: workflow.id,
      name: workflow.name,
      version: workflow.version,
    });
    return;
  }

  const created = await createWorkflow({
    name: '制作游戏角色',
    nodes: [],
    edges: [],
  });
  localStorage.setItem(STORAGE_KEY, created.id);
  store.setGraph(created, {
    workflowId: created.id,
    name: created.name,
    version: created.version,
  });
}

function ensureWorkspaceLoaded(): Promise<void> {
  if (workspacePromise === null) {
    // StrictMode 期间复用同一 Promise；失败后清空，下一次调用可重新加载。
    workspacePromise = loadWorkspace().catch((error: unknown) => {
      workspacePromise = null;
      throw error;
    });
  }
  return workspacePromise;
}

export default function App() {
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    ensureWorkspaceLoaded()
      .catch((error: unknown) => {
        if (!cancelled) {
          setLoadError(error instanceof Error ? error.message : '加载失败');
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (isEditableTarget(event.target)) return;
      const mod = event.metaKey || event.ctrlKey;
      const state = useWorkflowStore.getState();
      if (mod && event.key.toLowerCase() === 'z') {
        event.preventDefault();
        if (event.shiftKey) state.redo();
        else state.undo();
        return;
      }
      if (event.key === 'Delete' || event.key === 'Backspace') {
        event.preventDefault();
        state.deleteSelection();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, []);

  if (loading) {
    return <main className="app-error">加载中…</main>;
  }

  if (loadError) {
    return <main className="app-error">加载失败：{loadError}</main>;
  }

  return (
    <div className="app">
      <Toolbar />
      <NodePalette />
      <Canvas />
      <ConfigSidebar />
    </div>
  );
}
```

> 初始化语义：`ensureWorkspaceLoaded` 用模块级 Promise 去重，StrictMode 双执行不会重复请求；`loading` 覆盖请求期间。`getWorkflow` 只有返回 404 才删除 localStorage id，网络错误或 5xx 会保留 id 并显示加载失败。

- [ ] **Step 3: 工具栏加保存按钮**

把 `Toolbar.tsx` 替换为最终版本：

```tsx
import { useState } from 'react';
import { ApiError, createWorkflow, updateWorkflow } from '../api/client';
import { useWorkflowStore } from '../store/workflowStore';

const STORAGE_KEY = 'game-ai-canvas:workflowId';

export function Toolbar() {
  const name = useWorkflowStore((state) => state.name);
  const version = useWorkflowStore((state) => state.version);
  const dirty = useWorkflowStore((state) => state.dirty);
  const saving = useWorkflowStore((state) => state.saving);
  const past = useWorkflowStore((state) => state.past);
  const future = useWorkflowStore((state) => state.future);
  const undo = useWorkflowStore((state) => state.undo);
  const redo = useWorkflowStore((state) => state.redo);
  const renameWorkflow = useWorkflowStore((state) => state.renameWorkflow);
  const applySaveResult = useWorkflowStore((state) => state.applySaveResult);
  const setSaving = useWorkflowStore((state) => state.setSaving);
  const [saveError, setSaveError] = useState<string | null>(null);

  const save = async () => {
    setSaveError(null);
    setSaving(true);
    try {
      const state = useWorkflowStore.getState();
      const revisionAtSave = state.revision;
      const base = {
        name: state.name,
        nodes: state.nodes,
        edges: state.edges,
      };
      const saved = state.workflowId
        ? await updateWorkflow(state.workflowId, { ...base, version: state.version })
        : await createWorkflow(base);
      localStorage.setItem(STORAGE_KEY, saved.id);
      // 只有保存期间 revision 未变化才清除 dirty；否则保留“未保存”状态。
      applySaveResult(saved, revisionAtSave);
    } catch (error: unknown) {
      if (error instanceof ApiError && error.code === 'E_VERSION_CONFLICT') {
        setSaveError('版本冲突：请刷新页面后重试');
      } else {
        setSaveError(error instanceof Error ? error.message : '保存失败');
      }
    } finally {
      setSaving(false);
    }
  };

  return (
    <header className="toolbar">
      <input
        className="toolbar__name"
        value={name}
        onChange={(event) => renameWorkflow(event.target.value)}
      />
      <span className="toolbar__version">v{version || '-'}</span>
      <span className="toolbar__dirty">{dirty ? '未保存' : '已保存'}</span>
      <button onClick={undo} disabled={past.length === 0}>撤销</button>
      <button onClick={redo} disabled={future.length === 0}>重做</button>
      <button onClick={save} disabled={saving}>{saving ? '保存中…' : '保存'}</button>
      {saveError ? <span className="toolbar__error">{saveError}</span> : null}
    </header>
  );
}
```

追加样式：

```css
.toolbar__error {
  color: #b91c1c;
  font-size: 12px;
}
```


- [ ] **Step 4: 保存期间编辑的 dirty 状态测试（TDD）**

在 `src/store/workflowStore.test.ts` 追加：

```ts
describe('applySaveResult', () => {
  it('clears dirty when revision is unchanged', () => {
    const store = useWorkflowStore.getState();
    store.setSaving(true);
    const revisionAtSave = store.revision;

    store.applySaveResult({ id: 'w1', name: '服务端名字', version: 2 }, revisionAtSave);

    const after = useWorkflowStore.getState();
    expect(after.dirty).toBe(false);
    expect(after.name).toBe('服务端名字');
    expect(after.version).toBe(2);
    expect(after.saving).toBe(false);
  });

  it('keeps dirty and the current name when the graph changes during save', () => {
    const store = useWorkflowStore.getState();
    store.setSaving(true);
    const revisionAtSave = store.revision;
    store.renameWorkflow('保存期间改名');

    store.applySaveResult({ id: 'w1', name: '旧名字', version: 2 }, revisionAtSave);

    const after = useWorkflowStore.getState();
    expect(after.dirty).toBe(true);
    expect(after.name).toBe('保存期间改名');
    expect(after.version).toBe(2);
    expect(after.saving).toBe(false);
  });
});
```

运行：

```bash
npm --workspace apps/web run test
```

Expected: 新增测试通过；保存期间修改图或名称时 dirty 不会被错误清除。

- [ ] **Step 5: 保存后刷新恢复验证（手工）**

```bash
# 终端 1
cd apps/server && .venv/bin/uvicorn app.main:app --reload --port 8000
# 终端 2
npm run dev:web
```

浏览器打开 `http://localhost:5173`：

1. 左侧依次添加「任务输入」「需求分析」「美术」「代码」「Review」。
2. 连线：`任务输入.text → 需求分析.input`；`需求分析.spec → 美术.spec`；`美术.asset_manifest → 代码.asset_manifest`；`需求分析.spec → 代码.spec`；`代码.code → Review.code`；`需求分析.spec → Review.spec`；`美术.image → Review.image`。
3. 点击节点，在右侧修改 `prompt`。
4. 点击「保存」，确认显示「已保存」。
5. 刷新页面，确认节点、位置、连线和配置全部恢复。
6. 尝试把 `美术.image` 连到 `代码.spec`，应无法连接（`image` 与 `json` 类型不匹配）。
7. 环路校验：额外添加两个「美术」节点 A、B，连接 `A.asset_manifest → B.spec`，再尝试 `B.asset_manifest → A.spec`，应无法连接（`E_CYCLE`）；完成后删除这两个测试节点。
8. 撤销/重做若干步，确认画布与配置回退/前进。

- [ ] **Step 6: 构建与测试**

```bash
npm --workspace apps/web run build
npm --workspace apps/web run test
cd apps/server && .venv/bin/python -m pytest -q
```

- [ ] **Step 7: 提交**

```bash
git add apps/web/src
git commit -m "feat(web): add workflow save/load and refresh restore"
```

---

## Task 11：README、Known Limitations 与最终验收

**Files:**
- Modify: `README.md`

**Interfaces:**
- Produces: 可复现的启动/验收文档，诚实列出未实现项。

- [ ] **Step 1: 完善 README**

```markdown
# Game AI Canvas

游戏研发 Agent 可视化工作台。需求来源：`docs/SPEC.md`。

## 当前进度（SPEC §3–5 MVP）

- 节点注册表：`task.input`、`agent.requirement`、`agent.art`、`agent.code`、`agent.review`
- 工作流 CRUD + SQLite 持久化（`workflows.graph` JSON）
- PUT 全量更新，`name/version/nodes/edges` 全部必填；数据库条件更新实现乐观锁
- React Flow 画布、自定义节点、参数侧栏
- 编辑期结构校验：端口类型、单输入约束、环检测（不强制 required 输入）
- 命令模式撤销/重做（before/after 快照，添加/删除节点、连线、移动、改配置）
- 保存/加载；刷新后恢复最后一次保存的工作流；保存期间继续编辑不会被误标为已保存
- React StrictMode 下初始化去重，加载期间显示 loading
- 前后端单元测试

## 快速开始

### 后端

```bash
cd apps/server
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app.main:app --reload --port 8000
```

### 前端

```bash
npm install
npm run dev:web
```

打开 http://localhost:5173。

### 测试

```bash
cd apps/server && .venv/bin/python -m pytest -q
cd ../.. && npm --workspace apps/web run test
npm --workspace apps/web run build
```

## 目录

- `apps/server/app/registry`：节点注册表
- `apps/server/app/validation.py`：图校验
- `apps/server/app/api`：REST API
- `apps/web/src/graph`：前端校验与命令
- `apps/web/src/components`：画布、侧栏、工具栏

## 手工验收路径

1. 添加「任务输入 → 需求分析 → 美术 → 代码 → Review」，按端口类型连线（text→text、json→json、image→image、code→code）。推荐链路：`task.input.text → requirement.input`；`requirement.spec → art.spec`；`art.asset_manifest → code.asset_manifest`；`requirement.spec → code.spec`；`code.code → review.code`；`requirement.spec → review.spec`；`art.image → review.image`。
2. 配置各节点 prompt。
3. 保存，刷新页面，确认图恢复。
4. 非法连线（类型不匹配/成环）被阻止；required 输入未连接仍可保存（运行前校验属于执行引擎）。
5. 撤销/重做可用；删除节点或连线后撤销能恢复原顺序。
6. 保存期间继续编辑，状态保持「未保存」。

## Known Limitations

- 本轮只实现 SPEC §3–5；执行引擎、状态机、SSE、重试、断点恢复、故障注入均未实现。
- 未接入任何 LLM；没有 `LLM_MODE=live|mock|replay`，也没有 `llm` 客户端与 `fixtures/`。
- 未实现画布 Agent / ops 校验（V5 `configSchema` 校验、锁定节点、乐观版本冲突自动重试）。
- 编辑期不强制 `required: true` 输入已连接；运行前必填输入校验（预留 `E_REQUIRED_INPUT_MISSING`）属于执行引擎阶段，尚未实现。
- 未创建 `runs`、`node_runs`、`run_events` 表；没有运行快照。
- 未实现评测脚本、性能/项管 Agent、3D 预览、ComfyUI 导入导出。
- 工作流为单用户；无权限、无 CRDT 协同。
- 保存为手动触发；未保存修改在刷新后丢失。
- 保存遇到 409 时提示用户刷新重试，未实现自动重新读图与三方合并。
- 配置表单按 `defaultConfig` 的值为字符串/数字/布尔/JSON 渲染，只校验 JSON 字段的顶层对象/数组类型，不执行完整 JSON Schema。
```

- [ ] **Step 2: 最终检查**

```bash
# 禁止手写代码使用 any（生成的 schema.d.ts 不计）
rg -n "\bany\b" apps/web/src --glob '!src/api/schema.d.ts' || true
# SPEC 未被修改
git diff HEAD --exit-code -- docs/SPEC.md
# OpenAPI 导出不产生默认数据库副作用
rm -f /tmp/gac-export-check.db
cd apps/server && DATABASE_URL=sqlite:////tmp/gac-export-check.db \
  .venv/bin/python -m scripts.export_openapi > /dev/null
test ! -f /tmp/gac-export-check.db
# 后端测试
.venv/bin/python -m pytest -q
# 前端测试与构建
cd ../.. && npm --workspace apps/web run test && npm --workspace apps/web run build
```

Expected: 测试全部通过，构建成功；`rg` 无 `any`（若注释中出现再人工确认）；`docs/SPEC.md` 无 diff；导出脚本未创建 `/tmp/gac-export-check.db`。

- [ ] **Step 3: 提交**

```bash
git add README.md
git commit -m "docs: document MVP usage and known limitations"
```

---

## 验收清单

- [ ] `task.input`、`agent.requirement`、`agent.art`、`agent.code`、`agent.review` 出现在 `GET /api/node-types`。
- [ ] 端口契约符合：`requirement.spec(json)`、`art.spec(json)`、`art.image(image)`、`art.asset_manifest(json)`、`code.spec(json)`、`code.asset_manifest(json)`、`code.code(code)`、`review.spec(json)`、`review.image(image)`、`review.code(code)`、`review.report(report)`。
- [ ] 工作流 POST/GET/PUT/DELETE 均可用，SQLite 文件持久化。
- [ ] PUT 缺少 `name`、`version`、`nodes`、`edges` 任一字段返回 422；省略 `version` 不能绕过乐观锁。
- [ ] 两个请求携带同一 `version` 时，数据库条件更新保证只有一个成功，另一个返回 409。
- [ ] 保存非法图返回 422 且不落库。
- [ ] 画布可添加节点、拖动、连线、选中、删除。
- [ ] 类型不匹配、输入端口重复、成环的连线被阻止。
- [ ] 编辑期允许保存 required 输入未连接的工作流；运行前必填输入校验未在本轮实现（README 说明）。
- [ ] 参数侧栏可修改 prompt/model/tools/retry 等配置；JSON 字段的对象/数组类型不匹配会被拒绝。
- [ ] 撤销/重做覆盖添加/删除/连线/移动/改配置，且删除后撤销能恢复原始节点/连线数组顺序。
- [ ] 保存期间继续编辑时 `dirty` 保持为 true；revision 未变化时才标记已保存。
- [ ] React StrictMode 下初始化只启动一次；请求期间显示 loading；只有 404 才清除 localStorage 中的工作流 id。
- [ ] 手动搭出「需求分析 → 美术 → 代码 → Review」，保存后刷新恢复。
- [ ] 后端与前端测试全绿，前端 `tsc --noEmit` 通过且无 `any`。
- [ ] `docs/SPEC.md` 保持原始内容，未被修改。
- [ ] README 的 Known Limitations 与实际一致。

## SPEC 覆盖检查

| SPEC 条目 | 任务 |
|---|---|
| §3 技术栈与目录 | Task 0、1、5 |
| §4 PortType / NodeSpec | Task 2 |
| §4 连线规则（同类型、单输入） | Task 3、6 |
| §4 首批 5 个节点 | Task 2 |
| §5 Workflow / WFNode / WFEdge | Task 3 |
| §5 workflows 表与 graph JSON | Task 3、4 |
| §5 version 乐观并发（PUT 全字段必填 + 条件更新） | Task 4 |
| §9.4 刷新恢复 | Task 10 |
| §9.6 校验规则单测 | Task 3、6 |
| 编辑期结构校验 vs 运行前必填输入校验的分层说明 | 数据契约、Task 3、Task 11 |
| 命令模式撤销重做（before/after 快照） | Task 7、8、9 |
| 保存/加载与保存期 revision | Task 10 |
| StrictMode 初始化去重与 loading | Task 10 |
| Known Limitations | Task 11 |

## 明确延期（不属于本轮验收）

- §5 `runs`、`node_runs`、`run_events` 表与运行快照。
- §6 执行引擎、状态机、SSE、重试、恢复、故障注入、LLM 客户端。
- 运行前必填输入完整性校验（`E_REQUIRED_INPUT_MISSING`），属于执行引擎启动检查。
- §7 画布 Agent 与 ops 协议、V5/V6 校验。
- §8 评测脚本与报告。
- 加分的性能/项管 Agent、3D 预览、ComfyUI 导入导出。

## 执行方式

计划保存于 `docs/superpowers/plans/2026-12-13-mvp-canvas.md`。确认后建议按 Task 0→11 顺序在当前会话执行（每个 Task 结束跑测试并提交）；若希望每个 Task 由独立子代理执行并在任务间审查，可改用 `superpowers:subagent-driven-development`。
