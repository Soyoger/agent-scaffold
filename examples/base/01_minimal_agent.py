"""最小 Agent 示例：一次用户输入、一次模型回复和一次会话结束。"""

from __future__ import annotations

from common import build_text_wiring
from dotenv import load_dotenv

from core.types import Message, Response, ToolCall, TurnResult, Usage
from protocols.fake import FakeLLM
from tools.builtin.weather import weather_tool
from tools.pipeline import ToolPipeline
from tools.registry import ToolRegistry


def main() -> None:
    """手动编排一次天气工具调用，展示模型、工具和会话日志的关系。"""
    load_dotenv()
    wiring = build_text_wiring()
    wiring.llm = FakeLLM(
        [
            Response(
                Message("assistant", ""),
                (ToolCall("weather", '{"query":"杭州天气怎么样？"}', "call-1"),),
                Usage(3, 2),
            ),
            Response(Message("assistant", "杭州今天晴，22°C。"), usage=Usage(5, 4)),
        ]
    )
    registry = ToolRegistry()
    registry.register(weather_tool)
    pipeline = ToolPipeline(registry)

    wiring.log.append("user/message", {"message": {"role": "user", "content": "杭州天气如何？"}})
    wiring.log.append("turn/start", {"turn": 1})
    first = wiring.llm.chat(wiring.log.history())
    wiring.log.append(
        "model/response",
        {"message": {"role": "assistant", "content": first.message.content}},
    )
    for call in first.tool_calls:
        wiring.log.append(
            "tool/call",
            {"call": {"name": call.name, "args": call.args, "call_id": call.call_id}},
        )
        record = pipeline.execute(call, wiring.log)
        result = record.result
        wiring.log.append(
            "tool/result",
            {
                "result": {
                    "call_id": result.call_id,
                    "name": result.name,
                    "is_error": result.is_error,
                    "content": result.content,
                }
            },
        )
    final = wiring.llm.chat(wiring.log.history())
    wiring.log.append(
        "model/response",
        {"message": {"role": "assistant", "content": final.message.content}},
    )
    wiring.log.append("step/end", {"reason": "completed"})
    wiring.log.append("turn/end", {"reason": "completed"})
    result = TurnResult(
        wiring.log.session_id,
        final.message,
        "completed",
        Usage(
            first.usage.input_tokens + final.usage.input_tokens,
            first.usage.output_tokens + final.usage.output_tokens,
        ),
        2,
    )
    print(result.message.content)


if __name__ == "__main__":
    main()
