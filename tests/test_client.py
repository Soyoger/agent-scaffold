"""OpenAI 兼容客户端消息转换、工具参数和流式聚合测试。"""

from __future__ import annotations

from types import SimpleNamespace

from core.types import Message, Response, ToolCall, ToolResult, Usage
from protocols.base import StreamEnd, TextDelta, UsageEvent
from protocols.client import OpenAIClient
from protocols.fake import FakeLLM
from protocols.openai_compat import from_openai_response, to_openai_messages


def test_fake_llm_returns_scripted_response() -> None:
    response = Response(Message("assistant", "hello"), usage=Usage(2, 3, 0.01))
    llm = FakeLLM([response])

    assert llm.chat(()) == response
    assert llm.chat(()) == response


def test_fake_llm_streams_text_usage_and_end() -> None:
    response = Response(Message("assistant", "hello"), usage=Usage(2, 3, 0.01))
    events = list(FakeLLM([response]).chat_stream(()))

    assert any(isinstance(event, TextDelta) and event.text == "hello" for event in events)
    assert any(isinstance(event, UsageEvent) and event.usage == response.usage for event in events)
    assert isinstance(events[-1], StreamEnd)
    assert events[-1].response == response


def _openai_response() -> SimpleNamespace:
    """构造包含 sunny 文本和固定 token 用量的最小 OpenAI 响应。"""
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content="sunny", tool_calls=None))],
        usage=SimpleNamespace(prompt_tokens=2, completion_tokens=3),
    )


def _tool_schema() -> dict:
    """返回天气工具的内部参数 schema，用于验证客户端不会原地修改它。"""
    return {
        "name": "weather",
        "description": "Weather",
        "parameters": {"type": "object", "properties": {"city": {"type": "string"}}},
    }


def test_openai_chat_wraps_internal_tool_schemas() -> None:
    calls = []

    def create(**kwargs):
        """记录非流式请求参数，并返回固定天气响应。"""
        calls.append(kwargs)
        return _openai_response()

    client = OpenAIClient("test-model", client=SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=create))
    ))
    tool = _tool_schema()

    response = client.chat([Message("user", "weather?")], [tool])

    assert response.message.content == "sunny"
    assert calls[0]["tools"] == [{"type": "function", "function": tool}]
    assert tool == _tool_schema()


def test_openai_stream_wraps_internal_tool_schemas() -> None:
    calls = []

    def create(**kwargs):
        """记录流式请求参数，并返回一个包含 sunny 文本的响应块。"""
        calls.append(kwargs)
        chunk = SimpleNamespace(
            usage=None,
            choices=[SimpleNamespace(delta=SimpleNamespace(content="sunny", tool_calls=None))],
        )
        return iter([chunk])

    client = OpenAIClient("test-model", client=SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=create))
    ))
    tool = _tool_schema()

    events = list(client.chat_stream([Message("user", "weather?")], [tool]))

    assert calls[0]["stream"] is True
    assert calls[0]["tools"] == [{"type": "function", "function": tool}]
    assert any(isinstance(event, TextDelta) and event.text == "sunny" for event in events)


def test_openai_response_preserves_reasoning_content() -> None:
    response = SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(
                    content="sunny",
                    reasoning_content="check the forecast",
                    tool_calls=None,
                )
            )
        ],
        usage=SimpleNamespace(prompt_tokens=2, completion_tokens=3),
    )

    parsed = from_openai_response(response)

    assert parsed.message.reasoning_content == "check the forecast"


def test_openai_response_parses_tool_calls_from_choices() -> None:
    response = SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(
                    content=None,
                    tool_calls=[
                        SimpleNamespace(
                            id="c1",
                            function=SimpleNamespace(
                                name="weather",
                                arguments='{"city":"杭州"}',
                            ),
                        )
                    ],
                )
            )
        ],
        usage=SimpleNamespace(prompt_tokens=2, completion_tokens=3),
    )

    parsed = from_openai_response(response)

    assert parsed.message.content == ""
    assert parsed.tool_calls[0].name == "weather"
    assert parsed.tool_calls[0].args == '{"city":"杭州"}'
    assert parsed.tool_calls[0].call_id == "c1"


def test_openai_stream_aggregates_reasoning_content() -> None:
    def create(**kwargs):
        """忽略请求参数，返回携带两段推理内容的流式响应块。"""
        del kwargs
        chunks = [
            SimpleNamespace(
                usage=None,
                choices=[
                    SimpleNamespace(
                        delta=SimpleNamespace(
                            content=None,
                            reasoning_content="check ",
                            tool_calls=None,
                        )
                    )
                ],
            ),
            SimpleNamespace(
                usage=None,
                choices=[
                    SimpleNamespace(
                        delta=SimpleNamespace(
                            content="sunny",
                            reasoning_content="the forecast",
                            tool_calls=None,
                        )
                    )
                ],
            ),
        ]
        return iter(chunks)

    client = OpenAIClient("test-model", client=SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=create))
    ))

    events = list(client.chat_stream([Message("user", "weather?")]))

    assert events[-1].response.message.reasoning_content == "check the forecast"


def test_openai_history_replays_reasoning_with_tool_calls() -> None:
    history = [
        Message("user", "weather?"),
        Message("assistant", "", reasoning_content="check the forecast"),
        ToolCall("weather", '{"city":"杭州"}', "c1"),
        ToolResult("c1", "weather", False, "sunny"),
    ]

    messages = to_openai_messages(history)

    assert messages[1] == {
        "role": "assistant",
        "content": "",
        "reasoning_content": "check the forecast",
        "tool_calls": [
            {
                "id": "c1",
                "type": "function",
                "function": {"name": "weather", "arguments": '{"city":"杭州"}'},
            }
        ],
    }
    assert messages[2] == {"role": "tool", "tool_call_id": "c1", "content": "sunny"}
