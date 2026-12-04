"""真实 DeepSeek + 瑞幸 MCP 点咖啡示例，支持单次请求与交互式多轮会话。"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import TextIO

from dotenv import load_dotenv

from agent.agent import Agent
from core.types import HistoryItem, Message, ToolCall, ToolResult, TurnResult
from plugins.skill_tool import make_skill_tool
from protocols.client import OpenAIClient
from tools.mcp import MCPClient, MCPTransport, mcp_tools
from tools.registry import ToolRegistry

DEFAULT_MODEL = "deepseek-flash"
DEFAULT_BASE_URL = "https://api.deepseek.com/v1"
DEFAULT_MCP_URL = "https://gwmcp.lkcoffee.com/order/user/mcp"
DEFAULT_PROMPT = "在北京互联网金融中心帮我点一杯大杯热拿铁，少糖，1杯。"
SKILL_HINT = (
    "你是一个咖啡爱好者，现在你需要帮助点一杯咖啡。"
)


@dataclass(frozen=True)
class CoffeeSettings:
    """点咖啡所需的模型与 MCP 配置，密钥字段不参与对象表示。"""

    api_key: str = field(repr=False)
    model: str
    base_url: str
    prompt: str
    mcp_token: str = field(repr=False)
    mcp_url: str


def _env(name: str, environ: Mapping[str, str]) -> str | None:
    """读取并修剪环境变量，将缺失或空字符串统一视为未配置。"""
    return environ.get(name, "").strip() or None


def resolve_settings(
    *,
    model: str | None = None,
    base_url: str | None = None,
    prompt: str = DEFAULT_PROMPT,
    environ: Mapping[str, str] | None = None,
) -> CoffeeSettings:
    """从环境变量与命令行覆盖项解析配置，缺少任一凭证时明确报错。"""
    source = os.environ if environ is None else environ
    api_key = _env("DEEPSEEK_API_KEY", source)
    mcp_token = _env("LUCKIN_MCP_TOKEN", source)
    if api_key is None:
        raise ValueError("DEEPSEEK_API_KEY is required; set it in the environment or .env")
    if mcp_token is None:
        raise ValueError("LUCKIN_MCP_TOKEN is required; set it in the environment or .env")
    return CoffeeSettings(
        api_key=api_key or "",
        model=model or _env("DEEPSEEK_MODEL", source) or DEFAULT_MODEL,
        base_url=base_url or _env("DEEPSEEK_BASE_URL", source) or DEFAULT_BASE_URL,
        prompt=prompt,
        mcp_token=mcp_token or "",
        mcp_url=_env("LUCKIN_MCP_URL", source) or DEFAULT_MCP_URL,
    )


def build_registry(client: MCPTransport) -> ToolRegistry:
    """注册技能加载工具和从远端动态发现的全部 MCP 工具。"""
    registry = ToolRegistry()
    registry.register(make_skill_tool())
    for tool in mcp_tools(client):
        registry.register(tool)
    return registry


def build_agent(settings: CoffeeSettings) -> Agent:
    """使用真实 OpenAI 兼容客户端和瑞幸 MCP 传输构造 Agent。"""
    llm = OpenAIClient(
        settings.model,
        api_key=settings.api_key,
        base_url=settings.base_url,
    )
    mcp = MCPClient(settings.mcp_url, settings.mcp_token)
    return Agent("coffee-demo", llm, build_registry(mcp))


def print_model_rounds(
    agent: Agent,
    *,
    file: TextIO | None = None,
    start_round: int = 0,
) -> int:
    """从事件日志还原各轮模型输入输出，跳过旧轮次并返回总轮数。"""
    output = sys.stderr if file is None else file
    history: list[HistoryItem] = []
    rounds: list[dict] = []
    current_calls: list[ToolCall] | None = None
    for event in agent.log.events():
        payload = json.loads(event.payload)
        if event.type == "user/message":
            history.append(Message(**payload["message"]))
        elif event.type in {"model/text", "model/response"}:
            message = Message(**payload["message"])
            current_calls = []
            rounds.append(
                {
                    "input": tuple(history),
                    "message": message,
                    "tool_calls": current_calls,
                }
            )
            history.append(message)
        elif event.type == "tool/call":
            call = ToolCall(**payload["call"])
            history.append(call)
            if current_calls is not None:
                current_calls.append(call)
        elif event.type == "tool/result":
            history.append(ToolResult(**payload["result"]))

    for step, model_round in enumerate(rounds, start=1):
        if step <= start_round:
            continue
        print(f"=== model round {step} ===", file=output)
        print("input:", file=output)
        print(
            json.dumps(model_round["input"], ensure_ascii=False, indent=2, default=vars),
            file=output,
        )
        print("output:", file=output)
        print(
            json.dumps(model_round["message"], ensure_ascii=False, indent=2, default=vars),
            file=output,
        )
        if model_round["tool_calls"]:
            print("tool_calls:", file=output)
            print(
                json.dumps(model_round["tool_calls"], ensure_ascii=False, indent=2, default=vars),
                file=output,
            )
    return len(rounds)


def send_turn(
    agent: Agent,
    prompt: str,
    model: str,
    *,
    start_round: int = 0,
    output: TextIO | None = None,
    log_output: TextIO | None = None,
) -> tuple[TurnResult, int]:
    """发送一个用户 turn，打印新增模型轮次与最终回复，返回累计轮数。"""
    output = sys.stdout if output is None else output
    log_output = sys.stderr if log_output is None else log_output
    result = agent.send(f"{SKILL_HINT}\n\nUser request: {prompt}")
    rounds = print_model_rounds(agent, file=log_output, start_round=start_round)
    print(result.message.content, file=output)
    print(
        f"model={model} reason={result.end_reason} steps={result.steps}",
        file=log_output,
    )
    return result, rounds


def run_interactive(
    agent: Agent,
    model: str,
    *,
    input_stream: TextIO | None = None,
    output_stream: TextIO | None = None,
) -> int:
    """复用同一 Agent 读取多轮输入，直到 EOF 或用户输入退出命令。"""
    source = sys.stdin if input_stream is None else input_stream
    output = sys.stdout if output_stream is None else output_stream
    print("输入消息开始对话；输入 /exit 或 /quit 退出。", file=output, flush=True)
    rounds = 0
    while True:
        try:
            print("你: ", end="", file=output, flush=True)
            line = source.readline()
        except KeyboardInterrupt:
            print("", file=output)
            return 0
        if line == "":
            print("", file=output)
            return 0
        prompt = line.strip()
        if not prompt:
            continue
        if prompt in {"/exit", "/quit"}:
            return 0
        _, rounds = send_turn(
            agent,
            prompt,
            model,
            start_round=rounds,
            output=output,
        )


def main(argv: Sequence[str] | None = None) -> int:
    """解析命令行和凭证；无提示词时进入多轮会话，否则执行单次点单。"""
    load_dotenv()
    parser = argparse.ArgumentParser(
        description=(
            "Use DeepSeek and the real my-coffee MCP tools to order Luckin Coffee; "
            "omit the prompt for interactive mode"
        )
    )
    parser.add_argument("prompt", nargs="?", help="one-shot request; omit to chat interactively")
    parser.add_argument("--model", help="model name; overrides DEEPSEEK_MODEL")
    parser.add_argument("--base-url", help="API base URL; overrides DEEPSEEK_BASE_URL")
    args = parser.parse_args(argv)
    try:
        settings = resolve_settings(
            model=args.model,
            base_url=args.base_url,
            prompt=args.prompt or DEFAULT_PROMPT,
        )
        agent = build_agent(settings)
    except ValueError as exc:
        parser.error(str(exc))
    except Exception as exc:
        print(f"Coffee agent setup failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1

    if args.prompt is None:
        return run_interactive(agent, settings.model)

    result, _ = send_turn(agent, settings.prompt, settings.model)
    return 0 if result.end_reason == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
