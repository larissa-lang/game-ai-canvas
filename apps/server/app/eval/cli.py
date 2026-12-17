import argparse
import os
from pathlib import Path

from app.config import Settings
from app.eval.execution import run_execution_eval
from app.eval.metrics import compute_agent_metrics
from app.eval.report import render_not_run_report, render_report
from app.eval.runner import load_cases, run_agent_case
from app.llm.factory import build_llm_client
from app.llm.mock import MockLLMClient

ROOT = Path(__file__).resolve().parents[4]
LIVE_ENV_KEYS = (
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "GEMINI_API_KEY",
    "LITELLM_API_KEY",
    "DEEPSEEK_API_KEY",
)


def _has_live_credentials() -> bool:
    return any(os.getenv(key) for key in LIVE_ENV_KEYS)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["mock", "live"], default="mock")
    parser.add_argument("--allow-live", action="store_true")
    parser.add_argument("--cases", default=str(ROOT / "eval/cases.jsonl"))
    parser.add_argument("--output")
    args = parser.parse_args(argv)

    output = Path(
        args.output
        or (
            ROOT / "docs/eval-report.md"
            if args.mode == "mock"
            else ROOT / "docs/eval-report-live.md"
        )
    )

    if args.mode == "live":
        if not args.allow_live:
            report = render_not_run_report(
                "live", "未传 --allow-live，拒绝执行真实调用"
            )
            output.write_text(report, encoding="utf-8")
            print(report)
            return
        if not _has_live_credentials():
            report = render_not_run_report(
                "live", "未检测到 provider 凭据，未执行 live 评测"
            )
            output.write_text(report, encoding="utf-8")
            print(report)
            return
        live_settings = Settings(llm_mode="live")
        llm = build_llm_client(live_settings)
        model_label = live_settings.llm_default_model
    else:
        llm = MockLLMClient()
        model_label = "mock-model"

    cases = load_cases(Path(args.cases))
    results = [run_agent_case(case, llm) for case in cases]
    agent_metrics = compute_agent_metrics(results)
    execution = run_execution_eval()
    report = render_report(
        args.mode,
        agent_metrics,
        execution,
        results,
        model=model_label,
    )
    output.write_text(report, encoding="utf-8")
    print(report)
