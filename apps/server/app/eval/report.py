from app.eval.execution import ExecutionMetrics
from app.eval.metrics import AgentMetrics, CaseResult


def _pct(value: float) -> str:
    return f"{value * 100:.1f}%"


def _cell(value: str | None) -> str:
    return (
        str(value)
        .replace("\r", " ")
        .replace("\n", "<br>")
        .replace("|", "\\|")
    )


def render_report(
    mode: str,
    agent: AgentMetrics,
    execution: ExecutionMetrics,
    results: list[CaseResult],
    model: str = "unknown",
) -> str:
    lines = [
        "# 评测报告",
        "",
        f"- 模式：`{mode}`",
        f"- 模型：`{model}`",
        f"- 用例总数：{agent.total_cases}（合法 {agent.legal_cases}，应拒绝 {agent.reject_cases}）",
        "",
    ]
    if mode == "mock":
        lines.append(
            "> mock 模式采用固定响应，仅用于验证评测流程、指标计算和报告生成。结果达成率不代表真实模型的任务能力。"
        )
    else:
        lines.append(
            "> live 模式依赖真实 provider；若未配置凭据，失败会记录在用例明细中。"
        )
    lines.extend(
        [
            "",
            "## A. 画布 Agent 评测",
            "",
            "| 指标 | 数值 |",
            "|---|---|",
            f"| 最终操作合法率 | {_pct(agent.operation_legality)} |",
            f"| 一次通过率 | {_pct(agent.first_pass)} |",
            f"| 结果达成率 | {_pct(agent.goal_completion)} |",
            f"| 指令处理正确率 | {_pct(agent.instruction_handling)} |",
            f"| 拒绝正确率 | {_pct(agent.correct_rejection)} |",
            f"| 意外成功数 | {agent.unexpected_successes} |",
            f"| 平均修复次数（成功合法用例） | {agent.avg_repairs:.2f} |",
            f"| 平均 LLM 调用次数 | {agent.avg_llm_calls:.2f} |",
            f"| 平均耗时 | {agent.avg_duration_ms:.1f} ms |",
            f"| 平均每条用例 Tokens | {agent.avg_tokens:.1f} |",
            "",
            "### 用例明细",
            "",
            "| id | 类别 | 期望 | 结果 | 合法 ops | 达成 | 正确拒绝 | 意外成功 | attempts | LLM 调用 | ms | tokens | 模型说明 | 错误类型 | 错误信息 |",
            "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|",
        ]
    )
    for item in results:
        lines.append(
            f"| {item.id} | {item.category} | {item.expect_kind} | "
            f"{item.outcome} | {item.valid_ops} | {item.fulfilled} | "
            f"{item.correct_rejection} | {item.unexpected_success} | "
            f"{item.attempts if item.attempts is not None else '-'} | "
            f"{item.llm_calls} | {item.duration_ms} | {item.tokens} | "
            f"{_cell(item.response_message) if item.response_message else '-'} | "
            f"{_cell(item.error_type) if item.error_type else '-'} | "
            f"{_cell(item.error_message) if item.error_message else '-'} |"
        )
    repeated = ", ".join(
        f"{node}={count}"
        for node, count in execution.repeated_node_counts.items()
        if count > 0
    )
    lines.extend(
        [
            "",
            "## B. 执行恢复评测",
            "",
            "| 指标 | 数值 |",
            "|---|---|",
            f"| 场景数 | {execution.scenarios} |",
            f"| 恢复成功率 | {_pct(execution.recovery_success_rate)} |",
            f"| 恢复后重复执行的上游节点数 | {execution.repeated_upstream_nodes} |",
            f"| 重复节点明细 | {repeated or '-'} |",
            f"| 失败原因 | {execution.failure_reason or '-'} |",
            "",
            "## 说明",
            "",
            "- Agent 与执行恢复使用独立分母。",
            "- 模糊指令没有专用歧义错误码；拒绝正确只证明 planner 拒绝了业务操作，不证明澄清能力。",
            "- Tokens 只统计成功响应中可观测的消耗；失败请求可能产生未计入的消耗。",
            "- `live` 模式需要真实 provider 凭据；未配置时不应伪造数字。",
        ]
    )
    return "\n".join(lines) + "\n"


def render_not_run_report(mode: str, reason: str) -> str:
    return (
        "# 评测报告\n\n"
        f"- 模式：`{mode}`\n"
        "- 状态：**NOT RUN**\n"
        f"- 原因：{reason}\n\n"
        "未执行评测，不填写任何指标数值。\n"
    )
