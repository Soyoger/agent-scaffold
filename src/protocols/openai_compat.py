"""OpenAI Chat Completions 消息、工具描述与响应格式转换。"""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

from core.errors import ProtocolError
from core.events import canonical_json
from core.types import HistoryItem, Message, Response, ToolCall, ToolResult, Usage


def to_openai_tools(tools: Sequence[dict]) -> list[dict[str, Any]]:
    """把内部工具描述包装为 OpenAI function tool 列表。"""
    return [
        {
            "type": "function",
            "function": {
                "name": tool["name"],
                "description": tool.get("description", ""),
                "parameters": tool.get("parameters", {}),
            },
        }
        for tool in tools
    ]


def to_openai_messages(history: Sequence[HistoryItem]) -> list[dict[str, Any]]:
    """转换消息序列，并将连续的助手工具调用合并到同一消息。"""
    messages: list[dict[str, Any]] = []
    pending_calls: list[dict[str, Any]] = []
    pending_assistant: dict[str, Any] | None = None

    def flush_calls() -> None:
        """遇到新消息或历史结束时，把待处理工具调用写入助手消息。"""
        nonlocal pending_calls, pending_assistant
        if pending_calls:
            target = pending_assistant
            if target is None:
                target = {"role": "assistant", "content": None}
                messages.append(target)
            target["tool_calls"] = pending_calls
            pending_calls = []
            pending_assistant = None

    for item in history:
        if isinstance(item, Message):
            flush_calls()
            message = {"role": item.role, "content": item.content}
            if item.reasoning_content is not None:
                message["reasoning_content"] = item.reasoning_content
            messages.append(message)
            pending_assistant = message if item.role == "assistant" else None
        elif isinstance(item, ToolCall):
            try:
                args = canonical_json(json.loads(item.args))
            except json.JSONDecodeError as exc:
                raise ProtocolError(f"invalid tool args for {item.name}") from exc
            pending_calls.append(
                {
                    "id": item.call_id,
                    "type": "function",
                    "function": {"name": item.name, "arguments": args},
                }
            )
        elif isinstance(item, ToolResult):
            flush_calls()
            pending_assistant = None
            messages.append({"role": "tool", "tool_call_id": item.call_id, "content": item.content})
    flush_calls()
    return messages


def from_openai_response(response: Any) -> Response:
    """解析补全响应；工具参数必须是合法 JSON，否则抛出协议错误。"""
    message = response.choices[0].message
    calls = []
    for call in getattr(message, "tool_calls", None) or []:
        try:
            args = canonical_json(json.loads(call.function.arguments))
        except json.JSONDecodeError as exc:
            raise ProtocolError("malformed tool arguments") from exc
        calls.append(ToolCall(call.function.name, args, call.id))
    usage = response.usage
    return Response(
        Message("assistant", message.content or "", getattr(message, "reasoning_content", None)),
        tuple(calls),
        Usage(
            getattr(usage, "prompt_tokens", 0),
            getattr(usage, "completion_tokens", 0),
        ),
    )
