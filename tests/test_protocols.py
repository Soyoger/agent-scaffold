"""供应商消息格式转换与非法工具参数的协议错误测试。"""

from __future__ import annotations

import json

import pytest

from core.errors import ProtocolError
from core.types import Message, ToolCall, ToolResult
from protocols.openai_compat import from_openai_response, to_openai_messages


def test_openai_history_replay_keeps_tool_correlation() -> None:
    history = (
        Message("user", "weather?"),
        ToolCall("weather", '{"city":"杭州"}', "c1"),
        ToolResult("c1", "weather", False, "晴"),
        Message("assistant", "今天晴"),
    )
    messages = to_openai_messages(history)
    assert messages[0] == {"role": "user", "content": "weather?"}
    assert messages[1]["role"] == "assistant"
    assert messages[1]["tool_calls"][0]["id"] == "c1"
    assert messages[2] == {"role": "tool", "tool_call_id": "c1", "content": "晴"}


def test_malformed_tool_args_raise_protocol_error() -> None:
    with pytest.raises(ProtocolError):
        to_openai_messages((ToolCall("weather", "not-json", "c1"),))


def test_from_openai_response_parses_text_and_tool_calls() -> None:
    class _Message:
        """模拟同时包含文本与工具调用的 OpenAI 消息对象。"""

        content = "hello"
        tool_calls = [
            type(
                "Call",
                (),
                {
                    "id": "c1",
                    "function": type("Fn", (), {"name": "weather", "arguments": "{}"})(),
                },
            )()
        ]

    class _Response:
        """模拟包含单个消息选择和 token 用量的非流式响应。"""

        choices = [type("Choice", (), {"message": _Message()})()]
        usage = type("Usage", (), {"prompt_tokens": 2, "completion_tokens": 3})()

    response = from_openai_response(_Response())
    assert response.message.content == "hello"
    assert response.tool_calls[0].call_id == "c1"
    assert response.usage.input_tokens == 2


def test_canonical_tool_args_are_sorted() -> None:
    messages = to_openai_messages((ToolCall("weather", '{"b":1,"a":2}', "c1"),))
    assert json.loads(messages[0]["tool_calls"][0]["function"]["arguments"]) == {"a": 2, "b": 1}
