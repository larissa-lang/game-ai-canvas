from app.llm.base import LLMClient, LLMError, LLMRequest, LLMResult


class LiveLLMClient(LLMClient):
    def __init__(self, default_model: str):
        self._default_model = default_model

    async def complete(self, request: LLMRequest) -> LLMResult:
        import litellm

        model = request.model
        if model in {"", "mock-model"}:
            model = self._default_model
        try:
            response = await litellm.acompletion(
                model=model,
                messages=[{"role": "user", "content": request.prompt}],
            )
            text = response.choices[0].message.content or ""
            usage = getattr(response, "usage", None)
            tokens = int(getattr(usage, "total_tokens", 0) or 0)
            try:
                cost = float(
                    litellm.completion_cost(completion_response=response)
                )
            except Exception:
                cost = 0.0
            return LLMResult(text=text, tokens=tokens, cost=cost)
        except Exception as exc:
            raise LLMError(f"live LLM call failed: {exc}") from exc
