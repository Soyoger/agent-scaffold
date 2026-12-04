"""插件生命周期测试，验证注册、幂等加载和逆序撤销。"""

from __future__ import annotations

from core.session import SessionLog
from plugins.base import Ctx, PluginManager
from prompts.registry import PromptRegistry
from tools.base import Tool
from tools.registry import ToolRegistry


def test_plugin_undo_is_idempotent_and_reverse_order() -> None:
    registry = ToolRegistry()
    order = []
    manager = PluginManager()
    manager.add(lambda ctx: (order.append("undo1"), lambda: order.append("u1"))[1])
    manager.add(lambda ctx: (order.append("undo2"), lambda: order.append("u2"))[1])
    ctx = Ctx(registry, PromptRegistry(), SessionLog("plugin-test"))
    manager.load(ctx)
    manager.unload()
    manager.unload()
    assert order == ["undo1", "undo2", "u2", "u1"]


def test_plugin_can_register_tool() -> None:
    registry = ToolRegistry()
    manager = PluginManager()

    def plugin(ctx):
        """注册回显工具，并直接返回工具注册的撤销回调。"""
        return ctx.registry.register(Tool("echo", "echo", {"type": "object"}, lambda ctx: "ok"))

    manager.add(plugin)
    manager.load(Ctx(registry, PromptRegistry(), SessionLog("plugin-test")))
    assert "echo" in registry.snapshot()
