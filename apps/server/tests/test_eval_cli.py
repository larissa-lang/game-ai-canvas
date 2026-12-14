from pathlib import Path

from app.eval import cli


def _forbid_live(settings):
    raise AssertionError("live LLM must not be called")


def test_live_without_allow_live_writes_not_run(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(cli, "build_llm_client", _forbid_live)
    output = tmp_path / "live.md"
    cli.main(["--mode", "live", "--output", str(output)])
    text = Path(output).read_text(encoding="utf-8")
    assert "NOT RUN" in text
    assert "未传 --allow-live" in text


def test_live_without_credentials_writes_not_run(tmp_path, monkeypatch) -> None:
    for key in cli.LIVE_ENV_KEYS:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(cli, "build_llm_client", _forbid_live)
    output = tmp_path / "live.md"
    cli.main(
        ["--mode", "live", "--allow-live", "--output", str(output)]
    )
    text = Path(output).read_text(encoding="utf-8")
    assert "NOT RUN" in text
    assert "未检测到 provider 凭据" in text


def test_live_credentials_accept_deepseek(monkeypatch) -> None:
    for key in cli.LIVE_ENV_KEYS:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-test")
    assert cli._has_live_credentials() is True
