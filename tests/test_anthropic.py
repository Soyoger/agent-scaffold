"""Anthropic 消息格式转换及非流式、流式客户端适配测试。"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from core.types import Message
from protocols.anthropic_compat import from_anthropic_response, to_anthropic_blocks
from protocols.base import StreamEnd, TextDelta, ToolCallDelta, UsageEvent
from protocols.client import AnthropicClient


def test_anthropic_replays_two_tools() -> None:
    history = [
        {"role": "user", "content": "weather?"},
        {
            "role": "assistant",
            "content": [
                {"type": "tool_use", "id": "c1", "name": "weather", "input": {"city": "杭州"}},
                {"type": "tool_use", "id": "c2", "name": "time", "input": {}},
            ],
        },
        {
            "role": "user",
            "content": [
                {"type": "tool_result", "tool_use_id": "c1", "content": "晴"},
                {"type": "tool_result", "tool_use_id": "c2", "content": "12:00"},
            ],
        },
    ]
    assert to_anthropic_blocks(history) == history


def test_anthropic_converts_core_history() -> None:
    from core.types import Message, ToolCall, ToolResult

    blocks = to_anthropic_blocks(
        [
            Message("user", "hi"),
            ToolCall("echo", '{"x":1}', "c1"),
            ToolResult("c1", "echo", False, "ok"),
        ]
    )
    assert blocks[1]["content"][0]["type"] == "tool_use"
    assert blocks[2]["content"][0]["tool_use_id"] == "c1"


def test_from_anthropic_response_parses_text_tools_and_usage() -> None:
    response = SimpleNamespace(
        content=[
            SimpleNamespace(type="text", text="checking"),
            SimpleNamespace(
                type="tool_use", id="c1", name="weather", input={"city": "杭州", "days": 2}
            ),
        ],
        usage=SimpleNamespace(input_tokens=5, output_tokens=7),
    )
    parsed = from_anthropic_response(response)
    assert parsed.message.content == "checking"
    assert parsed.tool_calls[0].call_id == "c1"
    assert parsed.tool_calls[0].args == '{"city":"杭州","days":2}'
    assert parsed.usage.input_tokens == 5
    assert parsed.usage.output_tokens == 7


def test_from_anthropic_response_rejects_non_json_tool_input() -> None:
    response = SimpleNamespace(
        content=[
            SimpleNamespace(type="tool_use", id="c1", name="weather", input={"city": {"bad"}})
        ],
        usage=SimpleNamespace(input_tokens=1, output_tokens=1),
    )
    with pytest.raises(TypeError, match="not JSON serializable"):
        from_anthropic_response(response)


def test_anthropic_client_chat_translates_tools_and_history() -> None:
    calls = []

    def create(**kwargs):
        """记录 Messages API 请求参数，并返回固定文本响应。"""
        calls.append(kwargs)
        return SimpleNamespace(
            content=[SimpleNamespace(type="text", text="sunny")],
            usage=SimpleNamespace(input_tokens=3, output_tokens=2),
        )

    client = AnthropicClient(
        "test-model",
        max_tokens=128,
        client=SimpleNamespace(messages=SimpleNamespace(create=create)),
    )
    result = client.chat(
        [Message("user", "weather?")],
        [{"name": "weather", "description": "Weather", "parameters": {"type": "object"}}],
    )
    assert result.message.content == "sunny"
    assert calls[0]["max_tokens"] == 128
    assert calls[0]["messages"] == [{"role": "user", "content": "weather?"}]
    assert calls[0]["tools"] == [
        {"name": "weather", "description": "Weather", "input_schema": {"type": "object"}}
    ]


def test_anthropic_client_stream_aggregates_text_and_partial_tool_json() -> None:
    def stream(**kwargs):
        """校验请求启用流式，并产出文本与分片工具参数事件。"""
        assert kwargs["stream"] is True
        yield SimpleNamespace(
            type="message_start",
            message=SimpleNamespace(usage=SimpleNamespace(input_tokens=4, output_tokens=0)),
        )
        yield SimpleNamespace(
            type="content_block_start",
            content_block=SimpleNamespace(type="text", text=""),
        )
        yield SimpleNamespace(
            type="content_block_delta",
            delta=SimpleNamespace(type="text_delta", text="checking"),
        )
        yield SimpleNamespace(
            type="content_block_start",
            content_block=SimpleNamespace(
                type="tool_use", id="c1", name="weather", input={"city": "杭州"}
            ),
        )
        yield SimpleNamespace(
            type="content_block_delta",
            delta=SimpleNamespace(type="input_json_delta", partial_json='{"days":'),
        )
        yield SimpleNamespace(
            type="content_block_delta",
            delta=SimpleNamespace(type="input_json_delta", partial_json="2}"),
        )
        yield SimpleNamespace(
            type="message_delta",
            delta=SimpleNamespace(stop_reason="tool_use"),
            usage=SimpleNamespace(output_tokens=6),
        )
        yield SimpleNamespace(type="message_stop")

    client = AnthropicClient(
        "test-model", client=SimpleNamespace(messages=SimpleNamespace(create=stream))
    )
    events = list(client.chat_stream([Message("user", "weather?")]))
    assert any(isinstance(event, TextDelta) and event.text == "checking" for event in events)
    tool_deltas = [event for event in events if isinstance(event, ToolCallDelta)]
    assert "".join(event.args_delta for event in tool_deltas) == '{"days":2}'
    assert isinstance(events[-2], UsageEvent)
    assert events[-2].usage.input_tokens == 4
    assert events[-2].usage.output_tokens == 6
    assert isinstance(events[-1], StreamEnd)
    response = events[-1].response
    assert response.message.content == "checking"
    assert response.tool_calls[0].call_id == "c1"
    assert response.tool_calls[0].args == '{"city":"杭州","days":2}'
