from pathlib import Path

from app.config import Settings
from app.llm.base import LLMClient
from app.llm.live import LiveLLMClient
from app.llm.mock import MockLLMClient
from app.llm.replay import ReplayLLMClient


def build_llm_client(settings: Settings) -> LLMClient:
    mode = settings.llm_mode.lower()
    if mode == "mock":
        return MockLLMClient()
    if mode == "replay":
        path = Path(settings.llm_fixtures_path)
        if not path.is_absolute():
            # 相对 apps/server 解析，避免依赖启动时的工作目录。
            path = Path(__file__).resolve().parents[2] / path
        return ReplayLLMClient(path)
    if mode == "live":
        return LiveLLMClient(settings.llm_default_model)
    raise ValueError(f"unknown LLM_MODE: {settings.llm_mode}")
