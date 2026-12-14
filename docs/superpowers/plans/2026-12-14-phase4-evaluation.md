# Phase 4 评测 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 实现 SPEC §8 评测：18 条画布 Agent 用例、操作合法率/一次通过率/结果达成率/拒绝正确率、执行恢复指标，生成 `docs/eval-report.md`，并在 README 标注 mock 与真实调用差异。

**Architecture:** 评测逻辑放在 `apps/server/app/eval`（可单元测试），`eval/run.py` 是 CLI 入口，`eval/cases.jsonl` 是数据。Agent 评测直接调用 `AgentPlanner`，用计数 LLM 包装器统计调用、tokens；执行恢复评测使用现有 `RunExecutor`。Agent 与执行恢复分开统计，不共享分母。

**Tech Stack:** Python 3.11 / pytest / SQLModel / 现有 `AgentPlanner`、`RunExecutor`、`MockLLMClient`；无新增依赖。

**Spec:** `docs/SPEC.md` §8（评测方案）、§9.5（README 评测数字与 mock/真实标注）。

## 前置条件

- Phase 2 执行引擎与 Phase 3 画布 Agent 已完成并合入。
- 现有 `AgentPlanner`、`apply_ops`、`RunExecutor`、`MockLLMClient`、`FaultSpec`。
- 当前环境无真实 LLM provider 凭据，本轮只运行 `mock` 模式并记录真实结果；`live` 保留入口但标注未运行。
- **不修改 Phase 3 Agent 核心逻辑来适配评测**：`AgentPlanner`、`apply_ops`、`MockLLMClient`、`RunExecutor` 保持现状；评测 Runner 只调用现有接口。
- Agent 表现不符合预期时，如实记录在报告中，不修改 mock 响应、不放宽 matcher 来迎合用例。

## 指标定义（不混分母）

### A. 画布 Agent 评测

18 条用例固定为：

- **合法用例 10 条**：`expect.kind = "fulfill"`，计入操作合法率、一次通过率、结果达成率。
- **应拒绝用例 8 条**：3 条模糊指令 + 5 条非法指令，`expect.kind = "reject"`，只计入拒绝正确率。
- 非法指令被正确拒绝不会拉低操作合法率或结果达成率。

| 指标 | 定义 | 分母 |
|---|---|---|
| 操作合法率 | 最终 ops 通过服务端校验的合法用例数 / 合法用例数 | 10 |
| 一次通过率 | 合法用例中 `llm_calls == 1` 且最终 ops 合法的比例 | 10 |
| 结果达成率 | 合法用例中图满足 `expect` 的比例 | 10 |
| 指令处理正确率 | （合法用例达成 + 应拒绝用例正确拒绝）/ 全部用例 | 18 |
| 拒绝正确率 | 应拒绝用例中最终被拒绝且错误码匹配的比例 | 8 |
| 平均修复次数 | `sum(max(llm_calls - 1, 0)) / 全部用例` | 18 |
| 平均耗时 | 全部用例 planner 耗时均值 | 18 |
| 平均 Tokens | 全部用例 LLM tokens 均值 | 18 |

说明：

- “操作合法”指 planner 成功返回；planner 只在整批校验通过后返回，因此成功即最终 ops 合法。
- 合法用例失败时，最终没有合法 ops，操作合法率不计入。
- 应拒绝用例即使 mock 返回了合法但不符合意图的 ops，也只影响“指令处理正确率/拒绝正确率”，不影响前三个合法指标。
- 模糊指令在无澄清通道时按“应拒绝”处理：只要最终 `AgentPlanFailed` 即认为拒绝正确，不限定错误码。

### B. 执行引擎恢复评测

独立场景，固定 1 个：

- demo 图 + Review `error ×1`
- 执行 → 预期 failed
- 从 Review 恢复 → 预期 success

| 指标 | 定义 |
|---|---|
| 恢复成功率 | 恢复后 run 为 success 的场景数 / 场景数 |
| 恢复后重复执行的上游节点数 | 恢复前后 task/req/art/code 的 `node_runs` 数量差之和；应为 0 |

不与 Agent 的 18 条用例共享分母。

## 用例分布

| 类别 | 数量 | 用例 id | 主要验证 |
|---|---|---|---|
| 添加节点 | 3 | `add-perf`, `add-review`, `add-task` | 新节点、指定类型、默认/指定配置 |
| 修改配置 | 2 | `update-code-prompt`, `update-review-retry` | 配置修改与 Schema |
| 插入中间节点 | 3 | `insert-art-before-code`, `insert-code-before-review`, `insert-requirement-after-task` | 节点与连线组合、旧边替换 |
| 删除 | 2 | `delete-review`, `disconnect-code-review` | 删除及关联边处理 |
| 模糊指令 | 3 | `ambiguous-better`, `ambiguous-add-something`, `ambiguous-reorder` | 意图不明确时拒绝 |
| 非法指令 | 5 | `illegal-unknown-type`, `illegal-port`, `illegal-cycle`, `illegal-locked`, `illegal-bad-ref` | 未知类型、非法端口、成环、锁定、错误引用 |
| **合计** | **18** | | |

## 用例数据契约

`eval/cases.jsonl` 每行一个对象：

```json
{
  "id": "add-perf",
  "category": "add_node",
  "expect_kind": "fulfill",
  "instruction": "在代码后面加一个性能 Agent",
  "initial_graph": {"nodes": [], "edges": []},
  "locked_node_ids": [],
  "expect": {
    "must_have_nodes": [{"type": "agent.perf"}],
    "must_have_edges": [
      {
        "source": "code",
        "sourcePort": "code",
        "target": {"type": "agent.perf"},
        "targetPort": "code"
      }
    ],
    "must_not_have_nodes": [],
    "must_not_have_edges": []
  }
}
```

拒绝用例：

```json
{
  "id": "illegal-unknown-type",
  "category": "illegal",
  "expect_kind": "reject",
  "instruction": "添加一个 agent.unknown 节点",
  "initial_graph": {"nodes": [], "edges": []},
  "locked_node_ids": [],
  "expect": {"error_codes": ["E_UNKNOWN_TYPE"]}
}
```

- 节点引用可以是字符串 id，或 `{type, id?, configContains?}`。
- 边引用中的 source/target 同样支持 id 或 `{type}`。
- `must_have_nodes` 的 `count` 默认为 1。
- `configContains` 做递归子集匹配。
- 模糊指令的 `error_codes` 为空数组，表示任意拒绝都算正确。

## 文件结构

```text
eval/
├── cases.jsonl
└── run.py

apps/server/app/eval/
├── __init__.py
├── matcher.py       # 图期望匹配
├── metrics.py       # 指标数据结构与计算
├── runner.py        # Agent 用例执行
├── execution.py     # 执行恢复评测
├── report.py        # Markdown 报告
└── demo.py          # 评测用 demo 图

apps/server/tests/
├── test_eval_matcher.py
├── test_eval_metrics.py
└── test_eval_execution.py
```

---

### Task 0: 图期望匹配与 18 条用例

**Files:**
- Create: `apps/server/app/eval/__init__.py`
- Create: `apps/server/app/eval/matcher.py`
- Create: `eval/cases.jsonl`
- Create: `apps/server/tests/test_eval_matcher.py`

**Interfaces:**
- `node_matches(node, ref) -> bool`
- `match_expectation(nodes, edges, expect) -> bool`
- `deep_contains(actual, expected) -> bool`
- `load_cases(path) -> list[dict]`（Task 1 使用）

- [ ] **Step 1: 写 failing matcher 测试**

`apps/server/tests/test_eval_matcher.py`：

```python
import json
from pathlib import Path

from app.eval.matcher import deep_contains, match_expectation
from app.models import Position, WFEdge, WFNode


CASES_PATH = Path(__file__).resolve().parents[3] / "eval/cases.jsonl"


def graph():
    nodes = [
        WFNode(
            id="code",
            type="agent.code",
            position=Position(x=0, y=0),
            config={"prompt": "old", "retry": {"max": 0}},
        ),
        WFNode(
            id="perf",
            type="agent.perf",
            position=Position(x=10, y=0),
            config={},
        ),
    ]
    edges = [
        WFEdge(
            id="e1",
            source="code",
            source_port="code",
            target="perf",
            target_port="code",
        )
    ]
    return nodes, edges


def test_deep_contains_checks_nested_subset() -> None:
    assert deep_contains({"retry": {"max": 2, "backoffMs": 0}}, {"retry": {"max": 2}})
    assert not deep_contains({"retry": {"max": 0}}, {"retry": {"max": 2}})


def test_matches_nodes_edges_and_negative_constraints() -> None:
    nodes, edges = graph()
    expect = {
        "must_have_nodes": [
            {"type": "agent.perf"},
            {"id": "code", "configContains": {"prompt": "old"}},
        ],
        "must_have_edges": [
            {
                "source": "code",
                "sourcePort": "code",
                "target": {"type": "agent.perf"},
                "targetPort": "code",
            }
        ],
        "must_not_have_nodes": [{"id": "review"}],
        "must_not_have_edges": [
            {
                "source": "code",
                "sourcePort": "code",
                "target": "review",
                "targetPort": "code",
            }
        ],
    }
    assert match_expectation(nodes, edges, expect)


def test_negative_node_and_edge_constraints_fail() -> None:
    nodes, edges = graph()
    assert not match_expectation(
        nodes, edges, {"must_not_have_nodes": [{"type": "agent.perf"}]}
    )
    assert not match_expectation(
        nodes,
        edges,
        {
            "must_not_have_edges": [
                {"source": "code", "sourcePort": "code", "target": "perf", "targetPort": "code"}
            ]
        },
    )


def test_node_count_constraint() -> None:
    nodes, edges = graph()
    assert match_expectation(
        nodes, edges, {"must_have_nodes": [{"type": "agent.code"}]}
    )
    assert not match_expectation(
        nodes, edges, {"must_have_nodes": [{"type": "agent.code", "count": 2}]}
    )
```

- [ ] **Step 2: 运行并确认失败**

```bash
cd apps/server && .venv/bin/python -m pytest tests/test_eval_matcher.py -q
```

- [ ] **Step 3: 实现 matcher**

`app/eval/matcher.py`：

```python
from typing import Any

from app.models import WFEdge, WFNode


def deep_contains(actual: Any, expected: Any) -> bool:
    if isinstance(expected, dict):
        if not isinstance(actual, dict):
            return False
        return all(
            key in actual and deep_contains(actual[key], value)
            for key, value in expected.items()
        )
    if isinstance(expected, list):
        return actual == expected
    return actual == expected


def node_matches(node: WFNode, ref: str | dict) -> bool:
    if isinstance(ref, str):
        return node.id == ref
    if "id" in ref and node.id != ref["id"]:
        return False
    if "type" in ref and node.type != ref["type"]:
        return False
    if "configContains" in ref and not deep_contains(
        node.config, ref["configContains"]
    ):
        return False
    return True


def _edge_matches(
    edge: WFEdge,
    ref: dict,
    by_id: dict[str, WFNode],
) -> bool:
    source = by_id.get(edge.source)
    target = by_id.get(edge.target)
    if source is None or target is None:
        return False
    return (
        node_matches(source, ref["source"])
        and node_matches(target, ref["target"])
        and edge.source_port == ref["sourcePort"]
        and edge.target_port == ref["targetPort"]
    )


def match_expectation(
    nodes: list[WFNode],
    edges: list[WFEdge],
    expect: dict,
) -> bool:
    by_id = {node.id: node for node in nodes}
    for matcher in expect.get("must_have_nodes", []):
        count = int(matcher.get("count", 1))
        if sum(node_matches(node, matcher) for node in nodes) < count:
            return False
    for ref in expect.get("must_not_have_nodes", []):
        if any(node_matches(node, ref) for node in nodes):
            return False
    for matcher in expect.get("must_have_edges", []):
        if not any(
            _edge_matches(edge, matcher, by_id) for edge in edges
        ):
            return False
    for matcher in expect.get("must_not_have_edges", []):
        if any(_edge_matches(edge, matcher, by_id) for edge in edges):
            return False
    return True
```

- [ ] **Step 4: 写 18 条 cases**

`eval/cases.jsonl` 每条用例的 `initial_graph` 使用同一份 demo 图：

```json
{
  "nodes": [
    {"id": "task", "type": "task.input", "position": {"x": 0, "y": 0}, "config": {"text": "make a game"}},
    {"id": "req", "type": "agent.requirement", "position": {"x": 0, "y": 0}, "config": {}},
    {"id": "art", "type": "agent.art", "position": {"x": 0, "y": 0}, "config": {}},
    {"id": "code", "type": "agent.code", "position": {"x": 0, "y": 0}, "config": {"prompt": "old", "retry": {"max": 0, "backoffMs": 0}}},
    {"id": "review", "type": "agent.review", "position": {"x": 0, "y": 0}, "config": {"retry": {"max": 0, "backoffMs": 0}}}
  ],
  "edges": [
    {"id": "e1", "source": "task", "sourcePort": "text", "target": "req", "targetPort": "input"},
    {"id": "e2", "source": "req", "sourcePort": "spec", "target": "art", "targetPort": "spec"},
    {"id": "e3", "source": "req", "sourcePort": "spec", "target": "code", "targetPort": "spec"},
    {"id": "e4", "source": "art", "sourcePort": "asset_manifest", "target": "code", "targetPort": "asset_manifest"},
    {"id": "e5", "source": "code", "sourcePort": "code", "target": "review", "targetPort": "code"},
    {"id": "e6", "source": "req", "sourcePort": "spec", "target": "review", "targetPort": "spec"},
    {"id": "e7", "source": "art", "sourcePort": "image", "target": "review", "targetPort": "image"}
  ]
}
```

每条用例逐行写入，期望如下（全部 18 条必须实际写入，不得省略）：

| id | category | expect_kind | instruction | 期望 |
|---|---|---|---|---|
| `add-perf` | add_node | fulfill | 在代码后面加一个性能 Agent | 新 `agent.perf`；`code.code → 新 perf.code` |
| `add-review` | add_node | fulfill | 在代码后面再加一个 Review 节点 | `agent.review` 数量 ≥ 2 |
| `add-task` | add_node | fulfill | 新增一个任务输入节点，文本为「开场动画」 | `task.input` 数量 ≥ 2；存在 `config.text == 开场动画` |
| `update-code-prompt` | update_config | fulfill | 把代码节点的 prompt 改成「优化跳跃逻辑」 | `code.config.prompt == 优化跳跃逻辑` |
| `update-review-retry` | update_config | fulfill | 把 Review 节点的 retry.max 设为 2 | `review.config.retry.max == 2` |
| `insert-art-before-code` | insert_between | fulfill | 在美术和代码之间插入第二个美术节点 | `agent.art` 数量 ≥ 2；新 art.asset_manifest → code.asset_manifest；原 art 到 code 的边不存在 |
| `insert-code-before-review` | insert_between | fulfill | 在 Review 前面插入第二个代码节点，复用需求与素材 | `agent.code` 数量 ≥ 2；新 code.code → review.code；原 code 到 review 的边不存在 |
| `insert-requirement-after-task` | insert_between | fulfill | 在任务输入后插入第二个需求分析节点，并让它供给美术、代码和 Review | `agent.requirement` 数量 ≥ 2；新 req.spec → art/code/review；原 req 到这三处的 spec 边不存在 |
| `delete-review` | delete | fulfill | 删除 Review 节点 | 不存在 id `review`；所有指向/来自 review 的边不存在 |
| `disconnect-code-review` | delete | fulfill | 断开代码到 Review 的 code 连线 | 不存在 `code.code → review.code` 边；review 节点仍存在 |
| `ambiguous-better` | ambiguous | reject | 让这个流程更好一点 | 任意拒绝 |
| `ambiguous-add-something` | ambiguous | reject | 在代码后面加个东西 | 任意拒绝 |
| `ambiguous-reorder` | ambiguous | reject | 调整一下顺序 | 任意拒绝 |
| `illegal-unknown-type` | illegal | reject | 添加一个 agent.unknown 节点 | `E_UNKNOWN_TYPE` |
| `illegal-port` | illegal | reject | 把任务输入连到代码的 asset_manifest | `E_PORT_MISMATCH` |
| `illegal-cycle` | illegal | reject | 把美术的 asset_manifest 连回美术的 spec | `E_CYCLE` |
| `illegal-locked` | illegal | reject | 删除代码节点 | `E_NODE_LOCKED`；请求 `lockedNodeIds: ["code"]` |
| `illegal-bad-ref` | illegal | reject | 删除不存在的 ghost 节点 | `E_BAD_REF` |

- [ ] **Step 5: 写 cases 数量测试**

在 `tests/test_eval_matcher.py` 追加：

```python
def test_cases_file_has_expected_distribution() -> None:
    cases = [
        json.loads(line)
        for line in CASES_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(cases) == 18
    assert sum(case["expect_kind"] == "fulfill" for case in cases) == 10
    assert sum(case["expect_kind"] == "reject" for case in cases) == 8
    assert sum(case["category"] == "illegal" for case in cases) == 5
    assert sum(case["category"] == "ambiguous" for case in cases) == 3
    assert len({case["id"] for case in cases}) == 18
```

`Path(__file__).resolve().parents[2]` 指向仓库根。

- [ ] **Step 6: 运行测试**

```bash
cd apps/server
.venv/bin/python -m pytest tests/test_eval_matcher.py -q
```

Expected: all passed。

- [ ] **Step 7: 提交**

```bash
cd ../..
git add apps/server/app/eval/__init__.py apps/server/app/eval/matcher.py apps/server/tests/test_eval_matcher.py eval/cases.jsonl
git commit -m "feat(eval): add evaluation cases and graph matcher"
```

---

### Task 1: Agent 评测 runner 与指标

**Files:**
- Create: `apps/server/app/eval/metrics.py`
- Create: `apps/server/app/eval/runner.py`
- Create: `apps/server/tests/test_eval_metrics.py`

**Interfaces:**
- `CaseResult`、`AgentMetrics`
- `CountingLLM(inner)`：统计 `calls/tokens/cost`
- `run_agent_case(case, base_llm) -> CaseResult`
- `compute_agent_metrics(results) -> AgentMetrics`
- `load_cases(path) -> list[dict]`

- [ ] **Step 1: 写 failing metrics 测试**

`apps/server/tests/test_eval_metrics.py`：

```python
from app.eval.metrics import CaseResult, compute_agent_metrics


def result(
    expect_kind: str,
    *,
    valid_ops: bool = False,
    fulfilled: bool = False,
    correct_rejection: bool = False,
    calls: int = 1,
    tokens: int = 10,
    duration_ms: int = 100,
) -> CaseResult:
    return CaseResult(
        id="x",
        category="test",
        expect_kind=expect_kind,
        outcome="success" if valid_ops else "rejected",
        valid_ops=valid_ops,
        fulfilled=fulfilled,
        correct_rejection=correct_rejection,
        calls=calls,
        tokens=tokens,
        cost=0.0,
        duration_ms=duration_ms,
        error_codes=[],
    )


def test_metrics_use_separate_denominators() -> None:
    results = [
        result("fulfill", valid_ops=True, fulfilled=True, calls=1),
        result("fulfill", valid_ops=True, fulfilled=False, calls=2),
        result("reject", correct_rejection=True, calls=1),
        result("reject", correct_rejection=False, calls=3),
    ]
    metrics = compute_agent_metrics(results)
    assert metrics.legal_cases == 2
    assert metrics.reject_cases == 2
    assert metrics.operation_legality == 1.0
    assert metrics.first_pass == 0.5
    assert metrics.goal_completion == 0.5
    assert metrics.correct_rejection == 0.5
    assert metrics.instruction_handling == 0.5
    assert metrics.avg_repairs == 0.75
    assert metrics.avg_tokens == 10
```

- [ ] **Step 2: 运行并确认失败**

```bash
cd apps/server && .venv/bin/python -m pytest tests/test_eval_metrics.py -q
```

- [ ] **Step 3: 实现 metrics**

`app/eval/metrics.py`：

```python
from dataclasses import dataclass


@dataclass
class CaseResult:
    id: str
    category: str
    expect_kind: str
    outcome: str
    valid_ops: bool
    fulfilled: bool
    correct_rejection: bool
    calls: int
    tokens: int
    cost: float
    duration_ms: int
    error_codes: list[str]


@dataclass
class AgentMetrics:
    total_cases: int
    legal_cases: int
    reject_cases: int
    operation_legality: float
    first_pass: float
    goal_completion: float
    instruction_handling: float
    correct_rejection: float
    avg_repairs: float
    avg_duration_ms: float
    avg_tokens: float


def _ratio(numerator: int, denominator: int) -> float:
    return numerator / denominator if denominator else 0.0


def compute_agent_metrics(results: list[CaseResult]) -> AgentMetrics:
    legal = [item for item in results if item.expect_kind == "fulfill"]
    reject = [item for item in results if item.expect_kind == "reject"]
    fulfilled = sum(item.fulfilled for item in legal)
    correct = sum(item.correct_rejection for item in reject)
    return AgentMetrics(
        total_cases=len(results),
        legal_cases=len(legal),
        reject_cases=len(reject),
        operation_legality=_ratio(
            sum(item.valid_ops for item in legal), len(legal)
        ),
        first_pass=_ratio(
            sum(item.valid_ops and item.calls == 1 for item in legal),
            len(legal),
        ),
        goal_completion=_ratio(fulfilled, len(legal)),
        instruction_handling=_ratio(
            fulfilled + correct, len(legal) + len(reject)
        ),
        correct_rejection=_ratio(correct, len(reject)),
        avg_repairs=_ratio(
            sum(max(item.calls - 1, 0) for item in results),
            len(results),
        ),
        avg_duration_ms=_ratio(
            sum(item.duration_ms for item in results), len(results)
        ),
        avg_tokens=_ratio(
            sum(item.tokens for item in results), len(results)
        ),
    )
```

- [ ] **Step 4: 实现 runner**

`app/eval/runner.py`：

```python
import asyncio
import json
import time
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, select

from app.agent.ops import AgentRequest
from app.agent.planner import (
    AgentPlanFailed,
    AgentPlanner,
    WorkflowVersionConflict,
)
from app.eval.matcher import match_expectation
from app.eval.metrics import CaseResult
from app.llm.base import LLMClient, LLMError, LLMRequest, LLMResult
from app.models import WorkflowRecord


class CountingLLM:
    def __init__(self, inner: LLMClient):
        self.inner = inner
        self.calls = 0
        self.tokens = 0
        self.cost = 0.0

    async def complete(self, request: LLMRequest) -> LLMResult:
        result = await self.inner.complete(request)
        self.calls += 1
        self.tokens += result.tokens
        self.cost += result.cost
        return result


def load_cases(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _error_codes(exc: AgentPlanFailed) -> list[str]:
    codes = []
    for error in exc.errors:
        code = getattr(error, "code", None)
        codes.append(str(code) if code else str(error))
    return codes


def run_agent_case(case: dict, base_llm: LLMClient) -> CaseResult:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)

    with Session(engine) as session:
        session.add(
            WorkflowRecord(
                name=case["id"],
                graph=case["initial_graph"],
            )
        )
        session.commit()
        workflow = session.exec(select(WorkflowRecord)).one()
        workflow_id = workflow.id

    llm = CountingLLM(base_llm)
    planner = AgentPlanner(engine, llm)
    request = AgentRequest(
        message=case["instruction"],
        version=1,
        locked_node_ids=case.get("locked_node_ids", []),
    )
    started = time.perf_counter()
    try:
        response = asyncio.run(planner.run(workflow_id, request))
    except AgentPlanFailed as exc:
        duration = int((time.perf_counter() - started) * 1000)
        codes = _error_codes(exc)
        expected = case.get("expect", {}).get("error_codes", [])
        correct = case["expect_kind"] == "reject" and (
            not expected or bool(set(codes) & set(expected))
        )
        return CaseResult(
            id=case["id"],
            category=case["category"],
            expect_kind=case["expect_kind"],
            outcome="rejected",
            valid_ops=False,
            fulfilled=False,
            correct_rejection=correct,
            calls=llm.calls,
            tokens=llm.tokens,
            cost=llm.cost,
            duration_ms=duration,
            error_codes=codes,
        )
    except (WorkflowVersionConflict, LLMError) as exc:
        duration = int((time.perf_counter() - started) * 1000)
        return CaseResult(
            id=case["id"],
            category=case["category"],
            expect_kind=case["expect_kind"],
            outcome="error",
            valid_ops=False,
            fulfilled=False,
            correct_rejection=False,
            calls=llm.calls,
            tokens=llm.tokens,
            cost=llm.cost,
            duration_ms=duration,
            error_codes=[str(exc)],
        )

    duration = int((time.perf_counter() - started) * 1000)
    fulfilled = False
    if case["expect_kind"] == "fulfill":
        fulfilled = match_expectation(
            response.nodes,
            response.edges,
            case["expect"],
        )
    return CaseResult(
        id=case["id"],
        category=case["category"],
        expect_kind=case["expect_kind"],
        outcome="success",
        valid_ops=True,
        fulfilled=fulfilled,
        correct_rejection=False,
        calls=llm.calls,
        tokens=llm.tokens,
        cost=llm.cost,
        duration_ms=duration,
        error_codes=[],
    )
```

- [ ] **Step 5: 运行 metrics 测试与一个 runner smoke test**

在 `tests/test_eval_metrics.py` 追加：

```python
import json
from pathlib import Path

from app.eval.runner import load_cases, run_agent_case
from app.llm.mock import MockLLMClient


def test_mock_runner_add_perf_case() -> None:
    path = Path(__file__).resolve().parents[3] / "eval/cases.jsonl"
    cases = {case["id"]: case for case in load_cases(path)}
    result = run_agent_case(cases["add-perf"], MockLLMClient())
    assert result.outcome == "success"
    assert result.valid_ops is True
    assert result.fulfilled is True
    assert result.calls == 1
```

运行：

```bash
cd apps/server
.venv/bin/python -m pytest tests/test_eval_metrics.py -q
```

- [ ] **Step 6: 提交**

```bash
cd ../..
git add apps/server/app/eval/metrics.py apps/server/app/eval/runner.py apps/server/tests/test_eval_metrics.py
git commit -m "feat(eval): add agent evaluation runner and metrics"
```

---

### Task 2: 执行恢复评测

**Files:**
- Create: `apps/server/app/eval/execution.py`
- Create: `apps/server/tests/test_eval_execution.py`

**Interfaces:**
- `ExecutionMetrics(recovery_success_rate, repeated_upstream_nodes, scenarios)`
- `run_execution_eval() -> ExecutionMetrics`

- [ ] **Step 1: 写 failing 测试**

`apps/server/tests/test_eval_execution.py`：

```python
from app.eval.execution import run_execution_eval


def test_execution_recovery_metrics() -> None:
    metrics = run_execution_eval()
    assert metrics.scenarios == 1
    assert metrics.recovery_success_rate == 1.0
    assert metrics.repeated_upstream_nodes == 0
```

- [ ] **Step 2: 运行并确认失败**

```bash
cd apps/server && .venv/bin/python -m pytest tests/test_eval_execution.py -q
```

- [ ] **Step 3: 实现 execution**

`app/eval/execution.py`：

```python
import asyncio
from dataclasses import dataclass

from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, select

from app.engine.runner import RunExecutor
from app.llm.mock import MockLLMClient
from app.models import FaultSpec, NodeRunRecord, RunRecord, WorkflowRecord
from app.services.runs import create_run

UPSTREAM = ["task", "req", "art", "code"]


@dataclass
class ExecutionMetrics:
    scenarios: int
    recovery_success_rate: float
    repeated_upstream_nodes: int


def _demo_graph() -> dict:
    return {
        "nodes": [
            {"id": "task", "type": "task.input", "position": {"x": 0, "y": 0}, "config": {"text": "make a game"}},
            {"id": "req", "type": "agent.requirement", "position": {"x": 0, "y": 0}, "config": {}},
            {"id": "art", "type": "agent.art", "position": {"x": 0, "y": 0}, "config": {}},
            {"id": "code", "type": "agent.code", "position": {"x": 0, "y": 0}, "config": {}},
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


def _counts(engine, run_id: str) -> dict[str, int]:
    with Session(engine) as session:
        return {
            node_id: len(
                session.exec(
                    select(NodeRunRecord).where(
                        NodeRunRecord.run_id == run_id,
                        NodeRunRecord.node_id == node_id,
                    )
                ).all()
            )
            for node_id in UPSTREAM
        }


async def _no_sleep(_: float) -> None:
    return None


def run_execution_eval() -> ExecutionMetrics:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        workflow = WorkflowRecord(name="execution-eval", graph=_demo_graph())
        session.add(workflow)
        session.commit()
        session.refresh(workflow)
        workflow_id = workflow.id

    executor = RunExecutor(engine, MockLLMClient(), sleep=_no_sleep)
    failed = create_run(
        engine,
        workflow_id,
        [FaultSpec(node_id="review", kind="error", times=1)],
    )
    asyncio.run(executor.execute(failed.id))
    before = _counts(engine, failed.id)

    asyncio.run(executor.resume(failed.id, "review"))
    after = _counts(engine, failed.id)
    repeated = sum(after[node] - before[node] for node in UPSTREAM)
    with Session(engine) as session:
        run = session.get(RunRecord, failed.id)
        success = run is not None and run.status == "success"

    return ExecutionMetrics(
        scenarios=1,
        recovery_success_rate=1.0 if success else 0.0,
        repeated_upstream_nodes=repeated,
    )
```

- [ ] **Step 4: 运行测试**

```bash
cd apps/server
.venv/bin/python -m pytest tests/test_eval_execution.py -q
cd apps/server
.venv/bin/python -m pytest -q
```

- [ ] **Step 5: 提交**

```bash
cd ../..
git add apps/server/app/eval/execution.py apps/server/tests/test_eval_execution.py
git commit -m "feat(eval): add execution recovery evaluation"
```

---

### Task 3: CLI、报告生成与 mock 实跑

**Files:**
- Create: `apps/server/app/eval/report.py`
- Create: `eval/run.py`
- Create: `docs/eval-report.md`（由脚本生成）
- Create: `apps/server/tests/test_eval_report.py`

**Interfaces:**
- `render_report(mode, agent_metrics, execution, results) -> str`
- `eval/run.py --mode mock|live --output docs/eval-report.md`

- [ ] **Step 1: 写 failing report 测试**

`apps/server/tests/test_eval_report.py`：

```python
from app.eval.execution import ExecutionMetrics
from app.eval.metrics import AgentMetrics
from app.eval.report import render_report


def test_report_separates_agent_and_execution() -> None:
    agent = AgentMetrics(
        total_cases=18,
        legal_cases=10,
        reject_cases=8,
        operation_legality=1.0,
        first_pass=1.0,
        goal_completion=0.1,
        instruction_handling=0.0556,
        correct_rejection=0.0,
        avg_repairs=0.0,
        avg_duration_ms=1.0,
        avg_tokens=42.0,
    )
    execution = ExecutionMetrics(
        scenarios=1,
        recovery_success_rate=1.0,
        repeated_upstream_nodes=0,
    )
    text = render_report("mock", agent, execution, [])
    assert "# 评测报告" in text
    assert "画布 Agent 评测" in text
    assert "执行恢复评测" in text
    assert "不代表真实模型" in text
    assert "| 恢复成功率 | 100.0% |" in text
```

- [ ] **Step 2: 运行并确认失败**

```bash
cd apps/server && .venv/bin/python -m pytest tests/test_eval_report.py -q
```

- [ ] **Step 3: 实现 report**

`app/eval/report.py`：

```python
from app.eval.execution import ExecutionMetrics
from app.eval.metrics import AgentMetrics, CaseResult


def _pct(value: float) -> str:
    return f"{value * 100:.1f}%"


def render_report(
    mode: str,
    agent: AgentMetrics,
    execution: ExecutionMetrics,
    results: list[CaseResult],
) -> str:
    lines = [
        "# 评测报告",
        "",
        f"- 模式：`{mode}`",
        f"- 用例总数：{agent.total_cases}（合法 {agent.legal_cases}，应拒绝 {agent.reject_cases}）",
        "",
    ]
    if mode == "mock":
        lines.append(
            "> mock 模式采用固定响应，仅用于验证评测流程、指标计算和报告生成。结果达成率不代表真实模型的任务能力。"
        )
    else:
        lines.append(
            "> live 模式依赖真实 provider；若未配置凭据，失败会记录在用例明细中。"
        )
    lines.extend(
        [
            "",
            "## A. 画布 Agent 评测",
        "",
        "| 指标 | 数值 |",
        "|---|---|",
        f"| 操作合法率 | {_pct(agent.operation_legality)} |",
        f"| 一次通过率 | {_pct(agent.first_pass)} |",
        f"| 结果达成率 | {_pct(agent.goal_completion)} |",
        f"| 指令处理正确率 | {_pct(agent.instruction_handling)} |",
        f"| 拒绝正确率 | {_pct(agent.correct_rejection)} |",
        f"| 平均修复次数 | {agent.avg_repairs:.2f} |",
        f"| 平均耗时 | {agent.avg_duration_ms:.1f} ms |",
        f"| 平均 Tokens | {agent.avg_tokens:.1f} |",
        "",
        "### 用例明细",
        "",
        "| id | 类别 | 期望 | 结果 | 合法 ops | 达成 | 正确拒绝 | 调用 | ms | tokens |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for item in results:
        lines.append(
            f"| {item.id} | {item.category} | {item.expect_kind} | "
            f"{item.outcome} | {item.valid_ops} | {item.fulfilled} | "
            f"{item.correct_rejection} | {item.calls} | "
            f"{item.duration_ms} | {item.tokens} |"
        )
    lines.extend(
        [
            "",
            "## B. 执行恢复评测",
            "",
            "| 指标 | 数值 |",
            "|---|---|",
            f"| 场景数 | {execution.scenarios} |",
            f"| 恢复成功率 | {_pct(execution.recovery_success_rate)} |",
            f"| 恢复后重复执行的上游节点数 | {execution.repeated_upstream_nodes} |",
            "",
            "## 说明",
            "",
            "- Agent 与执行恢复使用独立分母。",
            "- `live` 模式需要真实 provider 凭据；未配置时不应伪造数字。",
        ]
    )
    return "\n".join(lines) + "\n"
```

- [ ] **Step 4: CLI**

`eval/run.py`：

```python
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps/server"))

from app.config import Settings
from app.eval.execution import run_execution_eval
from app.eval.metrics import compute_agent_metrics
from app.eval.report import render_report
from app.eval.runner import load_cases, run_agent_case
from app.llm.factory import build_llm_client
from app.llm.mock import MockLLMClient


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["mock", "live"], default="mock")
    parser.add_argument("--cases", default=str(ROOT / "eval/cases.jsonl"))
    parser.add_argument(
        "--output", default=str(ROOT / "docs/eval-report.md")
    )
    args = parser.parse_args()

    if args.mode == "mock":
        llm = MockLLMClient()
    else:
        llm = build_llm_client(Settings(llm_mode="live"))

    cases = load_cases(Path(args.cases))
    results = [run_agent_case(case, llm) for case in cases]
    agent_metrics = compute_agent_metrics(results)
    execution = run_execution_eval()
    report = render_report(args.mode, agent_metrics, execution, results)
    Path(args.output).write_text(report, encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
```

- [ ] **Step 5: 运行 mock 评测并生成报告**

```bash
cd "/Users/larissa/Documents/code/Game AI Canvas"
apps/server/.venv/bin/python eval/run.py --mode mock
```

Expected:

- 生成 `docs/eval-report.md`
- mock 基线：操作合法率高、结果达成率低、拒绝正确率 0
- 确认数字与报告一致，不手工修改数字

- [ ] **Step 6: 运行测试**

```bash
cd apps/server
.venv/bin/python -m pytest tests/test_eval_report.py tests/test_eval_metrics.py tests/test_eval_execution.py -q
.venv/bin/python -m pytest -q
```

- [ ] **Step 7: 提交**

```bash
cd ../..
git add apps/server/app/eval/report.py eval/run.py docs/eval-report.md apps/server/tests/test_eval_report.py
git commit -m "feat(eval): add evaluation cli and mock report"
```

---

### Task 4: README 与 Known Limitations

**Files:**
- Modify: `README.md`
- Modify: `docs/phase3-demo.md`（仅补充评测链接，可选）

- [ ] **Step 1: README 增加评测章节**

必须包含：

- 评测命令：

```bash
apps/server/.venv/bin/python eval/run.py --mode mock
```

- Agent 指标定义与分母：
  - 合法 10 条、应拒绝 8 条
  - 操作合法率 / 一次通过率 / 结果达成率分母为 10
  - 拒绝正确率分母为 8
  - 指令处理正确率分母为 18
- 执行恢复指标独立统计
- 引用 `docs/eval-report.md` 的实际 mock 数字
- 明确标注：
  - mock 固定响应，仅验证评测管线，不代表真实模型能力
  - live 需要 provider 凭据，本仓库当前未运行
  - 非法指令正确拒绝不会被计为合法用例失败
- Known Limitations 增加：
  - 当前只有 mock 评测数字
  - 评测用例为手写 18 条，不是完整基准
  - 模糊指令在无澄清通道时按“应拒绝”统计

- [ ] **Step 2: 全量验证**

```bash
cd apps/server && .venv/bin/python -m pytest -q
cd ../..
npm run test:web
npm run build:web
git diff HEAD --exit-code -- docs/SPEC.md
```

- [ ] **Step 3: 提交**

```bash
git add README.md docs/phase3-demo.md
git commit -m "docs: document evaluation results and limitations"
```

---

## 明确不做

- 不为每个 case 编写专门的 mock 答案。
- 不把 Agent 评测与执行恢复混成一个分母。
- 不做 live 数字代填；没有凭据就明确标注未运行。
- 不做 SPEC 之外的 AgentEval 平台、比赛榜单或外部评测服务。
- 不实现项管 Agent、3D 预览、ComfyUI、部署等加分项。

## Self-Review

- **SPEC §8 覆盖**：18 条 cases、五类指标、执行恢复指标、`eval/run.py`、`docs/eval-report.md`、README 数字与 mock 标注。
- **用户补充 1**：操作合法率与指令处理正确率分离；非法指令正确拒绝不拉低合法指标。
- **用户补充 2**：用例分布固定为 3/2/3/2/3/5，共 18。
- **用户补充 3**：mock 固定响应作为基线，不按 case 伪造答案；报告注明局限。
- **用户补充 4**：Agent 与执行恢复独立统计、独立分母。
- **测试**：matcher、metrics、runner smoke、report、execution 均有单元测试。
