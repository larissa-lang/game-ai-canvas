# Game AI Canvas

游戏研发 Agent 可视化工作台。需求来源：`docs/SPEC.md`。

## 当前进度（SPEC §3–6）

- 节点注册表：`task.input`、`agent.requirement`、`agent.art`、`agent.code`、`agent.review`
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

当前基线：后端 90 passed；前端 43 passed（vitest），`tsc --noEmit` 与生产构建通过。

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

## 目录

- `apps/server/app/registry`：节点注册表
- `apps/server/app/validation.py`：图校验与运行前必填输入校验
- `apps/server/app/engine`：图工具、状态机、事件、节点执行器、故障注入、运行执行器
- `apps/server/app/llm`：mock / replay / live LLM 客户端
- `apps/server/app/services`：运行创建、详情、列表、恢复校验、孤儿运行清理
- `apps/server/app/api`：REST API 与 SSE
- `apps/server/scripts/export_openapi.py`：OpenAPI 导出
- `apps/server/fixtures/llm/demo.jsonl`：replay 演示数据
- `apps/web/src/graph`：前端校验与命令
- `apps/web/src/store`：工作流状态与运行状态
- `apps/web/src/components`：画布、侧栏、运行面板、工具栏
- `apps/web/src/api`：API 客户端、SSE 订阅与生成类型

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

## 已实现能力与真实调用标注

- 工作流与运行数据为真实 API + SQLite 读写；画布交互为真实 React Flow。
- 节点执行逻辑为真实代码，但 `mock` 模式下 LLM 输出是固定假数据。
- Review 会真实解析代码 AST、检查需求 features 和可选图片。
- `replay` 只读取仓库内演示 fixtures，不代表真实模型质量。
- 没有评测脚本或评测数字。

## Known Limitations

- 执行为串行拓扑顺序，没有并行分支调度。
- SSE 服务端按 100ms 轮询数据库，不是数据库 pub/sub；单机本地场景可接受。
- `replay` 仅包含 `fixtures/llm/demo.jsonl` 演示数据；fixture 缺失时运行失败。
- `live` 依赖 LiteLLM 与外部 provider 凭据、模型名，本仓库未验证真实调用。
- 故障注入 UI 只提供「Review error ×1」开关；`error` / `timeout` / `bad_output` 与 `times` 可通过 API 使用。
- 运行中服务重启不会自动续跑；启动时遗留的 running/queued run 会被标记 failed，需要手动恢复。
- 未实现画布 Agent / ops、V5 `configSchema` 校验、节点锁、自然语言改图。
- 未实现 SPEC §8 评测（`cases.jsonl`、`run.py`、`eval-report.md`）、性能/项管 Agent、3D 预览、ComfyUI 导入导出、部署。
- 多用户、权限、CRDT 协同不在本阶段。
- 工作流保存为手动触发；未保存修改在刷新后丢失。
- 保存遇到 409 时提示刷新重试，未实现自动重新读图与三方合并。
- 参数表单按 `defaultConfig` 渲染，只校验 JSON 字段顶层对象/数组，不执行完整 JSON Schema。
- 前端交互通过 vitest、`tsc --noEmit`、生产构建与 Vite 代理联调验证；未引入 Playwright 等浏览器自动化测试。
- 当前环境全局 npm 为 6.14.5，workspaces 需通过 npm 10（`npx -p npm@10 -- npm`）执行。
