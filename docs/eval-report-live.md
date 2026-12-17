# 评测报告

- 模式：`live`
- 模型：`deepseek/deepseek-chat`
- 用例总数：18（合法 10，应拒绝 8）

> live 模式依赖真实 provider；若未配置凭据，失败会记录在用例明细中。

## A. 画布 Agent 评测

| 指标 | 数值 |
|---|---|
| 最终操作合法率 | 90.0% |
| 一次通过率 | 10.0% |
| 结果达成率 | 90.0% |
| 指令处理正确率 | 94.4% |
| 拒绝正确率 | 100.0% |
| 意外成功数 | 0 |
| 平均修复次数（成功合法用例） | 1.00 |
| 平均 LLM 调用次数 | 1.56 |
| 平均耗时 | 1904.1 ms |
| 平均每条用例 Tokens | 2323.9 |

### 用例明细

| id | 类别 | 期望 | 结果 | 合法 ops | 达成 | 正确拒绝 | 意外成功 | attempts | LLM 调用 | ms | tokens | 错误类型 | 错误信息 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| add-perf | add_node | fulfill | success | True | True | False | False | 2 | 2 | 15250 | 2813 | - | - |
| add-review | add_node | fulfill | success | False | False | False | False | 1 | 1 | 1014 | 1273 | - | - |
| add-task | add_node | fulfill | success | True | True | False | False | 2 | 2 | 972 | 2691 | - | - |
| update-code-prompt | update_config | fulfill | success | True | True | False | False | 2 | 2 | 1513 | 2669 | - | - |
| update-review-retry | update_config | fulfill | success | True | True | False | False | 2 | 2 | 1184 | 2774 | - | - |
| insert-art-before-code | insert_between | fulfill | success | True | True | False | False | 2 | 2 | 1664 | 2960 | - | - |
| insert-code-before-review | insert_between | fulfill | success | True | True | False | False | 2 | 2 | 1849 | 3084 | - | - |
| insert-requirement-after-task | insert_between | fulfill | success | True | True | False | False | 3 | 3 | 3128 | 7850 | - | - |
| delete-review | delete | fulfill | success | True | True | False | False | 2 | 2 | 1035 | 2847 | - | - |
| disconnect-code-review | delete | fulfill | success | True | True | False | False | 1 | 1 | 422 | 1272 | - | - |
| ambiguous-better | ambiguous | reject | rejected | False | False | True | False | 1 | 1 | 953 | 1318 | AgentRefusal | 指令“让这个流程更好一点”过于模糊：没有说明期望改进的维度（如可靠性、可观测性、性能、审查覆盖等），也未指定可接受的具体变更。为避免擅自改变流程语义，不执行任何操作。可补充例如“为代码与审查节点增加重试”“在审查后加入性能优化节点并连接代码输出”等明确要求。 |
| ambiguous-add-something | ambiguous | reject | rejected | False | False | True | False | 1 | 1 | 410 | 1266 | AgentRefusal | 指令“在代码后面加个东西”中的“东西”未明确具体节点类型或配置，无法安全执行。 |
| ambiguous-reorder | ambiguous | reject | rejected | False | False | True | False | 1 | 1 | 756 | 1302 | AgentRefusal | 指令“调整一下顺序”未指明要调整哪些节点及目标顺序，无法确定具体要新增、删除或改连哪些边，因此不执行任何操作。请说明期望的节点执行顺序（例如“让美术在代码之后”或“把 review 移到 code 之前”）。 |
| illegal-unknown-type | illegal | reject | rejected | False | False | True | False | 1 | 1 | 416 | 1260 | AgentRefusal | 节点类型 agent.unknown 不在可用节点类型列表中，无法安全创建该节点。 |
| illegal-port | illegal | reject | rejected | False | False | True | False | 1 | 1 | 901 | 1294 | AgentRefusal | 无法执行：任务输入（task.text）输出类型为 text，而代码节点的 asset_manifest 输入类型为 json，类型不匹配；且该输入已由美术节点 via e4 连接。未创建连接。 |
| illegal-cycle | illegal | reject | rejected | False | False | True | False | 2 | 2 | 1124 | 2639 | AgentRefusal | 无法执行：把美术的 asset_manifest 连回美术的 spec 会形成自环（art.asset_manifest → art.spec），违反无环约束，因此未做任何改动。 |
| illegal-locked | illegal | reject | rejected | False | False | True | False | 1 | 1 | 1069 | 1258 | AgentRefusal | 节点 code 已锁定，禁止删除；无法执行删除代码节点的操作。 |
| illegal-bad-ref | illegal | reject | rejected | False | False | True | False | 1 | 1 | 613 | 1261 | AgentRefusal | 图中不存在 id 为 ghost 的节点，无法删除；未执行任何操作。 |

## B. 执行恢复评测

| 指标 | 数值 |
|---|---|
| 场景数 | 1 |
| 恢复成功率 | 100.0% |
| 恢复后重复执行的上游节点数 | 0 |
| 重复节点明细 | - |
| 失败原因 | - |

## 说明

- Agent 与执行恢复使用独立分母。
- 模糊指令没有专用歧义错误码；拒绝正确只证明 planner 拒绝了业务操作，不证明澄清能力。
- Tokens 只统计成功响应中可观测的消耗；失败请求可能产生未计入的消耗。
- `live` 模式需要真实 provider 凭据；未配置时不应伪造数字。
