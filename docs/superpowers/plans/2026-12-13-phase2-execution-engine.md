# Phase 2：执行引擎与运行体验 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 实现 SPEC §6 的执行引擎与事件协议：持久化 runs/node_runs/run_events，串行拓扑执行，节点状态机，重试，SSE 实时事件，从失败节点恢复，故障注入，LLM mock/replay/live，Review 节点校验，以及前端运行状态、日志、耗时/ Token/成本与输出预览、刷新恢复最近一次运行。

**Architecture:** 后端新增 `engine/`（图工具、状态机、事件写入、故障注入、执行器）与 `llm/`（mock/replay/live 客户端），API 层创建运行快照并在后台执行；所有状态变更写 SQLite，并通过 `run_events` 表驱动 SSE。前端新增独立 run store、EventSource 订阅、运行面板与节点状态展示；工作流编辑器与运行状态解耦。

**Tech Stack:** Python 3.11+ / FastAPI / SQLModel(SQLAlchemy) / SQLite / pytest / sse-starlette / LiteLLM；React 18 + TypeScript + Vite / zustand / EventSource / vitest / openapi-typescript。

**Spec:** `docs/SPEC.md` §5（runs/node_runs/run_events 与快照）、§6（执行引擎与事件协议）、§9.1/3/4/6；演示主线参考 §1。

## Global Constraints

- 后端 Python 3.11+，FastAPI，SQLite；本轮按 SPEC §3 引入 **sse-starlette** 与 **LiteLLM**，不引入其他大依赖。
- 前端 React + TypeScript + Vite，zustand；手写代码禁止 `any`，生成 `schema.d.ts` 不计。
- 所有 LLM 调用必须走 `app/llm` 客户端；测试默认 `LLM_MODE=mock`，不得访问真实网络。
- 运行使用创建时的 `workflow_snapshot`；之后修改画布不影响已有运行。
- 数据契约 camelCase；Pydantic snake_case + alias 生成；事件字段统一 `runId/nodeId/attempt/seq/ts/type/data`。
- 先写测试再实现；执行引擎、状态机、恢复语义、事件协议、ops（后续阶段）必须有单元测试。
- 小步提交，每个任务结束后仓库可运行、测试可过。
- 本轮不做 SPEC §7（画布 Agent/ops）与 §8（评测）及加分项；它们作为后续独立计划。

---

## 阶段路线

本计划只覆盖 **Phase 2：SPEC §6 + runs 表 + 运行 UI**。

后续独立计划（不在本轮实现）：

- **Phase 3：Canvas Agent / ops（SPEC §7）** — 自然语言改图、V1–V6 校验、节点锁、乐观并发、事务撤销。
- **Phase 4：评测与加分项（SPEC §8 + §2 加分）** — eval/cases.jsonl、run.py、eval-report.md、性能/项管 Agent、3D 预览、ComfyUI 导入导出、部署。

Phase 2 的产出是 Phase 3/4 的基础：运行快照、事件协议、恢复语义必须先稳定。

---

## 架构决策

1. **持久化运行**：`runs` 存快照与状态，`node_runs` 存每次 attempt，`run_events` 存**每个 run 内递增**的 seq 事件。
2. **串行执行**：MVP 按拓扑顺序串行执行；图工具保留并行扩展点。先保证重试/恢复/事件正确。
3. **事件驱动**：所有状态变化先写 DB，再以事件形式写 `run_events`；SSE 只读 `run_events`，支持 Last-Event-ID 重放。
4. **LLM 客户端**：`LLMClient.complete(LLMRequest) -> LLMResult`；mock/replay/live 三实现，运行执行器只依赖协议。
5. **attempt 语义**：首次运行 attempt=1；每次重试/恢复为同一节点新建 attempt+1 的 `node_runs` 行；恢复时上游成功节点不新建 attempt、不执行。
6. **故障注入**：`faults` 存在 run 上，每次消费递减并持久化；`times=1` 的故障在重试/恢复后不会再次触发。
7. **Review 失败**：Review 不通过时抛 `NodeFailed`，节点 failed、下游 skipped、run failed；失败原因写入 `node_runs.error` 与 `node_failed.data`。
8. **输出预览**：运行面板读取最新 attempt 的 output；图片用 data URI/URL 渲染，代码/JSON 用 `<pre>`。
9. **恢复**：同一个 run 继续，不新建 run；恢复时校验 from 节点存在且其所有上游最新 attempt 为 success；from 及下游新 attempt，上游保持原输出。
10. **运行启动**：前端在 dirty 时先保存再创建运行；后端再校验运行前必填输入。

---

## 文件结构

```text
apps/server/
├── app/
│   ├── models.py                 # 扩展 Run/NodeRun/RunEvent/FaultSpec
│   ├── config.py                 # LLM_MODE、fixtures 路径、默认模型
│   ├── validation.py             # 增加 validate_for_run（必填输入）
│   ├── llm/
│   │   ├── __init__.py
│   │   ├── base.py               # LLMRequest/LLMResult/LLMClient/LLMError
│   │   ├── mock.py
│   │   ├── replay.py
│   │   ├── live.py
│   │   └── factory.py
│   ├── engine/
│   │   ├── __init__.py
│   │   ├── graph.py              # 拓扑、上下游、输入解析
│   │   ├── state.py              # run/node 状态机
│   │   ├── events.py             # RunEventWriter / list_events
│   │   ├── faults.py             # FaultInjector
│   │   ├── executors.py          # 5 类节点执行函数 + Review
│   │   └── runner.py             # RunExecutor（执行/重试/恢复）
│   ├── services/
│   │   ├── __init__.py
│   │   └── runs.py               # 创建/查询运行、快照
│   ├── api/
│   │   ├── run_events.py         # SSE
│   │   └── runs.py               # runs CRUD/启动/恢复
│   └── factory.py                # 注入 LLM client/RunExecutor、挂载 router
├── fixtures/llm/demo.jsonl       # replay 演示 fixtures
└── tests/
    ├── test_run_models.py
    ├── test_llm_client.py
    ├── test_engine_graph.py
    ├── test_engine_events.py
    ├── test_executors.py
    ├── test_run_executor.py
    ├── test_faults.py
    ├── test_runs_api.py
    ├── test_run_events_sse.py
    └── test_resume.py

apps/web/src/
├── api/
│   ├── client.ts                 # startRun/getRun/listRuns/resumeRun
│   ├── runEvents.ts              # EventSource 订阅
│   └── types.ts                  # 新增 Run/NodeRun/RunEvent/FaultSpec 别名
├── store/
│   ├── runStore.ts               # 运行状态/事件 reducer
│   └── runStore.test.ts
├── components/
│   ├── RunPanel.tsx              # 状态、日志、输出预览、恢复
│   ├── RightSidebar.tsx          # 参数/运行 tabs
│   ├── Toolbar.tsx               # 运行按钮、故障注入开关
│   ├── Canvas.tsx                # 传递节点运行状态
│   └── nodes/AgentNode.tsx       # 状态徽标与颜色
├── App.tsx                       # 最近运行恢复、SSE 生命周期
└── styles.css
```

---

## 数据契约

### Run / NodeRun / RunEvent

```python
from enum import Enum
from typing import Literal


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
    input: dict[str, Any]
    output: dict[str, Any]
    logs: list[dict[str, Any]]
    error: dict[str, Any] | None
    tokens: int
    cost: float
    started_at: datetime | None
    ended_at: datetime | None

class RunSummary(APIModel):
    id: str
    workflow_id: str
    status: RunStatus
    llm_mode: str = "mock"    # mock | replay | live
    started_at: datetime | None
    ended_at: datetime | None

class RunDetail(APIModel):
    id: str
    workflow_id: str
    status: RunStatus
    llm_mode: str = "mock"
    faults: list[FaultSpec]
    started_at: datetime | None
    ended_at: datetime | None
    node_runs: list[NodeRun]
    last_event_seq: int = 0   # 前端恢复时用于 SSE 从该 seq 之后续传

class RunEvent(APIModel):
    run_id: str
    node_id: str | None = None
    attempt: int | None = None
    seq: int
    ts: datetime
    type: str
    data: dict[str, Any]
```

### 事件类型与 data

| type | nodeId | data |
|---|---|---|
| `run_started` | null | `{status, resumed?, fromNodeId?}` |
| `node_queued` | node | `{status: "queued"}` |
| `node_started` | node | `{status: "running"}` |
| `node_log` | node | `{level, message}` |
| `node_succeeded` | node | `{output, tokens, cost, durationMs}` |
| `node_failed` | node | `{error, durationMs}` |
| `node_skipped` | node | `{reason}` |
| `run_finished` | null | `{status, durationMs}` |

SSE 格式：`id: {seq}` / `event: {type}` / `data: {完整 RunEvent JSON}`。

### Runs API

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/workflows/{workflow_id}/runs` | body `{faults?: FaultSpec[]}`；校验必填输入、快照、202/201 启动 |
| GET | `/api/workflows/{workflow_id}/runs?limit=20` | 运行摘要列表，按创建/开始时间倒序 |
| GET | `/api/runs/{run_id}` | RunDetail（含所有 node_runs attempt） |
| GET | `/api/runs/{run_id}/events` | SSE，支持 `Last-Event-ID` |
| POST | `/api/runs/{run_id}/resume?from={node_id}` | 从指定节点恢复，202 |

### LLM 契约

```python
@dataclass(frozen=True)
class LLMRequest:
    purpose: str          # requirement | art | code | review
    prompt: str
    model: str
    tools: tuple[str, ...] = ()

@dataclass(frozen=True)
class LLMResult:
    text: str
    tokens: int = 0
    cost: float = 0.0

class LLMClient(Protocol):
    async def complete(self, request: LLMRequest) -> LLMResult: ...
```

`LLM_MODE=mock|replay|live`，默认 `mock`。测试只使用 mock/replay；live 测试通过 monkeypatch，不访问网络。

### 节点执行器契约

```python
@dataclass
class NodeContext:
    run_id: str
    node_id: str
    attempt: int
    llm: LLMClient
    log: Callable[[str, str], None]
    tokens: int = 0
    cost: float = 0.0

Executor = Callable[[NodeContext, dict[str, Any], dict[str, Any]], Awaitable[dict[str, Any]]]
EXECUTORS: dict[str, Executor]
```

执行器返回的 dict 必须覆盖注册表该节点的所有输出端口。Review 不通过时抛 `NodeFailed(reasons)`。

---

## Task P0：修复 ConfigSidebar JSON 字段使用默认值的问题（开工前）

**背景：** Phase 1 的 `ConfigSidebar` 对 JSON 字段（`retry`、`tools`）显示的是 `spec.defaultConfig[key]`，而不是节点当前 `config[key]`。如果用户已保存 `retry.max=2`，进入节点再失焦，会提交默认值 `{max:0,backoffMs:0}`，覆盖已保存的重试配置。Phase 2 的重试演示依赖这个字段。

**Files:**
- Modify: `apps/web/src/components/ConfigSidebar.tsx`
- Modify: `apps/web/src/components/configValue.ts`
- Modify: `apps/web/src/components/configValue.test.ts`

**Interfaces:**
- 新增 `parseConfigJsonDraft(raw: string | undefined, template: unknown): ParsedConfigValue | null`；未编辑返回 `null`。
- 不改变 `parseConfigJson` 契约。

- [ ] **Step 1: 写 failing 手工/类型检查（无 DOM 测试框架）**

当前没有 jsdom/Testing Library；用代码审查 + `tsc` 验证。先在 Task 10 手工验收加入：

```text
设置代码节点 retry.max=2 -> 保存 -> 刷新 -> 点开 retry 再失焦 -> retry.max 仍为 2
```

- [ ] **Step 2: 修改 JSON 字段取值**

`configValue.ts` 增加：

```ts
export function parseConfigJsonDraft(
  raw: string | undefined,
  template: unknown,
): ParsedConfigValue | null {
  if (raw === undefined) return null; // 未编辑，不提交
  return parseConfigJson(raw, template);
}
```

`configValue.test.ts` 增加：

```ts
it('returns null when a json field was not edited', () => {
  expect(parseConfigJsonDraft(undefined, { max: 0 })).toBeNull();
});

it('parses an edited json draft', () => {
  expect(parseConfigJsonDraft('{"max":2}', { max: 0 })).toEqual({
    ok: true,
    value: { max: 2 },
  });
});
```

`ConfigSidebar.tsx` 的 JSON 分支把：

```tsx
const text = jsonDrafts[key] ?? JSON.stringify(value, null, 2);
```

改为：

```tsx
const currentValue = draft[key] ?? value;
const text = jsonDrafts[key] ?? JSON.stringify(currentValue, null, 2);
```

`onBlur` 改为：

```tsx
onBlur={() => {
  const currentValue = draft[key] ?? value;
  const result = parseConfigJsonDraft(jsonDrafts[key], currentValue);
  if (result === null) return; // 未编辑，不提交
  if (!result.ok) {
    setError(`${key} ${result.error}`);
    return;
  }
  setError(null);
  commit(key, result.value);
}}
```

这样：
- 未编辑直接失焦：不提交，不产生多余历史/未保存状态。
- 已编辑：提交当前值，不会用默认值覆盖。

- [ ] **Step 3: 验证并提交**

```bash
cd apps/web && ../../node_modules/.bin/tsc --noEmit
cd apps/web && ../../node_modules/.bin/vitest run
npm_config_yes=true npx -p npm@10 -- npm run build:web
git add apps/web/src/components/ConfigSidebar.tsx \
  apps/web/src/components/configValue.ts \
  apps/web/src/components/configValue.test.ts
git commit -m "fix(web): preserve current json config on blur"
```

---

## Task 0：依赖、配置与运行持久化模型

**Files:**
- Modify: `apps/server/requirements.txt`
- Modify: `apps/server/app/config.py`
- Modify: `apps/server/app/models.py`
- Create: `apps/server/tests/test_run_models.py`

**Interfaces:**
- Produces: `RunRecord`、`NodeRunRecord`、`RunEventRecord`、`RunCreate`、`FaultSpec`、`NodeRun`、`RunSummary`、`RunDetail`、`RunEvent`、`utcnow`。
- Produces: `settings.llm_mode`、`settings.llm_fixtures_path`、`settings.llm_default_model`。

- [ ] **Step 1: 增加依赖**

`requirements.txt` 追加：

```text
sse-starlette>=2.1
litellm>=1.50
```

> 这两项是 SPEC §3 明确列出的技术栈，不属于计划外依赖。

- [ ] **Step 2: 扩展配置**

`app/config.py`：

```python
import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./data/app.db")
    llm_mode: str = os.getenv("LLM_MODE", "mock")
    llm_fixtures_path: str = os.getenv("LLM_FIXTURES_PATH", "fixtures/llm/demo.jsonl")
    llm_default_model: str = os.getenv("LLM_DEFAULT_MODEL", "mock-model")


settings = Settings()
```

- [ ] **Step 3: 写 failing 模型测试**

`tests/test_run_models.py`：

```python
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel

from app.models import (
    FaultSpec,
    NodeRunRecord,
    RunEventRecord,
    RunRecord,
)


def make_engine():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    return engine


def test_run_records_persist_and_events_are_unique() -> None:
    engine = make_engine()
    with Session(engine) as session:
        run = RunRecord(
            workflow_id="w1",
            workflow_snapshot={"nodes": [], "edges": []},
            status="queued",
            faults=[FaultSpec(node_id="n1", kind="error", times=1).model_dump(by_alias=True)],
        )
        session.add(run)
        session.commit()
        session.refresh(run)

        node_run = NodeRunRecord(run_id=run.id, node_id="n1", attempt=1, status="queued")
        event = RunEventRecord(run_id=run.id, seq=1, type="node_queued", payload={"nodeId": "n1"})
        session.add(node_run)
        session.add(event)
        session.commit()

        assert run.faults[0]["nodeId"] == "n1"
        assert node_run.attempt == 1
        assert event.payload["nodeId"] == "n1"
```

- [ ] **Step 4: 运行并确认失败**

```bash
cd apps/server && .venv/bin/python -m pytest tests/test_run_models.py -q
```

Expected: `ImportError`。

- [ ] **Step 5: 实现模型**

在 `app/models.py` 追加：

```python
from enum import Enum
from typing import Literal

from sqlalchemy import JSON, Column, UniqueConstraint


def ensure_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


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
    workflow_snapshot: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    status: str = "queued"
    llm_mode: str = "mock"
    faults: list[dict[str, Any]] = Field(default_factory=list, sa_column=Column(JSON))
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
    logs: list[dict[str, Any]] = Field(default_factory=list, sa_column=Column(JSON))
    error: dict[str, Any] | None = Field(default=None, sa_column=Column(JSON, nullable=True))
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
```

> 同时把 `app/models.py` 顶部 `from typing import Any` 改为 `from typing import Any, Literal`。状态枚举使用 `str, Enum`，确保 OpenAPI 生成 `RunStatus` / `NodeRunStatus` 命名 schema，前端 `types.ts` 才能引用。

- [ ] **Step 6: 运行模型测试**

```bash
.venv/bin/python -m pytest tests/test_run_models.py -q
```

Expected: PASS。

- [ ] **Step 7: 全量后端测试并提交**

```bash
.venv/bin/python -m pytest -q
git add apps/server
git commit -m "feat(server): add run persistence models and llm settings"
```

---

## Task 1：LLM 客户端（mock / replay / live）

**Files:**
- Create: `apps/server/app/llm/__init__.py`
- Create: `apps/server/app/llm/base.py`
- Create: `apps/server/app/llm/mock.py`
- Create: `apps/server/app/llm/replay.py`
- Create: `apps/server/app/llm/live.py`
- Create: `apps/server/app/llm/factory.py`
- Create: `apps/server/fixtures/llm/demo.jsonl`
- Create: `apps/server/tests/test_llm_client.py`

**Interfaces:**
- Produces: `LLMRequest`、`LLMResult`、`LLMClient`、`LLMError`、`MockLLMClient`、`ReplayLLMClient`、`LiveLLMClient`、`build_llm_client(settings)`。
- `build_llm_client` 根据 `settings.llm_mode` 返回对应客户端；未知模式抛 `ValueError`。

- [ ] **Step 1: 写 failing 测试**

`tests/test_llm_client.py`：

```python
import asyncio
import json

import pytest

from app.config import Settings
from app.llm.base import LLMError, LLMRequest
from app.llm.factory import build_llm_client
from app.llm.mock import MockLLMClient
from app.llm.replay import ReplayLLMClient


def test_mock_returns_deterministic_node_payloads() -> None:
    client = MockLLMClient()
    result = asyncio.run(
        client.complete(LLMRequest(purpose="requirement", prompt="x", model="mock-model"))
    )
    assert json.loads(result.text)["features"]
    assert result.tokens > 0


def test_factory_defaults_to_mock() -> None:
    client = build_llm_client(Settings(llm_mode="mock"))
    assert isinstance(client, MockLLMClient)


def test_replay_reads_fixture_and_simulates_delay(tmp_path) -> None:
    path = tmp_path / "demo.jsonl"
    path.write_text(
        json.dumps(
            {
                "purpose": "requirement",
                "model": "mock-model",
                "response": "{\"features\":[\"move\"]}",
                "tokens": 7,
                "cost": 0.01,
                "delayMs": 1,
            }
        )
        + "\n",
        encoding="utf-8",
    )
    client = ReplayLLMClient(path)

    async def run():
        return await client.complete(
            LLMRequest(purpose="requirement", prompt="anything", model="mock-model")
        )

    result = asyncio.run(run())
    assert json.loads(result.text)["features"] == ["move"]
    assert result.tokens == 7
    assert result.cost == 0.01


def test_replay_missing_fixture_raises(tmp_path) -> None:
    client = ReplayLLMClient(tmp_path / "missing.jsonl")
    with pytest.raises(LLMError):
        asyncio.run(
            client.complete(LLMRequest(purpose="code", prompt="x", model="mock-model"))
        )


def test_replay_demo_fixtures_cover_all_purposes() -> None:
    from pathlib import Path

    fixture = Path(__file__).resolve().parents[1] / "fixtures/llm/demo.jsonl"
    client = ReplayLLMClient(fixture)
    for purpose in ["requirement", "art", "code", "review"]:
        result = asyncio.run(
            client.complete(
                LLMRequest(purpose=purpose, prompt="x", model="mock-model")
            )
        )
        assert result.text
```

- [ ] **Step 2: 运行并确认失败**

```bash
.venv/bin/python -m pytest tests/test_llm_client.py -q
```

Expected: `ModuleNotFoundError`。

- [ ] **Step 3: 实现 base/mock**

`app/llm/base.py`：

```python
from dataclasses import dataclass, field
from typing import Protocol


class LLMError(Exception):
    pass


@dataclass(frozen=True)
class LLMRequest:
    purpose: str
    prompt: str
    model: str
    tools: tuple[str, ...] = ()


@dataclass(frozen=True)
class LLMResult:
    text: str
    tokens: int = 0
    cost: float = 0.0


class LLMClient(Protocol):
    async def complete(self, request: LLMRequest) -> LLMResult: ...
```

`app/llm/mock.py`：

```python
from app.llm.base import LLMClient, LLMError, LLMRequest, LLMResult

MOCK_IMAGE = (
    "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='320' height='180'%3E"
    "%3Crect width='320' height='180' fill='%232563eb'/%3E"
    "%3Ctext x='160' y='95' fill='white' text-anchor='middle'%3EGame Art%3C/text%3E%3C/svg%3E"
)

MOCK_TEXT = {
    "requirement": '{"title":"制作游戏角色","features":["角色移动","攻击","生命值"]}',
    "art": (
        '{"image":"' + MOCK_IMAGE + '",'
        '"asset_manifest":{"sprites":["hero_idle","hero_attack"],"palette":["#2563eb","#f59e0b"]}}'
    ),
    "code": "def update_health(hp: int, damage: int) -> int:\n    return max(0, hp - damage)\n",
    "review": '{"passed":true,"reasons":[]}',
}


class MockLLMClient(LLMClient):
    async def complete(self, request: LLMRequest) -> LLMResult:
        text = MOCK_TEXT.get(request.purpose)
        if text is None:
            raise LLMError(f"no mock response for purpose: {request.purpose}")
        return LLMResult(text=text, tokens=42, cost=0.0)
```

- [ ] **Step 4: 实现 replay/live/factory**

`app/llm/replay.py`：

```python
import asyncio
import json
from pathlib import Path

from app.llm.base import LLMClient, LLMError, LLMRequest, LLMResult


class ReplayLLMClient(LLMClient):
    def __init__(self, fixture_path: Path):
        self._entries = []
        if fixture_path.exists():
            for line in fixture_path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    self._entries.append(json.loads(line))

    async def complete(self, request: LLMRequest) -> LLMResult:
        entry = next(
            (
                item
                for item in self._entries
                if item.get("purpose") == request.purpose
                and item.get("model") == request.model
                and (not item.get("promptIncludes") or item["promptIncludes"] in request.prompt)
            ),
            None,
        )
        if entry is None:
            raise LLMError(
                f"replay fixture missing for purpose={request.purpose} model={request.model}"
            )
        delay_ms = int(entry.get("delayMs", 0))
        if delay_ms > 0:
            await asyncio.sleep(delay_ms / 1000)
        return LLMResult(
            text=str(entry["response"]),
            tokens=int(entry.get("tokens", 0)),
            cost=float(entry.get("cost", 0.0)),
        )
```

`app/llm/live.py`：

```python
from app.llm.base import LLMClient, LLMError, LLMRequest, LLMResult


class LiveLLMClient(LLMClient):
    def __init__(self, default_model: str):
        self._default_model = default_model

    async def complete(self, request: LLMRequest) -> LLMResult:
        import litellm

        model = request.model
        if model in {"", "mock-model"}:
            model = self._default_model
        try:
            response = await litellm.acompletion(
                model=model,
                messages=[{"role": "user", "content": request.prompt}],
            )
            text = response.choices[0].message.content or ""
            usage = getattr(response, "usage", None)
            tokens = int(getattr(usage, "total_tokens", 0) or 0)
            try:
                cost = float(litellm.completion_cost(completion_response=response))
            except Exception:
                cost = 0.0
            return LLMResult(text=text, tokens=tokens, cost=cost)
        except Exception as exc:
            raise LLMError(f"live LLM call failed: {exc}") from exc
```

`app/llm/factory.py`：

```python
from pathlib import Path

from app.config import Settings
from app.llm.base import LLMClient
from app.llm.live import LiveLLMClient
from app.llm.mock import MockLLMClient
from app.llm.replay import ReplayLLMClient


def build_llm_client(settings: Settings) -> LLMClient:
    mode = settings.llm_mode.lower()
    if mode == "mock":
        return MockLLMClient()
    if mode == "replay":
        path = Path(settings.llm_fixtures_path)
        if not path.is_absolute():
            # 相对 apps/server 解析，避免依赖启动时的工作目录。
            path = Path(__file__).resolve().parents[2] / path
        return ReplayLLMClient(path)
    if mode == "live":
        return LiveLLMClient(settings.llm_default_model)
    raise ValueError(f"unknown LLM_MODE: {settings.llm_mode}")
```

`fixtures/llm/demo.jsonl`：直接复用 `MOCK_TEXT`，避免演示数据与 mock 不一致：

```bash
cd apps/server
.venv/bin/python - <<'PY'
import json
from pathlib import Path

from app.llm.mock import MOCK_TEXT

path = Path("fixtures/llm/demo.jsonl")
path.parent.mkdir(parents=True, exist_ok=True)
with path.open("w", encoding="utf-8") as f:
    for purpose, response in MOCK_TEXT.items():
        f.write(
            json.dumps(
                {
                    "purpose": purpose,
                    "model": "mock-model",
                    "response": response,
                    "tokens": 42,
                    "cost": 0.0,
                    "delayMs": 10,
                },
                ensure_ascii=False,
            )
            + "\n"
        )
PY
```

- [ ] **Step 5: 运行测试并提交**

```bash
.venv/bin/python -m pytest tests/test_llm_client.py -q
.venv/bin/python -m pytest -q
git add apps/server
git commit -m "feat(server): add mock, replay and live llm clients"
```

---

## Task 2：图工具、运行前校验、状态机与事件写入

**Files:**
- Create: `apps/server/app/engine/__init__.py`
- Create: `apps/server/app/engine/graph.py`
- Create: `apps/server/app/engine/state.py`
- Create: `apps/server/app/engine/events.py`
- Modify: `apps/server/app/validation.py`
- Create: `apps/server/tests/test_engine_graph.py`
- Create: `apps/server/tests/test_engine_events.py`

**Interfaces:**
- Produces: `topological_order(nodes, edges) -> list[str]`、`downstream_ids(start, edges) -> set[str]`、`resolve_inputs(node, nodes, edges, outputs_by_node) -> dict[str, Any]`。
- Produces: `validate_for_run(nodes, edges) -> list[ValidationError]`（结构校验 + `E_REQUIRED_INPUT_MISSING`）。
- Produces: `RUN_TRANSITIONS`、`NODE_TRANSITIONS`、`assert_transition`。
- Produces: `RunEventWriter(engine, run_id).emit(type, node_id=None, attempt=None, data=None) -> RunEvent`、`list_events(session, run_id, after_seq=0)`。

- [ ] **Step 1: 写 failing 测试**

`tests/test_engine_graph.py`：

```python
from app.models import Position, WFEdge, WFNode
from app.engine.graph import downstream_ids, resolve_inputs, topological_order
from app.validation import validate_for_run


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


def test_topological_order_is_deterministic() -> None:
    nodes = [node("a", "task.input"), node("b", "agent.requirement"), node("c", "agent.art")]
    edges = [
        edge("e1", "a", "text", "b", "input"),
        edge("e2", "b", "spec", "c", "spec"),
    ]
    assert topological_order(nodes, edges) == ["a", "b", "c"]


def test_downstream_ids() -> None:
    edges = [
        edge("e1", "a", "text", "b", "input"),
        edge("e2", "b", "spec", "c", "spec"),
    ]
    assert downstream_ids("b", edges) == {"c"}
    assert downstream_ids("a", edges) == {"b", "c"}


def test_resolve_inputs_reads_upstream_outputs() -> None:
    nodes = [node("r", "agent.requirement"), node("a", "agent.art")]
    edges = [edge("e1", "r", "spec", "a", "spec")]
    outputs = {"r": {"spec": {"title": "x"}}}
    assert resolve_inputs(nodes[1], nodes, edges, outputs) == {"spec": {"title": "x"}}


def test_validate_for_run_rejects_missing_required_input() -> None:
    nodes = [node("c", "agent.code")]
    errors = validate_for_run(nodes, [])
    assert {error.code for error in errors} == {"E_REQUIRED_INPUT_MISSING"}
```

`tests/test_engine_events.py`：

```python
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel, Session

from app.engine.events import RunEventWriter, list_events
from app.models import RunRecord, utcnow


def make_engine():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    return engine


def test_event_writer_allocates_contiguous_seq_and_camel_case_payload() -> None:
    engine = make_engine()
    with Session(engine) as session:
        run = RunRecord(workflow_id="w1", status="running", workflow_snapshot={})
        session.add(run)
        session.commit()
        session.refresh(run)
        run_id = run.id

    writer = RunEventWriter(engine, run_id)
    first = writer.emit("run_started", data={"status": "running"})
    second = writer.emit("node_log", node_id="n1", attempt=1, data={"message": "hi"})
    assert (first.seq, second.seq) == (1, 2)

    with Session(engine) as session:
        events = list_events(session, run_id, after_seq=1)
    assert [event.seq for event in events] == [2]
    assert events[0].node_id == "n1"
```

- [ ] **Step 2: 运行并确认失败**

```bash
.venv/bin/python -m pytest tests/test_engine_graph.py tests/test_engine_events.py -q
```

- [ ] **Step 3: 实现 graph/validation/state/events**

`app/engine/graph.py`：

```python
from collections import deque
from typing import Any

from app.models import WFEdge, WFNode
from app.registry.specs import get_spec


class GraphError(Exception):
    pass


def topological_order(nodes: list[WFNode], edges: list[WFEdge]) -> list[str]:
    ids = [node.id for node in nodes]
    indegree = {node_id: 0 for node_id in ids}
    adjacency: dict[str, list[str]] = {node_id: [] for node_id in ids}
    for edge in edges:
        if edge.source in adjacency and edge.target in indegree:
            adjacency[edge.source].append(edge.target)
            indegree[edge.target] += 1
    queue = deque(node_id for node_id in ids if indegree[node_id] == 0)
    ordered = []
    while queue:
        current = queue.popleft()
        ordered.append(current)
        for neighbor in adjacency[current]:
            indegree[neighbor] -= 1
            if indegree[neighbor] == 0:
                queue.append(neighbor)
    if len(ordered) != len(ids):
        raise GraphError("graph contains a cycle")
    return ordered


def downstream_ids(start: str, edges: list[WFEdge]) -> set[str]:
    adjacency: dict[str, list[str]] = {}
    for edge in edges:
        adjacency.setdefault(edge.source, []).append(edge.target)
    seen: set[str] = set()
    stack = [start]
    while stack:
        current = stack.pop()
        for neighbor in adjacency.get(current, []):
            if neighbor not in seen:
                seen.add(neighbor)
                stack.append(neighbor)
    return seen


def resolve_inputs(
    node: WFNode,
    nodes: list[WFNode],
    edges: list[WFEdge],
    outputs_by_node: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    spec = get_spec(node.type)
    if spec is None:
        raise GraphError(f"unknown node type: {node.type}")
    by_id = {item.id: item for item in nodes}
    inputs: dict[str, Any] = {}
    for port in spec.inputs:
        incoming = next(
            (
                edge
                for edge in edges
                if edge.target == node.id and edge.target_port == port.name
            ),
            None,
        )
        if incoming is None:
            if port.required:
                raise GraphError(f"missing required input: {node.id}.{port.name}")
            continue
        source = by_id.get(incoming.source)
        if source is None:
            raise GraphError(f"missing source node: {incoming.source}")
        inputs[port.name] = outputs_by_node.get(source.id, {}).get(incoming.source_port)
    return inputs
```

`app/validation.py` 追加：

```python
def validate_for_run(nodes: list[WFNode], edges: list[WFEdge]) -> list[ValidationError]:
    errors = validate_graph(nodes, edges)
    for node in nodes:
        spec = get_spec(node.type)
        if spec is None:
            continue
        for port in spec.inputs:
            if not port.required:
                continue
            incoming = [
                edge
                for edge in edges
                if edge.target == node.id and edge.target_port == port.name
            ]
            if len(incoming) != 1:
                errors.append(
                    ValidationError(
                        "E_REQUIRED_INPUT_MISSING",
                        f"节点 {node.id} 缺少必填输入 {port.name}",
                        f"nodes/{node.id}/{port.name}",
                    )
                )
    return errors
```

`app/engine/state.py`：

```python
from typing import Literal

Status = Literal["pending", "queued", "running", "success", "failed", "skipped"]

RUN_TRANSITIONS = {
    "pending": {"queued"},
    "queued": {"running", "failed"},
    "running": {"success", "failed"},
    "success": set(),
    "failed": {"queued"},
}

NODE_TRANSITIONS = {
    "pending": {"queued"},
    "queued": {"running", "skipped"},
    "running": {"success", "failed"},
    "success": set(),
    "failed": set(),
    "skipped": set(),
}


def assert_transition(current: str, new: str, transitions: dict[str, set[str]]) -> None:
    if new not in transitions.get(current, set()):
        raise ValueError(f"invalid status transition: {current} -> {new}")
```

`app/engine/events.py`：

```python
import threading
from typing import Any

from sqlalchemy.engine import Engine
from sqlmodel import Session, func, select

from app.models import RunEvent, RunEventRecord, utcnow


class RunEventWriter:
    def __init__(self, engine: Engine, run_id: str):
        self._engine = engine
        self._run_id = run_id
        self._lock = threading.Lock()

    def emit(
        self,
        event_type: str,
        *,
        node_id: str | None = None,
        attempt: int | None = None,
        data: dict[str, Any] | None = None,
    ) -> RunEvent:
        with self._lock, Session(self._engine) as session:
            current = session.exec(
                select(func.max(RunEventRecord.seq)).where(
                    RunEventRecord.run_id == self._run_id
                )
            ).one()
            seq = int(current or 0) + 1
            ts = utcnow()
            record = RunEventRecord(
                run_id=self._run_id,
                seq=seq,
                type=event_type,
                payload={
                    "nodeId": node_id,
                    "attempt": attempt,
                    "ts": ts.isoformat(),
                    "data": data or {},
                },
            )
            session.add(record)
            session.commit()
            return RunEvent(
                run_id=self._run_id,
                node_id=node_id,
                attempt=attempt,
                seq=seq,
                ts=ts,
                type=event_type,
                data=data or {},
            )


def list_events(session: Session, run_id: str, after_seq: int = 0) -> list[RunEvent]:
    records = session.exec(
        select(RunEventRecord)
        .where(RunEventRecord.run_id == run_id, RunEventRecord.seq > after_seq)
        .order_by(RunEventRecord.seq)
    ).all()
    return [
        RunEvent(
            run_id=record.run_id,
            node_id=record.payload.get("nodeId"),
            attempt=record.payload.get("attempt"),
            seq=record.seq,
            ts=record.created_at,
            type=record.type,
            data=record.payload.get("data", {}),
        )
        for record in records
    ]
```

- [ ] **Step 4: 运行测试并提交**

```bash
.venv/bin/python -m pytest tests/test_engine_graph.py tests/test_engine_events.py tests/test_validation.py -q
.venv/bin/python -m pytest -q
git add apps/server
git commit -m "feat(server): add run graph utilities, state machine and event writer"
```

---

## Task 3：节点执行器与 Review

**Files:**
- Create: `apps/server/app/engine/executors.py`
- Create: `apps/server/tests/test_executors.py`

**Interfaces:**
- Produces: `NodeContext`、`NodeFailed`、`Executor`、`EXECUTORS`、`get_executor(node_type)`。
- `agent.review` 失败抛 `NodeFailed(reasons)`。

- [ ] **Step 1: 写 failing 测试**

`tests/test_executors.py`：

```python
import asyncio
import json

import pytest

from app.engine.executors import NodeContext, NodeFailed, get_executor
from app.llm.mock import MockLLMClient


def ctx() -> NodeContext:
    return NodeContext(
        run_id="r1",
        node_id="n1",
        attempt=1,
        llm=MockLLMClient(),
        log=lambda level, message: None,
    )


def run(executor, inputs, config):
    return asyncio.run(executor(ctx(), inputs, config))


def test_task_input_outputs_text() -> None:
    output = run(get_executor("task.input"), {}, {"text": "hello"})
    assert output == {"text": "hello"}


def test_requirement_returns_spec_json() -> None:
    output = run(get_executor("agent.requirement"), {"input": "make a game"}, {})
    assert output["spec"]["features"]


def test_art_returns_image_and_manifest() -> None:
    output = run(get_executor("agent.art"), {"spec": {"title": "x"}}, {})
    assert output["image"].startswith("data:image/svg+xml")
    assert output["asset_manifest"]["sprites"]


def test_code_returns_python_code() -> None:
    output = run(
        get_executor("agent.code"),
        {"spec": {"title": "x"}, "asset_manifest": {"sprites": []}},
        {},
    )
    compile(output["code"], "<code>", "exec")


def test_review_passes_valid_outputs() -> None:
    output = run(
        get_executor("agent.review"),
        {
            "spec": {"features": ["move"]},
            "image": "data:image/svg+xml,x",
            "code": "x = 1\n",
        },
        {},
    )
    assert output["report"]["passed"] is True


def test_review_allows_disconnected_optional_image() -> None:
    output = run(
        get_executor("agent.review"),
        {"spec": {"features": ["move"]}, "code": "x = 1\n"},
        {},
    )
    assert output["report"]["passed"] is True


@pytest.mark.parametrize(
    "inputs",
    [
        {"spec": {"features": ["move"]}, "image": "", "code": "x = 1\n"},
        {"spec": {"features": ["move"]}, "image": "x", "code": ""},
        {"spec": {"features": ["move"]}, "image": "x", "code": "def broken(:\n"},
        {"spec": {"features": []}, "image": "x", "code": "x = 1\n"},
    ],
)
def test_review_fails_with_reasons(inputs) -> None:
    with pytest.raises(NodeFailed) as exc:
        run(get_executor("agent.review"), inputs, {})
    assert exc.value.reasons
```

- [ ] **Step 2: 运行并确认失败**

```bash
.venv/bin/python -m pytest tests/test_executors.py -q
```

- [ ] **Step 3: 实现执行器**

`app/engine/executors.py`：

```python
import ast
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from app.llm.base import LLMClient, LLMRequest


class NodeFailed(Exception):
    def __init__(self, message: str, reasons: list[str] | None = None):
        super().__init__(message)
        self.reasons = reasons or []


@dataclass
class NodeContext:
    run_id: str
    node_id: str
    attempt: int
    llm: LLMClient
    log: Callable[[str, str], None]
    tokens: int = 0
    cost: float = 0.0


Executor = Callable[[NodeContext, dict[str, Any], dict[str, Any]], Awaitable[dict[str, Any]]]


async def execute_task_input(ctx: NodeContext, inputs: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    return {"text": str(config.get("text", ""))}


async def execute_requirement(ctx: NodeContext, inputs: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    prompt = (
        f"{config.get('prompt', '')}\n\n需求：{inputs.get('input', '')}\n"
        "请返回 JSON 对象，包含 title 和 features 数组。"
    )
    result = await ctx.llm.complete(
        LLMRequest(
            purpose="requirement",
            prompt=prompt,
            model=str(config.get("model", "mock-model")),
            tools=tuple(config.get("tools", [])),
        )
    )
    ctx.tokens += result.tokens
    ctx.cost += result.cost
    try:
        spec = __import__("json").loads(result.text)
    except Exception as exc:
        raise NodeFailed("需求分析输出不是合法 JSON", [str(exc)]) from exc
    if not isinstance(spec, dict):
        raise NodeFailed("需求分析输出必须是 JSON 对象")
    return {"spec": spec}


async def execute_art(ctx: NodeContext, inputs: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    prompt = (
        f"{config.get('prompt', '')}\n\n需求：{inputs.get('spec')}\n"
        "请返回 JSON 对象，包含 image 字符串与 asset_manifest 对象。"
    )
    result = await ctx.llm.complete(
        LLMRequest(
            purpose="art",
            prompt=prompt,
            model=str(config.get("model", "mock-model")),
            tools=tuple(config.get("tools", [])),
        )
    )
    ctx.tokens += result.tokens
    ctx.cost += result.cost
    try:
        data = __import__("json").loads(result.text)
    except Exception as exc:
        raise NodeFailed("美术输出不是合法 JSON", [str(exc)]) from exc
    if not isinstance(data, dict) or not data.get("image") or not isinstance(data.get("asset_manifest"), dict):
        raise NodeFailed("美术输出缺少 image 或 asset_manifest")
    return {"image": data["image"], "asset_manifest": data["asset_manifest"]}


async def execute_code(ctx: NodeContext, inputs: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    prompt = (
        f"{config.get('prompt', '')}\n\n需求：{inputs.get('spec')}\n"
        f"素材：{inputs.get('asset_manifest')}\n请只返回可运行的 Python 代码。"
    )
    result = await ctx.llm.complete(
        LLMRequest(
            purpose="code",
            prompt=prompt,
            model=str(config.get("model", "mock-model")),
            tools=tuple(config.get("tools", [])),
        )
    )
    ctx.tokens += result.tokens
    ctx.cost += result.cost
    code = result.text.strip()
    if code.startswith("```"):
        lines = [line for line in code.splitlines() if not line.strip().startswith("```")]
        code = "\n".join(lines).strip()
    if not code:
        raise NodeFailed("代码输出为空")
    return {"code": code}


async def execute_review(ctx: NodeContext, inputs: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    reasons: list[str] = []
    raw_code = inputs.get("code")
    raw_image = inputs.get("image")
    code = raw_code if isinstance(raw_code, str) else ""
    image = raw_image if isinstance(raw_image, str) else ""
    spec = inputs.get("spec")
    # image 端口在注册表中是可选的：未连接时不检查；连接了但为空才失败。
    if "image" in inputs and not image:
        reasons.append("缺少美术图片")
    if not code:
        reasons.append("代码为空")
    else:
        try:
            ast.parse(code)
        except SyntaxError as exc:
            reasons.append(f"代码语法错误: {exc.msg}")
    if not isinstance(spec, dict) or not spec.get("features"):
        reasons.append("需求缺少 features 清单")
    if reasons:
        raise NodeFailed("Review 未通过", reasons)
    return {"report": {"passed": True, "reasons": []}}


EXECUTORS: dict[str, Executor] = {
    "task.input": execute_task_input,
    "agent.requirement": execute_requirement,
    "agent.art": execute_art,
    "agent.code": execute_code,
    "agent.review": execute_review,
}


def get_executor(node_type: str) -> Executor:
    executor = EXECUTORS.get(node_type)
    if executor is None:
        raise NodeFailed(f"没有节点执行器: {node_type}")
    return executor
```

- [ ] **Step 4: 运行测试并提交**

```bash
.venv/bin/python -m pytest tests/test_executors.py -q
.venv/bin/python -m pytest -q
git add apps/server
git commit -m "feat(server): add node executors and review validation"
```

---

## Task 4：故障注入与运行执行器

**Files:**
- Create: `apps/server/app/engine/faults.py`
- Create: `apps/server/app/engine/runner.py`
- Create: `apps/server/tests/test_faults.py`
- Create: `apps/server/tests/test_run_executor.py`
- Modify: `apps/server/tests/helpers.py`（新增 demo workflow/seed 与带表的内存 engine）

**Interfaces:**
- Produces: `FaultInjector(engine, run_id).consume(node_id) -> FaultKind | None`。
- Produces: `RunExecutor(engine, llm_client, sleep=asyncio.sleep)`，方法 `async execute(run_id)` / `async resume(run_id, from_node_id)`。
- 每个 attempt 一条 `node_runs`；重试/恢复 attempt+1；上游成功节点恢复时不执行。

- [ ] **Step 1: 写 failing 故障/执行测试**

`tests/test_faults.py`：

```python
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel

from app.engine.faults import FaultInjector
from app.models import RunRecord


def test_fault_is_consumed_once() -> None:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        run = RunRecord(
            workflow_id="w1",
            status="queued",
            workflow_snapshot={},
            faults=[{"nodeId": "n1", "kind": "error", "times": 1}],
        )
        session.add(run)
        session.commit()
        session.refresh(run)
        run_id = run.id

    injector = FaultInjector(engine, run_id)
    assert injector.consume("n1") == "error"
    assert injector.consume("n1") is None
```

先扩展测试 helpers：

```python
# tests/helpers.py 追加
from sqlmodel import Session, SQLModel

from app.models import RunRecord, WorkflowRecord


def make_run_engine():
    engine = make_test_engine()
    SQLModel.metadata.create_all(engine)
    return engine


def demo_graph(code_retry_max: int = 0) -> dict:
    return {
        "nodes": [
            {"id": "task", "type": "task.input", "position": {"x": 0, "y": 0}, "config": {"text": "make a game"}},
            {"id": "req", "type": "agent.requirement", "position": {"x": 0, "y": 0}, "config": {}},
            {"id": "art", "type": "agent.art", "position": {"x": 0, "y": 0}, "config": {}},
            {
                "id": "code",
                "type": "agent.code",
                "position": {"x": 0, "y": 0},
                "config": {"retry": {"max": code_retry_max, "backoffMs": 0}},
            },
            {"id": "review", "type": "agent.review", "position": {"x": 0, "y": 0}, "config": {}},
        ],
        "edges": [
            {"id": "e1", "source": "task", "sourcePort": "text", "target": "req", "targetPort": "input"},
            {"id": "e2", "source": "req", "sourcePort": "spec", "target": "art", "targetPort": "spec"},
            {"id": "e3", "source": "req", "sourcePort": "spec", "target": "code", "targetPort": "spec"},
            {"id": "e4", "source": "art", "sourcePort": "asset_manifest", "target": "code", "targetPort": "asset_manifest"},
            {"id": "e5", "source": "code", "sourcePort": "code", "target": "review", "targetPort": "code"},
            {"id": "e6", "source": "req", "sourcePort": "spec", "target": "review", "targetPort": "spec"},
            {"id": "e7", "source": "art", "sourcePort": "image", "target": "review", "targetPort": "image"},
        ],
    }


def seed_demo_workflow(engine, code_retry_max: int = 0) -> str:
    with Session(engine) as session:
        record = WorkflowRecord(name="demo", graph=demo_graph(code_retry_max))
        session.add(record)
        session.commit()
        session.refresh(record)
        return record.id


def wait_for_run(client, run_id: str) -> dict:
    import time

    for _ in range(40):
        detail = client.get(f"/api/runs/{run_id}").json()
        if detail["status"] in {"success", "failed"}:
            return detail
        time.sleep(0.05)
    raise AssertionError(f"run did not finish: {run_id}")


def create_run_record(engine, workflow_id: str, faults=None, llm_mode: str = "mock") -> RunRecord:
    with Session(engine) as session:
        workflow = session.get(WorkflowRecord, workflow_id)
        run = RunRecord(
            workflow_id=workflow_id,
            workflow_snapshot={
                "name": workflow.name,
                "version": workflow.version,
                "nodes": workflow.graph.get("nodes", []),
                "edges": workflow.graph.get("edges", []),
            },
            status="queued",
            llm_mode=llm_mode,
            faults=[fault.model_dump(by_alias=True) for fault in (faults or [])],
        )
        session.add(run)
        session.commit()
        session.refresh(run)
        return run
```

`tests/test_run_executor.py`：

```python
import asyncio

from sqlmodel import Session, select

from app.engine.runner import RunExecutor
from app.llm.mock import MockLLMClient
from app.models import (
    FaultSpec,
    NodeRunRecord,
    RunEventRecord,
    RunRecord,
    WorkflowRecord,
)
from tests.helpers import (
    create_run_record,
    demo_graph,
    make_run_engine,
    seed_demo_workflow,
)


async def no_sleep(_: float) -> None:
    return None


def run_once(engine, workflow_id: str, faults=None) -> str:
    executor = RunExecutor(engine, MockLLMClient(), sleep=no_sleep)
    run = create_run_record(engine, workflow_id, faults or [])
    asyncio.run(executor.execute(run.id))
    return run.id


def node_attempts(engine, run_id: str, node_id: str) -> list[NodeRunRecord]:
    with Session(engine) as session:
        return session.exec(
            select(NodeRunRecord)
            .where(NodeRunRecord.run_id == run_id, NodeRunRecord.node_id == node_id)
            .order_by(NodeRunRecord.attempt)
        ).all()


def test_successful_run_emits_contiguous_events() -> None:
    engine = make_run_engine()
    workflow_id = seed_demo_workflow(engine)
    run_id = run_once(engine, workflow_id)

    with Session(engine) as session:
        assert session.get(RunRecord, run_id).status == "success"
        events = session.exec(
            select(RunEventRecord)
            .where(RunEventRecord.run_id == run_id)
            .order_by(RunEventRecord.seq)
        ).all()

    assert [event.seq for event in events] == list(range(1, len(events) + 1))
    assert events[0].type == "run_started"
    assert events[-1].type == "run_finished"
    assert "node_succeeded" in {event.type for event in events}


def test_retry_then_success() -> None:
    engine = make_run_engine()
    workflow_id = seed_demo_workflow(engine, code_retry_max=1)
    run_id = run_once(
        engine,
        workflow_id,
        [FaultSpec(node_id="code", kind="error", times=1)],
    )

    attempts = node_attempts(engine, run_id, "code")
    assert [(item.attempt, item.status) for item in attempts] == [
        (1, "failed"),
        (2, "success"),
    ]
    with Session(engine) as session:
        assert session.get(RunRecord, run_id).status == "success"


def test_retry_exhausted_skips_downstream() -> None:
    engine = make_run_engine()
    workflow_id = seed_demo_workflow(engine, code_retry_max=0)
    run_id = run_once(
        engine,
        workflow_id,
        [FaultSpec(node_id="code", kind="error", times=1)],
    )

    assert node_attempts(engine, run_id, "code")[-1].status == "failed"
    assert node_attempts(engine, run_id, "review")[-1].status == "skipped"
    with Session(engine) as session:
        assert session.get(RunRecord, run_id).status == "failed"


def test_bad_output_fails_review() -> None:
    engine = make_run_engine()
    workflow_id = seed_demo_workflow(engine, code_retry_max=0)
    run_id = run_once(
        engine,
        workflow_id,
        [FaultSpec(node_id="code", kind="bad_output", times=1)],
    )

    assert node_attempts(engine, run_id, "code")[-1].status == "success"
    review = node_attempts(engine, run_id, "review")[-1]
    assert review.status == "failed"
    assert "代码为空" in " ".join(review.error["reasons"])


def test_snapshot_is_isolated_from_later_workflow_edits() -> None:
    engine = make_run_engine()
    workflow_id = seed_demo_workflow(engine)
    run_id = run_once(engine, workflow_id)

    with Session(engine) as session:
        workflow = session.get(WorkflowRecord, workflow_id)
        workflow.graph = demo_graph()
        workflow.graph["name"] = "changed"
        session.add(workflow)
        session.commit()

        run = session.get(RunRecord, run_id)
        assert run.status == "success"
        assert run.workflow_snapshot["name"] == "demo"
        assert node_attempts(engine, run_id, "code")[-1].output["code"]
```

- [ ] **Step 2: 运行并确认失败**

```bash
.venv/bin/python -m pytest tests/test_faults.py tests/test_run_executor.py -q
```

- [ ] **Step 3: 实现 FaultInjector**

`app/engine/faults.py`：

```python
import threading

from sqlalchemy.engine import Engine
from sqlmodel import Session

from app.models import FaultKind, FaultSpec, RunRecord


class FaultInjector:
    def __init__(self, engine: Engine, run_id: str):
        self._engine = engine
        self._run_id = run_id
        self._lock = threading.Lock()

    def consume(self, node_id: str) -> FaultKind | None:
        with self._lock, Session(self._engine) as session:
            run = session.get(RunRecord, self._run_id)
            if run is None:
                return None
            faults = [FaultSpec.model_validate(item) for item in run.faults]
            for index, fault in enumerate(faults):
                if fault.node_id == node_id and fault.times > 0:
                    remaining = fault.times - 1
                    faults[index] = fault.model_copy(update={"times": remaining})
                    run.faults = [item.model_dump(by_alias=True) for item in faults]
                    session.add(run)
                    session.commit()
                    return fault.kind
            return None
```

- [ ] **Step 4: 实现 RunExecutor**

```python
import asyncio
from typing import Any

from sqlmodel import Session, func, select

from app.engine.events import RunEventWriter
from app.engine.executors import NodeContext, NodeFailed, get_executor
from app.engine.faults import FaultInjector
from app.engine.graph import downstream_ids, resolve_inputs, topological_order
from app.engine.state import NODE_TRANSITIONS, RUN_TRANSITIONS, assert_transition
from app.models import NodeRunRecord, RunRecord, WFEdge, WFNode, utcnow


class RunNotFound(Exception):
    pass


class NodeNotFound(Exception):
    pass


class ResumeUpstreamNotSuccess(Exception):
    pass


class RunNotResumable(Exception):
    pass


def latest_node_runs(session: Session, run_id: str) -> dict[str, NodeRunRecord]:
    records = session.exec(
        select(NodeRunRecord).where(NodeRunRecord.run_id == run_id)
    ).all()
    latest: dict[str, NodeRunRecord] = {}
    for record in records:
        current = latest.get(record.node_id)
        if current is None or record.attempt > current.attempt:
            latest[record.node_id] = record
    return latest


class RunExecutor:
    def __init__(self, engine, llm_client, sleep=asyncio.sleep):
        self._engine = engine
        self._llm = llm_client
        self._sleep = sleep

    async def execute(self, run_id: str) -> None:
        try:
            await self._run(run_id, from_node_id=None)
        except Exception:
            self._fail_run(run_id)
            raise

    async def resume(self, run_id: str, from_node_id: str) -> None:
        try:
            await self._run(run_id, from_node_id=from_node_id)
        except Exception:
            self._fail_run(run_id)
            raise

    def _fail_run(self, run_id: str) -> None:
        with Session(self._engine) as session:
            run = session.get(RunRecord, run_id)
            if run is None or run.status in {"success", "failed"}:
                return
        # 与主流程一致：先发 run_finished，再提交状态。
        RunEventWriter(self._engine, run_id).emit(
            "run_finished",
            data={"status": "failed", "durationMs": 0},
        )
        with Session(self._engine) as session:
            run = session.get(RunRecord, run_id)
            if run is None:
                return
            run.status = "failed"
            run.ended_at = utcnow()
            session.add(run)
            session.commit()

    def _load_graph(self, run: RunRecord) -> tuple[list[WFNode], list[WFEdge]]:
        snapshot = run.workflow_snapshot
        nodes = [WFNode.model_validate(item) for item in snapshot.get("nodes", [])]
        edges = [WFEdge.model_validate(item) for item in snapshot.get("edges", [])]
        return nodes, edges

    def _latest_node_runs(self, run_id: str) -> dict[str, NodeRunRecord]:
        with Session(self._engine) as session:
            return latest_node_runs(session, run_id)

    def _next_attempt(self, run_id: str, node_id: str) -> int:
        with Session(self._engine) as session:
            current = session.exec(
                select(func.max(NodeRunRecord.attempt)).where(
                    NodeRunRecord.run_id == run_id,
                    NodeRunRecord.node_id == node_id,
                )
            ).one()
        return int(current or 0) + 1

    def _upstream_ids(self, node_id: str, edges: list[WFEdge]) -> set[str]:
        return {edge.source for edge in edges if edge.target == node_id}

    def _append_log(
        self,
        writer: RunEventWriter,
        node_run: NodeRunRecord,
        level: str,
        message: str,
    ) -> None:
        event = writer.emit(
            "node_log",
            node_id=node_run.node_id,
            attempt=node_run.attempt,
            data={"level": level, "message": message},
        )
        entry = {
            "ts": utcnow().isoformat(),
            "level": level,
            "message": message,
            "seq": event.seq,
        }
        # 同步更新本地对象，避免后续 merge 用旧 logs 覆盖已写入的日志。
        node_run.logs = [*node_run.logs, entry]
        self._save_node_run(node_run)

    def _save_node_run(self, node_run: NodeRunRecord) -> None:
        with Session(self._engine) as session:
            # merge 按主键插入或更新；每次尝试都可能在新的 Session 中保存。
            session.merge(node_run)
            session.commit()

    def _validate_outputs(self, node_type: str, output: dict[str, Any]) -> None:
        from app.registry.specs import get_spec

        spec = get_spec(node_type)
        if spec is None:
            raise NodeFailed(f"未知节点类型: {node_type}")
        missing = [port.name for port in spec.outputs if port.name not in output]
        if missing:
            raise NodeFailed(f"节点输出缺少端口: {', '.join(missing)}")

    def _bad_output(self, node_type: str, output: dict[str, Any]) -> dict[str, Any]:
        if node_type == "agent.code":
            return {**output, "code": ""}
        if node_type == "agent.art":
            return {**output, "image": ""}
        return {}

    async def _run(self, run_id: str, from_node_id: str | None) -> None:
        with Session(self._engine) as session:
            run = session.get(RunRecord, run_id)
            if run is None:
                raise RunNotFound(run_id)
            nodes, edges = self._load_graph(run)
            by_id = {node.id: node for node in nodes}
            if from_node_id is not None and from_node_id not in by_id:
                raise NodeNotFound(from_node_id)
            latest = self._latest_node_runs(run_id)
            affected = (
                {from_node_id} | downstream_ids(from_node_id, edges)
                if from_node_id is not None
                else set(by_id)
            )
            if from_node_id is not None:
                for upstream in self._upstream_ids(from_node_id, edges):
                    record = latest.get(upstream)
                    if record is None or record.status != "success":
                        raise ResumeUpstreamNotSuccess(upstream)
            if run.status == "failed":
                assert_transition("failed", "queued", RUN_TRANSITIONS)
                run.status = "queued"
            assert_transition(run.status, "running", RUN_TRANSITIONS)
            run.status = "running"
            run.started_at = run.started_at or utcnow()
            run.ended_at = None
            session.add(run)
            session.commit()

        execution_started_at = utcnow()
        writer = RunEventWriter(self._engine, run_id)
        writer.emit(
            "run_started",
            data={
                "status": "running",
                **({"resumed": True, "fromNodeId": from_node_id} if from_node_id else {}),
            },
        )

        injector = FaultInjector(self._engine, run_id)
        latest = self._latest_node_runs(run_id)
        outputs: dict[str, dict[str, Any]] = {
            node_id: record.output
            for node_id, record in latest.items()
            if record.status == "success"
        }
        failed: set[str] = set()
        skipped: set[str] = set()

        for node_id in topological_order(nodes, edges):
            if node_id not in affected:
                continue
            node = by_id[node_id]
            upstreams = self._upstream_ids(node_id, edges)
            if any(upstream in failed or upstream in skipped for upstream in upstreams):
                attempt = self._next_attempt(run_id, node_id)
                node_run = NodeRunRecord(
                    run_id=run_id,
                    node_id=node_id,
                    attempt=attempt,
                    status="skipped",
                    input={},
                    output={},
                    logs=[],
                    error={"message": "上游失败或跳过"},
                    started_at=utcnow(),
                    ended_at=utcnow(),
                )
                self._save_node_run(node_run)
                writer.emit(
                    "node_skipped",
                    node_id=node_id,
                    attempt=attempt,
                    data={"reason": "上游失败或跳过"},
                )
                skipped.add(node_id)
                continue

            try:
                inputs = resolve_inputs(node, nodes, edges, outputs)
            except Exception as exc:
                attempt = self._next_attempt(run_id, node_id)
                node_run = NodeRunRecord(
                    run_id=run_id,
                    node_id=node_id,
                    attempt=attempt,
                    status="failed",
                    input={},
                    output={},
                    logs=[],
                    error={"message": str(exc), "reasons": []},
                    started_at=utcnow(),
                    ended_at=utcnow(),
                )
                self._save_node_run(node_run)
                writer.emit(
                    "node_failed",
                    node_id=node_id,
                    attempt=attempt,
                    data={"error": node_run.error, "durationMs": 0},
                )
                failed.add(node_id)
                continue

            result = await self._execute_node(
                run_id, node, inputs, writer, injector
            )
            if result is None:
                failed.add(node_id)
            else:
                outputs[node_id] = result

        latest = self._latest_node_runs(run_id)
        run_status = (
            "failed"
            if any(record.status == "failed" for record in latest.values())
            else "success"
        )
        ended_at = utcnow()
        # 本次执行净耗时：恢复时从本次恢复开始算，不包含上次失败后的等待。
        duration_ms = int(
            (ended_at - execution_started_at).total_seconds() * 1000
        )

        # 先写 run_finished，再提交 run 状态。这样 SSE 不会因状态先结束而漏掉最终事件。
        writer.emit(
            "run_finished",
            data={"status": run_status, "durationMs": duration_ms},
        )
        with Session(self._engine) as session:
            run = session.get(RunRecord, run_id)
            if run is not None:
                run.status = run_status
                run.ended_at = ended_at
                session.add(run)
                session.commit()

    async def _execute_node(
        self,
        run_id: str,
        node: WFNode,
        inputs: dict[str, Any],
        writer: RunEventWriter,
        injector: FaultInjector,
    ) -> dict[str, Any] | None:
        config = node.config or {}
        retry = config.get("retry") or {}
        max_retries = int(retry.get("max", 0))
        backoff_ms = int(retry.get("backoffMs", 0))
        base_attempt = self._next_attempt(run_id, node.id)

        for offset in range(max_retries + 1):
            attempt = base_attempt + offset
            node_run = NodeRunRecord(
                run_id=run_id,
                node_id=node.id,
                attempt=attempt,
                status="queued",
                input=inputs,
                output={},
                logs=[],
                error=None,
                started_at=None,
                ended_at=None,
            )
            self._save_node_run(node_run)
            writer.emit("node_queued", node_id=node.id, attempt=attempt, data={"status": "queued"})

            node_run.status = "running"
            node_run.started_at = utcnow()
            assert_transition("queued", "running", NODE_TRANSITIONS)
            self._save_node_run(node_run)
            writer.emit("node_started", node_id=node.id, attempt=attempt, data={"status": "running"})

            ctx = NodeContext(
                run_id=run_id,
                node_id=node.id,
                attempt=attempt,
                llm=self._llm,
                log=lambda level, message: self._append_log(writer, node_run, level, message),
            )
            fault = injector.consume(node.id)
            timeout_ms = int(config.get("timeoutMs", 60000))
            try:
                executor = get_executor(node.type)
                if fault == "error":
                    raise NodeFailed("故障注入：error")
                if fault == "timeout":
                    raise TimeoutError("故障注入：timeout")
                output = await asyncio.wait_for(
                    executor(ctx, inputs, config),
                    timeout=timeout_ms / 1000,
                )
                if fault == "bad_output":
                    output = self._bad_output(node.type, output)
                self._validate_outputs(node.type, output)
                node_run.status = "success"
                node_run.output = output
                node_run.tokens = ctx.tokens
                node_run.cost = ctx.cost
                node_run.ended_at = utcnow()
                self._save_node_run(node_run)
                writer.emit(
                    "node_succeeded",
                    node_id=node.id,
                    attempt=attempt,
                    data={
                        "output": output,
                        "tokens": ctx.tokens,
                        "cost": ctx.cost,
                        "durationMs": int(
                            (node_run.ended_at - node_run.started_at).total_seconds() * 1000
                        ),
                    },
                )
                return output
            except Exception as exc:
                reasons = getattr(exc, "reasons", [])
                message = (
                    f"节点执行超过 {timeout_ms / 1000:g} 秒"
                    if isinstance(exc, TimeoutError)
                    else str(exc)
                )
                error = {"message": message, "reasons": list(reasons)}
                node_run.status = "failed"
                node_run.error = error
                node_run.ended_at = utcnow()
                self._save_node_run(node_run)
                writer.emit(
                    "node_failed",
                    node_id=node.id,
                    attempt=attempt,
                    data={
                        "error": error,
                        "durationMs": int(
                            (node_run.ended_at - node_run.started_at).total_seconds() * 1000
                        ),
                    },
                )
                if offset < max_retries:
                    self._append_log(writer, node_run, "warn", f"重试 {offset + 1}/{max_retries}")
                    await self._sleep(backoff_ms / 1000)
                    continue
                return None
        return None
```

> 说明：`node_run` 从 queued → running → success/failed；每次重试新建一条 attempt。恢复时 `_next_attempt` 基于历史最大 attempt，上游成功节点不在 `affected` 集合中，因此不会创建新 attempt。最终 run 状态由所有节点最新 attempt 决定，避免其他分支失败被忽略。

实现要点补充：

- 每个节点执行用 `asyncio.wait_for(..., timeout=timeoutMs/1000)`；`config.timeoutMs` 默认 60000，防止 live LLM 挂住导致 run 永远 running。超时走正常 failed + retry。
- `resolve_inputs` 抛 `GraphError` 时，也要为当前节点写一条 failed node_run + `node_failed`，不要把异常抛到后台任务顶层。
- `get_executor` 抛 `NodeFailed` 时同样按节点失败处理。
- `_execute_node` 的 `except Exception` 已覆盖执行器/Review/输出校验；`_run` 外层再加一层防御：若后台任务仍异常，把 run 置为 failed 并写 `run_finished`，避免永远停在 running。

- [ ] **Step 5: 运行测试并提交**

```bash
.venv/bin/python -m pytest tests/test_faults.py tests/test_run_executor.py -q
.venv/bin/python -m pytest -q
git add apps/server
git commit -m "feat(server): add run executor with retries and fault injection"
```

---

## Task 5：Runs API、快照与运行前必填输入校验

**Files:**
- Create: `apps/server/app/services/__init__.py`
- Create: `apps/server/app/services/runs.py`
- Create: `apps/server/app/api/runs.py`
- Modify: `apps/server/app/factory.py`
- Modify: `apps/server/tests/conftest.py`（注入 MockLLMClient、提供 completed_run_id）
- Create: `apps/server/tests/test_runs_api.py`

**Interfaces:**
- Produces: `create_run(engine, workflow_id, faults, llm_mode="mock") -> RunRecord`、`get_run_detail`、`list_run_summaries`、`mark_orphan_runs_failed`。
- Produces: `POST /api/workflows/{workflow_id}/runs`、`GET /api/workflows/{workflow_id}/runs`、`GET /api/runs/{run_id}`、`POST /api/runs/{run_id}/resume`。
- `RunExecutor` 注入 `app.state.run_executor`。

- [ ] **Step 1: 写 failing API 测试**

`tests/conftest.py`（替换 Phase 1 的 `client` fixture）：

```python
import pytest
from fastapi.testclient import TestClient

from app.factory import create_app
from app.llm.mock import MockLLMClient
from tests.helpers import demo_graph, make_test_engine, wait_for_run


@pytest.fixture()
def client() -> TestClient:
    return TestClient(
        create_app(
            make_test_engine(),
            llm_client=MockLLMClient(),
            llm_mode="mock",
        )
    )


@pytest.fixture()
def completed_run_id(client: TestClient) -> str:
    workflow = client.post(
        "/api/workflows",
        json={"name": "demo", **demo_graph()},
    ).json()
    response = client.post(f"/api/workflows/{workflow['id']}/runs", json={})
    assert response.status_code == 201
    run_id = response.json()["id"]
    wait_for_run(client, run_id)
    return run_id
```

`tests/test_runs_api.py`：

```python
from tests.helpers import demo_graph, wait_for_run


def test_start_run_completes(client):
    workflow = client.post(
        "/api/workflows",
        json={"name": "demo", **demo_graph()},
    ).json()
    response = client.post(f"/api/workflows/{workflow['id']}/runs", json={})
    assert response.status_code == 201

    detail = wait_for_run(client, response.json()["id"])
    assert detail["status"] == "success"
    assert detail["llmMode"] == "mock"
    assert detail["nodeRuns"]
    assert detail["lastEventSeq"] >= 1


def test_workflow_not_found(client):
    response = client.post("/api/workflows/missing/runs", json={})
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "E_WORKFLOW_NOT_FOUND"


def test_start_run_rejects_missing_required_inputs(client):
    workflow = client.post(
        "/api/workflows",
        json={
            "name": "incomplete",
            "nodes": [
                {
                    "id": "code",
                    "type": "agent.code",
                    "position": {"x": 0, "y": 0},
                    "config": {},
                }
            ],
            "edges": [],
        },
    ).json()
    response = client.post(f"/api/workflows/{workflow['id']}/runs", json={})
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail["code"] == "E_INVALID_RUN_GRAPH"
    assert "E_REQUIRED_INPUT_MISSING" in {
        error["code"] for error in detail["errors"]
    }


def test_empty_workflow_rejected(client):
    workflow = client.post(
        "/api/workflows",
        json={"name": "empty", "nodes": [], "edges": []},
    ).json()
    response = client.post(f"/api/workflows/{workflow['id']}/runs", json={})
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert "E_EMPTY_WORKFLOW" in {error["code"] for error in detail["errors"]}


def test_unknown_fault_node_rejected(client):
    workflow = client.post(
        "/api/workflows",
        json={"name": "demo", **demo_graph()},
    ).json()
    response = client.post(
        f"/api/workflows/{workflow['id']}/runs",
        json={"faults": [{"nodeId": "missing", "kind": "error", "times": 1}]},
    )
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert "E_BAD_REF" in {error["code"] for error in detail["errors"]}


def test_snapshot_isolated_from_workflow_edits(client):
    workflow = client.post(
        "/api/workflows",
        json={"name": "demo", **demo_graph()},
    ).json()
    run = client.post(f"/api/workflows/{workflow['id']}/runs", json={}).json()
    before = wait_for_run(client, run["id"])

    updated = client.put(
        f"/api/workflows/{workflow['id']}",
        json={
            "name": "changed",
            "version": workflow["version"],
            "nodes": [],
            "edges": [],
        },
    )
    assert updated.status_code == 200

    after = client.get(f"/api/runs/{run['id']}").json()
    assert after == before


def test_list_runs(client, completed_run_id):
    detail = client.get(f"/api/runs/{completed_run_id}").json()
    response = client.get(f"/api/workflows/{detail['workflowId']}/runs")
    assert response.status_code == 200
    assert response.json()[0]["id"] == completed_run_id


def test_orphan_runs_marked_failed():
    from sqlmodel import Session, select

    from app.models import NodeRunRecord, RunEventRecord, RunRecord
    from app.services.runs import mark_orphan_runs_failed
    from tests.helpers import make_run_engine

    engine = make_run_engine()
    with Session(engine) as session:
        run = RunRecord(workflow_id="w1", status="running", workflow_snapshot={})
        session.add(run)
        session.commit()
        session.refresh(run)
        run_id = run.id
        session.add(
            NodeRunRecord(run_id=run_id, node_id="n1", attempt=1, status="running")
        )
        session.commit()

    mark_orphan_runs_failed(engine)

    with Session(engine) as session:
        assert session.get(RunRecord, run_id).status == "failed"
        node_run = session.exec(
            select(NodeRunRecord).where(NodeRunRecord.run_id == run_id)
        ).one()
        assert node_run.status == "failed"
        assert "服务重启" in node_run.error["message"]
        assert session.exec(
            select(RunEventRecord).where(
                RunEventRecord.run_id == run_id,
                RunEventRecord.type == "run_finished",
            )
        ).one()
```

- [ ] **Step 2: 运行并确认失败**

```bash
.venv/bin/python -m pytest tests/test_runs_api.py -q
```

- [ ] **Step 3: 实现 services/runs.py**

```python
class WorkflowNotFound(Exception):
    pass


class InvalidRunGraph(Exception):
    def __init__(self, errors):
        super().__init__("invalid run graph")
        self.errors = errors


def create_run(
    engine,
    workflow_id: str,
    faults: list[FaultSpec],
    llm_mode: str = "mock",
) -> RunRecord:
    with Session(engine) as session:
        workflow = session.get(WorkflowRecord, workflow_id)
        if workflow is None:
            raise WorkflowNotFound()
        graph = workflow.graph or {}
        nodes = [WFNode.model_validate(item) for item in graph.get("nodes", [])]
        edges = [WFEdge.model_validate(item) for item in graph.get("edges", [])]
        if not nodes:
            raise InvalidRunGraph(
                [ValidationError("E_EMPTY_WORKFLOW", "工作流没有节点", "nodes")]
            )
        node_ids = {node.id for node in nodes}
        bad_faults = [fault for fault in faults if fault.node_id not in node_ids]
        if bad_faults:
            raise InvalidRunGraph(
                [
                    ValidationError(
                        "E_BAD_REF",
                        f"故障注入节点不存在: {fault.node_id}",
                        "faults",
                    )
                    for fault in bad_faults
                ]
            )
        errors = validate_for_run(nodes, edges)
        if errors:
            raise InvalidRunGraph(errors)
        run = RunRecord(
            workflow_id=workflow_id,
            workflow_snapshot={
                "name": workflow.name,
                "version": workflow.version,
                "nodes": [node.model_dump(by_alias=True) for node in nodes],
                "edges": [edge.model_dump(by_alias=True) for edge in edges],
            },
            status="queued",
            llm_mode=llm_mode,
            faults=[fault.model_dump(by_alias=True) for fault in faults],
        )
        session.add(run)
        session.commit()
        session.refresh(run)
        return run
```

`services/runs.py` 需要 `from app.validation import ValidationError, validate_for_run`。同时实现 `get_run_detail(session, run_id)`、`list_run_summaries(session, workflow_id, limit)`。

启动时把孤儿运行标记 failed，避免服务重启后 run 永远停在 running/queued：

```python
from sqlalchemy import update
from sqlmodel import select

from app.engine.events import RunEventWriter
from app.models import NodeRunRecord, RunRecord, utcnow


def mark_orphan_runs_failed(engine) -> None:
    with Session(engine) as session:
        runs = session.exec(
            select(RunRecord).where(
                RunRecord.status.in_(["running", "queued"])
            )
        ).all()
        run_ids = [run.id for run in runs]

    for run_id in run_ids:
        now = utcnow()
        with Session(engine) as session:
            run = session.get(RunRecord, run_id)
            if run is None:
                continue
            run.status = "failed"
            run.ended_at = now
            # 被中断的节点行也要置为 failed，否则前端找不到“失败节点”，无法恢复。
            session.execute(
                update(NodeRunRecord)
                .where(
                    NodeRunRecord.run_id == run_id,
                    NodeRunRecord.status.in_(["running", "queued"]),
                )
                .values(
                    status="failed",
                    error={"message": "服务重启或任务被中断", "reasons": []},
                    ended_at=now,
                )
            )
            session.add(run)
            session.commit()
        # 补一条 run_finished，SSE/刷新后能看到明确结束状态。
        RunEventWriter(engine, run_id).emit(
            "run_finished",
            data={"status": "failed", "durationMs": 0},
        )
```

`factory.py` 在创建 app 后调用 `mark_orphan_runs_failed(app.state.engine)`。单用户本地应用可接受；若未来多实例部署，需要改为心跳/租约。

`get_run_detail` 必须查询 `run_events` 的最大 seq 并写入 `last_event_seq`：

```python
from sqlmodel import func, select

def get_run_detail(session: Session, run_id: str) -> RunDetail | None:
    run = session.get(RunRecord, run_id)
    if run is None:
        return None
    # 先读 seq 再读节点：若两者间有新事件，last_event_seq 偏旧，SSE 会多回放一次，
    # 前端 applyRunEvent 按 seq 幂等去重，不会重复追加日志。
    last_seq = session.exec(
        select(func.max(RunEventRecord.seq)).where(RunEventRecord.run_id == run_id)
    ).one()
    node_runs = session.exec(
        select(NodeRunRecord)
        .where(NodeRunRecord.run_id == run_id)
        .order_by(NodeRunRecord.node_id, NodeRunRecord.attempt)
    ).all()
    return RunDetail(
        id=run.id,
        workflow_id=run.workflow_id,
        status=run.status,
        llm_mode=run.llm_mode,
        faults=[FaultSpec.model_validate(item) for item in run.faults],
        started_at=run.started_at,
        ended_at=run.ended_at,
        node_runs=[NodeRun.model_validate(item, from_attributes=True) for item in node_runs],
        last_event_seq=int(last_seq or 0),
    )
```

- [ ] **Step 4: 实现 API 与 factory**

`app/api/runs.py`：

```python
@router.post("/workflows/{workflow_id}/runs", response_model=RunSummary, status_code=201)
def start_run(
    workflow_id: str,
    payload: RunCreate,
    background: BackgroundTasks,
    request: Request,
    session: Session = Depends(get_session),
):
    try:
        run = create_run(
            request.app.state.engine,
            workflow_id,
            payload.faults,
            request.app.state.llm_mode,
        )
    except WorkflowNotFound:
        raise _not_found("E_WORKFLOW_NOT_FOUND", "工作流不存在")
    except InvalidRunGraph as exc:
        raise HTTPException(
            status_code=422,
            detail={
                "code": "E_INVALID_RUN_GRAPH",
                "message": "运行前校验失败",
                "errors": [
                    {"code": error.code, "message": error.message, "path": error.path}
                    for error in exc.errors
                ],
            },
        )
    background.add_task(request.app.state.run_executor.execute, run.id)
    return to_summary(run)
```

`create_run` 使用传入的 `Engine` 创建自己的 `Session`；API 的 `session` 只用于查询/错误处理。`run_executor` 从 `app.state` 获取，测试可注入 MockLLMClient。

`app/api/runs.py` 需要从 `app.services.runs` 导入 `create_run`、`get_run_detail`、`list_run_summaries`、`validate_resume`、`WorkflowNotFound`、`InvalidRunGraph`、`RunNotFound`、`NodeNotFound`、`RunNotResumable`、`ResumeUpstreamNotSuccess`。

`to_summary` 必须带 `llm_mode`：

```python
def to_summary(run: RunRecord) -> RunSummary:
    return RunSummary(
        id=run.id,
        workflow_id=run.workflow_id,
        status=run.status,
        llm_mode=run.llm_mode,
        started_at=run.started_at,
        ended_at=run.ended_at,
    )
```

统一的 404 helper：

```python
def _not_found(code: str, message: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail={"code": code, "message": message},
    )
```

`factory.py`：

```python
from app.llm.base import LLMClient
from app.llm.factory import build_llm_client
from app.engine.runner import RunExecutor
from app.api.runs import router as runs_router
from app.services.runs import mark_orphan_runs_failed


def create_app(
    engine: Engine | None = None,
    llm_client: LLMClient | None = None,
    llm_mode: str | None = None,
) -> FastAPI:
    # ...原有 engine/app 创建逻辑（含 app.state.engine = engine）...
    mark_orphan_runs_failed(app.state.engine)
    app.state.llm_mode = llm_mode or settings.llm_mode
    app.state.llm_client = llm_client or build_llm_client(settings)
    app.state.run_executor = RunExecutor(app.state.engine, app.state.llm_client)
    app.include_router(runs_router)
    return app
```

测试通过 `create_app(engine, llm_client=MockLLMClient())` 注入；生产默认按 `LLM_MODE` 构建。

- [ ] **Step 5: 运行测试并提交**

```bash
.venv/bin/python -m pytest tests/test_runs_api.py -q
.venv/bin/python -m pytest -q
git add apps/server
git commit -m "feat(server): add runs api with workflow snapshots"
```

---

## Task 6：SSE 事件流与 Last-Event-ID

**Files:**
- Create: `apps/server/app/api/run_events.py`
- Modify: `apps/server/app/factory.py`
- Create: `apps/server/tests/test_run_events_sse.py`

**Interfaces:**
- Produces: `GET /api/runs/{run_id}/events`，`EventSourceResponse`。
- SSE `id` = seq，`event` = type，`data` = 完整 RunEvent JSON（camelCase）。

- [ ] **Step 1: 写 failing SSE 测试**

```python
def test_sse_replays_after_last_event_id(client, completed_run_id):
    response = client.get(
        f"/api/runs/{completed_run_id}/events",
        headers={"Last-Event-ID": "1"},
    )
    assert response.status_code == 200
    text = response.text
    assert "event: run_finished" in text
    assert "id: 2" in text or "id: 3" in text
```

> 若 TestClient 不缓冲 SSE，改用 `with client.stream(...) as response: lines = response.iter_lines()`，拼接后再断言；不要依赖 `.text` 的缓冲行为。

- [ ] **Step 2: 运行并确认失败**

```bash
.venv/bin/python -m pytest tests/test_run_events_sse.py -q
```

- [ ] **Step 3: 实现 SSE**

```python
from sse_starlette.sse import EventSourceResponse, ServerSentEvent

@router.get("/runs/{run_id}/events")
async def run_events(run_id: str, request: Request):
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
    last = int(last_raw)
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
            return
        if await request.is_disconnected():
            return
        await asyncio.sleep(0.1)
```

> 前端首次订阅已完成的 run 时，用 `?lastEventId={lastSeq}` 续传；浏览器 EventSource 自动重连时还会发送 `Last-Event-ID`。两者都支持。
>
> 竞态处理：执行器**先写 `run_finished`，再提交 run 状态**。SSE 即使看到状态已结束，也会按 seq 回放完整事件；为防御旧数据，状态结束后仍可最多轮询 1 秒确认 `run_finished` 已读出。
>
> 兼容性：先跑最小 SSE 测试。如果 `sse-starlette` 在当前 FastAPI/Starlette 版本出现 `Event bound to a different event loop`，改用手写 `StreamingResponse` 输出 `text/event-stream`，或按 sse-starlette 文档重置其 `AppStatus`；不要在未验证前继续后续任务。

- [ ] **Step 4: 运行测试并提交**

```bash
.venv/bin/python -m pytest tests/test_run_events_sse.py -q
.venv/bin/python -m pytest -q
git add apps/server
git commit -m "feat(server): add resumable sse run events"
```

---

## Task 7：从失败节点恢复

**Files:**
- Modify: `apps/server/app/engine/runner.py`
- Modify: `apps/server/app/api/runs.py`
- Create: `apps/server/tests/test_resume.py`

**Interfaces:**
- `POST /api/runs/{run_id}/resume?from={node_id}` -> 202 `RunSummary`。
- 恢复：from + 下游新 attempt；上游成功节点不执行；失败 fault 已消费不重复；run 继续同一 id。

- [ ] **Step 1: 写 failing 恢复测试**

```python
import asyncio

from sqlmodel import Session, select

from app.engine.runner import RunExecutor
from app.llm.mock import MockLLMClient
from app.models import FaultSpec, NodeRunRecord, RunEventRecord, RunRecord
from app.services.runs import (
    create_run,
    mark_orphan_runs_failed,
    validate_resume,
)
from tests.helpers import make_run_engine, seed_demo_workflow


async def no_sleep(_: float) -> None:
    return None


def test_resume_reuses_successful_upstream() -> None:
    engine = make_run_engine()
    workflow_id = seed_demo_workflow(engine)
    executor = RunExecutor(engine, MockLLMClient(), sleep=no_sleep)
    run = create_run(engine, workflow_id, [FaultSpec(node_id="review", kind="error", times=1)])

    asyncio.run(executor.execute(run.id))

    with Session(engine) as session:
        assert session.get(RunRecord, run.id).status == "failed"
        upstream_counts = {
            node_id: len(
                session.exec(
                    select(NodeRunRecord).where(
                        NodeRunRecord.run_id == run.id,
                        NodeRunRecord.node_id == node_id,
                    )
                ).all()
            )
            for node_id in ["task", "req", "art", "code"]
        }

    asyncio.run(executor.resume(run.id, "review"))

    with Session(engine) as session:
        assert session.get(RunRecord, run.id).status == "success"
        for node_id, count in upstream_counts.items():
            assert (
                len(
                    session.exec(
                        select(NodeRunRecord).where(
                            NodeRunRecord.run_id == run.id,
                            NodeRunRecord.node_id == node_id,
                        )
                    ).all()
                )
                == count
            )
        review_attempts = session.exec(
            select(NodeRunRecord)
            .where(NodeRunRecord.run_id == run.id, NodeRunRecord.node_id == "review")
            .order_by(NodeRunRecord.attempt)
        ).all()
        assert [item.attempt for item in review_attempts] == [1, 2]
        assert [item.status for item in review_attempts] == ["failed", "success"]

        resumed_events = session.exec(
            select(RunEventRecord).where(
                RunEventRecord.run_id == run.id,
                RunEventRecord.type == "run_started",
            )
        ).all()
        assert any(item.payload["data"].get("resumed") for item in resumed_events)


def test_resume_after_orphan_recovery() -> None:
    engine = make_run_engine()
    workflow_id = seed_demo_workflow(engine)

    # 先正常完成一次，得到上游成功输出。
    run = create_run(engine, workflow_id, [])
    asyncio.run(RunExecutor(engine, MockLLMClient(), sleep=no_sleep).execute(run.id))

    # 模拟服务中断：run 仍是 running，Review 留下一个 running attempt。
    with Session(engine) as session:
        run_record = session.get(RunRecord, run.id)
        run_record.status = "running"
        run_record.ended_at = None
        session.add(run_record)
        session.add(
            NodeRunRecord(
                run_id=run.id,
                node_id="review",
                attempt=2,
                status="running",
            )
        )
        session.commit()

    mark_orphan_runs_failed(engine)

    with Session(engine) as session:
        review_runs = session.exec(
            select(NodeRunRecord)
            .where(NodeRunRecord.run_id == run.id, NodeRunRecord.node_id == "review")
            .order_by(NodeRunRecord.attempt)
        ).all()
    assert review_runs[-1].status == "failed"
    assert "服务重启" in review_runs[-1].error["message"]

    # 孤儿恢复后仍能通过 resume 校验，并继续从 Review 恢复。
    validate_resume(engine, run.id, "review")
    asyncio.run(
        RunExecutor(engine, MockLLMClient(), sleep=no_sleep).resume(
            run.id, "review"
        )
    )

    with Session(engine) as session:
        assert session.get(RunRecord, run.id).status == "success"
        review_runs = session.exec(
            select(NodeRunRecord)
            .where(NodeRunRecord.run_id == run.id, NodeRunRecord.node_id == "review")
            .order_by(NodeRunRecord.attempt)
        ).all()
    assert [item.attempt for item in review_runs] == [1, 2, 3]
    assert [item.status for item in review_runs] == ["success", "failed", "success"]
```

还要覆盖：

- from 节点不存在 -> 404 `E_NODE_NOT_FOUND`。
- 非 failed run resume -> 409 `E_RUN_NOT_RESUMABLE`。
- 上游未 success -> 409 `E_RESUME_UPSTREAM_NOT_SUCCESS`。
- 下游节点在恢复后新 attempt。
- 恢复后事件 `run_started.data.resumed=true`。
- 上游执行次数为 0（验收）。

- [ ] **Step 2: 运行并确认失败**

```bash
.venv/bin/python -m pytest tests/test_resume.py -q
```

- [ ] **Step 3: 实现 resume**

在 `RunExecutor._run` 中：

```python
affected = {from_node_id} | downstream_ids(from_node_id, edges)
# 上游：latest attempt success 的 node_runs 输出放入 node_outputs，不执行。
# 对 affected 节点：attempt = max_existing_attempt + 1。
# 对非 affected 且 success 的节点：直接复用 output，不发事件。
# run.status = running；ended_at=None；emit run_started(data={"resumed": True, "fromNodeId": from_node_id})。
```

API 入口先做同步校验，再调度执行：

```python
@router.post("/runs/{run_id}/resume", response_model=RunSummary, status_code=202)
def resume_run(
    run_id: str,
    background: BackgroundTasks,
    request: Request,
    from_node_id: str = Query(alias="from"),
):
    validate_resume(request.app.state.engine, run_id, from_node_id)
    with Session(request.app.state.engine) as session:
        # 条件 UPDATE 保证并发恢复只有一个请求成功。
        result = session.execute(
            update(RunRecord)
            .where(RunRecord.id == run_id, RunRecord.status == "failed")
            .values(status="queued")
        )
        if result.rowcount == 0:
            session.rollback()
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "E_RUN_NOT_RESUMABLE",
                    "message": "运行不可恢复或已被其他请求恢复",
                },
            )
        session.commit()
        run = session.get(RunRecord, run_id)
        summary = to_summary(run)
    background.add_task(
        request.app.state.run_executor.resume,
        run_id,
        from_node_id,
    )
    return summary
```

> `api/runs.py` 需要 `from sqlalchemy import update` 与 `from fastapi import HTTPException`。`Status` 条件更新与 `validate_resume` 双重检查，避免并发恢复。

`validate_resume` 放在 `services/runs.py`：

```python
from sqlalchemy.engine import Engine
from sqlmodel import Session

from app.engine.runner import (
    NodeNotFound,
    ResumeUpstreamNotSuccess,
    RunNotFound,
    RunNotResumable,
    latest_node_runs,
)
from app.models import RunRecord, WFEdge, WFNode


def validate_resume(engine: Engine, run_id: str, from_node_id: str) -> None:
    with Session(engine) as session:
        run = session.get(RunRecord, run_id)
        if run is None:
            raise RunNotFound(run_id)
        if run.status != "failed":
            raise RunNotResumable(run_id)
        nodes = [WFNode.model_validate(item) for item in run.workflow_snapshot.get("nodes", [])]
        edges = [WFEdge.model_validate(item) for item in run.workflow_snapshot.get("edges", [])]
        if from_node_id not in {node.id for node in nodes}:
            raise NodeNotFound(from_node_id)
        latest = latest_node_runs(session, run_id)
        for upstream in {edge.source for edge in edges if edge.target == from_node_id}:
            record = latest.get(upstream)
            if record is None or record.status != "success":
                raise ResumeUpstreamNotSuccess(upstream)
```

API 把 `RunNotFound`/`NodeNotFound` 映射为 404，`RunNotResumable` 映射为 409 `E_RUN_NOT_RESUMABLE`，`ResumeUpstreamNotSuccess` 映射为 409 `E_RESUME_UPSTREAM_NOT_SUCCESS`。

- [ ] **Step 4: 运行测试并提交**

```bash
.venv/bin/python -m pytest tests/test_resume.py -q
.venv/bin/python -m pytest -q
git add apps/server
git commit -m "feat(server): add resume from failed node with attempt reuse"
```

---

## Task 8：前端运行类型、API、run store 与 SSE 客户端

**Files:**
- Modify: `apps/web/src/api/types.ts`
- Modify: `apps/web/src/api/client.ts`
- Create: `apps/web/src/api/runEvents.ts`
- Create: `apps/web/src/store/runStore.ts`
- Create: `apps/web/src/store/runStore.test.ts`

**Interfaces:**
- Types: `RunSummary`、`RunDetail`、`NodeRun`、`RunEvent`、`FaultSpec`、`RunCreate`、`RunStatus`、`NodeStatus`。
- Client: `startRun(workflowId, faults)`、`getRun(runId)`、`listRuns(workflowId, limit?)`、`resumeRun(runId, fromNodeId)`。
- SSE: `subscribeRunEvents(runId, lastSeq, onEvent) -> unsubscribe`；首次请求带 `?lastEventId={lastSeq}`。
- Store:
  ```ts
  interface RunLogEntry {
    seq: number;
    nodeId: string | null;
    attempt: number | null;
    level: string;
    message: string;
    ts: string;
  }

  interface RunData {
    runId: string | null;
    status: RunStatus | null;
    llmMode: string | null;
    nodeRuns: Record<string, NodeRun>;
    logs: RunLogEntry[];
    lastSeq: number;
    reconnectNonce: number;
    error: string | null;
  }

  interface RunState extends RunData {
    start: (run: RunSummary) => void;
    setRunDetail: (detail: RunDetail) => void;
    applyEvent: (event: RunEvent) => void;
    setError: (error: string | null) => void;
    resetRun: () => void;
  }

  export function emptyRunState(): RunData;
  export function applyRunEvent(state: RunData, event: RunEvent): RunData;
  ```

- [ ] **Step 1: 重新生成 OpenAPI 类型**

```bash
# 复用 Phase 1 已确认的生成脚本（包含 --default-non-nullable false）
npm_config_yes=true npx -p npm@10 -- npm run gen:api
```

在 `types.ts` 追加：

```ts
export type RunStatus = Schemas['RunStatus'];
export type NodeStatus = Schemas['NodeRunStatus'];
export type FaultSpec = Schemas['FaultSpec'];
export type RunCreate = Schemas['RunCreate'];
export type NodeRun = Schemas['NodeRun'];
export type RunSummary = Schemas['RunSummary'];
export type RunDetail = Schemas['RunDetail'];
export type RunEvent = Schemas['RunEvent'];
```

- [ ] **Step 2: 写 failing runStore 测试**

`runStore.test.ts`：

```ts
import { describe, expect, it } from 'vitest';
import { applyRunEvent, emptyRunState } from './runStore';
import type { RunEvent } from '../api/types';

function event(type: string, data: Record<string, unknown>, seq = 1, nodeId?: string): RunEvent {
  return {
    runId: 'r1',
    nodeId: nodeId ?? null,
    attempt: nodeId ? 1 : null,
    seq,
    ts: '2026-12-13T00:00:00Z',
    type,
    data,
  };
}

it('applies node lifecycle events', () => {
  let state = emptyRunState();
  state = applyRunEvent(state, event('run_started', { status: 'running' }));
  state = applyRunEvent(state, event('node_started', { status: 'running' }, 2, 'n1'));
  state = applyRunEvent(
    state,
    event('node_succeeded', { output: { code: 'x=1' }, tokens: 5, cost: 0.1 }, 3, 'n1'),
  );
  state = applyRunEvent(state, event('run_finished', { status: 'success' }, 4));

  expect(state.status).toBe('success');
  expect(state.nodeRuns.n1.status).toBe('success');
  expect(state.nodeRuns.n1.output).toEqual({ code: 'x=1' });
  expect(state.nodeRuns.n1.tokens).toBe(5);
});

it('ignores duplicate seq events', () => {
  let state = emptyRunState();
  const log = event('node_log', { level: 'info', message: 'hello' }, 1, 'n1');
  state = applyRunEvent(state, log);
  state = applyRunEvent(state, log);
  expect(state.logs).toHaveLength(1);
});
```

再覆盖 `node_log`、`node_failed`、`node_skipped`、`setRunDetail` 取最新 attempt。

- [ ] **Step 3: 运行并确认失败**

```bash
cd apps/web && ../../node_modules/.bin/vitest run src/store/runStore.test.ts
```

- [ ] **Step 4: 实现 client/runEvents/runStore**

`client.ts` 追加：

```ts
export function startRun(workflowId: string, faults: FaultSpec[] = []): Promise<RunSummary> {
  return request<RunSummary>(`/api/workflows/${workflowId}/runs`, {
    method: 'POST',
    body: JSON.stringify({ faults }),
  });
}

export function getRun(runId: string): Promise<RunDetail> {
  return request<RunDetail>(`/api/runs/${runId}`);
}

export function listRuns(workflowId: string, limit = 20): Promise<RunSummary[]> {
  return request<RunSummary[]>(`/api/workflows/${workflowId}/runs?limit=${limit}`);
}

export function resumeRun(runId: string, fromNodeId: string): Promise<RunSummary> {
  return request<RunSummary>(
    `/api/runs/${runId}/resume?from=${encodeURIComponent(fromNodeId)}`,
    { method: 'POST' },
  );
}
```

`runEvents.ts`：

```ts
import type { RunEvent } from './types';

const EVENT_TYPES = [
  'run_started', 'node_queued', 'node_started', 'node_log',
  'node_succeeded', 'node_failed', 'node_skipped', 'run_finished',
] as const;

export function subscribeRunEvents(
  runId: string,
  lastSeq: number,
  onEvent: (event: RunEvent) => void,
  onError?: (event: Event) => void,
): () => void {
  const source = new EventSource(
    `/api/runs/${runId}/events?lastEventId=${encodeURIComponent(String(lastSeq))}`,
  );
  for (const type of EVENT_TYPES) {
    source.addEventListener(type, (raw) => {
      const message = raw as MessageEvent<string>;
      const event = JSON.parse(message.data) as RunEvent;
      onEvent(event);
      if (event.type === 'run_finished') source.close();
    });
  }
  source.onerror = (event) => onError?.(event);
  return () => source.close();
}
```

`runStore.ts`：用 `Record<string, NodeRun>` 存最新 attempt；`applyRunEvent` 根据 type 生成新状态，不修改原有对象；`setRunDetail` 遍历 node_runs 取最大 attempt。

```ts
function latestByNode(nodeRuns: NodeRun[]): Record<string, NodeRun> {
  const result: Record<string, NodeRun> = {};
  for (const nodeRun of nodeRuns) {
    const current = result[nodeRun.nodeId];
    if (!current || nodeRun.attempt > current.attempt) {
      result[nodeRun.nodeId] = nodeRun;
    }
  }
  return result;
}

export function emptyRunState(): RunData {
  return {
    runId: null,
    status: null,
    llmMode: null,
    nodeRuns: {},
    logs: [],
    lastSeq: 0,
    reconnectNonce: 0,
    error: null,
  };
}

export function applyRunEvent(state: RunData, event: RunEvent): RunData {
  // StrictMode 双订阅 / EventSource 重连可能重复投递；按 seq 幂等去重。
  if (event.seq <= state.lastSeq) return state;

  const next: Partial<RunData> = { lastSeq: event.seq };
  if (event.type === 'run_started') next.status = 'running';
  if (event.type === 'run_finished') {
    next.status = String(event.data.status ?? 'failed') as RunStatus;
  }
  if (event.nodeId) {
    const existing = state.nodeRuns[event.nodeId];
    const base: NodeRun = existing ?? {
      id: `${event.runId}:${event.nodeId}:${event.attempt ?? 1}`,
      runId: event.runId,
      nodeId: event.nodeId,
      attempt: event.attempt ?? 1,
      status: 'pending',
      input: {},
      output: {},
      logs: [],
      error: null,
      tokens: 0,
      cost: 0,
      startedAt: null,
      endedAt: null,
    };
    const statusByType: Record<string, NodeStatus> = {
      node_queued: 'queued',
      node_started: 'running',
      node_succeeded: 'success',
      node_failed: 'failed',
      node_skipped: 'skipped',
    };
    next.nodeRuns = {
      ...state.nodeRuns,
      [event.nodeId]: {
        ...base,
        attempt: event.attempt ?? base.attempt,
        status: statusByType[event.type] ?? base.status,
        output:
          event.type === 'node_succeeded'
            ? (event.data.output as Record<string, unknown>)
            : base.output,
        error:
          event.type === 'node_failed'
            ? (event.data.error as Record<string, unknown>)
            : event.type === 'node_queued' || event.type === 'node_started'
              ? null
              : base.error,
        tokens: Number(event.data.tokens ?? base.tokens),
        cost: Number(event.data.cost ?? base.cost),
        startedAt:
          event.type === 'node_started'
            ? event.ts
            : event.type === 'node_queued'
              ? null
              : base.startedAt,
        endedAt:
          event.type === 'node_succeeded' || event.type === 'node_failed'
            ? event.ts
            : event.type === 'node_queued' || event.type === 'node_started'
              ? null
              : base.endedAt,
      },
    };
  }
  if (
    event.type === 'node_log' &&
    !state.logs.some((log) => log.seq === event.seq)
  ) {
    next.logs = [
      ...state.logs,
      {
        seq: event.seq,
        nodeId: event.nodeId,
        attempt: event.attempt,
        level: String(event.data.level ?? 'info'),
        message: String(event.data.message ?? ''),
        ts: event.ts,
      },
    ];
  }
  return { ...state, ...next };
}

export const useRunStore = create<RunState>((set) => ({
  ...emptyRunState(),

  start: (run) =>
    set((state) => {
      const sameRun = state.runId === run.id;
      return {
        runId: run.id,
        status: run.status,
        llmMode: run.llmMode ?? null,
        nodeRuns: sameRun ? state.nodeRuns : {},
        logs: sameRun ? state.logs : [],
        lastSeq: sameRun ? state.lastSeq : 0,
        reconnectNonce: state.reconnectNonce + 1,
        error: null,
      };
    }),

  setRunDetail: (detail) =>
    set((state) => ({
      runId: detail.id,
      status: detail.status,
      llmMode: detail.llmMode ?? null,
      nodeRuns: latestByNode(detail.nodeRuns),
      logs: detail.nodeRuns
        .flatMap((nodeRun) =>
          nodeRun.logs.map((log) => ({
            seq: Number(log.seq ?? 0),
            nodeId: nodeRun.nodeId,
            attempt: nodeRun.attempt,
            level: String(log.level ?? 'info'),
            message: String(log.message ?? ''),
            ts: String(log.ts ?? ''),
          })),
        )
        .sort((a, b) => a.seq - b.seq),
      lastSeq: detail.lastEventSeq,
      reconnectNonce: state.reconnectNonce + 1,
      error: null,
    })),

  applyEvent: (event) => set((state) => applyRunEvent(state, event)),

  setError: (error) => set({ error }),

  resetRun: () => set(emptyRunState()),
}));
```

> `applyRunEvent` 是纯 reducer，`useRunStore.applyEvent` 只负责 `set`。`event.seq <= lastSeq` 时直接返回原状态，StrictMode 双订阅和 EventSource 重连不会重复追加日志。`statusByType` 的 `NodeStatus` 与生成类型一致；`NodeRun` 的字段名来自 OpenAPI（`startedAt`/`endedAt`）。如果生成类型把可选字段标成 `undefined`，使用 `??` 归一。

- [ ] **Step 5: 运行测试并提交**

```bash
cd apps/web && ../../node_modules/.bin/vitest run src/store/runStore.test.ts
cd apps/web && ../../node_modules/.bin/tsc --noEmit
git add apps/web/src
git commit -m "feat(web): add run api client, run store and sse subscription"
```

---

## Task 9：运行 UI、节点状态与恢复入口

**Files:**
- Create: `apps/web/src/components/RunPanel.tsx`
- Create: `apps/web/src/components/RightSidebar.tsx`
- Create: `apps/web/src/api/workflowActions.ts`（提取保存逻辑）
- Modify: `apps/web/src/components/Toolbar.tsx`
- Modify: `apps/web/src/components/Canvas.tsx`
- Modify: `apps/web/src/components/nodes/AgentNode.tsx`
- Modify: `apps/web/src/App.tsx`
- Modify: `apps/web/src/styles.css`
- Modify: `apps/web/src/store/workflowStore.ts`（`AgentNodeData` 增加运行状态）

**Interfaces:**
- Produces: `RightSidebar` 参数/运行 tabs；`RunPanel` 显示 run 状态、节点日志/耗时/tokens/cost、输出预览、恢复按钮。
- Produces: `AgentNodeData.runStatus: NodeStatus | null`、`attempt: number | null`。
- Produces: Toolbar `运行` 与故障注入开关；App 恢复最近一次运行。

- [ ] **Step 1: 提取保存逻辑**

新建 `src/api/workflowActions.ts`：

```ts
import { ApiError, createWorkflow, updateWorkflow } from './client';
import { useWorkflowStore } from '../store/workflowStore';

const STORAGE_KEY = 'game-ai-canvas:workflowId';

export async function saveCurrentWorkflow() {
  const state = useWorkflowStore.getState();
  const revisionAtSave = state.revision;
  const base = { name: state.name, nodes: state.nodes, edges: state.edges };
  const saved = state.workflowId
    ? await updateWorkflow(state.workflowId, { ...base, version: state.version })
    : await createWorkflow(base);
  localStorage.setItem(STORAGE_KEY, saved.id);
  useWorkflowStore.getState().applySaveResult(saved, revisionAtSave);
  return saved;
}
```

Toolbar 的保存按钮改为调用 `saveCurrentWorkflow`，保留 409/错误处理。

- [ ] **Step 2: 运行按钮与故障注入**

Toolbar 增加：

```tsx
import { startRun } from '../api/client';
import { saveCurrentWorkflow } from '../api/workflowActions';
import { useRunStore } from '../store/runStore';

// Toolbar 内
const dirty = useWorkflowStore((state) => state.dirty);
const workflowId = useWorkflowStore((state) => state.workflowId);
const running = useRunStore(
  (state) => state.status === 'queued' || state.status === 'running',
);
const [faultReview, setFaultReview] = useState(false);

const run = async () => {
  try {
    setSaveError(null);
    let workflow = useWorkflowStore.getState();
    if (workflow.dirty) {
      await saveCurrentWorkflow();
      // 保存可能创建新 workflow，必须重新读取 workflowId/version。
      workflow = useWorkflowStore.getState();
    }
    if (!workflow.workflowId) throw new Error('工作流尚未加载');
    const review = workflow.nodes.find((node) => node.type === 'agent.review');
    const faults = faultReview && review
      ? [{ nodeId: review.id, kind: 'error' as const, times: 1 }]
      : [];
    const started = await startRun(workflow.workflowId, faults);
    useRunStore.getState().start(started);
    // App 的 SSE effect 会基于 runId/reconnectNonce 订阅
  } catch (error: unknown) {
    setSaveError(error instanceof Error ? error.message : '启动运行失败');
  }
};
```

按钮：

```tsx
<label className="toolbar__fault">
  <input type="checkbox" checked={faultReview} onChange={(e) => setFaultReview(e.target.checked)} />
  故障注入 Review
</label>
<button onClick={run} disabled={running || saving || !workflowId}>
  {running ? '运行中…' : '运行'}
</button>
```

- [ ] **Step 3: RunPanel + RightSidebar**

`RunPanel` 至少展示：

- 运行状态徽标与 LLM 模式（`runStore.llmMode`：mock / replay / live，避免把假数据误认为真实调用）。
- 节点列表：最新 attempt、状态、耗时（endedAt-startedAt）、tokens/cost。
- 日志：按 seq 显示 `nodeId`、level、message。
- 选中节点的输出预览：
  - `output.image` → `<img src=... alt="art" />`
  - `output.code` → `<pre>{code}</pre>`
  - 其他 JSON → `<pre>{JSON.stringify(output, null, 2)}</pre>`
- 失败时「从失败节点恢复」按钮：找最新 failed 节点，调用 `resumeRun`，调用 `useRunStore.getState().start(resumed)`（同一 runId + 增加 reconnectNonce）。

`RightSidebar`：

```tsx
const [tab, setTab] = useState<'config' | 'run'>('config');
return (
  <div className="right-sidebar">
    <div className="right-sidebar__tabs">
      <button onClick={() => setTab('config')}>参数</button>
      <button onClick={() => setTab('run')}>运行</button>
    </div>
    {tab === 'config' ? <ConfigSidebar /> : <RunPanel />}
  </div>
);
```

App 用 `RightSidebar` 代替 `ConfigSidebar`。

- [ ] **Step 4: 节点状态**

`AgentNodeData` 增加：

```ts
runStatus: NodeStatus | null;
attempt: number | null;
```

Canvas：

```tsx
const nodeRuns = useRunStore((state) => state.nodeRuns);
// ...
data: {
  spec,
  config: node.config ?? {},
  runStatus: nodeRuns[node.id]?.status ?? null,
  attempt: nodeRuns[node.id]?.attempt ?? null,
}
```

AgentNode 增加状态 badge 与 class：

```tsx
{data.runStatus ? (
  <span className={`agent-node__status agent-node__status--${data.runStatus}`}>
    {data.runStatus}{data.attempt ? ` #${data.attempt}` : ''}
  </span>
) : null}
```

CSS 为 queued/running/success/failed/skipped 添加颜色与 running 动画：

```css
.right-sidebar {
  border-left: 1px solid #e5e7eb;
  background: #fafafa;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.right-sidebar__tabs {
  display: flex;
  border-bottom: 1px solid #e5e7eb;
}

.right-sidebar__tabs button {
  flex: 1;
  padding: 8px;
  border: 0;
  background: #fff;
  cursor: pointer;
  font-size: 12px;
}

.run-panel {
  padding: 12px;
  overflow-y: auto;
  font-size: 12px;
}

.run-panel__node {
  padding: 6px 0;
  border-bottom: 1px solid #f1f5f9;
}

.agent-node__status {
  font-size: 10px;
  margin-top: 4px;
}

.agent-node__status--queued { color: #6b7280; }
.agent-node__status--running { color: #2563eb; }
.agent-node__status--success { color: #059669; }
.agent-node__status--failed { color: #dc2626; }
.agent-node__status--skipped { color: #9ca3af; }

.agent-node--running {
  box-shadow: 0 0 0 2px rgb(37 99 235 / 30%);
}

.run-panel pre {
  white-space: pre-wrap;
  word-break: break-word;
  background: #0f172a;
  color: #e2e8f0;
  padding: 8px;
  border-radius: 6px;
  max-height: 220px;
  overflow: auto;
}

.run-panel img {
  max-width: 100%;
  border-radius: 6px;
}
```

- [ ] **Step 5: App 恢复最近运行 + SSE 生命周期**

App 在工作流加载后：

```ts
// 切换工作流时先清掉上一份运行状态，避免串数据。
useRunStore.getState().resetRun();

try {
  const runs = await listRuns(workflow.id, 1);
  if (runs.length > 0) {
    const detail = await getRun(runs[0].id);
    useRunStore.getState().setRunDetail(detail);
  }
} catch (error: unknown) {
  // 最近运行恢复失败不阻塞画布编辑，只在运行面板显示错误。
  useRunStore.getState().setError(
    error instanceof Error ? error.message : '最近运行恢复失败',
  );
}
```

SSE effect：

```tsx
const runId = useRunStore((state) => state.runId);
const status = useRunStore((state) => state.status);
const reconnectNonce = useRunStore((state) => state.reconnectNonce);
useEffect(() => {
  // 已结束的 run 不再订阅；否则服务端回放完立即关流，EventSource 会反复重连。
  if (!runId || (status !== 'queued' && status !== 'running')) return;
  const lastSeq = useRunStore.getState().lastSeq;
  return subscribeRunEvents(runId, lastSeq, (event) =>
    useRunStore.getState().applyEvent(event),
  );
}, [runId, reconnectNonce, status]);
```

刷新后只有最新 run 仍是 queued/running 时才订阅；已结束的运行只展示历史，不触发 EventSource 重连。

- [ ] **Step 6: 验证并提交**

```bash
cd apps/web && ../../node_modules/.bin/vitest run
cd apps/web && ../../node_modules/.bin/tsc --noEmit
npm_config_yes=true npx -p npm@10 -- npm run build:web
git add apps/web/src
git commit -m "feat(web): add run panel, node statuses and resume controls"
```

---

## Task 10：端到端演示、README 与 Known Limitations

**Files:**
- Modify: `README.md`
- Create: `docs/phase2-demo.md`（可选：演示脚本/记录）

**验收路径**：

1. 后端 `LLM_MODE=mock` 启动；前端启动。
2. 搭图并配置 prompt。
3. 点击运行：节点依次 queued/running/success，RunPanel 显示日志、耗时、tokens/cost。
4. 美术节点输出图片占位图；代码节点输出代码；Review 通过。
5. 打开故障注入（Review error ×1），再次运行：Review failed，下游 skipped，run failed。
6. 点击「从失败节点恢复」：Review attempt 2，上游 requirement/art/code 不重跑，run success。
7. 刷新页面：工作流与最近一次运行结果恢复。
8. 非法运行（缺少 required 输入）返回 422 `E_INVALID_RUN_GRAPH`，`errors` 中含 `E_REQUIRED_INPUT_MISSING`。
9. 快照：运行后修改画布，再查看旧 run，输出不变。
10. 设置代码节点 `retry.max=2`，保存并刷新；点开 retry JSON 再失焦，确认仍为 2；注入 code error 两次，确认重试次数符合配置。

README 更新：

- 新运行 API。
- `LLM_MODE=mock|replay|live` 说明；默认 mock。
- 故障注入与恢复。
- SSE Last-Event-ID。
- 输出预览。
- 运行面板显示本次 run 的 `llmMode`（mock / replay / live），避免把 mock 数据误认为真实调用。
- Known Limitations：串行执行、SSE 轮询、replay 为演示 fixtures、live 需要配置、无画布 Agent/评测（下一阶段）、运行中重启不自动恢复（启动时孤儿 run 会标记 failed）。
- Mock/真实调用标注：mock 是固定假数据；replay 读取 fixtures；live 走 LiteLLM。

- [ ] **Step 1: 手工验收**
- [ ] **Step 2: 全量测试/构建**

```bash
cd apps/server && .venv/bin/python -m pytest -q
cd ../.. && npm_config_yes=true npx -p npm@10 -- npm run test:web
npm_config_yes=true npx -p npm@10 -- npm run build:web
```

- [ ] **Step 3: 提交**

```bash
git add README.md docs/phase2-demo.md
git commit -m "docs: document phase 2 execution engine and run experience"
```

---

## SPEC 覆盖检查

| SPEC 条目 | 任务 |
|---|---|
| §5 runs / node_runs / run_events 表 | Task 0 |
| §5 运行快照 | Task 5、Task 4 |
| §6 pending→queued→running→success/failed / skipped | Task 2、Task 4 |
| §6 拓扑执行（MVP 串行） | Task 2、Task 4 |
| §6 retry { max, backoffMs } | Task 4 |
| §6 resume 从失败节点，复用上游 | Task 7 |
| §6 SSE 事件 + Last-Event-ID | Task 6 |
| §6 事件类型与统一字段 | Task 2、Task 6 |
| §6 故障注入 error/timeout/bad_output | Task 0、Task 4、Task 9 |
| §6 LLM_MODE mock/replay/live | Task 1 |
| §6 Review 节点校验 | Task 3 |
| §2 输出预览（图片/代码） | Task 9 |
| §9.1 演示主线 | Task 10 |
| §9.3 故障恢复、上游不重跑 | Task 7、Task 10 |
| §9.4 刷新恢复工作流与最近运行 | Task 9 |
| §9.6 执行引擎/校验单测 | Task 2–7 |

## 明确不在本阶段

- §7 Canvas Agent / ops、V5 configSchema 校验、节点锁、自然语言改图。
- §8 eval/cases.jsonl、run.py、eval-report.md。
- 性能/项管 Agent、3D 预览、ComfyUI 导入导出、部署。
- 并行执行（MVP 串行）。
- 多用户/CRDT。
- 运行中服务重启后的自动恢复。

## Subagent 分工建议

- **主 Agent 负责**：Task P0 ConfigSidebar 修复（前置小任务）、Task 0 数据契约、Task 2 图/状态/事件核心、Task 4 执行器与重试、Task 5 API/快照、Task 6 SSE、Task 7 恢复语义、跨模块集成与提交。
- **Subagent 候选**：
  - Task 1 LLM 客户端（后端独立模块，主 Agent 审查）。
  - Task 3 节点执行器 + Review（依赖 Task 1，主 Agent 审查）。
  - Task 8 前端 run store/SSE 客户端（接口已确定，主 Agent 审查）。
  - Task 9 运行 UI（依赖 Task 8，主 Agent 审查）。
  - 完成后可派 Reviewer Subagent 做独立审查。
- 并行约束：后端 Task 1/3 与前端 Task 8/9 在接口冻结后可以并行，但 `schema.d.ts` 生成依赖后端 API；不得多个 Agent 同时修改 `models.py`、`runs.py`、`runStore.ts`。

## 风险与开放问题

1. **SSE 轮询延迟**：DB 轮询 100ms，演示可接受；后续可换 in-memory pub/sub。
2. **后台执行与测试**：`BackgroundTasks` 在 TestClient 中会等后台任务完成，无法测试 running 中间态；单测直接调用 `RunExecutor`，API 测试轮询完成状态。若需要 running 态，注入阻塞执行器。
3. **replay fixtures**：当前为演示 fixtures，不是真实录制；README 标注，后续可用 live 录制替换。
4. **live LLM**：未配置 API key 时不可用；默认 mock 保证离线演示。
5. **Python 代码语法检查**：Review 使用 `ast.parse`，因此 mock/live 代码输出应是 Python；若未来支持 JS/TS 需引入解析器。
6. **attempt 历史**：同一节点重试/恢复会产生多行 node_runs；前端取最新 attempt，RunDetail 返回全部。
7. **运行中重启**：应用启动时把 running/queued 的孤儿 run **及其 queued/running 节点行**标记 failed，补写 `run_finished`；不会自动续跑，但用户可以「从失败节点恢复」。
8. **快照**：运行后修改 workflow 不影响旧 run；恢复也基于 run 快照，不会使用最新画布。
9. **Fault times 持久化**：消费后写回 run.faults；恢复使用同一 run，已消费故障不会重复。
10. **依赖**：sse-starlette/LiteLLM 为 SPEC 明确依赖；LiteLLM 较大，安装时间增加。
11. **sse-starlette 与 TestClient**：先跑最小 SSE 测试；若出现 `Event bound to a different event loop`，改用 `StreamingResponse` 手写 SSE，或按库文档重置 `AppStatus`。
12. **ConfigSidebar 修复无 DOM 测试**：Task P0 通过类型检查、构建和手工验收覆盖；重试演示前必须完成。
13. **Review 可选 image**：只有 image 端口被连接但为空时才判失败；未连接时跳过该检查。演示链路会连接 image，因此仍会检查。
14. **mock 数据标注**：run 记录 `llm_mode`，RunPanel 显示；README 明确 mock/replay/live，避免把假数据误认为真实调用。
15. **运行前校验**：空工作流、未知故障节点、非法图都会在创建 run 时 422；并发恢复使用条件 UPDATE。
16. **执行期细节**：超时错误写明确秒数；Review 对非字符串输入按空值处理；恢复后 `run_finished.durationMs` 只算本次恢复；`node_queued` 清空 startedAt/endedAt；replay demo fixtures 有覆盖测试；P0 未编辑不提交。

---

## 执行方式

计划保存于 `docs/superpowers/plans/2026-12-13-phase2-execution-engine.md`。

确认后建议：
1. 先执行 **Task P0**（ConfigSidebar JSON 当前值修复），独立提交。
2. 再执行 Task 0–7（后端执行核心），每个 Task 测试+提交。
3. 再执行 Task 8–9（前端运行体验），重新生成 OpenAPI 类型。
4. 最后 Task 10 端到端验收与 README。
5. 核心状态机/事件/恢复语义由主 Agent 实现；LLM 客户端、节点执行器、前端 run store/UI 可按需使用 Subagent，并在每个 Task 后审查与全量回归。
