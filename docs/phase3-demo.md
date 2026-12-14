# Phase 3 画布 Agent 演示与验收记录

日期：2026-12-14
范围：SPEC §7 画布 Agent 操作协议、V1–V6 校验、ops 流式返回、前端事务化应用。

## 环境

- 后端：`LLM_MODE=mock`，临时 SQLite（`/tmp/gaic-agent.db`），uvicorn 实际进程，端口 8124
- 前端：生产构建通过；浏览器交互按下方清单人工验收
- mock Agent 固定生成「添加性能 Agent」ops，忽略指令文本差异

## 自动化验收结果

通过实际 HTTP 请求对运行中的服务执行以下检查，全部通过：

```text
[ok] Agent SSE 返回 2 个已验证 op，最终图包含 code → perf
[ok] Agent 调用不直接持久化工作流
[ok] 锁定 code 时新增连线仍成功
[ok] 旧版本请求返回 409 E_VERSION_CONFLICT
[ok] 保存 Agent 结果后运行成功，agent.perf 输出优化建议
```

补充说明：

- 锁定节点的破坏性操作（remove/update/disconnect）返回 422 `E_NODE_LOCKED`，由 `tests/test_agent_api.py` 与 `tests/test_agent_ops.py` 覆盖。
- LLM 期间版本变化后的有界重试由 `tests/test_agent_planner.py` 覆盖。
- mock 无法按指令生成破坏性 ops，因此 UI 上不能演示锁定拒绝。

## 演示主线

1. 启动后端（mock）与前端。
2. 搭建 demo 图并保存：
   - `task.input` → `agent.requirement`
   - `agent.requirement` → `agent.art`
   - `agent.requirement` → `agent.code`
   - `agent.art` → `agent.code`
   - `agent.code` → `agent.review`
   - `agent.requirement` → `agent.review`
   - `agent.art` → `agent.review`
3. 打开右侧「Agent」tab，输入「在代码后面加一个性能 Agent」。
4. 观察：
   - 画布一次性出现 `agent.perf` 节点与 `code.code → perf.code` 连线
   - 聊天框显示 mock 模式、attempts、tokens
   - 撤销一次恢复原图，重做恢复
5. 选中代码节点后再次发送同一指令：新增连线仍成功。
6. 保存后运行：`agent.perf` 输出优化建议 report。

## 前端手工验收清单

以下交互依赖浏览器，本轮未引入浏览器自动化：

- [ ] 右侧三个 tab 切换后 Agent 聊天记录仍在
- [ ] Agent 请求期间编辑画布，响应后拒绝应用并提示重新提交
- [ ] 另一标签页保存导致版本冲突，前端重新拉取并重提一次
- [ ] 再次冲突时显示版本错误
- [ ] 锁定 code 时新增 perf 连线成功
- [ ] Agent 结果一次撤销恢复调用前图
- [ ] `agent.perf` 节点在运行面板显示 report 输出

## 评测

Phase 4 评测见 [`eval-report.md`](eval-report.md)。注意 mock 基线不代表真实模型能力。

## 与 SPEC 的差异

- 画布在整批完成后一次性出现，没有逐个出现的效果。
- Agent 没有走工具调用（`get_graph` / `list_node_types` / `apply_ops`）；图与节点类型清单直接放在提示词中，模型输出 JSON ops，服务端调用 `apply_ops`。
- V6 只保护用户正在编辑的节点本身：禁止 remove/update/disconnect 既有连线/删除邻居级联；允许 connect 新增连线。
