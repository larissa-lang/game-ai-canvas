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


class MockLLMClient(LLMClient):
    async def complete(self, request: LLMRequest) -> LLMResult:
        text = MOCK_TEXT.get(request.purpose)
        if text is None:
            raise LLMError(f"no mock response for purpose: {request.purpose}")
        return LLMResult(text=text, tokens=42, cost=0.0)
