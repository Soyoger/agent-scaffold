"""Anthropic Messages API 的 content blocks 与内部消息类型互转。"""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

from core.errors import ProtocolError
from core.events import canonical_json
from core.types import HistoryItem, Message, Response, ToolCall, ToolResult, Usage


def to_anthropic_blocks(history: Sequence[HistoryItem | dict]) -> list[dict[str, Any]]:
    """转换为 Messages API 块格式，并合并相邻同角色消息。"""
    blocks: list[dict[str, Any]] = []
    for item in history:
        if isinstance(item, dict):
            role = item["role"]
            content = item["content"]
            if blocks and blocks[-1]["role"] == role:
                previous = blocks[-1]["content"]
                additions = (
                    content if isinstance(content, list) else [{"type": "text", "text": content}]
                )
                previous.extend(additions)
            else:
                blocks.append({"role": role, "content": content})
        elif isinstance(item, Message):
            role = "assistant" if item.role == "assistant" else "user"
            if blocks and blocks[-1]["role"] == role:
                blocks[-1]["content"] += item.content
            else:
                blocks.append({"role": role, "content": item.content})
        elif isinstance(item, ToolCall):
            try:
                args = json.loads(item.args)
            except json.JSONDecodeError as exc:
                raise ProtocolError("invalid tool args") from exc
            block = {"type": "tool_use", "id": item.call_id, "name": item.name, "input": args}
            if blocks and blocks[-1]["role"] == "assistant":
                blocks[-1]["content"] = [{"type": "text", "text": blocks[-1]["content"]}]
                blocks[-1]["content"].append(block)
            else:
                blocks.append({"role": "assistant", "content": [block]})
        elif isinstance(item, ToolResult):
            block = {"type": "tool_result", "tool_use_id": item.call_id, "content": item.content}
            if blocks and blocks[-1]["role"] == "user":
                blocks[-1]["content"] = [{"type": "text", "text": blocks[-1]["content"]}]
                blocks[-1]["content"].append(block)
            else:
                blocks.append({"role": "user", "content": [block]})
    return blocks


def from_anthropic_response(response: Any) -> Response:
    """拼接文本块和工具调用块，并读取输入输出 token 用量。"""
    text: list[str] = []
    calls: list[ToolCall] = []
    for block in response.content:
        if block.type == "text":
            text.append(block.text)
        elif block.type == "tool_use":
            calls.append(ToolCall(block.name, canonical_json(block.input), block.id))
    usage = response.usage
    return Response(
        Message("assistant", "".join(text)),
        tuple(calls),
        Usage(
            getattr(usage, "input_tokens", 0),
            getattr(usage, "output_tokens", 0),
        ),
    )
