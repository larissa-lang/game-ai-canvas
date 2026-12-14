import json

from app.llm.base import LLMClient, LLMError, LLMRequest, LLMResult

MOCK_IMAGE = (
    "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='320' height='180'%3E"
    "%3Crect width='320' height='180' fill='%232563eb'/%3E"
    "%3Ctext x='160' y='95' fill='white' text-anchor='middle'%3EGame Art%3C/text%3E%3C/svg%3E"
)

MOCK_TEXT = {
    "requirement": '{"title":"制作游戏角色","features":["角色移动","攻击","生命值"]}',
    "art": (
        '{"image":"' + MOCK_IMAGE + '",'
        '"asset_manifest":{"sprites":["hero_idle","hero_attack"],"palette":["#2563eb","#f59e0b"]}}'
    ),
    "code": "def update_health(hp: int, damage: int) -> int:\n    return max(0, hp - damage)\n",
    "review": '{"passed":true,"reasons":[]}',
    "perf": '{"suggestions":["缓存 sprite 资源","合并状态更新循环"],"profiler":{"fps":58}}',
}


GRAPH_MARKER = "GRAPH_JSON:"


def _graph_from_prompt(prompt: str) -> dict:
    index = prompt.find(GRAPH_MARKER)
    if index == -1:
        return {}
    raw = prompt[index + len(GRAPH_MARKER):].strip()
    try:
        value, _ = json.JSONDecoder().raw_decode(raw)
    except json.JSONDecodeError:
        return {}
    return value if isinstance(value, dict) else {}


def _mock_agent_text(prompt: str) -> str:
    graph = _graph_from_prompt(prompt)
    nodes = [
        item
        for item in graph.get("nodes", [])
        if isinstance(item, dict) and isinstance(item.get("id"), str)
    ]
    existing = {item["id"] for item in nodes}
    index = 1
    while f"perf-{index}" in existing:
        index += 1
    perf_id = f"perf-{index}"
    code = next(
        (item for item in nodes if item.get("type") == "agent.code"),
        None,
    )
    position = {"x": 640, "y": 80}
    if code and isinstance(code.get("position"), dict):
        position = {
            "x": float(code["position"].get("x", 0)) + 300,
            "y": float(code["position"].get("y", 0)),
        }
    ops = [
        {
            "op": "add_node",
            "id": perf_id,
            "nodeType": "agent.perf",
            "position": position,
        }
    ]
    if code:
        ops.append(
            {
                "op": "connect",
                "source": code["id"],
                "sourcePort": "code",
                "target": perf_id,
                "targetPort": "code",
            }
        )
    return json.dumps(
        {"message": "已添加性能 Agent", "ops": ops},
        ensure_ascii=False,
    )


class MockLLMClient(LLMClient):
    async def complete(self, request: LLMRequest) -> LLMResult:
        if request.purpose in {"agent", "agent_repair"}:
            return LLMResult(
                text=_mock_agent_text(request.prompt),
                tokens=42,
                cost=0.0,
            )
        text = MOCK_TEXT.get(request.purpose)
        if text is None:
            raise LLMError(f"no mock response for purpose: {request.purpose}")
        return LLMResult(text=text, tokens=42, cost=0.0)
