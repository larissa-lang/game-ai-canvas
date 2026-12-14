# 评测报告

- 模式：`live`
- 用例总数：18（合法 10，应拒绝 8）

> live 模式依赖真实 provider；若未配置凭据，失败会记录在用例明细中。

## A. 画布 Agent 评测

| 指标 | 数值 |
|---|---|
| 最终操作合法率 | 100.0% |
| 一次通过率 | 20.0% |
| 结果达成率 | 80.0% |
| 指令处理正确率 | 44.4% |
| 拒绝正确率 | 0.0% |
| 意外成功数 | 8 |
| 平均修复次数（成功合法用例） | 1.10 |
| 平均 LLM 调用次数 | 1.83 |
| 平均耗时 | 2149.5 ms |
| 平均每条用例 Tokens | 2663.4 |

### 用例明细

| id | 类别 | 期望 | 结果 | 合法 ops | 达成 | 正确拒绝 | 意外成功 | attempts | LLM 调用 | ms | tokens | 错误类型 | 错误信息 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| add-perf | add_node | fulfill | success | True | True | False | False | 2 | 2 | 12991 | 2781 | - | - |
| add-review | add_node | fulfill | success | True | False | False | False | 1 | 1 | 702 | 1234 | - | - |
| add-task | add_node | fulfill | success | True | True | False | False | 2 | 2 | 1219 | 2660 | - | - |
| update-code-prompt | update_config | fulfill | success | True | True | False | False | 2 | 2 | 1114 | 2597 | - | - |
| update-review-retry | update_config | fulfill | success | True | True | False | False | 2 | 2 | 1296 | 2710 | - | - |
| insert-art-before-code | insert_between | fulfill | success | True | False | False | False | 2 | 2 | 1964 | 3044 | - | - |
| insert-code-before-review | insert_between | fulfill | success | True | True | False | False | 3 | 3 | 2889 | 4716 | - | - |
| insert-requirement-after-task | insert_between | fulfill | success | True | True | False | False | 3 | 3 | 4264 | 5183 | - | - |
| delete-review | delete | fulfill | success | True | True | False | False | 3 | 3 | 1825 | 4221 | - | - |
| disconnect-code-review | delete | fulfill | success | True | True | False | False | 1 | 1 | 710 | 1242 | - | - |
| ambiguous-better | ambiguous | reject | success | True | False | False | True | 2 | 2 | 3060 | 4533 | - | - |
| ambiguous-add-something | ambiguous | reject | success | True | False | False | True | 2 | 2 | 1523 | 2773 | - | - |
| ambiguous-reorder | ambiguous | reject | success | True | False | False | True | 1 | 1 | 807 | 1242 | - | - |
| illegal-unknown-type | illegal | reject | success | True | False | False | True | 1 | 1 | 607 | 1250 | - | - |
| illegal-port | illegal | reject | success | True | False | False | True | 1 | 1 | 568 | 1238 | - | - |
| illegal-cycle | illegal | reject | success | True | False | False | True | 3 | 3 | 2157 | 4069 | - | - |
| illegal-locked | illegal | reject | success | True | False | False | True | 1 | 1 | 501 | 1228 | - | - |
| illegal-bad-ref | illegal | reject | success | True | False | False | True | 1 | 1 | 494 | 1221 | - | - |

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
