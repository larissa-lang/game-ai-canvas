# Game AI Canvas

游戏研发 Agent 可视化工作台。需求来源：`docs/SPEC.md`。

## 当前进度（SPEC §3–5 MVP）

- 节点注册表：`task.input`、`agent.requirement`、`agent.art`、`agent.code`、`agent.review`
- 工作流 CRUD + SQLite 持久化（`workflows.graph` JSON）
- PUT 全量更新，`name/version/nodes/edges` 全部必填；数据库条件更新实现乐观锁
- React Flow 画布、自定义节点、节点面板、参数侧栏
- 编辑期结构校验：端口类型、单输入约束、环检测（不强制 required 输入）
- 命令模式撤销/重做（before/after 快照，添加/删除节点、连线、移动、改配置）
- 保存/加载；刷新后恢复最后一次保存的工作流；保存期间继续编辑不会被误标为已保存
- React StrictMode 下初始化去重，加载期间显示 loading
- 前后端单元测试

> 本阶段聚焦「画布编辑 + 工作流持久化」。节点不会实际执行，未接入 LLM、SSE、重试或恢复；详见 Known Limitations。

## 快速开始

### 前置要求

- Python 3.11+
- Node 18+（当前验证 Node 20）
- npm >= 7（当前环境全局 npm 6.14.5 不支持 workspaces）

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
.venv/bin/uvicorn app.main:app --reload --port 8000
```

### 前端

```bash
# 根目录执行；安装 workspace 依赖并生成根 package-lock.json
npm_config_yes=true npx -p npm@10 -- npm install

# 启动 Vite，/api 代理到 127.0.0.1:8000
npm_config_yes=true npx -p npm@10 -- npm run dev:web
```

打开 http://localhost:5173。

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

当前基线：后端 41 passed；前端 35 passed（vitest）。

### 重新生成 API 类型

`npm run gen:api` 使用内存 SQLite 运行 `apps/server/scripts/export_openapi.py`，
不会创建默认 `data/app.db`：

```bash
npm_config_yes=true npx -p npm@10 -- npm run gen:api
```

生成文件：`apps/web/src/api/schema.d.ts`。

## API

- `GET /api/health`
- `GET /api/node-types`
- `GET /api/workflows`
- `POST /api/workflows`
- `GET /api/workflows/{id}`
- `PUT /api/workflows/{id}`
- `DELETE /api/workflows/{id}`

## 目录

- `apps/server/app/registry`：节点注册表
- `apps/server/app/validation.py`：图校验
- `apps/server/app/api`：REST API
- `apps/server/scripts/export_openapi.py`：OpenAPI 导出
- `apps/web/src/graph`：前端校验与命令
- `apps/web/src/store`：zustand 工作流状态
- `apps/web/src/components`：画布、侧栏、工具栏
- `apps/web/src/api`：API 客户端与生成类型

## 手工验收路径

1. 启动后端与前端。
2. 添加「任务输入 → 需求分析 → 美术 → 代码 → Review」，按端口类型连线。推荐链路：`task.input.text → requirement.input`；`requirement.spec → art.spec`；`art.asset_manifest → code.asset_manifest`；`requirement.spec → code.spec`；`code.code → review.code`；`requirement.spec → review.spec`；`art.image → review.image`。
3. 配置各节点 prompt / model / tools / retry。
4. 保存，刷新页面，确认节点、位置、连线与配置恢复。
5. 非法连线（类型不匹配/成环）被阻止；required 输入未连接仍可保存（运行前校验属于执行引擎）。
6. 撤销/重做可用；删除节点或连线后撤销能恢复原顺序。
7. 保存期间继续编辑，状态保持「未保存」。

## Mock / 真实调用

- 本阶段**没有任何 LLM 调用**；节点配置只保存，不会执行。
- 没有 mock / replay / live 模式，也没有 `fixtures/`。
- 没有评测脚本或评测数字。
- 后端与前端均为真实 API + SQLite 读写；画布交互为真实 React Flow。

## Known Limitations

- 本轮只实现 SPEC §3–5；执行引擎、节点状态机、SSE、重试、断点恢复、故障注入均未实现。
- 未接入任何 LLM；没有 `LLM_MODE=live|mock|replay`，也没有 `llm` 客户端与 `fixtures/`。
- 未实现画布 Agent / ops 校验（V5 `configSchema` 校验、锁定节点、乐观版本冲突自动重试）。
- 编辑期不强制 `required: true` 输入已连接；运行前必填输入校验（预留 `E_REQUIRED_INPUT_MISSING`）属于执行引擎阶段，尚未实现。
- 未创建 `runs`、`node_runs`、`run_events` 表；没有运行快照。
- 未实现评测脚本、性能/项管 Agent、3D 预览、ComfyUI 导入导出。
- 工作流为单用户；无权限、无 CRDT 协同。
- 保存为手动触发；未保存修改在刷新后丢失。
- 保存遇到 409 时提示用户刷新重试，未实现自动重新读图与三方合并。
- 配置表单按 `defaultConfig` 的值为字符串/数字/布尔/JSON 渲染，只校验 JSON 字段的顶层对象/数组类型，不执行完整 JSON Schema。
- 前端交互目前通过 vitest、`tsc --noEmit`、生产构建与 Vite 代理联调验证；未引入 Playwright 等浏览器自动化测试。
- 当前环境全局 npm 为 6.14.5，workspaces 需通过 npm 10（`npx -p npm@10 -- npm`）执行。
