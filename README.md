# Game AI Canvas

> 游戏研发 Agent 可视化工作台：在画布上把「需求分析 → 美术 → 代码 → Review → 性能」等 Agent 连成工作流，运行时状态实时可见、失败可恢复，也可以直接用自然语言让 Agent 搭建、修改画布。
>
> *A visual workbench for orchestrating game-development AI agents: compose, run, observe, recover — or just ask an agent to edit the canvas for you.*

## 为什么做这个项目

游戏研发里，程序、美术、策划、项目管理各有大量重复且可流程化的工作。把这些环节做成 **可编排的 Agent 节点**，真正难的不是「调用一次模型」，而是：

1. **怎么让使用者低成本地搭出、改出一条流程**（节点画布 + 自然语言改图）；
2. **怎么让一次运行可观察、可复现、失败后能从中间接着跑**（执行引擎、事件流、故障恢复）；
3. **怎么让 Agent 改动画布时可校验、可回滚、不破坏用户正在做的事**（ops 协议、规则校验、事务撤销）；
4. **怎么证明改得对**（评测集与指标）。

这个项目把以上四件事做成一个端到端、可演示、可测试的完整闭环。

## 30 秒体验

1. 首次启动会创建名为「制作游戏角色」的工作流；按下方推荐链路添加节点并连线、保存。
2. 点击 **运行**：节点依次变色，右侧「运行」页显示日志、耗时、Token/成本；美术节点显示图片预览，代码节点显示代码。
3. 勾选 **故障注入 Review** 再运行：Review 失败、下游被跳过；点击 **从失败节点恢复**，上游节点不会重跑。
4. 切到 **Agent** 页，输入「在代码后面加一个性能 Agent」：画布出现性能节点并自动连线；按一次撤销，整体回到原样。
5. 刷新页面：工作流和最近一次运行结果都会恢复。

> 默认使用 mock 模型，Agent 会固定添加性能节点，与输入的具体文字无关；接入真实模型请见「LLM 模式」与「DeepSeek 示例」。

---

## 亮点速览

| | |
|---|---|
| **节点编辑器** | React Flow 画布；节点类型、端口、配置表单全部由注册表驱动；连线实时校验（类型匹配 / 单输入 / 环路）；命令模式撤销重做 |
| **执行引擎** | DAG 拓扑执行、节点状态机、每次尝试持久化；重试 + 退避；超时；故障注入；**从失败节点恢复且上游不重跑** |
| **可观测** | 全部状态变化落库为带序号的事件，SSE 推送并支持 `Last-Event-ID` 断线续传；节点日志、耗时、Token、成本；刷新后恢复最近一次运行 |
| **画布 Agent** | 模型只提交 **ops**（增删节点、连线、断线、改配置），服务端按六条规则校验，失败回传错误让模型自修复，前端以**单个事务**应用，一次撤销整体回滚 |
| **可复现** | LLM 统一抽象为 `mock / replay / live`；测试与演示默认离线，不依赖网络和 API Key |
| **工程化** | npm workspaces monorepo，TypeScript 严格模式且手写代码无 `any`，由 OpenAPI 生成前端类型，pytest + Vitest |

---

## 研发角色 → Agent 节点

| 研发环节 | 节点 | 当前能力 |
|---|---|---|
| 策划 / 产品 | 需求分析 | 把一句任务描述整理成结构化需求（标题、功能清单） |
| 美术 | 美术 | 产出素材清单与预览图（mock 为占位图；live 模式下由模型生成清单与图片地址） |
| 程序 | 代码 | 根据需求与素材清单生成代码片段 |
| 质量 / 技术负责人 | Review | 规则检查：需求清单、代码非空且可解析、已连接图片非空；不通过则节点失败并给出原因 |
| 性能 | 性能优化 | 读取代码与可选的 Profiler JSON，输出优化建议 |
| 项目管理 | —— | 暂未提供，新增节点只需一份注册表定义和一个执行器（见路线图） |

---

## 架构

```mermaid
flowchart LR
  subgraph Web["apps/web · React + TypeScript"]
    C["Canvas<br/>React Flow"] --> WS["workflowStore<br/>+ 命令历史"]
    AP["Agent 面板"] --> WS
    RP["运行面板<br/>runStore（事件 reducer）"]
  end
  subgraph Server["apps/server · FastAPI"]
    API["REST API"] --> REG["节点注册表"]
    API --> ENG["RunExecutor"]
    ENG --> EX["节点执行器"]
    EX --> LLM["LLMClient<br/>mock / replay / live"]
    PL["Agent Planner"] --> OPS["apply_ops<br/>V1–V6 校验"]
    PL --> LLM
    ENG --> DB[("SQLite<br/>workflows / runs<br/>node_runs / run_events")]
  end
  Web -- "REST" --> API
  DB -- "run_events 轮询" --> SSE["SSE 事件流"] --> RP
```

```text
game-ai-canvas/
├── apps/
│   ├── web/                # 画布、运行面板、Agent 面板
│   │   └── src/{components,graph,store,api}
│   └── server/
│       ├── app/registry/   # 节点注册表（类型、端口、配置 Schema）
│       ├── app/engine/     # 状态机、事件、故障注入、执行器、RunExecutor
│       ├── app/agent/      # ops 模型、apply_ops（V1–V6）、planner
│       ├── app/eval/       # 评测 matcher、指标、runner、报告、CLI
│       ├── app/llm/        # mock / replay / live 客户端
│       ├── app/api/        # workflows / runs / events / agent
│       └── fixtures/llm/   # replay 演示数据
├── eval/                   # 评测用例与 CLI
├── docs/                   # SPEC、实施计划、演示记录、评测报告
└── package.json
```

---

## 核心设计

### 1. 节点注册表驱动一切

一份 `NodeSpec`（类型、标题、输入输出端口及其类型、配置 JSON Schema、默认配置）同时驱动：画布渲染与手柄、连线校验、参数表单、运行前校验、执行器分发，以及 Agent 看到的「可用节点类型」。新增一种 Agent **只需新增一份定义和一个执行器**，前端无需改动。

### 2. 校验分两层，允许保存「未完成」的图

编辑期校验端口类型、单输入约束、环路；运行前再校验必填输入。因此可以先保存半成品，真正运行前才要求完整。

### 3. 命令与 Agent 事务

每次改动保存前后完整快照，撤销直接还原 `before`，**节点与连线的数组顺序原样保留**。画布 Agent 的一次调用也是一条命令，所以「Agent 改了 5 处」只需撤销一次。

### 4. 执行引擎

```mermaid
stateDiagram-v2
  [*] --> queued
  queued --> running
  queued --> skipped: 上游失败
  running --> success
  running --> failed
  failed --> [*]: 重试 / 恢复会新建 attempt
```

- **一次尝试一行**：每次重试、每次恢复都为节点新增一条 `node_runs` 记录（`attempt + 1`），完整保留历史；节点当前状态取最大 attempt。
- **重试与超时**：节点配置 `retry { max, backoffMs }` 与 `timeoutMs`；超时、模型错误、输出校验失败都会转成节点失败而不是让运行卡住。
- **故障注入**：`error / timeout / bad_output` 三种，次数持久化并递减，`times=1` 的故障在重试或恢复后**不会重复触发**，保证演示与测试确定。
- **恢复语义**：同一个 run 继续，不新建 run；校验 `from` 节点的上游全部成功；`from` 及其所有下游生成新 attempt，**上游成功节点不执行、不新增记录**。
- **快照隔离**：运行使用创建时的工作流快照，之后改动画布不影响历史运行；恢复也基于快照。

### 5. 事件协议与 SSE

所有状态变化先落库再成事件，每个 run 内序号递增；SSE 只读事件表，因此天然支持 `Last-Event-ID` 断线续传、多客户端、以及「刷新后继续看进行中的运行」。运行结束的状态与 `run_finished` 事件有明确的提交顺序，避免客户端漏掉最后一个事件。

| 事件 | 含义 |
|---|---|
| `run_started` | 运行开始（恢复时带 `resumed` / `fromNodeId`） |
| `node_queued` / `node_started` | 节点进入队列 / 开始执行 |
| `node_log` | 节点日志 |
| `node_succeeded` | 成功，携带输出、Token、成本、耗时 |
| `node_failed` / `node_skipped` | 失败（含原因）/ 因上游失败被跳过 |
| `run_finished` | 运行结束，携带最终状态 |

前端用**纯函数 reducer** 把事件折叠成运行状态，按 `seq` 幂等去重；运行状态与工作流编辑状态完全分离。

### 6. LLM 抽象：mock / replay / live

执行器只依赖 `LLMClient.complete()`：

| 模式 | 用途 |
|---|---|
| `mock` | 固定假数据，测试与在线演示默认使用 |
| `replay` | 读取 `apps/server/fixtures/` 中的演示数据并模拟延迟，离线也能演示「像真的一样」 |
| `live` | 通过 LiteLLM 调用真实模型，需自行配置 API Key |

测试全程不访问网络。

### 7. 画布 Agent：只提交「操作」，不重写整张图

```text
用户指令 ──► Planner 读取当前图与可用节点类型
        ──► 模型输出 { message, ops[] }
        ──► apply_ops 在图的副本上依次应用，并做 V1–V6 校验
              ├─ 失败：把错误码与原因回传模型，最多修复 2 次
              └─ 通过：按顺序发送已验证的 ops + 完整结果图
        ──► 前端以一次事务应用，可整体撤销
```

支持五种 op：`add_node`、`remove_node`、`connect`、`disconnect`、`update_config`。

| 规则 | 校验内容 | 错误码 |
|---|---|---|
| V1 | 节点类型必须在注册表中 | `E_UNKNOWN_TYPE` |
| V2 | 引用的节点 / 连线存在，id 不重复 | `E_BAD_REF` |
| V3 | 端口存在且类型兼容（另含单输入约束） | `E_PORT_MISMATCH` / `E_PORT_OCCUPIED` |
| V4 | 不得产生环 | `E_CYCLE` |
| V5 | 节点配置必须通过其 JSON Schema | `E_BAD_CONFIG` |
| V6 | 不得操作锁定节点；允许新增连线 | `E_NODE_LOCKED` |

**与人共同编辑的并发策略**：请求级节点锁（选中的节点）+ 工作流版本号乐观并发（版本过期则重新读图再规划）+ 前端 `revision` 守卫（Agent 处理期间画布被改动则放弃应用，不覆盖用户的修改）。

### 8. 评测

针对画布修改指令构建 18 条评测用例（10 条合法 + 8 条应拒绝，覆盖加节点、改配置、插入中间节点、删除、模糊指令、非法指令）：

```bash
apps/server/.venv/bin/python eval/run.py --mode mock

# live 需要真实 provider 凭据
apps/server/.venv/bin/python eval/run.py --mode live --allow-live
```

live 实测（`deepseek/deepseek-chat`，18 条用例，报告见 `docs/eval-report-live.md`）：

| 指标 | 结果 |
|---|---|
| 最终操作合法率 | 90.0% |
| 一次通过率 | 10.0% |
| 结果达成率 | 90.0% |
| 指令处理正确率 | 94.4% |
| 拒绝正确率 | 100.0% |
| 意外成功数 | 0 |
| 平均修复次数 | 1.00 |
| 平均 LLM 调用次数 | 1.56 |
| 平均耗时 | 1904.1 ms |
| 平均每条用例 Tokens | 2323.9 |
| 故障注入恢复成功率 / 恢复后上游重复执行数 | 100.0% / 0 |

说明：

- 9/10 合法用例达成；唯一未达成的是 `add-review`，模型返回空 ops。
- 8/8 应拒绝用例被明确拒绝（`AgentRefusal`），包括模糊指令、非法端口、成环、锁定节点和错误引用。
- 合法用例多数需要 1–2 次修复（一次通过率 10%），但最终达成率 90%。
- Agent 支持拒绝：非法/模糊/无法安全执行的指令返回 `ops: []` 和说明。
- 后续运行报告会记录 `LLM_DEFAULT_MODEL` 和模型响应说明（「模型说明」列）；mock 基线见 `docs/eval-report.md`，mock 固定响应只验证评测管线，不代表模型能力。

---

## 技术栈

| 层 | 选型 |
|---|---|
| 前端 | React 18、TypeScript（strict）、Vite、@xyflow/react（React Flow）、zustand、Vitest |
| 后端 | Python 3.11、FastAPI、SQLModel / SQLite、SSE、LiteLLM、pytest |
| 工程化 | npm workspaces monorepo、openapi-typescript 生成前端类型 |

## 本地运行

```bash
# 后端
cd apps/server
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
LLM_MODE=mock .venv/bin/uvicorn app.main:app --reload --port 8000

# 前端（另开终端，仓库根目录）
npm install
npm run dev:web        # http://localhost:5173
```

| 环境变量 | 默认 | 说明 |
|---|---|---|
| `LLM_MODE` | `mock` | `mock` / `replay` / `live` |
| `LLM_FIXTURES_PATH` | `fixtures/llm/demo.jsonl` | replay 使用的演示数据（相对 `apps/server`） |
| `LLM_DEFAULT_MODEL` | `mock-model` | live 模式下的默认模型（LiteLLM 模型名） |
| `DATABASE_URL` | `sqlite:///./data/app.db` | 数据库位置 |

### DeepSeek 示例

```bash
export DEEPSEEK_API_KEY=sk-你的key
export LLM_MODE=live
export LLM_DEFAULT_MODEL=deepseek/deepseek-chat

cd apps/server
.venv/bin/uvicorn app.main:app --reload --port 8000
```

- 节点 model 保持 `mock-model` 时，live 客户端使用 `LLM_DEFAULT_MODEL`
- 也可以把节点 model 直接设为 `deepseek/deepseek-chat`
- requirement/art/perf/code 会清理 Markdown 代码围栏后再解析
- DeepSeek 是文本模型，美术节点需要返回图片 URL 或 data URI，不会真实生成图片

## 测试

```bash
cd apps/server && .venv/bin/python -m pytest -q     # 后端：校验、状态机、执行引擎、恢复、ops、Agent、评测
npm run test:web                                     # 前端：命令历史、图校验、事件 reducer、Agent 事务
npm run build:web                                    # 类型检查 + 构建
npm run gen:api                                      # 由后端 OpenAPI 重新生成前端类型
```

当前本地验证：后端 161 passed，前端 47 passed，`tsc --noEmit` 与生产构建通过。执行引擎、校验规则、状态机、恢复语义、ops 应用均有单元测试。

---

## 取舍与已知限制

我更看重「边界清楚、行为可验证」，下面是刻意的取舍：

- **串行执行**：按拓扑序逐个执行，保证演示与测试的确定性；并行执行留作扩展点。
- **SSE 基于数据库轮询**（约 100ms）：换来断线续传与多客户端的简单性，不是推送式。
- **画布 Agent 在整批校验通过后才发送结果**，前端一次性应用，因此没有「节点逐个出现」的动画；这样才能保证事务语义与整体撤销。
- **Agent 没有走工具调用**：当前图与可用节点类型放入提示词，模型输出 JSON ops，由服务端调用 `apply_ops` 校验。
- **mock Agent 固定添加性能节点**：与输入文字无关；replay 的演示数据假定图中存在 id 为 `code` 的节点。
- **美术节点只产出占位图**（mock）或模型返回的图片地址，没有接入真实图像生成。
- **Review 的语法检查仅支持 Python**（`ast.parse`）；非 Python 代码会被判为语法错误。
- **节点锁为请求级**（当前选中的节点），没有跨标签页或多用户锁，也没有 CRDT。
- **版本冲突**只重新拉取并重提一次，不做三方合并。
- **运行中途服务重启**：启动时会把未完成的运行标记为失败，可从失败节点恢复，但不会自动续跑。
- **live 评测**中 `add-review` 返回空 ops，导致合法用例达成率 90%；该用例的模型说明在旧报告中未记录，后续运行会包含在「模型说明」列。
- **未实现**：项管 Agent、3D 预览、ComfyUI 导入导出、部署、GitHub Actions CI。
- 没有在线演示部署；本地默认 mock。

## 路线图

按与「AI 画布」场景的相关度排序：

1. **glTF 3D 预览节点**（Three.js）：启用已预留的 `model3d` 端口类型，在画布节点内预览模型。
2. **ComfyUI 工作流 JSON 导入 / 导出**，以及美术节点接入真实图像生成。
3. **项目管理 Agent**（任务拆解、排期风险）：只需新增注册表定义与执行器。
4. **并行执行**：对无依赖分支并发调度。
5. **多人协作**：节点级锁升级为协同编辑（CRDT）。

## 开发方式

项目按「先规格、再计划、后实现」推进：需求在 [`docs/SPEC.md`](docs/SPEC.md)，各阶段实施计划在 [`docs/superpowers/plans/`](docs/superpowers/plans/)。开发过程使用 Claude Code 辅助实现，规格、架构取舍与每个计划的评审由作者完成。

## License

MIT
