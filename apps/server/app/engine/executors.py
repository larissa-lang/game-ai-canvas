import ast
import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from app.llm.base import LLMClient, LLMRequest


class NodeFailed(Exception):
    def __init__(self, message: str, reasons: list[str] | None = None):
        super().__init__(message)
        self.reasons = reasons or []


@dataclass
class NodeContext:
    run_id: str
    node_id: str
    attempt: int
    llm: LLMClient
    log: Callable[[str, str], None]
    tokens: int = 0
    cost: float = 0.0


Executor = Callable[
    [NodeContext, dict[str, Any], dict[str, Any]],
    Awaitable[dict[str, Any]],
]


def _strip_code_fence(text: str) -> str:
    value = text.strip()
    if value.startswith("```"):
        lines = [
            line
            for line in value.splitlines()
            if not line.strip().startswith("```")
        ]
        return "\n".join(lines).strip()
    return value


async def execute_task_input(
    ctx: NodeContext,
    inputs: dict[str, Any],
    config: dict[str, Any],
) -> dict[str, Any]:
    return {"text": str(config.get("text", ""))}


async def execute_requirement(
    ctx: NodeContext,
    inputs: dict[str, Any],
    config: dict[str, Any],
) -> dict[str, Any]:
    prompt = (
        f"{config.get('prompt', '')}\n\n需求：{inputs.get('input', '')}\n"
        "请返回 JSON 对象，包含 title 和 features 数组。"
    )
    result = await ctx.llm.complete(
        LLMRequest(
            purpose="requirement",
            prompt=prompt,
            model=str(config.get("model", "mock-model")),
            tools=tuple(config.get("tools", [])),
        )
    )
    ctx.tokens += result.tokens
    ctx.cost += result.cost
    try:
        spec = json.loads(_strip_code_fence(result.text))
    except Exception as exc:
        raise NodeFailed("需求分析输出不是合法 JSON", [str(exc)]) from exc
    if not isinstance(spec, dict):
        raise NodeFailed("需求分析输出必须是 JSON 对象")
    return {"spec": spec}


async def execute_art(
    ctx: NodeContext,
    inputs: dict[str, Any],
    config: dict[str, Any],
) -> dict[str, Any]:
    prompt = (
        f"{config.get('prompt', '')}\n\n需求：{inputs.get('spec')}\n"
        "请返回 JSON 对象，包含 image 字符串与 asset_manifest 对象。"
    )
    result = await ctx.llm.complete(
        LLMRequest(
            purpose="art",
            prompt=prompt,
            model=str(config.get("model", "mock-model")),
            tools=tuple(config.get("tools", [])),
        )
    )
    ctx.tokens += result.tokens
    ctx.cost += result.cost
    try:
        data = json.loads(_strip_code_fence(result.text))
    except Exception as exc:
        raise NodeFailed("美术输出不是合法 JSON", [str(exc)]) from exc
    if (
        not isinstance(data, dict)
        or not data.get("image")
        or not isinstance(data.get("asset_manifest"), dict)
    ):
        raise NodeFailed("美术输出缺少 image 或 asset_manifest")
    return {
        "image": data["image"],
        "asset_manifest": data["asset_manifest"],
    }


async def execute_code(
    ctx: NodeContext,
    inputs: dict[str, Any],
    config: dict[str, Any],
) -> dict[str, Any]:
    prompt = (
        f"{config.get('prompt', '')}\n\n需求：{inputs.get('spec')}\n"
        f"素材：{inputs.get('asset_manifest')}\n请只返回可运行的 Python 代码。"
    )
    result = await ctx.llm.complete(
        LLMRequest(
            purpose="code",
            prompt=prompt,
            model=str(config.get("model", "mock-model")),
            tools=tuple(config.get("tools", [])),
        )
    )
    ctx.tokens += result.tokens
    ctx.cost += result.cost
    code = _strip_code_fence(result.text)
    if not code:
        raise NodeFailed("代码输出为空")
    return {"code": code}


async def execute_review(
    ctx: NodeContext,
    inputs: dict[str, Any],
    config: dict[str, Any],
) -> dict[str, Any]:
    reasons: list[str] = []
    raw_code = inputs.get("code")
    raw_image = inputs.get("image")
    code = raw_code if isinstance(raw_code, str) else ""
    image = raw_image if isinstance(raw_image, str) else ""
    spec = inputs.get("spec")

    # image 端口在注册表中是可选的：未连接时不检查；连接了但为空才失败。
    if "image" in inputs and not image:
        reasons.append("缺少美术图片")
    if not code:
        reasons.append("代码为空")
    else:
        try:
            ast.parse(code)
        except SyntaxError as exc:
            reasons.append(f"代码语法错误: {exc.msg}")
    if not isinstance(spec, dict) or not spec.get("features"):
        reasons.append("需求缺少 features 清单")

    if reasons:
        raise NodeFailed("Review 未通过", reasons)
    return {"report": {"passed": True, "reasons": []}}


async def execute_perf(
    ctx: NodeContext,
    inputs: dict[str, Any],
    config: dict[str, Any],
) -> dict[str, Any]:
    profiler = inputs.get("profiler") or {}
    prompt = (
        f"{config.get('prompt', '')}\n\n代码：{inputs.get('code', '')}\n"
        f"Profiler：{profiler}\n"
        "请返回 JSON 对象，包含 suggestions 数组。"
    )
    result = await ctx.llm.complete(
        LLMRequest(
            purpose="perf",
            prompt=prompt,
            model=str(config.get("model", "mock-model")),
            tools=tuple(config.get("tools", [])),
        )
    )
    ctx.tokens += result.tokens
    ctx.cost += result.cost
    try:
        data = json.loads(_strip_code_fence(result.text))
    except Exception as exc:
        raise NodeFailed("性能分析输出不是合法 JSON", [str(exc)]) from exc
    if not isinstance(data, dict) or not isinstance(
        data.get("suggestions"), list
    ):
        raise NodeFailed("性能分析输出缺少 suggestions 数组")
    return {"report": data}


EXECUTORS: dict[str, Executor] = {
    "task.input": execute_task_input,
    "agent.requirement": execute_requirement,
    "agent.art": execute_art,
    "agent.code": execute_code,
    "agent.review": execute_review,
    "agent.perf": execute_perf,
}


def get_executor(node_type: str) -> Executor:
    executor = EXECUTORS.get(node_type)
    if executor is None:
        raise NodeFailed(f"没有节点执行器: {node_type}")
    return executor
