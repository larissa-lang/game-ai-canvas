# Phase 2 演示与验收记录

日期：2026-12-13
范围：SPEC §6 执行引擎、运行 API、SSE、故障注入与恢复、前端运行面板。

## 环境

- 后端：`LLM_MODE=mock`，临时 SQLite（`/tmp/gaic-demo.db`），uvicorn 实际进程
- 前端：Vite dev server，经 `/api` 代理访问后端
- 运行数据全部为 mock：固定需求/美术/代码/Review 文本，美术图片为内联 SVG 占位图
- 未配置任何真实 LLM provider 凭据

## 自动化验收结果

通过实际 HTTP 请求对运行中的服务执行以下检查，全部通过：

```text
[ok] 正常运行 success，Review 1 次通过，llmMode=mock
[ok] SSE 从 Last-Event-ID=1 回放并能读到 run_finished
[ok] Review 故障注入后 run failed，上游 code 已成功
[ok] 恢复后 Review attempt 2，上游 task/req/art/code 未重跑
[ok] 工作流修改后旧 run 快照与节点结果不变
[ok] 缺少必填输入返回 422，包含 E_REQUIRED_INPUT_MISSING
[ok] retry.max=2 时 code 失败两次后第 3 次成功
[ok] bad_output 注入 code 空代码后 Review 校验失败，run failed
```

同时验证：

- 前端 dev server 返回页面，`/api/health` 经 Vite 代理返回 `{"status":"ok"}`
- 生产构建与 `tsc --noEmit` 通过

## 演示主线

1. 启动后端（mock）与前端。
2. 画布搭建：
   - `task.input` → `agent.requirement`（text → input）
   - `agent.requirement` → `agent.art`（spec → spec）
   - `agent.requirement` → `agent.code`（spec → spec）
   - `agent.art` → `agent.code`（asset_manifest → asset_manifest）
   - `agent.code` → `agent.review`（code → code）
   - `agent.requirement` → `agent.review`（spec → spec）
   - `agent.art` → `agent.review`（image → image）
3. 保存后点击「运行」。
4. 观察节点状态 queued → running → success；右侧「运行」tab 显示：
   - 运行状态与 `LLM: mock`
   - 每个节点最新 attempt、耗时、tokens、cost
   - 日志
   - 选中节点后的图片/代码/JSON 输出预览
5. 勾选「故障注入 Review」，再次运行。
   - Review failed，run failed
   - 运行面板出现「从失败节点恢复（review）」
6. 点击恢复，确认 Review attempt 2 成功，上游节点 attempt 仍为 1。
7. 刷新页面，确认工作流与最近一次运行结果恢复。

## 故障与重试验证

- `review error ×1`：失败后恢复成功，上游不重跑。
- `code error ×2` + `retry.max=2`：code attempt 1/2 failed，attempt 3 success。
- `code bad_output ×1`：code 成功但输出空代码，Review 失败（`Review 未通过`），run failed。
- 运行前缺 required 输入：HTTP 422，`E_INVALID_RUN_GRAPH` + `E_REQUIRED_INPUT_MISSING`。

## 手工 UI 验收清单

以下交互依赖浏览器，本轮未引入浏览器自动化，需按步骤人工确认：

- [ ] 工具栏「运行」按钮在运行中显示「运行中…」并禁用
- [ ] 节点徽标与 running 高亮动画
- [ ] 参数/运行 tab 切换
- [ ] 美术输出图片、代码输出、Review JSON 预览
- [ ] 故障注入开关生效
- [ ] 恢复按钮调用成功并继续接收 SSE
- [ ] 刷新后最近运行恢复；已结束 run 不持续重连 SSE
- [ ] `retry.max=2` 在保存刷新后保持为 2
