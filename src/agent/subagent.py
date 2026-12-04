"""子 Agent 配置，继承父级工具并限制嵌套深度与剩余预算。"""

from __future__ import annotations

from dataclasses import replace

from agent.agent import Agent
from core.types import Usage
from protocols.base import LLM
from safety.guards import Guards
from tools.registry import ToolRegistry


class SubAgent(Agent):
    """由父 Agent 派生的子任务执行者，使用受限预算和独立会话路径。"""

    def __init__(
        self,
        agent_id: str,
        llm: LLM,
        parent: Agent,
        registry: ToolRegistry | None = None,
        guards: Guards | None = None,
        used_budget: Usage | None = None,
    ) -> None:
        """默认复制父级工具快照，并从父级剩余步数和费用派生安全上限。"""
        used_budget = used_budget or Usage()
        child_guards = guards or replace(
            parent.guards,
            max_steps=min(parent.guards.max_steps, max(1, parent.remaining_steps)),
            max_input_tokens=parent.guards.max_input_tokens,
            max_cost=max(0.0, parent.guards.max_cost - used_budget.cost),
        )
        if child_guards.max_steps > parent.guards.max_steps:
            raise ValueError("subagent step budget exceeds parent")
        if child_guards.max_input_tokens > parent.guards.max_input_tokens:
            raise ValueError("subagent input budget exceeds parent")
        if child_guards.max_cost > parent.guards.max_cost:
            raise ValueError("subagent cost budget exceeds parent")
        if registry is None:
            registry = ToolRegistry()
            for tool in parent.registry.snapshot(parent.agent_id).values():
                registry.register(tool)
        super().__init__(
            agent_id,
            llm,
            registry,
            guards=child_guards,
            parent=parent,
            depth=parent.depth + 1,
            session_id=f"{parent.log.session_id}/{agent_id}",
        )
        # 仅声明作用域标识；当前未接入父 Agent 的 Memory 后端。
        self.memory_scope = f"session:{self.log.session_id}"
