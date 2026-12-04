"""插件协议与生命周期管理，卸载时按注册逆序撤销副作用。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from core.session import SessionLog
from prompts.registry import PromptRegistry
from tools.registry import ToolRegistry


@dataclass(frozen=True)
class Ctx:
    """插件注册时可访问的 Agent 级工具、提示与会话设施。"""

    registry: ToolRegistry
    prompts: PromptRegistry
    log: SessionLog
    agent_id: str | None = None


class Plugin(Protocol):
    """插件注册协议；register 返回用于撤销注册副作用的回调。"""

    def register(self, ctx: Ctx) -> Undo:
        """向给定上下文注册能力，并返回幂等的撤销函数。"""
        ...


class Undo(Protocol):
    """插件、工具或提示注册的统一撤销回调协议。"""

    def __call__(self) -> None:
        """撤销此前注册产生的副作用。"""
        ...


class PluginManager:
    """管理插件的添加、加载与逆序卸载，同一上下文只加载一次。"""

    def __init__(self) -> None:
        """初始化待加载插件、撤销回调和加载状态。"""
        self._plugins: list[Plugin] = []
        self._undos: list[Undo] = []
        self._loaded = False

    def add(self, plugin: Plugin) -> None:
        """加载前添加插件；加载期间冻结插件集合以保证可撤销性。"""
        if self._loaded:
            raise RuntimeError("cannot add plugin while loaded")
        self._plugins.append(plugin)

    def load(self, ctx: Ctx) -> None:
        """顺序注册全部插件，并将撤销回调包装为只执行一次。"""
        if self._loaded:
            return
        for plugin in self._plugins:
            undo = plugin(ctx) if callable(plugin) else plugin.register(ctx)
            state = {"active": True}

            def once(callback=undo, state=state) -> None:
                """确保同一插件的撤销回调在重复卸载时只执行一次。"""
                if state["active"]:
                    state["active"] = False
                    callback()

            self._undos.append(once)
        self._loaded = True

    def unload(self) -> None:
        """按注册逆序卸载插件，允许之后为新的上下文重新加载。"""
        for undo in reversed(self._undos):
            undo()
        self._undos.clear()
        self._loaded = False
