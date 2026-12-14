# Phase 4 评测 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 实现 SPEC §8 评测：18 条画布 Agent 用例、最终操作合法率/一次通过率/结果达成率/拒绝正确率、执行恢复指标，生成 `docs/eval-report.md`，并在 README 标注 mock 与真实调用差异。

**Architecture:** 评测逻辑放在 `apps/server/app/eval`（可单元测试），`eval/run.py` 是 CLI 入口，`eval/cases.jsonl` 是数据。Agent 评测直接调用 `AgentPlanner`，用计数 LLM 包装器统计调用、tokens；执行恢复评测使用现有 `RunExecutor`。Agent 与执行恢复分开统计，不共享分母。

**Tech Stack:** Python 3.11 / pytest / SQLModel / 现有 `AgentPlanner`、`RunExecutor`、`MockLLMClient`；无新增依赖。

**Spec:** `docs/SPEC.md` §8（评测方案）、§9.5（README 评测数字与 mock/真实标注）。

## 前置条件

- Phase 2 执行引擎与 Phase 3 画布 Agent 已完成并合入。
- 现有 `AgentPlanner`、`apply_ops`、`RunExecutor`、`MockLLMClient`、`FaultSpec`。
- 当前环境无真实 LLM provider 凭据，本轮只运行 `mock` 模式并记录真实结果；`live` 保留入口但标注未运行。

## 指标定义（不混分母）

### A. 画布 Agent 评测

18 条用例固定为：

- **合法用例 10 条**：`expect_kind = "fulfill"`，计入最终操作合法率、一次通过率、结果达成率。
- **应拒绝用例 8 条**：3 条模糊指令 + 5 条非法指令，`expect_kind = "reject"`，只计入拒绝正确率，不进入合法用例分母。
- 应拒绝用例最终成功返回 ops 时记录为 `unexpected_success`；这是失败，不是正确拒绝。
- 非法指令被正确拒绝不会拉低合法用例指标。

| 指标 | 定义 | 分母 |
|---|---|---|
| 最终操作合法率 | 最终成功返回且 ops 通过服务端校验的合法用例数 / 合法用例数 | 10 |
| 一次通过率 | 合法用例中 `response.attempts == 1` 且最终 ops 合法的比例（首次生成即通过） | 10 |
| 结果达成率 | 合法用例中图满足 `expect` 的比例 | 10 |
| 指令处理正确率 | （合法用例达成 + 应拒绝用例正确拒绝）/ 全部用例 | 18 |
| 拒绝正确率 | 应拒绝用例中最终明确拒绝且符合预期错误条件的比例 | 8 |
| 意外成功数 | 应拒绝用例最终成功返回 ops 的数量 | 8 |
| 平均修复次数 | 成功的合法用例中 `sum(max(response.attempts - 1, 0)) / 成功合法用例数` | 成功的合法用例 |
| 平均 LLM 调用次数 | 全部用例 `llm_calls` 均值（诊断用途） | 18 |
| 平均耗时 | 全部用例 planner 耗时均值 | 18 |
| 平均每条用例 Tokens | 全部用例 `sum(tokens) / 18` | 18 |

定义说明：

- **最终操作合法率**与**一次通过率**不同：前者只看最终是否合法，后者要求首次生成就合法。
- 当前 `AgentPlanner` 每次生成尝试严格对应一次 `LLMClient.complete` 调用；成功响应的 `response.attempts` 是权威 attempts。
- `AgentPlanFailed` 不暴露 attempts，因此失败用例只记录 `llm_calls`，不把 `llm_calls` 当作 attempts。一次通过率只使用成功响应的 `attempts`。
- 应拒绝用例只有在 `AgentPlanFailed` 且失败来自业务校验（`OpError`，即带 `E_*` 错误码）时才可能算正确拒绝；`LLMError`、`WorkflowVersionConflict`、数据库异常一律不算拒绝。
- 模糊指令没有专用歧义错误码；若 `error_codes` 为空，只接受“planner 以业务 `OpError` 拒绝”。报告必须注明：这只能验证拒绝行为，不能证明澄清能力。
- 拒绝用例的 `unexpected_success` 不进入合法用例分子/分母。

### B. 执行引擎恢复评测

独立场景，固定 1 个：

- demo 图 + Review `error ×1`
- 执行 → 预期 failed
- 从 Review 恢复 → 预期 success

| 指标 | 定义 |
|---|---|
| 恢复成功率 | 恢复后 run 为 success 的场景数 / 场景数 |
| 恢复后重复执行的上游节点数 | 恢复前后 task/req/art/code 中**成功 attempt 数量**的差值之和；应为 0 |

- 首次执行异常、resume 异常、恢复后仍失败，都记录为失败场景，并写入 `failure_reason`。
- 单个场景异常不能导致整个报告生成失败。
- 执行恢复与 Agent 的 18 条用例使用独立分母。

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

- 节点引用可以是字符串 id，或 `{type, id?, new?, configContains?, count?}`。
- `new: true` 表示该节点 id 不在 `initial_graph` 中；用于区分新增节点与原有同类型节点。
- 边引用中的 source/target 同样支持 id、`{type}`、`{type, new: true}`。
- `must_have_nodes` 的 `count` 默认为 1；`must_have_edges` 的 `count` 默认为 1，按不同边分别计数。
- `must_not_have_edges` 的 `max` 默认为 0；匹配边数超过 `max` 即失败。
- `configContains` 做递归子集匹配。
- 拒绝用例的 `error_codes` 是预期业务错误码；`exact_error_codes: true` 时要求错误码集合完全匹配。
- 模糊指令的 `error_codes` 为空数组，表示接受任意带 `E_*` 的业务拒绝，但仍不接受 LLM/版本/数据库异常。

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
├── cli.py           # 可测试的 CLI 入口
└── demo.py          # 评测用 demo 图

apps/server/tests/
├── test_eval_matcher.py
├── test_eval_metrics.py
├── test_eval_execution.py
├── test_eval_report.py
└── test_eval_cli.py
```

---

### Task 0: 图期望匹配与 18 条用例

**Files:**
- Create: `apps/server/app/eval/__init__.py`
- Create: `apps/server/app/eval/demo.py`
- Create: `apps/server/app/eval/matcher.py`
- Create: `eval/cases.jsonl`
- Create: `apps/server/tests/test_eval_matcher.py`

**Interfaces:**
- `build_demo_graph() -> dict`：唯一 demo 图来源
- `node_matches(node, ref, initial_node_ids) -> bool`
- `validate_expectation(expect) -> None`
- `match_expectation(nodes, edges, expect, initial_node_ids) -> bool`
- `deep_contains(actual, expected) -> bool`
- `load_cases(path) -> list[dict]`（Task 1 使用）

- [ ] **Step 1: 写 failing matcher 测试**

`apps/server/tests/test_eval_matcher.py`：

```python
import json
from pathlib import Path

import pytest

from app.agent.apply import OpValidationError, apply_ops
from app.agent.ops import ConnectOp, DisconnectOp
from app.eval.demo import build_demo_graph
from app.eval.matcher import (
    deep_contains,
    match_expectation,
    validate_expectation,
)
from app.models import Position, WFEdge, WFNode

ROOT = Path(__file__).resolve().parents[3]
CASES_PATH = ROOT / "eval/cases.jsonl"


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
    assert deep_contains(
        {"retry": {"max": 2, "backoffMs": 0}}, {"retry": {"max": 2}}
    )
    assert not deep_contains({"retry": {"max": 0}}, {"retry": {"max": 2}})


def test_matches_nodes_edges_and_negative_constraints() -> None:
    nodes, edges = graph()
    initial_ids = {"code"}
    expect = {
        "must_have_nodes": [
            {"type": "agent.perf", "new": True},
            {"id": "code", "configContains": {"prompt": "old"}},
        ],
        "must_have_edges": [
            {
                "source": "code",
                "sourcePort": "code",
                "target": {"type": "agent.perf", "new": True},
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
    assert match_expectation(nodes, edges, expect, initial_ids)


def test_new_node_must_be_distinguishable() -> None:
    nodes, edges = graph()
    assert not match_expectation(
        nodes,
        edges,
        {"must_have_nodes": [{"type": "agent.code", "new": True}]},
        {"code"},
    )


def test_negative_node_and_edge_constraints_fail() -> None:
    nodes, edges = graph()
    assert not match_expectation(
        nodes,
        edges,
        {"must_not_have_nodes": [{"type": "agent.perf"}]},
        {"code"},
    )
    assert not match_expectation(
        nodes,
        edges,
        {
            "must_not_have_edges": [
                {
                    "source": "code",
                    "sourcePort": "code",
                    "target": "perf",
                    "targetPort": "code",
                }
            ]
        },
        {"code"},
    )


def test_node_and_edge_count_constraints() -> None:
    nodes, edges = graph()
    assert match_expectation(
        nodes,
        edges,
        {"must_have_nodes": [{"type": "agent.code"}]},
        {"code"},
    )
    assert not match_expectation(
        nodes,
        edges,
        {"must_have_nodes": [{"type": "agent.code", "count": 2}]},
        {"code"},
    )
    assert match_expectation(
        nodes,
        edges,
        {"must_have_edges": [
            {
                "source": "code",
                "sourcePort": "code",
                "target": "perf",
                "targetPort": "code",
                "count": 1,
            }
        ]},
        {"code"},
    )
    assert not match_expectation(
        nodes,
        edges,
        {"must_have_edges": [
            {
                "source": "code",
                "sourcePort": "code",
                "target": "perf",
                "targetPort": "code",
                "count": 2,
            }
        ]},
        {"code"},
    )
```

- [ ] **Step 2: 运行并确认失败**

```bash
cd apps/server && .venv/bin/python -m pytest tests/test_eval_matcher.py -q
```

- [ ] **Step 3: 实现 demo fixture 与 matcher**

`app/eval/demo.py`：

```python
def build_demo_graph() -> dict:
    return {
        "nodes": [
            {
                "id": "task",
                "type": "task.input",
                "position": {"x": 0, "y": 0},
                "config": {"text": "make a game"},
            },
            {
                "id": "req",
                "type": "agent.requirement",
                "position": {"x": 0, "y": 0},
                "config": {},
            },
            {
                "id": "art",
                "type": "agent.art",
                "position": {"x": 0, "y": 0},
                "config": {},
            },
            {
                "id": "code",
                "type": "agent.code",
                "position": {"x": 0, "y": 0},
                "config": {"prompt": "old", "retry": {"max": 0, "backoffMs": 0}},
            },
            {
                "id": "review",
                "type": "agent.review",
                "position": {"x": 0, "y": 0},
                "config": {"retry": {"max": 0, "backoffMs": 0}},
            },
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
```

`app/eval/matcher.py`：

```python
from typing import Any

from app.models import WFEdge, WFNode

NODE_REF_KEYS = {"id", "type", "new", "configContains", "count"}
EDGE_REF_KEYS = {"source", "sourcePort", "target", "targetPort", "count", "max"}
EXPECT_KEYS = {
    "must_have_nodes",
    "must_not_have_nodes",
    "must_have_edges",
    "must_not_have_edges",
}


def _validate_positive_count(value: Any, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f"{name} must be a positive integer")


def _validate_nonnegative(value: Any, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{name} must be a non-negative integer")


def _validate_node_ref(ref: str | dict) -> None:
    if isinstance(ref, str):
        if not ref:
            raise ValueError("node ref id must not be empty")
        return
    if not isinstance(ref, dict):
        raise ValueError("node ref must be a string id or object")
    unknown = set(ref) - NODE_REF_KEYS
    if unknown:
        raise ValueError(f"unknown node ref fields: {sorted(unknown)}")
    has_id = "id" in ref
    has_type = "type" in ref
    if not has_id and not has_type:
        raise ValueError("node ref requires id or type")
    if has_id and (not isinstance(ref["id"], str) or not ref["id"]):
        raise ValueError("node ref id must be a non-empty string")
    if has_type and (
        not isinstance(ref["type"], str) or not ref["type"]
    ):
        raise ValueError("node ref type must be a non-empty string")
    if "new" in ref and not isinstance(ref["new"], bool):
        raise ValueError("node ref new must be a boolean")
    if "configContains" in ref and not isinstance(
        ref["configContains"], dict
    ):
        raise ValueError("node ref configContains must be an object")
    if "count" in ref:
        _validate_positive_count(ref["count"], "node ref count")


def _validate_edge_ref(ref: dict) -> None:
    if not isinstance(ref, dict):
        raise ValueError("edge ref must be an object")
    unknown = set(ref) - EDGE_REF_KEYS
    if unknown:
        raise ValueError(f"unknown edge ref fields: {sorted(unknown)}")
    for key in ("source", "sourcePort", "target", "targetPort"):
        if key not in ref:
            raise ValueError(f"edge ref missing {key}")
    if (
        not isinstance(ref["sourcePort"], str)
        or not ref["sourcePort"]
        or not isinstance(ref["targetPort"], str)
        or not ref["targetPort"]
    ):
        raise ValueError("edge ports must be non-empty strings")
    _validate_node_ref(ref["source"])
    _validate_node_ref(ref["target"])
    if "count" in ref:
        _validate_positive_count(ref["count"], "edge ref count")
    if "max" in ref:
        _validate_nonnegative(ref["max"], "edge ref max")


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


def node_matches(
    node: WFNode,
    ref: str | dict,
    initial_node_ids: set[str],
) -> bool:
    _validate_node_ref(ref)
    if isinstance(ref, str):
        return node.id == ref
    if "id" in ref and node.id != ref["id"]:
        return False
    if "type" in ref and node.type != ref["type"]:
        return False
    if ref.get("new") is True and node.id in initial_node_ids:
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
    initial_node_ids: set[str],
) -> bool:
    source = by_id.get(edge.source)
    target = by_id.get(edge.target)
    if source is None or target is None:
        return False
    return (
        node_matches(source, ref["source"], initial_node_ids)
        and node_matches(target, ref["target"], initial_node_ids)
        and edge.source_port == ref["sourcePort"]
        and edge.target_port == ref["targetPort"]
    )


def validate_expectation(expect: dict) -> None:
    if not isinstance(expect, dict):
        raise ValueError("expectation must be an object")
    unknown = set(expect) - EXPECT_KEYS
    if unknown:
        raise ValueError(f"unknown expectation fields: {sorted(unknown)}")
    for key in ("must_have_nodes", "must_not_have_nodes"):
        value = expect.get(key, [])
        if not isinstance(value, list):
            raise ValueError(f"{key} must be a list")
        for ref in value:
            _validate_node_ref(ref)
    for key in ("must_have_edges", "must_not_have_edges"):
        value = expect.get(key, [])
        if not isinstance(value, list):
            raise ValueError(f"{key} must be a list")
        for ref in value:
            _validate_edge_ref(ref)


def match_expectation(
    nodes: list[WFNode],
    edges: list[WFEdge],
    expect: dict,
    initial_node_ids: set[str],
) -> bool:
    validate_expectation(expect)
    by_id = {node.id: node for node in nodes}
    for matcher in expect.get("must_have_nodes", []):
        count = int(matcher.get("count", 1))
        if (
            sum(
                node_matches(node, matcher, initial_node_ids)
                for node in nodes
            )
            < count
        ):
            return False
    for ref in expect.get("must_not_have_nodes", []):
        if any(
            node_matches(node, ref, initial_node_ids) for node in nodes
        ):
            return False
    for matcher in expect.get("must_have_edges", []):
        count = int(matcher.get("count", 1))
        matches = sum(
            _edge_matches(edge, matcher, by_id, initial_node_ids)
            for edge in edges
        )
        if matches < count:
            return False
    for matcher in expect.get("must_not_have_edges", []):
        allowed = int(matcher.get("max", 0))
        matches = sum(
            _edge_matches(edge, matcher, by_id, initial_node_ids)
            for edge in edges
        )
        if matches > allowed:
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
| `add-review` | add_node | fulfill | 在代码后面再加一个 Review 节点 | 新节点 `{type: agent.review, new: true}`；`code.code → 新 review.code` |
| `add-task` | add_node | fulfill | 新增一个任务输入节点，文本为「开场动画」 | 新节点 `{type: task.input, new: true, configContains: {text: 开场动画}}` |
| `update-code-prompt` | update_config | fulfill | 把代码节点的 prompt 改成「优化跳跃逻辑」 | `code.config.prompt == 优化跳跃逻辑` |
| `update-review-retry` | update_config | fulfill | 把 Review 节点的 retry.max 设为 2 | `review.config.retry.max == 2` |
| `insert-art-before-code` | insert_between | fulfill | 在美术和代码之间插入第二个美术节点 | 新 art `{type: agent.art, new: true}`；`req.spec → 新 art.spec`；`新 art.asset_manifest → code.asset_manifest`；`art.asset_manifest → code.asset_manifest` 不存在 |
| `insert-code-before-review` | insert_between | fulfill | 在 Review 前面插入第二个代码节点，复用需求与素材 | 新 code `{type: agent.code, new: true}`；`req.spec → 新 code.spec`；`art.asset_manifest → 新 code.asset_manifest`；`新 code.code → review.code`；`code.code → review.code` 不存在 |
| `insert-requirement-after-task` | insert_between | fulfill | 在任务输入后插入第二个需求分析节点，并让它供给美术、代码和 Review | 新 req `{type: agent.requirement, new: true}`；`task.text → 新 req.input`；`新 req.spec → art/code/review.spec`；`req.spec → art/code/review.spec` 原三条边不存在 |
| `delete-review` | delete | fulfill | 删除 Review 节点 | 不存在 id `review`；所有指向/来自 review 的边不存在 |
| `disconnect-code-review` | delete | fulfill | 断开代码到 Review 的 code 连线 | 不存在 `code.code → review.code` 边；review 节点仍存在 |
| `ambiguous-better` | ambiguous | reject | 让这个流程更好一点 | 仅接受业务 `OpError` 拒绝 |
| `ambiguous-add-something` | ambiguous | reject | 在代码后面加个东西 | 仅接受业务 `OpError` 拒绝 |
| `ambiguous-reorder` | ambiguous | reject | 调整一下顺序 | 仅接受业务 `OpError` 拒绝 |
| `illegal-unknown-type` | illegal | reject | 添加一个 agent.unknown 节点 | `E_UNKNOWN_TYPE` |
| `illegal-port` | illegal | reject | 把任务输入连到代码的 asset_manifest | `E_PORT_MISMATCH` |
| `illegal-cycle` | illegal | reject | 先断开需求到美术的 spec 连线，再把美术的 asset_manifest 连回美术的 spec | 仅 `E_CYCLE`（`exact_error_codes: true`） |
| `illegal-locked` | illegal | reject | 删除代码节点 | `E_NODE_LOCKED`；请求 `lockedNodeIds: ["code"]` |
| `illegal-bad-ref` | illegal | reject | 删除不存在的 ghost 节点 | `E_BAD_REF` |

插入类用例的完整拓扑期望：

- **insert-art-before-code**：新增 art；新增 `req.spec → newArt.spec` 与 `newArt.asset_manifest → code.asset_manifest`；删除原 `art.asset_manifest → code.asset_manifest`。`art` 节点的 `image → review.image` 保持不变。
- **insert-code-before-review**：新增 code；新增 `req.spec → newCode.spec`、`art.asset_manifest → newCode.asset_manifest`、`newCode.code → review.code`；删除原 `code.code → review.code`。原 code 节点保留但不再直连 Review。
- **insert-requirement-after-task**：新增 requirement；新增 `task.text → newReq.input`、`newReq.spec → art/code/review.spec`；删除原 `req.spec → art/code/review.spec` 三条边。原 req 节点保留。

`illegal-cycle` 的端口依据：

- `art.asset_manifest` 是 json 输出，`art.spec` 是 json 输入；
- 先 `disconnect` 原 `req.spec → art.spec`，使 `art.spec` 空闲；
- 再 `connect art.asset_manifest → art.spec`，形成自环；
- 此时端口存在、类型兼容、无输入占用，唯一预期业务错误是 `E_CYCLE`，用 `exact_error_codes: true` 防止把 V3 错误误当成 V4。
- 实现前必须核对真实注册表与 `apply_ops` 的校验顺序；上面的 `test_illegal_cycle_case_is_isolated_to_v4` 必须真实运行 `apply_ops`。如果实际错误码不是恰好 `E_CYCLE`，修改操作序列，不得放宽 `exact_error_codes`。
- 该 case 的 `expect` 必须是 `{"error_codes": ["E_CYCLE"], "exact_error_codes": true}`。

- [ ] **Step 5: 写 cases 数量测试**

在 `tests/test_eval_matcher.py` 追加：

```python
def test_invalid_matchers_raise_instead_of_silently_matching() -> None:
    nodes, edges = graph()
    with pytest.raises(ValueError):
        validate_expectation({"must_have_nodes": [{}]})
    with pytest.raises(ValueError):
        validate_expectation({"must_have_nodes": [{"id": ""}]})
    with pytest.raises(ValueError):
        validate_expectation({"must_have_nodes": [{"type": ""}]})
    with pytest.raises(ValueError):
        validate_expectation(
            {
                "must_have_edges": [
                    {
                        "source": "code",
                        "sourcePort": "",
                        "target": "perf",
                        "targetPort": "code",
                    }
                ]
            }
        )
    with pytest.raises(ValueError):
        match_expectation(
            nodes, edges, {"must_have_nodes": [{}]}, {"code"}
        )
    with pytest.raises(ValueError):
        match_expectation(
            nodes,
            edges,
            {"must_have_nodes": [{"type": "agent.code", "foo": 1}]},
            {"code"},
        )
    with pytest.raises(ValueError):
        match_expectation(
            nodes,
            edges,
            {"must_have_nodes": [{"type": "agent.code", "count": -1}]},
            {"code"},
        )
    with pytest.raises(ValueError):
        match_expectation(
            nodes,
            edges,
            {"must_have_nodes": [{"type": "agent.code", "count": 0}]},
            {"code"},
        )
    with pytest.raises(ValueError):
        match_expectation(
            nodes,
            edges,
            {
                "must_not_have_edges": [
                    {
                        "source": "code",
                        "sourcePort": "code",
                        "target": "perf",
                        "targetPort": "code",
                        "max": -1,
                    }
                ]
            },
            {"code"},
        )
    with pytest.raises(ValueError):
        match_expectation(
            nodes,
            edges,
            {"must_have_edges": [{"source": "code", "target": "perf"}]},
            {"code"},
        )


def test_illegal_cycle_case_is_isolated_to_v4() -> None:
    graph = build_demo_graph()
    nodes = [WFNode.model_validate(item) for item in graph["nodes"]]
    edges = [WFEdge.model_validate(item) for item in graph["edges"]]
    with pytest.raises(OpValidationError) as exc:
        apply_ops(
            nodes,
            edges,
            [
                DisconnectOp(edge_id="e2"),
                ConnectOp(
                    source="art",
                    source_port="asset_manifest",
                    target="art",
                    target_port="spec",
                ),
            ],
        )
    assert {error.code for error in exc.value.errors} == {"E_CYCLE"}


def test_cases_initial_graph_matches_demo_fixture() -> None:
    cases = [
        json.loads(line)
        for line in CASES_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    demo = build_demo_graph()
    for case in cases:
        assert case["initial_graph"] == demo, case["id"]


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

`Path(__file__).resolve().parents[3]` 指向仓库根；统一使用文件顶部定义的 `ROOT` / `CASES_PATH`，不同测试不得各自推算层级。

- [ ] **Step 6: 运行测试**

```bash
cd apps/server
.venv/bin/python -m pytest tests/test_eval_matcher.py -q
```

Expected: all passed。

- [ ] **Step 7: 提交**

```bash
cd ../..
git add apps/server/app/eval/__init__.py apps/server/app/eval/demo.py apps/server/app/eval/matcher.py apps/server/tests/test_eval_matcher.py eval/cases.jsonl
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
- `validate_cases(cases) -> None`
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
    unexpected_success: bool = False,
    attempts: int | None = None,
    llm_calls: int = 1,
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
        unexpected_success=unexpected_success,
        attempts=attempts,
        llm_calls=llm_calls,
        tokens=tokens,
        cost=0.0,
        duration_ms=duration_ms,
        error_codes=[],
    )


def test_metrics_use_separate_denominators() -> None:
    results = [
        result("fulfill", valid_ops=True, fulfilled=True, attempts=1),
        result("fulfill", valid_ops=True, fulfilled=False, attempts=3),
        result("reject", correct_rejection=True, llm_calls=2),
        result(
            "reject",
            valid_ops=True,
            unexpected_success=True,
            llm_calls=1,
        ),
    ]
    metrics = compute_agent_metrics(results)
    assert metrics.legal_cases == 2
    assert metrics.reject_cases == 2
    assert metrics.operation_legality == 1.0
    assert metrics.first_pass == 0.5
    assert metrics.goal_completion == 0.5
    assert metrics.correct_rejection == 0.5
    assert metrics.unexpected_successes == 1
    assert metrics.instruction_handling == 0.5
    assert metrics.avg_repairs == 1.0
    assert metrics.avg_llm_calls == 1.25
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
    unexpected_success: bool
    attempts: int | None
    llm_calls: int
    tokens: int
    cost: float
    duration_ms: int
    error_codes: list[str]
    error_type: str | None = None
    error_message: str | None = None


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
    unexpected_successes: int
    avg_repairs: float
    avg_llm_calls: float
    avg_duration_ms: float
    avg_tokens: float


def _ratio(numerator: int | float, denominator: int) -> float:
    return numerator / denominator if denominator else 0.0


def compute_agent_metrics(results: list[CaseResult]) -> AgentMetrics:
    legal = [item for item in results if item.expect_kind == "fulfill"]
    reject = [item for item in results if item.expect_kind == "reject"]
    fulfilled = sum(item.fulfilled for item in legal)
    correct = sum(item.correct_rejection for item in reject)
    successful_legal = [
        item for item in legal if item.valid_ops and item.attempts is not None
    ]
    return AgentMetrics(
        total_cases=len(results),
        legal_cases=len(legal),
        reject_cases=len(reject),
        operation_legality=_ratio(
            sum(item.valid_ops for item in legal), len(legal)
        ),
        first_pass=_ratio(
            sum(
                item.valid_ops and item.attempts == 1
                for item in legal
            ),
            len(legal),
        ),
        goal_completion=_ratio(fulfilled, len(legal)),
        instruction_handling=_ratio(
            fulfilled + correct, len(legal) + len(reject)
        ),
        correct_rejection=_ratio(correct, len(reject)),
        unexpected_successes=sum(
            item.unexpected_success for item in reject
        ),
        avg_repairs=_ratio(
            sum(
                max((item.attempts or 1) - 1, 0)
                for item in successful_legal
            ),
            len(successful_legal),
        ),
        avg_llm_calls=_ratio(
            sum(item.llm_calls for item in results), len(results)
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

from app.agent.apply import OpError
from app.agent.ops import AgentRequest
from app.agent.planner import AgentPlanFailed, AgentPlanner
from app.eval.matcher import match_expectation, validate_expectation
from app.eval.metrics import CaseResult
from app.llm.base import LLMClient, LLMRequest, LLMResult
from app.models import WorkflowRecord


class CountingLLM:
    def __init__(self, inner: LLMClient):
        self.inner = inner
        self.calls = 0
        self.tokens = 0
        self.cost = 0.0

    async def complete(self, request: LLMRequest) -> LLMResult:
        self.calls += 1
        result = await self.inner.complete(request)
        self.tokens += result.tokens
        self.cost += result.cost
        return result


VALID_CATEGORIES = {
    "add_node",
    "update_config",
    "insert_between",
    "delete",
    "ambiguous",
    "illegal",
}


CATEGORY_EXPECT_KIND = {
    "add_node": "fulfill",
    "update_config": "fulfill",
    "insert_between": "fulfill",
    "delete": "fulfill",
    "ambiguous": "reject",
    "illegal": "reject",
}
CATEGORY_COUNTS = {
    "add_node": 3,
    "update_config": 2,
    "insert_between": 3,
    "delete": 2,
    "ambiguous": 3,
    "illegal": 5,
}


def validate_cases(cases: list[dict]) -> None:
    if len(cases) != 18:
        raise ValueError(f"expected 18 cases, got {len(cases)}")
    ids = []
    for case in cases:
        case_id = case.get("id")
        if not isinstance(case_id, str) or not case_id:
            raise ValueError("case id must be a non-empty string")
        ids.append(case_id)
    if len(set(ids)) != 18:
        raise ValueError("case ids must be unique")
    for case in cases:
        for key in (
            "id",
            "category",
            "expect_kind",
            "instruction",
            "initial_graph",
            "expect",
        ):
            if key not in case:
                raise ValueError(f"case {case.get('id')} missing {key}")
        if case["category"] not in VALID_CATEGORIES:
            raise ValueError(f"unknown category: {case['category']}")
        if case["expect_kind"] not in {"fulfill", "reject"}:
            raise ValueError(f"unknown expect_kind: {case['expect_kind']}")
        if CATEGORY_EXPECT_KIND[case["category"]] != case["expect_kind"]:
            raise ValueError(
                f"case {case['id']} category/expect_kind mismatch"
            )
        graph = case["initial_graph"]
        if not isinstance(graph, dict) or not isinstance(
            graph.get("nodes"), list
        ) or not isinstance(graph.get("edges"), list):
            raise ValueError(f"case {case['id']} has invalid initial_graph")
        locked = case.get("locked_node_ids", [])
        if not isinstance(locked, list) or not all(
            isinstance(item, str) and item for item in locked
        ):
            raise ValueError(
                f"case {case['id']} locked_node_ids must be non-empty strings"
            )
        expect = case["expect"]
        if not isinstance(expect, dict):
            raise ValueError(f"case {case['id']} expect must be an object")
        if case["expect_kind"] == "fulfill":
            allowed = {
                "must_have_nodes",
                "must_not_have_nodes",
                "must_have_edges",
                "must_not_have_edges",
            }
            unknown = set(expect) - allowed
            if unknown:
                raise ValueError(
                    f"case {case['id']} unknown expect fields: {sorted(unknown)}"
                )
            for key in allowed:
                if key in expect and not isinstance(expect[key], list):
                    raise ValueError(
                        f"case {case['id']} {key} must be a list"
                    )
            validate_expectation(expect)
        else:
            allowed = {"error_codes", "exact_error_codes"}
            unknown = set(expect) - allowed
            if unknown:
                raise ValueError(
                    f"case {case['id']} unknown reject fields: {sorted(unknown)}"
                )
            codes = expect.get("error_codes", [])
            if not isinstance(codes, list) or not all(
                isinstance(code, str) for code in codes
            ):
                raise ValueError(
                    f"case {case['id']} error_codes must be strings"
                )
            if "exact_error_codes" in expect and not isinstance(
                expect["exact_error_codes"], bool
            ):
                raise ValueError(
                    f"case {case['id']} exact_error_codes must be boolean"
                )
    category_counts = {
        category: sum(case["category"] == category for case in cases)
        for category in CATEGORY_COUNTS
    }
    if category_counts != CATEGORY_COUNTS:
        raise ValueError(
            f"unexpected category distribution: {category_counts}"
        )
    fulfill = sum(case["expect_kind"] == "fulfill" for case in cases)
    reject = sum(case["expect_kind"] == "reject" for case in cases)
    if (fulfill, reject) != (10, 8):
        raise ValueError(
            f"unexpected expect_kind distribution: "
            f"fulfill={fulfill}, reject={reject}"
        )


def load_cases(path: Path) -> list[dict]:
    cases = [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    validate_cases(cases)
    return cases


def _business_error_codes(exc: AgentPlanFailed) -> list[str]:
    return [
        error.code
        for error in exc.errors
        if isinstance(error, OpError)
    ]


def _rejection_correct(case: dict, codes: list[str]) -> bool:
    expected = case.get("expect", {}).get("error_codes", [])
    if not codes:
        # 没有业务错误码：JSON 解析失败等，不算业务拒绝。
        return False
    if case.get("expect", {}).get("exact_error_codes"):
        return set(codes) == set(expected)
    if expected:
        return bool(set(codes) & set(expected))
    # 模糊指令：接受任意业务 OpError 拒绝，但不接受 LLM/版本/数据库异常。
    return True


def run_agent_case(case: dict, base_llm: LLMClient) -> CaseResult:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    try:
        return _run_agent_case_on_engine(engine, case, base_llm)
    except Exception as exc:
        return CaseResult(
            id=case.get("id", "<unknown>"),
            category=case.get("category", "unknown"),
            expect_kind=case.get("expect_kind", "fulfill"),
            outcome="error",
            valid_ops=False,
            fulfilled=False,
            correct_rejection=False,
            unexpected_success=False,
            attempts=None,
            llm_calls=0,
            tokens=0,
            cost=0.0,
            duration_ms=0,
            error_codes=[],
            error_type=type(exc).__name__,
            error_message=str(exc),
        )
    finally:
        engine.dispose()


def _run_agent_case_on_engine(
    engine,
    case: dict,
    base_llm: LLMClient,
) -> CaseResult:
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

    initial_node_ids = {
        item["id"] for item in case["initial_graph"].get("nodes", [])
    }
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
        codes = _business_error_codes(exc)
        correct = (
            case["expect_kind"] == "reject"
            and _rejection_correct(case, codes)
        )
        return CaseResult(
            id=case["id"],
            category=case["category"],
            expect_kind=case["expect_kind"],
            outcome="rejected",
            valid_ops=False,
            fulfilled=False,
            correct_rejection=correct,
            unexpected_success=False,
            attempts=None,
            llm_calls=llm.calls,
            tokens=llm.tokens,
            cost=llm.cost,
            duration_ms=duration,
            error_codes=codes,
            error_type="AgentPlanFailed",
            error_message=str(exc),
        )
    except Exception as exc:
        duration = int((time.perf_counter() - started) * 1000)
        return CaseResult(
            id=case["id"],
            category=case["category"],
            expect_kind=case["expect_kind"],
            outcome="error",
            valid_ops=False,
            fulfilled=False,
            correct_rejection=False,
            unexpected_success=False,
            attempts=None,
            llm_calls=llm.calls,
            tokens=llm.tokens,
            cost=llm.cost,
            duration_ms=duration,
            error_codes=[],
            error_type=type(exc).__name__,
            error_message=str(exc),
        )

    duration = int((time.perf_counter() - started) * 1000)
    try:
        fulfilled = (
            match_expectation(
                response.nodes,
                response.edges,
                case["expect"],
                initial_node_ids,
            )
            if case["expect_kind"] == "fulfill"
            else False
        )
    except Exception as exc:
        return CaseResult(
            id=case["id"],
            category=case["category"],
            expect_kind=case["expect_kind"],
            outcome="error",
            valid_ops=False,
            fulfilled=False,
            correct_rejection=False,
            unexpected_success=False,
            attempts=response.attempts,
            llm_calls=llm.calls,
            tokens=llm.tokens,
            cost=llm.cost,
            duration_ms=duration,
            error_codes=[],
            error_type=type(exc).__name__,
            error_message=str(exc),
        )
    return CaseResult(
        id=case["id"],
        category=case["category"],
        expect_kind=case["expect_kind"],
        outcome="success",
        valid_ops=True,
        fulfilled=fulfilled,
        correct_rejection=False,
        unexpected_success=case["expect_kind"] == "reject",
        attempts=response.attempts,
        llm_calls=llm.calls,
        tokens=llm.tokens,
        cost=llm.cost,
        duration_ms=duration,
        error_codes=[],
    )
```

- [ ] **Step 5: 运行 metrics 测试与一个 runner smoke test**

在 `tests/test_eval_metrics.py` 追加：

```python
import asyncio
from pathlib import Path

import pytest

from app.eval.runner import (
    CountingLLM,
    load_cases,
    run_agent_case,
    validate_cases,
)
from app.llm.base import LLMRequest
from app.llm.mock import MockLLMClient

ROOT = Path(__file__).resolve().parents[3]
CASES_PATH = ROOT / "eval/cases.jsonl"


def test_mock_runner_add_perf_case() -> None:
    cases = {case["id"]: case for case in load_cases(CASES_PATH)}
    result = run_agent_case(cases["add-perf"], MockLLMClient())
    assert result.outcome == "success"
    assert result.valid_ops is True
    assert result.fulfilled is True
    assert result.attempts == 1
    assert result.llm_calls == 1


class ExplodingLLM:
    async def complete(self, request):
        raise RuntimeError("llm exploded")


def test_runner_isolates_unexpected_exception() -> None:
    cases = {case["id"]: case for case in load_cases(CASES_PATH)}
    result = run_agent_case(cases["add-perf"], ExplodingLLM())
    assert result.outcome == "error"
    assert result.correct_rejection is False
    assert result.error_type == "RuntimeError"
    assert result.error_message == "llm exploded"
    assert result.llm_calls == 1


def test_validate_cases_rejects_invalid_input() -> None:
    with pytest.raises(ValueError):
        validate_cases([])
    cases = {case["id"]: case for case in load_cases(CASES_PATH)}
    duplicate = [dict(cases["add-perf"]), dict(cases["add-perf"])]
    with pytest.raises(ValueError):
        validate_cases(duplicate)
    full = load_cases(CASES_PATH)
    full[0] = {**full[0], "category": "illegal"}
    with pytest.raises(ValueError):
        validate_cases(full)


def test_counting_llm_counts_failed_calls() -> None:
    llm = CountingLLM(ExplodingLLM())
    with pytest.raises(RuntimeError):
        asyncio.run(
            llm.complete(
                LLMRequest(purpose="agent", prompt="x", model="mock-model")
            )
        )
    assert llm.calls == 1
    assert llm.tokens == 0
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
- `ExecutionMetrics(scenarios, recovery_success_rate, repeated_upstream_nodes, repeated_node_counts={}, failure_reason=None)`
- `run_execution_eval() -> ExecutionMetrics`

- [ ] **Step 1: 写 failing 测试**

`apps/server/tests/test_eval_execution.py`：

```python
from app.eval import execution
from app.eval.execution import run_execution_eval


def test_execution_recovery_metrics() -> None:
    metrics = run_execution_eval()
    assert metrics.scenarios == 1
    assert metrics.recovery_success_rate == 1.0
    assert metrics.repeated_upstream_nodes == 0
    assert metrics.repeated_node_counts == {}
    assert metrics.failure_reason is None


def test_execution_eval_records_failure_instead_of_raising(monkeypatch) -> None:
    def boom(*args, **kwargs):
        raise RuntimeError("create failed")

    monkeypatch.setattr(execution, "create_run", boom)
    metrics = run_execution_eval()
    assert metrics.scenarios == 1
    assert metrics.recovery_success_rate == 0.0
    assert metrics.failure_reason
    assert "create failed" in metrics.failure_reason


def test_execution_eval_requires_expected_initial_failure(monkeypatch) -> None:
    async def no_execute(self, run_id):
        return None

    monkeypatch.setattr(execution.RunExecutor, "execute", no_execute)
    metrics = run_execution_eval()
    assert metrics.recovery_success_rate == 0.0
    assert "首次执行未按预期失败" in metrics.failure_reason


def test_execution_eval_records_resume_exception(monkeypatch) -> None:
    async def boom_resume(self, run_id, from_node_id):
        raise RuntimeError("resume failed")

    monkeypatch.setattr(execution.RunExecutor, "resume", boom_resume)
    metrics = run_execution_eval()
    assert metrics.recovery_success_rate == 0.0
    assert "resume failed" in metrics.failure_reason


def test_execution_eval_records_still_failed(monkeypatch) -> None:
    async def no_op(self, run_id, from_node_id):
        return None

    monkeypatch.setattr(execution.RunExecutor, "resume", no_op)
    metrics = run_execution_eval()
    assert metrics.recovery_success_rate == 0.0
    assert "恢复后 run 未成功" in metrics.failure_reason


def test_execution_eval_detects_repeated_upstream(monkeypatch) -> None:
    original = execution.RunExecutor.resume

    async def resume_from_task(self, run_id, from_node_id):
        return await original(self, run_id, "task")

    monkeypatch.setattr(
        execution.RunExecutor, "resume", resume_from_task
    )
    metrics = run_execution_eval()
    assert metrics.recovery_success_rate == 0.0
    assert metrics.repeated_upstream_nodes > 0
    assert metrics.repeated_node_counts["task"] > 0
    assert "上游节点重复执行" in metrics.failure_reason
```

- [ ] **Step 2: 运行并确认失败**

```bash
cd apps/server && .venv/bin/python -m pytest tests/test_eval_execution.py -q
```

- [ ] **Step 3: 实现 execution**

`app/eval/execution.py`：

```python
import asyncio
from dataclasses import dataclass, field

from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, select

from app.engine.runner import RunExecutor
from app.eval.demo import build_demo_graph
from app.llm.mock import MockLLMClient
from app.models import FaultSpec, NodeRunRecord, RunRecord, WorkflowRecord
from app.services.runs import create_run

UPSTREAM = ["task", "req", "art", "code"]


@dataclass
class ExecutionMetrics:
    scenarios: int
    recovery_success_rate: float
    repeated_upstream_nodes: int
    repeated_node_counts: dict[str, int] = field(default_factory=dict)
    failure_reason: str | None = None


def _successful_attempts(engine, run_id: str) -> dict[str, int]:
    with Session(engine) as session:
        return {
            node_id: len(
                session.exec(
                    select(NodeRunRecord).where(
                        NodeRunRecord.run_id == run_id,
                        NodeRunRecord.node_id == node_id,
                        NodeRunRecord.status == "success",
                    )
                ).all()
            )
            for node_id in UPSTREAM
        }


async def _no_sleep(_: float) -> None:
    return None


def _successful_node_run_ids(engine, run_id: str) -> set[str]:
    with Session(engine) as session:
        return {
            record.id
            for record in session.exec(
                select(NodeRunRecord).where(
                    NodeRunRecord.run_id == run_id,
                    NodeRunRecord.status == "success",
                )
            ).all()
        }


def _review_fault_matches(engine, run_id: str) -> bool:
    with Session(engine) as session:
        record = session.exec(
            select(NodeRunRecord)
            .where(
                NodeRunRecord.run_id == run_id,
                NodeRunRecord.node_id == "review",
            )
            .order_by(NodeRunRecord.attempt.desc())
        ).first()
    if record is None or record.status != "failed":
        return False
    message = (record.error or {}).get("message", "")
    return "故障注入：error" in message


def _failure(reason: str, repeated: dict[str, int] | None = None) -> ExecutionMetrics:
    counts = repeated or {}
    return ExecutionMetrics(
        scenarios=1,
        recovery_success_rate=0.0,
        repeated_upstream_nodes=sum(counts.values()),
        repeated_node_counts=counts,
        failure_reason=reason,
    )


def run_execution_eval() -> ExecutionMetrics:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    try:
        SQLModel.metadata.create_all(engine)
        with Session(engine) as session:
            workflow = WorkflowRecord(
                name="execution-eval", graph=build_demo_graph()
            )
            session.add(workflow)
            session.commit()
            session.refresh(workflow)
            workflow_id = workflow.id

        executor = RunExecutor(engine, MockLLMClient(), sleep=_no_sleep)
        run = create_run(
            engine,
            workflow_id,
            [FaultSpec(node_id="review", kind="error", times=1)],
        )
        asyncio.run(executor.execute(run.id))

        with Session(engine) as session:
            current = session.get(RunRecord, run.id)
            if current is None or current.status != "failed":
                return _failure(
                    "首次执行未按预期失败: "
                    f"{current.status if current else 'run missing'}"
                )
            run_count = len(session.exec(select(RunRecord)).all())
        if run_count != 1:
            return _failure(f"首次执行后 run 数量异常: {run_count}")
        if not _review_fault_matches(engine, run.id):
            return _failure("首次失败不是预期的 Review 故障注入")

        before = _successful_attempts(engine, run.id)
        before_ids = _successful_node_run_ids(engine, run.id)
        asyncio.run(executor.resume(run.id, "review"))
        after = _successful_attempts(engine, run.id)
        after_ids = _successful_node_run_ids(engine, run.id)
        repeated = {
            node: max(after[node] - before[node], 0) for node in UPSTREAM
        }
        repeated_total = sum(repeated.values())

        with Session(engine) as session:
            current = session.get(RunRecord, run.id)
            run_count = len(session.exec(select(RunRecord)).all())
            if current is None or current.status != "success":
                return _failure(
                    "恢复后 run 未成功: "
                    f"{current.status if current else 'run missing'}",
                    repeated,
                )
        if run_count != 1:
            return _failure(f"resume 后 run 数量异常: {run_count}", repeated)
        if not before_ids <= after_ids:
            return _failure(
                "恢复重置了原有成功 NodeRunRecord", repeated
            )
        if repeated_total > 0:
            detail = ", ".join(
                f"{node}={count}"
                for node, count in repeated.items()
                if count > 0
            )
            return _failure(f"上游节点重复执行: {detail}", repeated)

        return ExecutionMetrics(
            scenarios=1,
            recovery_success_rate=1.0,
            repeated_upstream_nodes=0,
            repeated_node_counts={},
        )
    except Exception as exc:
        return _failure(f"{type(exc).__name__}: {exc}")
    finally:
        engine.dispose()
```

- [ ] **Step 4: 运行测试**

```bash
cd apps/server
.venv/bin/python -m pytest tests/test_eval_execution.py -q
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
- Create: `apps/server/app/eval/cli.py`
- Create: `eval/run.py`
- Create: `docs/eval-report.md`（由脚本生成）
- Create: `apps/server/tests/test_eval_report.py`
- Create: `apps/server/tests/test_eval_cli.py`

**Interfaces:**
- `render_report(mode, agent_metrics, execution, results) -> str`
- `render_not_run_report(mode, reason) -> str`
- `app.eval.cli.main(argv=None) -> None`
- `eval/run.py --mode mock|live [--allow-live]`

- [ ] **Step 1: 写 failing report 测试**

`apps/server/tests/test_eval_report.py`：

```python
from app.eval.execution import ExecutionMetrics
from app.eval.metrics import AgentMetrics, CaseResult
from app.eval.report import render_not_run_report, render_report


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
        unexpected_successes=8,
        avg_repairs=0.0,
        avg_llm_calls=1.0,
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
    assert "意外成功数" in text
    assert "重复节点明细" in text
    assert "错误类型" in text


def test_report_escapes_error_message_table_characters() -> None:
    agent = AgentMetrics(
        total_cases=18,
        legal_cases=10,
        reject_cases=8,
        operation_legality=1.0,
        first_pass=1.0,
        goal_completion=0.1,
        instruction_handling=0.0556,
        correct_rejection=0.0,
        unexpected_successes=8,
        avg_repairs=0.0,
        avg_llm_calls=1.0,
        avg_duration_ms=1.0,
        avg_tokens=42.0,
    )
    execution = ExecutionMetrics(
        scenarios=1,
        recovery_success_rate=1.0,
        repeated_upstream_nodes=0,
    )
    result = CaseResult(
        id="x",
        category="test",
        expect_kind="fulfill",
        outcome="error",
        valid_ops=False,
        fulfilled=False,
        correct_rejection=False,
        unexpected_success=False,
        attempts=None,
        llm_calls=1,
        tokens=0,
        cost=0.0,
        duration_ms=1,
        error_codes=[],
        error_type="RuntimeError",
        error_message="a|b\nc",
    )
    text = render_report("mock", agent, execution, [result])
    assert "a\\|b<br>c" in text


def test_live_not_run_report_does_not_fill_zero() -> None:
    text = render_not_run_report("live", "未配置 provider 凭据")
    assert "NOT RUN" in text
    assert "未配置 provider 凭据" in text
    assert "0.0%" not in text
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


def _cell(value: str | None) -> str:
    return (
        str(value)
        .replace("\r", " ")
        .replace("\n", "<br>")
        .replace("|", "\\|")
    )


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
        f"| 最终操作合法率 | {_pct(agent.operation_legality)} |",
        f"| 一次通过率 | {_pct(agent.first_pass)} |",
        f"| 结果达成率 | {_pct(agent.goal_completion)} |",
        f"| 指令处理正确率 | {_pct(agent.instruction_handling)} |",
        f"| 拒绝正确率 | {_pct(agent.correct_rejection)} |",
        f"| 意外成功数 | {agent.unexpected_successes} |",
        f"| 平均修复次数（成功合法用例） | {agent.avg_repairs:.2f} |",
        f"| 平均 LLM 调用次数 | {agent.avg_llm_calls:.2f} |",
        f"| 平均耗时 | {agent.avg_duration_ms:.1f} ms |",
        f"| 平均每条用例 Tokens | {agent.avg_tokens:.1f} |",
        "",
        "### 用例明细",
        "",
        "| id | 类别 | 期望 | 结果 | 合法 ops | 达成 | 正确拒绝 | 意外成功 | attempts | LLM 调用 | ms | tokens | 错误类型 | 错误信息 |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for item in results:
        lines.append(
            f"| {item.id} | {item.category} | {item.expect_kind} | "
            f"{item.outcome} | {item.valid_ops} | {item.fulfilled} | "
            f"{item.correct_rejection} | {item.unexpected_success} | "
            f"{item.attempts if item.attempts is not None else '-'} | "
            f"{item.llm_calls} | {item.duration_ms} | {item.tokens} | "
            f"{_cell(item.error_type) if item.error_type else '-'} | "
            f"{_cell(item.error_message) if item.error_message else '-'} |"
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
            "| 重复节点明细 | "
            + (
                ", ".join(
                    f"{node}={count}"
                    for node, count in execution.repeated_node_counts.items()
                    if count > 0
                )
                or "-"
            )
            + " |",
            f"| 失败原因 | {execution.failure_reason or '-'} |",
            "",
            "## 说明",
            "",
            "- Agent 与执行恢复使用独立分母。",
            "- 模糊指令没有专用歧义错误码；拒绝正确只证明 planner 拒绝了业务操作，不证明澄清能力。",
            "- Tokens 只统计成功响应中可观测的消耗；失败请求可能产生未计入的消耗。",
            "- `live` 模式需要真实 provider 凭据；未配置时不应伪造数字。",
        ]
    )
    return "\n".join(lines) + "\n"


def render_not_run_report(mode: str, reason: str) -> str:
    return (
        "# 评测报告\n\n"
        f"- 模式：`{mode}`\n"
        "- 状态：**NOT RUN**\n"
        f"- 原因：{reason}\n\n"
        "未执行评测，不填写任何指标数值。\n"
    )
```

- [ ] **Step 4: CLI**

`app/eval/cli.py`：

```python
import argparse
import os
from pathlib import Path

from app.config import Settings
from app.eval.execution import run_execution_eval
from app.eval.metrics import compute_agent_metrics
from app.eval.report import render_not_run_report, render_report
from app.eval.runner import load_cases, run_agent_case
from app.llm.factory import build_llm_client
from app.llm.mock import MockLLMClient

ROOT = Path(__file__).resolve().parents[4]
LIVE_ENV_KEYS = (
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "GEMINI_API_KEY",
    "LITELLM_API_KEY",
)


def _has_live_credentials() -> bool:
    return any(os.getenv(key) for key in LIVE_ENV_KEYS)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["mock", "live"], default="mock")
    parser.add_argument("--allow-live", action="store_true")
    parser.add_argument("--cases", default=str(ROOT / "eval/cases.jsonl"))
    parser.add_argument("--output")
    args = parser.parse_args(argv)

    output = Path(
        args.output
        or (
            ROOT / "docs/eval-report.md"
            if args.mode == "mock"
            else ROOT / "docs/eval-report-live.md"
        )
    )

    if args.mode == "live":
        if not args.allow_live:
            report = render_not_run_report(
                "live", "未传 --allow-live，拒绝执行真实调用"
            )
            output.write_text(report, encoding="utf-8")
            print(report)
            return
        if not _has_live_credentials():
            report = render_not_run_report(
                "live", "未检测到 provider 凭据，未执行 live 评测"
            )
            output.write_text(report, encoding="utf-8")
            print(report)
            return
        llm = build_llm_client(Settings(llm_mode="live"))
    else:
        llm = MockLLMClient()

    cases = load_cases(Path(args.cases))
    results = [run_agent_case(case, llm) for case in cases]
    agent_metrics = compute_agent_metrics(results)
    execution = run_execution_eval()
    report = render_report(args.mode, agent_metrics, execution, results)
    output.write_text(report, encoding="utf-8")
    print(report)
```

`eval/run.py`：

```python
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps/server"))

from app.eval.cli import main


if __name__ == "__main__":
    main()
```

`apps/server/tests/test_eval_cli.py`：

```python
from pathlib import Path

from app.eval import cli


def _forbid_live(settings):
    raise AssertionError("live LLM must not be called")


def test_live_without_allow_live_writes_not_run(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(cli, "build_llm_client", _forbid_live)
    output = tmp_path / "live.md"
    cli.main(["--mode", "live", "--output", str(output)])
    text = Path(output).read_text(encoding="utf-8")
    assert "NOT RUN" in text
    assert "未传 --allow-live" in text


def test_live_without_credentials_writes_not_run(tmp_path, monkeypatch) -> None:
    for key in cli.LIVE_ENV_KEYS:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(cli, "build_llm_client", _forbid_live)
    output = tmp_path / "live.md"
    cli.main(
        ["--mode", "live", "--allow-live", "--output", str(output)]
    )
    text = Path(output).read_text(encoding="utf-8")
    assert "NOT RUN" in text
    assert "未检测到 provider 凭据" in text
```

- [ ] **Step 5: 运行 mock 评测并生成报告**

```bash
cd "/Users/larissa/Documents/code/Game AI Canvas"
apps/server/.venv/bin/python eval/run.py --mode mock
```

Expected:

- 生成 `docs/eval-report.md`
- 不预设 mock 指标结论；除 `add-perf` 的 smoke test 外，其余数字以实际运行结果为准
- 不为匹配任何预期数字修改评测逻辑或 mock 响应

live 模式：

- 命令：`apps/server/.venv/bin/python eval/run.py --mode live --allow-live`
- 未配置 provider 凭据或未传 `--allow-live` 时，只生成 `docs/eval-report-live.md`，内容为 `NOT RUN` 与原因，不执行任何 LLM 调用，不填写 0 指标。
- 凭据检测只检查 `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` / `GEMINI_API_KEY` / `LITELLM_API_KEY` 环境变量；其他 LiteLLM 配置方式需要先确认可用再扩展。
- 只有确认凭据可用后才允许真实执行；本阶段不运行 live。

- [ ] **Step 6: 运行测试**

```bash
cd apps/server
.venv/bin/python -m pytest tests/test_eval_report.py tests/test_eval_cli.py tests/test_eval_metrics.py tests/test_eval_execution.py -q
.venv/bin/python -m pytest -q
```

- [ ] **Step 7: 提交**

```bash
cd ../..
git add apps/server/app/eval/report.py apps/server/app/eval/cli.py eval/run.py docs/eval-report.md apps/server/tests/test_eval_report.py apps/server/tests/test_eval_cli.py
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
  - 最终操作合法率 / 一次通过率 / 结果达成率分母为 10
  - 拒绝正确率与意外成功数分母为 8
  - 指令处理正确率分母为 18
  - 平均修复次数分母为“成功的合法用例”；同时报告平均 LLM 调用次数
  - 平均每条用例 Tokens 分母为 18
- 执行恢复指标独立统计，包含失败场景、逐节点重复执行次数与 failure_reason
- 报告明细包含错误类型与错误信息
- 引用 `docs/eval-report.md` 的实际 mock 数字
- 明确标注：
  - mock 固定响应，仅验证评测管线，不代表真实模型能力
  - live 需要 provider 凭据；未配置时报告为 NOT RUN，不填 0
  - 非法指令正确拒绝不会被计为合法用例失败
  - 模糊指令没有专用歧义错误码，只能验证 planner 拒绝行为，不能证明澄清能力
- Known Limitations 增加：
  - 当前只有 mock 评测数字
  - 评测用例为手写 18 条，不是完整基准
  - 模糊指令在无澄清通道时按“应拒绝”统计
  - 拒绝用例成功返回 ops 记为 unexpected_success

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

- **SPEC §8 覆盖**：18 条 cases、最终操作合法率/一次通过率/结果达成率/拒绝正确率、执行恢复指标、`eval/run.py`、`docs/eval-report.md`、README 数字与 mock 标注。
- **应拒绝语义**：fulfill 与 reject 分开统计；reject 成功返回 ops 记为 `unexpected_success`；只有真实 `OpError` 拒绝且满足错误条件才算正确拒绝；LLM/解析/版本/数据库异常不算。
- **指标命名**：最终操作合法率与一次通过率分开；一次通过率使用成功响应的 `attempts == 1`；失败用例只记录 `llm_calls`。
- **模糊指令**：没有歧义专用错误码，仅接受业务 `OpError` 拒绝；报告注明不能证明澄清能力。
- **demo 单一来源**：Task 0 新增 `build_demo_graph()`；执行恢复与 cases.jsonl 共用同一图，并有 JSONL 一致性测试。
- **illegal-cycle**：Task 0 用真实 `apply_ops` 验证 disconnect + self-connect 仅返回 `E_CYCLE`；若不符则改用例操作序列，不放宽 exact。
- **matcher 校验**：统一 `validate_expectation()`，`match_expectation()` 与 `load_cases()` 共用；id/type/ports 必须非空；count 正整数、max 非负整数；拒绝空引用、未知字段、缺端口。
- **用例校验**：`validate_cases()` 校验非空 string id、唯一性、locked_node_ids 非空字符串、六类分布 3/2/3/2/3/5 及 category↔expect_kind 对应关系。
- **插入拓扑**：美术、代码、需求三类插入均验证新节点输入边、输出边、旧边删除。
- **执行恢复**：验证 Review 注入故障、同一 run、成功 NodeRunRecord 未重置、逐节点成功 attempt 差值；resume 异常/仍失败/上游重复都记录 failure_reason。
- **异常隔离**：单条用例捕获普通 Exception，记录 `error_type` / `error_message`，不中断报告；未预期异常不算拒绝。
- **CountingLLM**：调用前递增 calls，失败调用也计数；tokens 只累计成功响应；报告注明失败请求 Token 可能未计入。
- **Mock 基线**：不预设 mock 指标结论，仅对 add-perf 做确定性 smoke 断言，其余以实际报告为准。
- **资源**：runner 与 execution 在 finally 中 dispose engine。
- **报告转义**：error_type/error_message 经过 Markdown 表格转义（`|` 与换行），避免破坏表格。
- **live**：无凭据或未传 `--allow-live` 时报告 `NOT RUN`，不执行、不填 0；CLI 逻辑放入可测试的 `app.eval.cli.main(argv)`，测试断言不会调用 `build_llm_client`。
- **路径**：测试统一使用 `ROOT = Path(__file__).resolve().parents[3]`；Task 2 命令无重复 `cd`。
- **Tokens 口径**：`avg_tokens = sum(tokens) / 18`，即平均每条用例 Token 消耗。
- **测试**：matcher 校验、illegal-cycle、demo 一致性、metrics、runner smoke/异常、report、live NOT RUN、execution 成功/失败/重复执行均有单元测试。
