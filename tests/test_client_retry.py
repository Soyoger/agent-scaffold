"""模型调用重试测试，验证有限退避且不重复流式输出。"""

from __future__ import annotations

from core.types import Message, Response
from protocols.client import ReliableClient


class _Flaky:
    """前两次非流式调用超时、第三次成功的可计数模型替身。"""

    def __init__(self) -> None:
        """将调用计数归零。"""
        self.calls = 0

    def chat(self, history, tools=()):
        """记录调用，并在前两次抛出临时超时。"""
        self.calls += 1
        if self.calls < 3:
            raise TimeoutError("temporary")
        return Response(Message("assistant", "ok"))

    def chat_stream(self, history, tools=()):
        """提供不产生事件且不增加调用计数的空流。"""
        yield from ()


def test_reliable_client_retries_non_streaming_chat() -> None:
    flaky = _Flaky()
    client = ReliableClient(flaky, retries=3)
    assert client.chat(()).message.content == "ok"
    assert flaky.calls == 3


def test_reliable_client_does_not_retry_stream() -> None:
    flaky = _Flaky()
    client = ReliableClient(flaky, retries=3)
    assert list(client.chat_stream(())) == []
    assert flaky.calls == 0
