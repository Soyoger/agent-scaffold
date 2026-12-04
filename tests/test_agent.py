"""Agent 主循环、并发互斥、取消与工厂注册的离线测试。"""

from __future__ import annotations

from threading import Event, Thread

import pytest

from agent.agent import Agent
from agent.registry import AgentRegistry
from core.errors import AgentBusyError
from core.types import Message, Response, ToolCall
from protocols.base import StreamEnd
from protocols.fake import FakeLLM
from tools.base import Tool
from tools.registry import ToolRegistry


def test_agent_runs_tool_then_answers_and_records_history() -> None:
    registry = ToolRegistry()
    registry.register(Tool("echo", "echo", {"type": "object"}, lambda ctx: ctx.call_id))
    llm = FakeLLM(
        [
            Response(Message("assistant", ""), (ToolCall("echo", "{}", "c1"),)),
            Response(Message("assistant", "done")),
        ]
    )
    agent = Agent("a1", llm, registry)
    result = agent.send("hello")
    assert result.message.content == "done"
    assert result.end_reason == "completed"
    assert result.steps == 2
    assert agent.log.history()[-2].call_id == "c1"


def test_agent_rejects_concurrent_send() -> None:
    entered, release = Event(), Event()
    registry = ToolRegistry()

    def blocked(ctx):
        """标记工具已进入，并阻塞等待测试方释放以维持并发 turn。"""
        entered.set()
        release.wait(2)
        return "ok"

    registry.register(Tool("wait", "wait", {"type": "object"}, blocked))
    llm = FakeLLM(
        [
            Response(Message("assistant", ""), (ToolCall("wait", "{}", "c1"),)),
            Response(Message("assistant", "done")),
        ]
    )
    agent = Agent("a1", llm, registry)
    worker = Thread(target=lambda: agent.send("hello"))
    worker.start()
    assert entered.wait(1)
    with pytest.raises(AgentBusyError):
        agent.send("second")
    release.set()
    worker.join(2)
    assert not worker.is_alive()


def test_agent_registry_default_and_lookup() -> None:
    registry = AgentRegistry(default_agent=lambda: "default")
    assert registry.get("missing") == "default"
    registry.register("one", lambda: "one")
    assert registry.get("one") == "one"


def test_agent_stream_preserves_reasoning_for_tool_follow_up() -> None:
    class ReasoningLLM:
        """首次流式调用请求工具并携带推理内容，后续返回完成消息。"""

        def __init__(self) -> None:
            """将流式调用计数归零。"""
            self.calls = 0

        def chat(self, history, tools=()):
            """直接返回完成响应，供工具执行后的非流式回退使用。"""
            return Response(Message("assistant", "done"))

        def chat_stream(self, history, tools=()):
            """先产出带推理内容的工具调用结束事件，再产出最终完成事件。"""
            self.calls += 1
            if self.calls == 1:
                yield StreamEnd(
                    Response(
                        Message("assistant", "", reasoning_content="check the forecast"),
                        (ToolCall("echo", "{}", "c1"),),
                    )
                )
                return
            assistant = next(
                item
                for item in history
                if isinstance(item, Message) and item.role == "assistant"
            )
            assert assistant.reasoning_content == "check the forecast"
            yield StreamEnd(Response(Message("assistant", "done")))

    registry = ToolRegistry()
    registry.register(Tool("echo", "echo", {"type": "object"}, lambda ctx: "ok"))
    agent = Agent("a1", ReasoningLLM(), registry)

    result = agent.send("hello", stream=True)

    assert result.end_reason == "completed", result.message.content
    assert result.steps == 2
    assert agent.log.history()[1].reasoning_content == "check the forecast"
