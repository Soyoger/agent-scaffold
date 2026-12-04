"""OpenAI 兼容与 Anthropic 模型客户端；供应商 SDK 仅在本模块延迟导入。"""

from __future__ import annotations

import json
from collections.abc import Iterator, Sequence
from typing import Any

from core.errors import ProtocolError
from core.events import canonical_json
from core.types import HistoryItem, Message, Response, ToolCall, Usage
from protocols.anthropic_compat import from_anthropic_response, to_anthropic_blocks
from protocols.base import StreamEnd, StreamEvent, TextDelta, ToolCallDelta, UsageEvent
from protocols.openai_compat import from_openai_response, to_openai_messages, to_openai_tools
from protocols.reliable import ReliableClient

__all__ = ["AnthropicClient", "OpenAIClient", "ReliableClient"]


class OpenAIClient:
    """OpenAI Chat Completions 兼容客户端，也可用于 DeepSeek 等服务。"""

    def __init__(
        self,
        model: str,
        api_key: str | None = None,
        base_url: str | None = None,
        client: Any | None = None,
    ) -> None:
        """允许注入 SDK 客户端；未注入时才导入并构造 OpenAI SDK。"""
        if client is None:
            from openai import OpenAI

            client = OpenAI(api_key=api_key, base_url=base_url)
        self.client = client
        self.model = model

    def chat(self, history: Sequence[HistoryItem], tools: Sequence[dict] = ()) -> Response:
        """转换历史与工具描述，执行非流式补全并归一化响应。"""
        kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": to_openai_messages(history),
        }
        if tools:
            kwargs["tools"] = to_openai_tools(tools)
        return from_openai_response(self.client.chat.completions.create(**kwargs))

    def chat_stream(
        self, history: Sequence[HistoryItem], tools: Sequence[dict] = ()
    ) -> Iterator[StreamEvent]:
        """聚合文本、推理与工具参数增量，最终报告完整响应和用量。"""
        kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": to_openai_messages(history),
            "stream": True,
        }
        if tools:
            kwargs["tools"] = to_openai_tools(tools)
        content = ""
        reasoning_content = ""
        calls: dict[int, dict[str, str]] = {}
        usage = {"prompt_tokens": 0, "completion_tokens": 0}
        for chunk in self.client.chat.completions.create(**kwargs):
            if getattr(chunk, "usage", None) is not None:
                usage["prompt_tokens"] = getattr(chunk.usage, "prompt_tokens", 0)
                usage["completion_tokens"] = getattr(chunk.usage, "completion_tokens", 0)
            choice = chunk.choices[0]
            delta = choice.delta
            reasoning_delta = getattr(delta, "reasoning_content", None)
            if reasoning_delta:
                reasoning_content += reasoning_delta
            if delta.content:
                content += delta.content
                yield TextDelta(delta.content)
            for tool_delta in delta.tool_calls or []:
                index = tool_delta.index
                slot = calls.setdefault(index, {"id": "", "name": "", "args": ""})
                if tool_delta.id:
                    slot["id"] = tool_delta.id
                if tool_delta.function and tool_delta.function.name:
                    slot["name"] = tool_delta.function.name
                if tool_delta.function and tool_delta.function.arguments:
                    slot["args"] += tool_delta.function.arguments
                    yield ToolCallDelta(slot["name"], tool_delta.function.arguments, slot["id"])
        response = Response(
            Message("assistant", content, reasoning_content or None),
            tuple(ToolCall(call["name"], call["args"], call["id"]) for call in calls.values()),
            Usage(usage["prompt_tokens"], usage["completion_tokens"]),
        )
        yield UsageEvent(response.usage)
        yield StreamEnd(response)


class AnthropicClient:
    """Anthropic Messages API 客户端，SDK 延迟导入以保持 core 可独立使用。"""

    def __init__(
        self,
        model: str,
        max_tokens: int = 1024,
        api_key: str | None = None,
        client: Any | None = None,
    ) -> None:
        """允许测试注入客户端；生产环境默认从 ANTHROPIC_API_KEY 取凭证。"""
        if client is None:
            from anthropic import Anthropic

            client = Anthropic(api_key=api_key)
        self.client = client
        self.model = model
        self.max_tokens = max_tokens

    def _kwargs(self, history: Sequence[HistoryItem], tools: Sequence[dict]) -> dict[str, Any]:
        """将内部历史与工具定义转换为 Messages API 请求参数。"""
        kwargs: dict[str, Any] = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "messages": to_anthropic_blocks(history),
        }
        if tools:
            kwargs["tools"] = [
                {
                    "name": tool["name"],
                    "description": tool.get("description", ""),
                    "input_schema": tool.get("input_schema", tool.get("parameters", {})),
                }
                for tool in tools
            ]
        return kwargs

    def chat(self, history: Sequence[HistoryItem], tools: Sequence[dict] = ()) -> Response:
        """执行 Messages API 非流式请求并转换为内部 Response。"""
        response = self.client.messages.create(**self._kwargs(history, tools))
        return from_anthropic_response(response)

    def chat_stream(
        self, history: Sequence[HistoryItem], tools: Sequence[dict] = ()
    ) -> Iterator[StreamEvent]:
        """消费 Anthropic 流事件，合并工具输入 JSON 并校验参数完整性。"""
        kwargs = self._kwargs(history, tools)
        kwargs["stream"] = True
        content = ""
        calls: list[dict[str, Any]] = []
        active: dict[str, Any] | None = None
        usage = Usage()
        for event in self.client.messages.create(**kwargs):
            if event.type == "message_start":
                usage = Usage(
                    getattr(event.message.usage, "input_tokens", 0),
                    getattr(event.message.usage, "output_tokens", 0),
                )
            elif event.type == "content_block_start":
                block = event.content_block
                if block.type == "tool_use":
                    active = {
                        "id": block.id,
                        "name": block.name,
                        "initial": block.input,
                        "delta": "",
                    }
                    calls.append(active)
            elif event.type == "content_block_delta":
                delta = event.delta
                if delta.type == "text_delta":
                    content += delta.text
                    yield TextDelta(delta.text)
                elif delta.type == "input_json_delta" and active is not None:
                    active["delta"] += delta.partial_json
                    yield ToolCallDelta(active["name"], delta.partial_json, active["id"])
            elif event.type == "content_block_stop":
                active = None
            elif event.type == "message_delta":
                usage = Usage(
                    usage.input_tokens,
                    getattr(event.usage, "output_tokens", usage.output_tokens),
                )
        parsed_calls = []
        for call in calls:
            initial = call["initial"] or {}
            if call["delta"]:
                try:
                    initial = {**initial, **json.loads(call["delta"])}
                except json.JSONDecodeError as exc:
                    raise ProtocolError("malformed streamed tool arguments") from exc
            parsed_calls.append(ToolCall(call["name"], canonical_json(initial), call["id"]))
        response = Response(Message("assistant", content), tuple(parsed_calls), usage)
        yield UsageEvent(usage)
        yield StreamEnd(response)
