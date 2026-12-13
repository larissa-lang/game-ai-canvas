1. 目标与演示主线
一句话：游戏研发 Agent 可视化工作台。用户在画布上编排需求分析、美术、代码、Review 等 Agent，运行后实时看到状态、日志、耗时和输出；失败可重试或从失败节点恢复；也可以用自然语言让画布 Agent 帮忙搭图、改图。
5 分钟演示主线
1.  新建「制作游戏角色」工作流。
2.  连接 需求分析 → 美术 → 代码 → Review。
3.  配置节点的 Prompt、模型、工具。
4.  点击运行，节点依次变色，侧栏显示日志与耗时。
5.  美术节点输出图片（或占位图），代码节点输出代码片段。
6.  打开故障注入，让 Review 失败，再从失败节点恢复，上游不重跑。
7.  保存，刷新页面，工作流和最近一次运行结果恢复。
8.  在聊天框说「在代码后面加一个性能 Agent」，节点自动出现，可一键撤销。
2. 范围
必做
• 画布、节点注册表、连线校验、保存与恢复、撤销重做
• 执行引擎、节点状态机、SSE 实时推送、日志/耗时/成本
• 节点重试、从失败节点恢复、故障注入、离线回放模式
• 需求分析/美术/代码/Review 四类节点和对应输出预览
• 画布 Agent（自然语言改图）及其校验
• 评测脚本与结果报告
加分
• 性能 Agent（读取模拟 Profiler JSON 给优化建议）、项管 Agent（任务拆解）
• glTF 3D 预览节点
• ComfyUI 风格工作流 JSON 导入/导出
• 部署到可访问地址
不做
• 本地运行 ComfyUI、模型训练或微调
• CRDT 协同、多用户与权限系统
3. 技术栈与目录
• 前端：React + TypeScript + Vite，@xyflow/react（React Flow），zustand，可选 Three.js
• 后端：Python 3.11+，FastAPI，SQLite（SQLAlchemy/SQLModel），sse-starlette，LiteLLM
• 类型共享：后端 pydantic 模型导出 OpenAPI，前端用 openapi-typescript 生成类型
game-ai-canvas/
  apps/web/        # 前端
  apps/server/     # 后端：registry/ engine/ agent/ api/
  eval/            # 评测集与脚本
  fixtures/        # 录制的 LLM 响应，用于 replay
  docs/            # SPEC.md、eval-report.md、架构图
  CLAUDE.md
4. 核心设计一：节点注册表
新增一种 Agent 只需新增一份定义，画布、校验、执行器都从注册表读取。这是「平台」而不是「写死的流程」的关键。
type PortType = 'text' | 'json' | 'image' | 'code' | 'model3d' | 'report';

interface NodeSpec {
  type: string;                  // 如 'agent.requirement'
  title: string;
  category: 'task' | 'agent' | 'preview';
  inputs:  { name: string; type: PortType; required: boolean }[];
  outputs: { name: string; type: PortType }[];
  configSchema: object;          // JSON Schema：prompt、model、tools、retry 等
  defaultConfig: Record<string, unknown>;
}
连线规则：输出与输入类型相同才可连；一个输出可连多个下游；一个输入默认只接一条线。
首批节点：task.input、agent.requirement、agent.art、agent.code、agent.review；加分：agent.perf、agent.pm、preview.image、preview.code、preview.model3d。
后端每种节点对应一个执行函数：execute(ctx, inputs, config) -> outputs，ctx 里带 run_id、日志函数、LLM 客户端、故障注入信息。
5. 核心设计二：工作流与数据模型
interface Workflow { id: string; name: string; version: number; nodes: WFNode[]; edges: WFEdge[] }
interface WFNode { id: string; type: string; position: { x: number; y: number }; config: object }
interface WFEdge { id: string; source: string; sourcePort: string; target: string; targetPort: string }
数据表：
• workflows：id、name、version、graph(JSON)
• runs：id、workflow_id、workflow_snapshot、status、faults、started_at、ended_at
• node_runs：id、run_id、node_id、attempt、status、input、output、logs、error、tokens、cost、started_at、ended_at
• run_events：run_id、seq、type、payload（用于 SSE 断线续传）
运行时保存工作流快照，后续修改画布不影响已有运行记录。
6. 核心设计三：执行引擎与事件协议
状态机：pending → queued → running → success 或 failed；上游失败时下游为 skipped。
执行：按拓扑顺序；无依赖节点可并行（asyncio），MVP 串行即可。
重试：节点配置 retry { max, backoffMs }。超限则节点 failed，下游 skipped，run 为 failed。
恢复语义（面试必问，自己要讲清楚）：POST /runs/{id}/resume?from=nodeId 新建一次 attempt，复用已经 success 且上游输入未变的节点输出，从指定节点开始重跑，其下游全部重置。验收：恢复后上游节点执行次数为 0。
SSE：GET /runs/{id}/events，支持 Last-Event-ID 续传。事件类型：run_started、node_queued、node_started、node_log、node_succeeded、node_failed、node_skipped、run_finished。统一字段：runId、nodeId、attempt、seq、ts、data。
故障注入：启动运行时带 faults: [{ nodeId, kind: 'error' | 'timeout' | 'bad_output', times: 1 }]，前端提供开关。保证现场演示一定能展示失败与恢复。
LLM 模式：环境变量 LLM_MODE=live | mock | replay。mock 返回固定假数据；replay 读取 fixtures 中录制的真实响应并模拟延迟，防止现场网络或 API 故障。
Review 节点：检查上游输出——代码非空且能通过语法解析、图片字段存在、满足需求清单的关键点（可选 LLM 判定）。返回 { passed, reasons[] }，不通过则节点 failed 并带原因。
7. 核心设计四：画布 Agent 的操作协议
Agent 不直接重写整张图，只提交「操作」。
type Op =
  | { op: 'add_node'; nodeType: string; id?: string; position?: { x: number; y: number }; config?: object }
  | { op: 'remove_node'; id: string }
  | { op: 'connect'; source: string; sourcePort: string; target: string; targetPort: string }
  | { op: 'disconnect'; edgeId: string }
  | { op: 'update_config'; id: string; patch: object };
Agent 工具：get_graph()、list_node_types()、apply_ops(ops[])。
流程：读图和节点类型 → 提交 ops → 服务端校验 → 通过则流式返回前端，前端按序应用并写入命令栈（一次 Agent 调用 = 一个事务，可整体撤销）→ 校验失败则把错误码和原因返回给 Agent 让其修复，最多 2 次。
校验规则
• V1 nodeType 必须存在于注册表（E_UNKNOWN_TYPE）
• V2 引用的节点/连线必须存在，id 不重复（E_BAD_REF）
• V3 端口存在且类型兼容（E_PORT_MISMATCH）
• V4 不得产生环（E_CYCLE）
• V5 config 必须通过 configSchema（E_BAD_CONFIG）
• V6 不得操作被用户锁定的节点（E_NODE_LOCKED）
并发：前端把用户正在选中或编辑的节点加锁；workflow.version 做乐观并发，冲突时 Agent 重新读图再提交。不实现 CRDT，面试时讲清楚为什么够用、什么情况下需要它。
8. 评测方案
eval/cases.jsonl 每行一条：
{ id, instruction, initial_graph, expect: { must_have_nodes, must_have_edges, forbidden } }
准备 15–20 条，覆盖加节点、改配置、插入中间节点、删除、模糊指令、非法指令（要求不存在的节点类型）。
指标：操作合法率、一次通过率（无需修复）、结果达成率（满足 expect）、平均修复次数、平均耗时与 Token。
执行侧：故障注入下的恢复成功率、恢复后被重复执行的上游节点数（应为 0）。
脚本：python eval/run.py --mode live|mock，输出 docs/eval-report.md，README 引用其中数字。
9. 验收标准
1.  5 分钟内走完第 1 节的演示主线。
2.  自然语言改画布成功，且可一键撤销。
3.  故障注入后从失败节点恢复，上游不重跑。
4.  刷新页面后工作流和最近一次运行结果恢复。
5.  README 有评测数字，并明确标注哪些部分是 Mock、哪些是真实调用。
6.  执行引擎、校验规则、ops 应用都有单元测试。
