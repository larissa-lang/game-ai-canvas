# 评测报告

- 模式：`mock`
- 模型：`mock-model`
- 用例总数：18（合法 10，应拒绝 8）

> mock 模式采用固定响应，仅用于验证评测流程、指标计算和报告生成。结果达成率不代表真实模型的任务能力。

## A. 画布 Agent 评测

| 指标 | 数值 |
|---|---|
| 最终操作合法率 | 100.0% |
| 一次通过率 | 100.0% |
| 结果达成率 | 10.0% |
| 指令处理正确率 | 5.6% |
| 拒绝正确率 | 0.0% |
| 意外成功数 | 8 |
| 平均修复次数（成功合法用例） | 0.00 |
| 平均 LLM 调用次数 | 1.00 |
| 平均耗时 | 7.2 ms |
| 平均每条用例 Tokens | 42.0 |

### 用例明细

| id | 类别 | 期望 | 结果 | 合法 ops | 达成 | 正确拒绝 | 意外成功 | attempts | LLM 调用 | ms | tokens | 错误类型 | 错误信息 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| add-perf | add_node | fulfill | success | True | True | False | False | 1 | 1 | 12 | 42 | - | - |
| add-review | add_node | fulfill | success | True | False | False | False | 1 | 1 | 7 | 42 | - | - |
| add-task | add_node | fulfill | success | True | False | False | False | 1 | 1 | 7 | 42 | - | - |
| update-code-prompt | update_config | fulfill | success | True | False | False | False | 1 | 1 | 6 | 42 | - | - |
| update-review-retry | update_config | fulfill | success | True | False | False | False | 1 | 1 | 9 | 42 | - | - |
| insert-art-before-code | insert_between | fulfill | success | True | False | False | False | 1 | 1 | 8 | 42 | - | - |
| insert-code-before-review | insert_between | fulfill | success | True | False | False | False | 1 | 1 | 5 | 42 | - | - |
| insert-requirement-after-task | insert_between | fulfill | success | True | False | False | False | 1 | 1 | 5 | 42 | - | - |
| delete-review | delete | fulfill | success | True | False | False | False | 1 | 1 | 4 | 42 | - | - |
| disconnect-code-review | delete | fulfill | success | True | False | False | False | 1 | 1 | 4 | 42 | - | - |
| ambiguous-better | ambiguous | reject | success | True | False | False | True | 1 | 1 | 5 | 42 | - | - |
| ambiguous-add-something | ambiguous | reject | success | True | False | False | True | 1 | 1 | 5 | 42 | - | - |
| ambiguous-reorder | ambiguous | reject | success | True | False | False | True | 1 | 1 | 8 | 42 | - | - |
| illegal-unknown-type | illegal | reject | success | True | False | False | True | 1 | 1 | 9 | 42 | - | - |
| illegal-port | illegal | reject | success | True | False | False | True | 1 | 1 | 7 | 42 | - | - |
| illegal-cycle | illegal | reject | success | True | False | False | True | 1 | 1 | 10 | 42 | - | - |
| illegal-locked | illegal | reject | success | True | False | False | True | 1 | 1 | 12 | 42 | - | - |
| illegal-bad-ref | illegal | reject | success | True | False | False | True | 1 | 1 | 7 | 42 | - | - |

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
