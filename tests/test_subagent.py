"""子 Agent 的预算继承、工具可见性和嵌套 turn 行为测试。"""

from __future__ import annotations

from agent.agent import Agent
from core.types import Message, Response, ToolCall
from safety.guards import Guards
from tools.registry import ToolRegistry


def _llm():
    """返回覆盖子 Agent 委托调用及子任务回复的脚本模型。"""
    from protocols.fake import FakeLLM

    return FakeLLM(
        [
            Response(Message("assistant", ""), (ToolCall("delegate", '{"task":"sub"}', "d1"),)),
            Response(Message("assistant", "child answer")),
            Response(Message("assistant", "parent answer")),
        ]
    )


def _parent_llm():
    """返回只覆盖父 Agent 委托调用与最终回复的脚本模型。"""
    from protocols.fake import FakeLLM

    return FakeLLM(
        [
            Response(Message("assistant", ""), (ToolCall("delegate", '{"task":"sub"}', "d1"),)),
            Response(Message("assistant", "parent answer")),
        ]
    )


def test_subagent_output_returns_as_parent_tool_result() -> None:
    from agent.subagent import SubAgent

    registry = ToolRegistry()
    parent = Agent("parent", _parent_llm(), registry)
    child = SubAgent("child", _llm(), parent)
    parent.executor = lambda calls, tools, session, cancel: (
        type("Record", (), {"result": child_result(calls[0], child)})(),
    )
    result = parent.send("delegate")
    assert result.message.content == "parent answer"
    history = parent.log.history()
    assert history[-2].name == "delegate"
    assert history[-2].content == "child answer"


def child_result(call, child):
    """将子 Agent 对工具参数的回复包装为父 Agent 的工具结果。"""
    from core.types import ToolResult

    return ToolResult(call.call_id, call.name, False, child.send(call.args).message.content)


def test_subagent_budget_cannot_exceed_parent() -> None:
    from agent.subagent import SubAgent

    parent = Agent("parent", _llm(), ToolRegistry(), guards=Guards(max_steps=2))
    child = SubAgent("child", _llm(), parent)
    assert child.guards.max_steps <= 2
    assert child.guards.max_input_tokens <= parent.guards.max_input_tokens
    assert child.log.parent_id == "parent"
    assert child.depth == 1
