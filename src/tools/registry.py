"""支持全局与 Agent 级作用域、可撤销注册的工具注册表。"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from tools.base import Tool


@dataclass
class _Registration:
    """保存工具、注册作用域和是否仍参与可见性解析的状态。"""

    tool: Tool
    agent_id: str | None
    active: bool = True


class ToolRegistry:
    """保留注册历史；撤销只停用记录，Agent 专属工具覆盖同名全局工具。"""

    def __init__(self) -> None:
        """初始化空注册历史，后续快照由完整历史计算可见工具。"""
        self._registrations: list[_Registration] = []

    def register(
        self, tool: Tool | Mapping[str, Any], agent_id: str | None = None
    ) -> Callable[[], None]:
        """注册工具并返回幂等的撤销闭包；重复注册时后注册者优先。"""
        if not isinstance(tool, Tool):
            tool = Tool(**tool)
        registration = _Registration(tool=tool, agent_id=agent_id)
        self._registrations.append(registration)

        def undo() -> None:
            """停用本次注册记录，不改变其他同名注册的历史。"""
            registration.active = False

        return undo

    def snapshot(self, agent_id: str | None = None) -> dict[str, Tool]:
        """生成当前可见工具映射，供一轮执行固定工具集合。"""
        visible: dict[str, Tool] = {}
        for scoped in (False, True):
            for registration in self._registrations:
                is_scoped = registration.agent_id is not None
                if not registration.active or is_scoped != scoped:
                    continue
                if not is_scoped or registration.agent_id == agent_id:
                    visible[registration.tool.name] = registration.tool
        return visible
