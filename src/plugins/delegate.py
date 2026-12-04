"""将 SubAgent handoff 暴露为可供主 Agent 调用的阻塞式工具。"""

from __future__ import annotations

from typing import TYPE_CHECKING

from core.types import Usage
from subagents.handoff import HandoffRegistry, LaunchRequest
from tools.base import Tool

if TYPE_CHECKING:
    from agent.agent import Agent


def make_delegate_tool(handoffs: HandoffRegistry, parent: Agent) -> Tool:
    """创建 delegate 工具，等待子 Agent 完成后返回其最终输出。"""
    def delegate(ctx) -> str:
        """校验目标参数后启动 handoff，并阻塞等待结果。"""
        target = str(ctx.args.get("target", "child"))
        request = LaunchRequest(
            target=target,
            task=str(ctx.args.get("task", "")),
            parent_chain=(parent.agent_id,),
            depth=parent.depth + 1,
            used_budget=Usage(),
            remaining_steps=parent.remaining_steps,
            parent=parent,
        )
        run = handoffs.launch(request)
        run.done.wait()
        return run.read_output()

    return Tool(
        "delegate",
        "Delegate a task; args require target and task",
        {
            "type": "object",
            "properties": {"target": {"type": "string"}, "task": {"type": "string"}},
            "required": ["target", "task"],
        },
        delegate,
    )
