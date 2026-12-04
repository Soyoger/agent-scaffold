"""ReAct 与规划执行策略：决定每轮系统提示和是否追加反思指令。"""

from __future__ import annotations

from typing import Protocol

from core.session import SessionLog
from core.types import StepOutcome


class StepPolicy(Protocol):
    """步骤策略协议：prepare 生成提示，observe 可返回追加指令。"""

    def prepare(self, session: SessionLog, wiring: object) -> tuple[str, ...]:
        """根据当前会话与依赖装配返回本轮系统提示块。"""
        ...

    def observe(self, session: SessionLog, step: StepOutcome, wiring: object) -> str | None:
        """观察步骤结果，返回反思提示或 None 表示继续正常循环。"""
        ...


class ReActPolicy:
    """标准 ReAct 策略，提示模型思考、执行工具并根据观察作答。"""

    def prepare(self, session: SessionLog, wiring: object) -> tuple[str, ...]:
        """返回固定 ReAct 系统提示，不读取会话历史。"""
        return ("You are a concise ReAct agent. Think, act, observe, then answer.",)

    def observe(self, session: SessionLog, step: StepOutcome, wiring: object) -> str | None:
        """不追加额外指令，由主循环按工具调用情况继续。"""
        return None
