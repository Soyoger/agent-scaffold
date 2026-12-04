"""DeepSeek 流式 Agent 示例，使用真实接口与高德天气工具。"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from dotenv import load_dotenv

from agent.agent import Agent
from protocols.client import OpenAIClient
from tools.builtin.weather import weather_tool
from tools.registry import ToolRegistry

DEFAULT_MODEL = "deepseek-flash"
DEFAULT_BASE_URL = "https://api.deepseek.com/v1"
DEFAULT_PROMPT = "杭州天气怎么样？"


@dataclass(frozen=True)
class DeepSeekSettings:
    """DeepSeek 连接与请求配置，API 密钥不进入对象表示。"""

    api_key: str = field(repr=False)
    model: str
    base_url: str
    prompt: str


def _env(name: str, environ: Mapping[str, str]) -> str | None:
    """读取并修剪环境变量，将缺失或空字符串统一视为未配置。"""
    return environ.get(name, "").strip() or None


def resolve_settings(
    *,
    model: str | None = None,
    base_url: str | None = None,
    prompt: str = DEFAULT_PROMPT,
    environ: Mapping[str, str] | None = None,
) -> DeepSeekSettings:
    """合并环境变量和命令行覆盖项，并校验模型凭证存在。"""
    source = os.environ if environ is None else environ
    api_key = _env("DEEPSEEK_API_KEY", source)
    if api_key is None:
        raise ValueError("DEEPSEEK_API_KEY is required; set it in the environment or .env")
    return DeepSeekSettings(
        api_key=api_key,
        model=model or _env("DEEPSEEK_MODEL", source) or DEFAULT_MODEL,
        base_url=base_url or _env("DEEPSEEK_BASE_URL", source) or DEFAULT_BASE_URL,
        prompt=prompt,
    )


def build_agent(settings: DeepSeekSettings) -> Agent:
    """构造 DeepSeek Agent；实际是否流式由 send 的 stream 参数决定。"""
    client = OpenAIClient(
        settings.model,
        api_key=settings.api_key,
        base_url=settings.base_url,
    )
    registry = ToolRegistry()
    registry.register(weather_tool)
    return Agent("deepseek-demo", client, registry)


def print_tool_errors(agent: Agent) -> None:
    """将本轮所有失败的工具结果输出到标准错误，便于诊断。"""
    for event in agent.log.events():
        if event.type != "tool/result":
            continue
        result = json.loads(event.payload)["result"]
        if result["is_error"]:
            print(
                f"tool error: {result['name']} call_id={result['call_id']}",
                file=sys.stderr,
            )
            print(result["content"], file=sys.stderr)


def main(argv: Sequence[str] | None = None) -> int:
    """解析参数、构造 Agent、通过流式路径执行请求并报告结束原因。"""
    load_dotenv()
    parser = argparse.ArgumentParser(description="Run an Agent with the DeepSeek API")
    parser.add_argument("prompt", nargs="?", default=DEFAULT_PROMPT)
    parser.add_argument("--model", help="model name; overrides DEEPSEEK_MODEL")
    parser.add_argument("--base-url", help="API base URL; overrides DEEPSEEK_BASE_URL")
    parser.add_argument(
        "--stream",
        default=True,
        action="store_true",
        help="use the streaming client path",
    )
    args = parser.parse_args(argv)
    try:
        settings = resolve_settings(
            model=args.model,
            base_url=args.base_url,
            prompt=args.prompt,
        )
        agent = build_agent(settings)
    except ValueError as exc:
        parser.error(str(exc))
    except Exception as exc:
        print(f"DeepSeek client setup failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1

    result = agent.send(settings.prompt, stream=args.stream)
    print_tool_errors(agent)
    print(result.message.content)
    print(
        f"model={settings.model} reason={result.end_reason} steps={result.steps}",
        file=sys.stderr,
    )
    return 0 if result.end_reason == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
