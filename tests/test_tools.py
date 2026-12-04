"""基础工具注册表、可见性快照和执行记录测试。"""

from __future__ import annotations

from core.session import SessionLog
from core.types import ToolCall
from tools.pipeline import ToolPipeline
from tools.registry import ToolRegistry


def _tool(name: str, fn):
    """将名称和执行函数包装为注册表接受的工具描述字典。"""
    return {
        "name": name,
        "description": name,
        "parameters": {"type": "object", "properties": {}},
        "fn": fn,
    }


def test_unknown_tool_returns_unified_error() -> None:
    record = ToolPipeline(ToolRegistry()).execute(ToolCall("missing", "{}", "c1"), SessionLog("s1"))
    assert record.result.is_error
    assert record.result.call_id == "c1"


def test_malformed_args_return_unified_error() -> None:
    registry = ToolRegistry()
    registry.register(_tool("echo", lambda ctx: "ok"))
    record = ToolPipeline(registry).execute(ToolCall("echo", "not-json", "c1"), SessionLog("s1"))
    assert record.result.is_error
    assert "JSON" in record.result.content


def test_tool_exception_returns_unified_error() -> None:
    def boom(ctx):
        """抛出固定运行时异常，验证工具失败会被转换为统一结果。"""
        raise RuntimeError("boom")

    registry = ToolRegistry()
    registry.register(_tool("boom", boom))
    record = ToolPipeline(registry).execute(ToolCall("boom", "{}", "c1"), SessionLog("s1"))
    assert record.result.is_error
    assert "boom" in record.result.content
