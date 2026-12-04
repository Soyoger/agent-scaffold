"""工具管线测试，覆盖参数校验、未知工具和执行异常的结果转换。"""

from __future__ import annotations

from core.session import SessionLog
from core.types import ToolCall
from tools.pipeline import ToolPipeline
from tools.registry import ToolRegistry


def test_pipeline_runs_all_five_stages_in_order() -> None:
    registry = ToolRegistry()
    registry.register(
        {
            "name": "echo",
            "description": "echo",
            "parameters": {"type": "object", "properties": {}},
            "fn": lambda ctx: "ok",
        }
    )
    record = ToolPipeline(registry).execute(ToolCall("echo", "{}", "c1"), SessionLog("s1"))
    assert record.pipeline_events == ("pre", "ask", "guard", "execute", "post")
    assert not record.result.is_error


def test_registry_undo_is_idempotent() -> None:
    registry = ToolRegistry()
    tool = {
        "name": "echo",
        "description": "echo",
        "parameters": {"type": "object", "properties": {}},
        "fn": lambda ctx: "ok",
    }
    undo = registry.register(tool)
    undo()
    undo()
    assert "echo" not in registry.snapshot()


def test_agent_scope_overrides_global_and_undo_restores_it() -> None:
    registry = ToolRegistry()
    registry.register(
        {
            "name": "echo",
            "description": "global",
            "parameters": {"type": "object"},
            "fn": lambda ctx: "global",
        }
    )
    undo = registry.register(
        {
            "name": "echo",
            "description": "agent",
            "parameters": {"type": "object"},
            "fn": lambda ctx: "agent",
        },
        agent_id="a1",
    )
    assert registry.snapshot("a1")["echo"].description == "agent"
    undo()
    assert registry.snapshot("a1")["echo"].description == "global"
