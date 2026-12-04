"""模型供应商无关的流式事件类型与 LLM 协议。"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from typing import Protocol

from core.types import HistoryItem, Response, Usage


@dataclass(frozen=True)
class TextDelta:
    """流式文本增量事件。"""

    text: str


@dataclass(frozen=True)
class ToolCallDelta:
    """流式工具参数增量；多次增量通过 call_id 归属同一调用。"""

    name: str
    args_delta: str
    call_id: str


@dataclass(frozen=True)
class UsageEvent:
    """流结束前报告的累计 token 用量。"""

    usage: Usage


@dataclass(frozen=True)
class StreamEnd:
    """流式结束事件，携带聚合后的完整响应。"""

    response: Response


StreamEvent = TextDelta | ToolCallDelta | UsageEvent | StreamEnd


class LLM(Protocol):
    """Agent 依赖的最小模型接口，兼容非流式与流式调用。"""

    def chat(self, history: Sequence[HistoryItem], tools: Sequence[dict] = ()) -> Response:
        """根据完整历史和可用工具返回一次非流式响应。"""
        ...

    def chat_stream(
        self, history: Sequence[HistoryItem], tools: Sequence[dict] = ()
    ) -> Iterator[StreamEvent]:
        """增量返回响应事件，并以 StreamEnd 给出聚合结果。"""
        ...
