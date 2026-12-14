# Game AI Canvas

游戏研发 Agent 可视化工作台。需求来源：`docs/SPEC.md`。

## 当前进度（SPEC §3–8）

- 节点注册表：`task.input`、`agent.requirement`、`agent.art`、`agent.code`、`agent.review`、`agent.perf`
- 工作流 CRUD + SQLite 持久化（`workflows.graph` JSON）；PUT 全量更新，条件更新实现乐观锁
- React Flow 画布、自定义节点、节点面板、参数侧栏、命令模式撤销/重做、保存/加载、刷新恢复
- 运行模型：`runs`、`node_runs`、`run_events`；每次运行保存工作流快照
- 执行引擎：Kahn 拓扑排序、MVP 串行执行、节点 attempt、`retry { max, backoffMs }`
- 状态机：run `pending → queued → running → success | failed`；node 增加 `skipped`
- 故障注入：`error`、`timeout`、`bad_output`，按节点消费 `times`
- 从失败节点恢复：同一 run、终点及下游新 attempt，上游成功节点不重跑
- SSE 事件流：`Last-Event-ID` / `lastEventId` 续传，事件 seq 连续
- LLM 客户端：`mock` / `replay` / `live`，所有调用统一走 `app/llm`
- 前端运行体验：运行/故障注入开关、节点状态徽标、运行面板日志/耗时/tokens/cost、输出预览、恢复按钮、最近运行恢复
- 画布 Agent：自然语言 → JSON ops、V1–V6 校验、修复循环、已验证 ops 流式返回、前端事务化应用与整体撤销
- `agent.perf`：读取代码与可选 Profiler JSON，输出优化建议 report
- 评测：18 条手写用例、Agent 指标、执行恢复指标、`eval/run.py`、`docs/eval-report.md`

## 快速开始

### 前置要求

- Python 3.11+
- Node 18+（当前验证 Node 22.24.0）
- npm >= 7（workspaces）

当前环境使用 npm 10 via npx，不修改全局 npm：

```bash
npm_config_yes=true npx -p npm@10 -- npm --version
```

如果本机 npm 已 >= 7，可直接使用 `npm` 替换下面命令中的
`npm_config_yes=true npx -p npm@10 -- npm`。

### 后端

```bash
cd apps/server
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# 默认 LLM_MODE=mock，使用固定假数据，不发起真实 LLM 调用
.venv/bin/uvicorn app.main:app --reload --port 8000
```

可选环境变量：

| 变量 | 默认值 | 说明 |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./data/app.db` | SQLite 连接串 |
| `LLM_MODE` | `mock` | `mock` / `replay` / `live` |
| `LLM_FIXTURES_PATH` | `fixtures/llm/demo.jsonl` | replay 模式读取的 fixtures |
| `LLM_DEFAULT_MODEL` | `mock-model` | live 模式默认模型 |

### 前端

```bash
# 根目录执行
npm_config_yes=true npx -p npm@10 -- npm install
npm_config_yes=true npx -p npm@10 -- npm run dev:web
```

打开 http://localhost:5173。Vite 已将 `/api` 代理到 `127.0.0.1:8000`。

复现依赖安装（使用根 lockfile）：

```bash
npm_config_yes=true npx -p npm@10 -- npm ci
```

### 测试

```bash
cd apps/server && .venv/bin/python -m pytest -q
cd ../.. && npm_config_yes=true npx -p npm@10 -- npm run test:web
npm_config_yes=true npx -p npm@10 -- npm run build:web
```

当前基线：后端 154 passed；前端 47 passed（vitest），`tsc --noEmit` 与生产构建通过。

### 重新生成 API 类型

`npm run gen:api` 使用内存 SQLite 运行 `apps/server/scripts/export_openapi.py`，
不会创建默认 `data/app.db`：

```bash
npm_config_yes=true npx -p npm@10 -- npm run gen:api
```

生成文件：`apps/web/src/api/schema.d.ts`。

## LLM 模式

| 模式 | 行为 | 适用场景 |
|---|---|---|
| `mock`（默认） | 返回固定需求/美术/代码/Review 假数据，图片为内联 SVG 占位图 | 本地演示与测试，不产生真实费用 |
| `replay` | 按 `purpose + model + promptIncludes` 匹配 `fixtures/llm/demo.jsonl` | 可重复的演示/回归；fixture 缺失会报错 |
| `live` | 通过 LiteLLM 调用真实模型 | 需要自行配置 provider 凭据与模型名；本仓库未验证任何真实调用 |

运行面板会显示本次 run 的 `llmMode`，避免把 mock 数据误认为真实 LLM 输出。
mock 的 cost 固定为 0，tokens 为固定假值。

### DeepSeek 示例

```bash
export DEEPSEEK_API_KEY=sk-你的key
export LLM_MODE=live
export LLM_DEFAULT_MODEL=deepseek/deepseek-chat

cd apps/server
.venv/bin/uvicorn app.main:app --reload --port 8000
```

- 节点 model 保持 `mock-model` 时，live 客户端会使用 `LLM_DEFAULT_MODEL`
- 也可以把节点 model 直接设为 `deepseek/deepseek-chat`
- requirement/art/perf/code 会清理 Markdown 代码围栏后再解析
- `eval/run.py --mode live --allow-live` 已识别 `DEEPSEEK_API_KEY`，但只有实际配置 key 后才会执行
- DeepSeek 是文本模型，美术节点仍需要图片 URL/data URI，不能真实生成图片

## 运行与事件

### 启动运行

`POST /api/workflows/{id}/runs`，请求体可带故障注入：

```json
{
  "faults": [
    {"nodeId": "review", "kind": "error", "times": 1}
  ]
}
```

运行前校验包括：工作流非空、图结构合法、故障节点存在、所有 `required` 输入已连接。
失败返回 422 `E_INVALID_RUN_GRAPH`，`errors` 中包含具体错误码（如 `E_REQUIRED_INPUT_MISSING`）。

### 重试与故障

- 节点配置 `retry: { max, backoffMs }`，`max` 表示额外重试次数
- `error`：节点直接失败
- `timeout`：按节点 `timeoutMs`（默认 60000）判定超时
- `bad_output`：让 code 输出空代码、art 输出空图片，触发下游 Review 校验失败
- `times` 在每次消费后持久化递减，恢复后不会重复触发已消费的故障

### 恢复

`POST /api/runs/{run_id}/resume?from={node_id}`：

- 仅 failed run 可恢复
- 起点节点的直接上游最新 attempt 必须 success
- 起点与下游使用新 attempt；上游成功节点不重跑
- 同一 run id，SSE 事件 seq 继续递增

### SSE

`GET /api/runs/{run_id}/events`

- 支持 `Last-Event-ID` 请求头与 `?lastEventId=` 查询参数
- `id` 为事件 seq，`event` 为事件类型，`data` 为完整 `RunEvent` JSON
- 事件类型：`run_started`、`node_queued`、`node_started`、`node_log`、`node_succeeded`、`node_failed`、`node_skipped`、`run_finished`
- 已结束的 run 只回放历史，前端不会持续重连

### 快照

每次运行保存当时的 `name/version/nodes/edges`。运行后继续编辑或清空工作流，
旧 run 的节点结果与输出保持不变。

## 画布 Agent

`POST /api/workflows/{id}/agent`，请求体：

```json
{
  "message": "在代码后面加一个性能 Agent",
  "version": 1,
  "lockedNodeIds": ["code"]
}
```

响应为 `text/event-stream`：

- `agent_op`：已通过整批校验的操作，按顺序发送
- `agent_finished`：完整结果，包含 `message`、`ops`、`nodes`、`edges`、`version`、`attempts`、`tokens`、`cost`、`llmMode`
- 所有错误在流开始前以 JSON 返回

支持的五类 op：`add_node`、`remove_node`、`connect`、`disconnect`、`update_config`。

校验规则：

| 规则 | 说明 | 错误码 |
|---|---|---|
| V1 | nodeType 必须存在 | `E_UNKNOWN_TYPE` |
| V2 | 节点/连线引用存在，ID 不重复 | `E_BAD_REF` |
| V3 | 端口存在且类型兼容；输入默认单连接 | `E_PORT_MISMATCH` / `E_PORT_OCCUPIED` |
| V4 | 不得产生环 | `E_CYCLE` |
| V5 | config 通过 configSchema | `E_BAD_CONFIG` |
| V6 | 保护锁定节点本身；允许新增连线 | `E_NODE_LOCKED` |

V6 语义：锁定节点禁止 `remove_node`、`update_config`、`disconnect` 既有连线、`add_node` 使用锁定 id，以及删除邻居导致锁定节点关联边被级联删除；允许 `connect` 新增连线，不论锁定节点是 source 还是 target。

前端：

- 三个右侧面板始终挂载，切换不丢聊天记录
- 请求前自动保存脏画布
- 响应后检查画布 `revision`；期间有编辑则拒绝应用并提示重新提交
- 检查响应 `version` 与本地版本；不一致时重新拉取工作流并重提一次
- 所有 ops 通过一次 `commitSnapshot` 应用，可一键撤销

## 评测

```bash
# mock 基线；生成 docs/eval-report.md
apps/server/.venv/bin/python eval/run.py --mode mock

# live 需要真实 provider 凭据；未传 --allow-live 或无凭据时只生成 NOT RUN 报告
apps/server/.venv/bin/python eval/run.py --mode live --allow-live
```

18 条手写用例：

- 10 条合法（添加节点 3、修改配置 2、插入中间节点 3、删除 2）
- 8 条应拒绝（模糊指令 3、非法指令 5）
- 应拒绝用例不进入合法指标分母；非法指令被正确拒绝不会拉低合法指标

指标口径：

- 最终操作合法率、一次通过率、结果达成率：分母 10 条合法用例
- 拒绝正确率、意外成功数：分母 8 条应拒绝用例
- 指令处理正确率：分母 18
- 平均修复次数：分母为成功的合法用例，使用 `AgentResponse.attempts`
- 平均每条用例 Tokens：`sum(tokens) / 18`

当前 `mock` 基线（固定响应，不代表真实模型能力）：

| 指标 | 数值 |
|---|---|
| 最终操作合法率 | 100.0% |
| 一次通过率 | 100.0% |
| 结果达成率 | 10.0% |
| 指令处理正确率 | 5.6% |
| 拒绝正确率 | 0.0% |
| 意外成功数 | 8 |
| 平均修复次数 | 0.00 |
| 平均 LLM 调用次数 | 1.00 |
| 平均每条用例 Tokens | 42.0 |

执行恢复评测（独立分母）：

| 指标 | 数值 |
|---|---|
| 场景数 | 1 |
| 恢复成功率 | 100.0% |
| 恢复后重复执行的上游节点数 | 0 |

完整明细见 [`docs/eval-report.md`](docs/eval-report.md)。

说明：

- mock Agent 固定生成「添加性能 Agent」的 ops，所以只有 add-perf 达成，其余合法用例“合法但不符合意图”；应拒绝用例全部意外成功。
- 这组数字只验证评测管线、指标计算与报告生成，不代表真实模型能力。
- 当前未配置真实 provider 凭据，`live` 报告为 `NOT RUN`，不填 0。
- 模糊指令没有专用歧义错误码，拒绝正确只证明 planner 拒绝业务操作，不证明澄清能力。

## 与 SPEC 的差异

- 画布在整批完成后一次性出现，没有逐个出现的效果。
- Agent 没有走工具调用（`get_graph` / `list_node_types` / `apply_ops`）；图与节点类型清单直接放在提示词中，模型输出 JSON ops，服务端调用 `apply_ops`。
- V6 只保护用户正在编辑的节点本身：禁止 remove/update/disconnect 既有连线/删除邻居级联；允许 connect 新增连线。

## API

- `GET /api/health`
- `GET /api/node-types`
- `GET /api/workflows`
- `POST /api/workflows`
- `GET /api/workflows/{id}`
- `PUT /api/workflows/{id}`
- `DELETE /api/workflows/{id}`
- `POST /api/workflows/{id}/runs`
- `GET /api/workflows/{id}/runs?limit=20`
- `GET /api/runs/{id}`
- `POST /api/runs/{id}/resume?from={node_id}`
- `GET /api/runs/{id}/events`（`text/event-stream`）
- `POST /api/workflows/{id}/agent`（`text/event-stream`）

## 目录

- `apps/server/app/registry`：节点注册表
- `apps/server/app/validation.py`：图校验与运行前必填输入校验
- `apps/server/app/engine`：图工具、状态机、事件、节点执行器、故障注入、运行执行器
- `apps/server/app/agent`：ops 模型、ops 应用与 V1–V6 校验、Agent planner
- `apps/server/app/eval`：评测 matcher、指标、runner、执行恢复评测、报告与 CLI
- `apps/server/app/llm`：mock / replay / live LLM 客户端
- `apps/server/app/services`：运行创建、详情、列表、恢复校验、孤儿运行清理
- `apps/server/app/api`：REST API 与 SSE
- `apps/server/scripts/export_openapi.py`：OpenAPI 导出
- `apps/server/fixtures/llm/demo.jsonl`：replay 演示数据
- `eval/cases.jsonl`：18 条评测用例
- `eval/run.py`：评测 CLI
- `apps/web/src/graph`：前端校验与命令
- `apps/web/src/store`：工作流状态与运行状态
- `apps/web/src/components`：画布、侧栏、运行面板、Agent 面板、工具栏
- `apps/web/src/api`：API 客户端、SSE 订阅、Agent 流式客户端与生成类型

## 手工验收路径

完整记录见 [`docs/phase2-demo.md`](docs/phase2-demo.md)。

1. 后端以 `LLM_MODE=mock` 启动，前端启动。
2. 添加「任务输入 → 需求分析 → 美术 → 代码 → Review」并连线：
   `task.input.text → requirement.input`；`requirement.spec → art.spec`；
   `art.asset_manifest → code.asset_manifest`；`requirement.spec → code.spec`；
   `code.code → review.code`；`requirement.spec → review.spec`；`art.image → review.image`。
3. 配置各节点 prompt / model / tools / retry，保存。
4. 点击「运行」：节点依次 queued/running/success；运行面板显示 LLM=mock、日志、耗时、tokens/cost。
5. 选中美术节点查看内联图片；选中代码节点查看代码；选中 Review 查看报告 JSON。
6. 勾选「故障注入 Review」，再次运行：Review failed，run failed。
7. 点击「从失败节点恢复（review）」：Review attempt 2，上游 requirement/art/code 不重跑，run success。
8. 刷新页面：工作流与最近一次运行结果恢复。
9. 构造缺少 required 输入的工作流并运行：返回 422 `E_INVALID_RUN_GRAPH`，含 `E_REQUIRED_INPUT_MISSING`。
10. 运行后修改画布再查看旧 run：输出不变。
11. 设置代码节点 `retry.max=2`，保存并刷新；再次打开 retry JSON 后失焦，确认仍为 2；通过 API 注入 code error 两次，确认节点尝试 1/2 失败、3 成功。

### Phase 3 Agent 验收路径

完整 API 记录见 [`docs/phase3-demo.md`](docs/phase3-demo.md)。

1. 搭建并保存 demo 图（包含 `code` 节点）。
2. 打开右侧「Agent」tab，输入「在代码后面加一个性能 Agent」。
3. 画布一次性出现 `agent.perf` 节点与 `code.code → perf.code` 连线；撤销一次恢复原图，重做恢复。
4. 选中代码节点后再次发送同一指令：新增连线仍应成功（V6 允许 connect）。
5. Agent 请求期间修改画布：响应返回后拒绝应用，提示重新提交。
6. 另一标签页修改并保存导致版本冲突：前端重新拉取工作流并重提一次；再次冲突提示刷新。
7. 保存 Agent 结果后运行：`agent.perf` 输出优化建议 report。
8. 锁定节点的破坏性操作（remove/update/disconnect）由后端测试覆盖；mock Agent 忽略指令文本，无法在 UI 用 mock 演示拒绝场景。

## 已实现能力与真实调用标注

- 工作流与运行数据为真实 API + SQLite 读写；画布交互为真实 React Flow。
- 节点执行逻辑为真实代码，但 `mock` 模式下 LLM 输出是固定假数据。
- Review 会真实解析代码 AST、检查需求 features 和可选图片。
- `replay` 只读取仓库内演示 fixtures，不代表真实模型质量。
- mock Agent 固定生成「在代码后添加性能 Agent」的 ops，并忽略指令文本差异。
- 评测 Runner 直接调用现有 `AgentPlanner` 与 `RunExecutor`，未修改其行为。
- 当前只有 mock 评测数字；live 未运行，报告为 NOT RUN。

## Known Limitations

- 执行为串行拓扑顺序，没有并行分支调度。
- SSE 服务端按 100ms 轮询数据库，不是数据库 pub/sub；单机本地场景可接受。
- `replay` 仅包含 `fixtures/llm/demo.jsonl` 演示数据；fixture 缺失时运行失败。
- `live` 依赖 LiteLLM 与外部 provider 凭据、模型名，本仓库未验证真实调用。
- 故障注入 UI 只提供「Review error ×1」开关；`error` / `timeout` / `bad_output` 与 `times` 可通过 API 使用。
- 运行中服务重启不会自动续跑；启动时遗留的 running/queued run 会被标记 failed，需要手动恢复。
- Agent ops 结果流只发送已验证操作，不展示 LLM Token 流式输出或思考过程；画布整批一次性出现，没有逐个动画。
- Agent 节点锁为请求级 `lockedNodeIds`，不做跨标签页/多用户锁；新增连线不受锁限制。
- mock Agent 固定添加性能节点并忽略指令文本；replay 依赖 demo fixture 中的 `code` 节点 id。
- Agent 只支持五类 ops，不支持修改节点位置；不做三方合并，版本冲突只重新拉取并重提一次。
- 评测用例为手写 18 条，不是完整基准；当前只有 mock 数字，live 未运行。
- 模糊指令在无澄清通道时按“应拒绝”统计；只能验证 planner 拒绝行为，不能证明澄清能力。
- 拒绝用例成功返回 ops 记为 `unexpected_success`；mock 基线下 8 条应拒绝用例全部如此。
- Tokens 只统计成功响应中可观测的消耗，失败请求可能产生未计入的消耗。
- 未实现项管 Agent、3D 预览、ComfyUI 导入导出、部署。
- 多用户、权限、CRDT 协同不在本阶段。
- 工作流保存为手动触发；未保存修改在刷新后丢失。
- 保存遇到 409 时提示刷新重试，未实现自动重新读图与三方合并。
- 参数表单按 `defaultConfig` 渲染，只校验 JSON 字段顶层对象/数组，不执行完整 JSON Schema。
- 前端交互通过 vitest、`tsc --noEmit`、生产构建与 Vite 代理联调验证；未引入 Playwright 等浏览器自动化测试。
- 当前环境全局 npm 为 6.14.5，workspaces 需通过 npm 10（`npx -p npm@10 -- npm`）执行。
