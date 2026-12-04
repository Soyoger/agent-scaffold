"""跨层传递的不可变消息、工具调用与执行结果数据模型。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal, TypeAlias


@dataclass(frozen=True)
class Message:
    """一条模型可回放消息；reasoning_content 单独保存推理内容。"""

    role: str
    content: str
    reasoning_content: str | None = None


@dataclass(frozen=True)
class ToolCall:
    """模型请求执行的工具调用；args 保留原始 JSON 参数文本。"""

    name: str
    args: str
    call_id: str


@dataclass(frozen=True)
class ToolResult:
    """与 ToolCall 按 call_id 对应的工具执行结果。"""

    call_id: str
    name: str
    is_error: bool
    content: str


@dataclass(frozen=True)
class Usage:
    """模型调用的 token 用量及可选的费用估算。"""

    input_tokens: int = 0
    output_tokens: int = 0
    cost: float = 0.0


@dataclass(frozen=True)
class Response:
    """一次模型响应，包含文本消息、工具调用和用量。"""

    message: Message
    tool_calls: tuple[ToolCall, ...] = ()
    usage: Usage = Usage()


EndReason: TypeAlias = Literal["completed", "guard_tripped", "error", "cancelled"]


@dataclass(frozen=True)
class StepEnd:
    """单个执行步骤的终止原因及可选诊断信息。"""

    reason: EndReason
    detail: str | None = None


@dataclass(frozen=True)
class StepOutcome:
    """模型与工具处理后的单步输出，供步骤策略观察。"""

    message: Message
    end: StepEnd
    usage: Usage


@dataclass(frozen=True)
class TurnResult:
    """一次用户 turn 的最终结果；turn 可包含多个模型与工具 step。"""

    session_id: str
    message: Message
    end_reason: EndReason
    usage: Usage
    steps: int


@dataclass(frozen=True)
class SessionEvent:
    """带单调序号和 UTC 时间戳的不可变会话事件。"""

    seq: int
    timestamp: datetime
    session_id: str
    type: str
    payload: str
    schema_version: int = 1


HistoryItem: TypeAlias = Message | ToolCall | ToolResult
