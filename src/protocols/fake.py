"""离线测试使用的脚本化 LLM，不访问任何外部模型服务。"""

from __future__ import annotations

from collections.abc import Iterator, Sequence

from core.types import HistoryItem, Response
from protocols.base import LLM, StreamEnd, StreamEvent, TextDelta, ToolCallDelta, UsageEvent


class FakeLLM:
    """按预设响应顺序返回；响应耗尽后重复最后一个响应。"""

    def __init__(self, responses: Sequence[Response]) -> None:
        """保存响应脚本，并要求至少提供一个响应。"""
        if not responses:
            raise ValueError("FakeLLM needs at least one response")
        self._responses = tuple(responses)
        self._index = 0

    def _next(self) -> Response:
        """按顺序消费响应，脚本耗尽后固定重复最后一个响应。"""
        response = self._responses[min(self._index, len(self._responses) - 1)]
        self._index += 1
        return response

    def chat(self, history: Sequence[HistoryItem], tools: Sequence[dict] = ()) -> Response:
        """消费下一个脚本响应，不依赖输入历史。"""
        return self._next()

    def chat_stream(
        self, history: Sequence[HistoryItem], tools: Sequence[dict] = ()
    ) -> Iterator[StreamEvent]:
        """将脚本响应拆成文本、工具调用、用量和结束事件。"""
        response = self._next()
        if response.message.content:
            yield TextDelta(response.message.content)
        for call in response.tool_calls:
            yield ToolCallDelta(call.name, call.args, call.call_id)
        yield UsageEvent(response.usage)
        yield StreamEnd(response)


__all__ = ["FakeLLM", "LLM"]
