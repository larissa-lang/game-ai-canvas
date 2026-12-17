import json

from pydantic import ValidationError
from sqlalchemy.engine import Engine
from sqlmodel import Session

from app.agent.apply import OpError, OpValidationError, apply_ops
from app.agent.ops import AGENT_OPS_ADAPTER, AgentRequest, AgentResponse
from app.llm.base import LLMClient, LLMRequest
from app.models import WFEdge, WFNode, WorkflowRecord
from app.registry.specs import list_specs
from app.services.runs import WorkflowNotFound

GRAPH_MARKER = "GRAPH_JSON:"

MAX_VERSION_ATTEMPTS = 2


class WorkflowVersionConflict(Exception):
    pass


class AgentPlanFailed(Exception):
    def __init__(self, errors: list[OpError | str]):
        super().__init__("agent could not produce valid ops")
        self.errors = errors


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


def _parse_payload(text: str) -> tuple[str, list]:
    try:
        payload = json.loads(_strip_code_fence(text))
    except json.JSONDecodeError as exc:
        raise ValueError(f"输出不是合法 JSON: {exc.msg}") from exc
    if not isinstance(payload, dict):
        raise ValueError("输出必须是 JSON 对象")
    message = payload.get("message")
    ops = payload.get("ops")
    if not isinstance(message, str) or not isinstance(ops, list):
        raise ValueError("输出必须包含字符串 message 与数组 ops")
    try:
        validated = AGENT_OPS_ADAPTER.validate_python(ops)
    except ValidationError as exc:
        raise ValueError(f"ops 结构不合法: {exc.errors()}") from exc
    return message, validated


def _build_prompt(
    message: str,
    version: int,
    locked_node_ids: list[str],
    nodes: list[WFNode],
    edges: list[WFEdge],
) -> str:
    types = [
        {
            "type": spec.type,
            "title": spec.title,
            "inputs": [port.model_dump(by_alias=True) for port in spec.inputs],
            "outputs": [
                port.model_dump(by_alias=True) for port in spec.outputs
            ],
            "defaultConfig": spec.default_config,
        }
        for spec in list_specs()
    ]
    graph = {
        "version": version,
        "nodes": [node.model_dump(by_alias=True) for node in nodes],
        "edges": [edge.model_dump(by_alias=True) for edge in edges],
    }
    return (
        "你是游戏 AI 画布 Agent。根据用户指令返回图操作。\n"
        "只允许以下 op：add_node、remove_node、connect、disconnect、update_config。\n"
        "add_node 如果后续会被 connect 引用，必须显式提供 id。\n"
        "锁定节点禁止 remove/update/disconnect 既有连线，但允许新增 connect。\n"
        "如果用户指令非法、模糊、缺少必要信息或无法安全执行，请返回 ops: []，"
        "并在 message 中说明原因；不要擅自替换成其他操作。\n"
        "只返回严格 JSON：{\"message\": string, \"ops\": [...]}，不要代码块。\n"
        f"用户指令：{message}\n"
        f"锁定节点：{locked_node_ids}\n"
        f"可用节点类型：{json.dumps(types, ensure_ascii=False)}\n"
        f"{GRAPH_MARKER}{json.dumps(graph, ensure_ascii=False)}"
    )


class AgentPlanner:
    def __init__(self, engine: Engine, llm_client: LLMClient):
        self._engine = engine
        self._llm = llm_client

    async def _generate(
        self,
        nodes: list[WFNode],
        edges: list[WFEdge],
        request: AgentRequest,
        version: int,
    ) -> AgentResponse:
        prompt = _build_prompt(
            request.message,
            version,
            request.locked_node_ids,
            nodes,
            edges,
        )
        tokens = 0
        cost = 0.0
        last_errors: list[OpError | str] = []

        for attempt in range(3):
            result = await self._llm.complete(
                LLMRequest(
                    purpose="agent" if attempt == 0 else "agent_repair",
                    prompt=prompt,
                    model=request.model,
                )
            )
            tokens += result.tokens
            cost += result.cost
            try:
                message, ops = _parse_payload(result.text)
                result_nodes, result_edges, applied = apply_ops(
                    nodes,
                    edges,
                    ops,
                    request.locked_node_ids,
                )
                return AgentResponse(
                    message=message,
                    ops=applied,
                    nodes=result_nodes,
                    edges=result_edges,
                    attempts=attempt + 1,
                    version=version,
                    tokens=tokens,
                    cost=cost,
                )
            except (ValueError, OpValidationError) as exc:
                if isinstance(exc, OpValidationError):
                    last_errors = list(exc.errors)
                    detail = "; ".join(
                        f"{error.code}: {error.message}"
                        for error in exc.errors
                    )
                else:
                    last_errors = [str(exc)]
                    detail = str(exc)
                prompt = (
                    f"{prompt}\n\n上一次提交失败：{detail}\n"
                    "请修复后只返回完整 JSON。"
                )

        raise AgentPlanFailed(last_errors)

    async def run(
        self,
        workflow_id: str,
        request: AgentRequest,
    ) -> AgentResponse:
        expected_version = request.version
        total_attempts = 0
        total_tokens = 0
        total_cost = 0.0

        for _ in range(MAX_VERSION_ATTEMPTS):
            with Session(self._engine) as session:
                workflow = session.get(WorkflowRecord, workflow_id)
                if workflow is None:
                    raise WorkflowNotFound()
                if workflow.version != expected_version:
                    # 请求基于旧版本，直接让前端刷新后重新提交。
                    raise WorkflowVersionConflict()
                graph = workflow.graph or {}
                nodes = [
                    WFNode.model_validate(item)
                    for item in graph.get("nodes", [])
                ]
                edges = [
                    WFEdge.model_validate(item)
                    for item in graph.get("edges", [])
                ]

            generated = await self._generate(
                nodes,
                edges,
                request,
                expected_version,
            )
            total_attempts += generated.attempts
            total_tokens += generated.tokens
            total_cost += generated.cost

            # LLM 期间版本可能被其他请求推进；只在版本未变时返回结果。
            with Session(self._engine) as session:
                latest = session.get(WorkflowRecord, workflow_id)
            if latest is None:
                raise WorkflowNotFound()
            if latest.version == expected_version:
                return generated.model_copy(
                    update={
                        "version": expected_version,
                        "attempts": total_attempts,
                        "tokens": total_tokens,
                        "cost": total_cost,
                    }
                )
            # 基于最新 graph 重新生成；次数有界，超过后返回冲突。
            expected_version = latest.version

        raise WorkflowVersionConflict()
