"""多 turn 会话与长期记忆 API 示例；记忆检索结果需由调用方显式使用。"""

from __future__ import annotations

import argparse
import json

from dotenv import load_dotenv

from agent.agent import Agent
from core.types import Message, Response, ToolCall
from memory.session import InMemoryStore
from protocols.fake import FakeLLM
from tools.builtin.weather import weather_tool
from tools.registry import ToolRegistry


def main() -> int:
    """运行带工具的 Agent turn，并单独展示长期记忆 API 的读写。"""
    load_dotenv()
    parser = argparse.ArgumentParser()
    parser.add_argument("--fake", action="store_true")
    parser.add_argument("--stream", action="store_true")
    args = parser.parse_args()
    registry = ToolRegistry()
    registry.register(weather_tool)
    # 这里只演示 Memory API；示例未把检索结果注入 Agent。
    memory = InMemoryStore()
    memory.remember("user", "demo", "city", "杭州")
    llm = FakeLLM(
        [
            Response(
                Message("assistant", ""),
                (ToolCall("weather", '{"query":"杭州天气怎么样？"}', "c1"),),
            ),
            Response(Message("assistant", "杭州今天晴，22°C。")),
        ]
    )
    agent = Agent("demo", llm, registry)
    result = agent.send("杭州天气怎么样？", stream=args.stream)
    print(
        json.dumps(
            {
                "answer": result.message.content,
                "steps": result.steps,
                "memory": memory.search("user", "demo", "杭州")[0].content,
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
