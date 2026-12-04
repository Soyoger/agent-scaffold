"""工具定义、调用上下文与执行记录等核心契约。"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from threading import Event
from typing import Any, Literal

from core.session import SessionLog
from core.types import ToolResult


@dataclass(frozen=True)
class ToolContext:
    """单次工具调用的会话、参数、取消信号与截止时间。"""

    call_id: str
    session: SessionLog
    cancel_event: Event | None = None
    deadline: datetime | None = None
    args: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Tool:
    """可被模型调用的工具，包含 JSON Schema、执行函数与安全元数据。"""

    name: str
    description: str
    parameters: Mapping[str, Any]
    fn: Callable[[ToolContext], str]
    dangerous: bool = False
    is_concurrency_safe: bool = False
    supports_cancellation: bool = False
    execution_mode: Literal["in_process", "subprocess"] = "in_process"
    subprocess_command: Callable[[ToolContext], tuple[str, ...]] | None = None

    def schema(self) -> dict[str, Any]:
        """返回模型可见的工具描述，不暴露执行函数等内部元数据。"""
        return {
            "name": self.name,
            "description": self.description,
            "parameters": dict(self.parameters),
        }


@dataclass(frozen=True)
class ToolExecutionRecord:
    """一次工具执行的结果、起止时间及经过的管线阶段。"""

    result: ToolResult
    started_at: datetime
    finished_at: datetime
    pipeline_events: tuple[str, ...] = field(default_factory=tuple)
