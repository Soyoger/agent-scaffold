"""带指数退避与随机抖动的非流式模型调用重试装饰器。"""

from __future__ import annotations

import random
import time
from collections.abc import Iterator, Sequence

from core.types import HistoryItem, Response
from protocols.base import LLM, StreamEvent


class ReliableClient:
    """仅对非流式调用做有限重试；避免流式内容重复。"""

    def __init__(
        self,
        inner: LLM,
        retries: int = 3,
        base_delay: float = 0.05,
        max_delay: float = 1.0,
        sleeper=time.sleep,
        jitter=random.uniform,
    ) -> None:
        """保存重试配置，并允许注入睡眠与抖动函数以进行离线测试。"""
        if retries < 0:
            raise ValueError("retries must be non-negative")
        self.inner = inner
        self.retries = retries
        self.base_delay = base_delay
        self.max_delay = max_delay
        self._sleep = sleeper
        self._jitter = jitter

    def chat(self, history: Sequence[HistoryItem], tools: Sequence[dict] = ()) -> Response:
        """对超时和连接错误做有限指数退避重试，其他异常直接传播。"""
        for attempt in range(self.retries + 1):
            try:
                return self.inner.chat(history, tools)
            except (TimeoutError, ConnectionError):
                if attempt == self.retries:
                    raise
                delay = min(self.max_delay, self.base_delay * 2**attempt)
                self._sleep(delay * self._jitter(0.5, 1.5))

    def chat_stream(
        self, history: Sequence[HistoryItem], tools: Sequence[dict] = ()
    ) -> Iterator[StreamEvent]:
        """直接透传流式事件，不重试已开始输出的流以避免内容重复。"""
        yield from self.inner.chat_stream(history, tools)
