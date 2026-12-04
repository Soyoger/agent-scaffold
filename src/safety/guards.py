"""步骤数、token、费用与截止时间的硬性运行护栏。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from core.errors import GuardTripped
from core.types import Usage


@dataclass(frozen=True)
class Guards:
    """不可变的运行限制集合，触发任一限制即抛出 GuardTripped。"""

    max_steps: int = 8
    max_input_tokens: int = 32_000
    max_cost: float = 1.0
    request_timeout: float = 30.0
    tool_timeout: float = 10.0

    def check_step(self, step: int, usage: Usage) -> None:
        """在新步骤开始前检查剩余步数与累计费用、输入 token。"""
        if step >= self.max_steps:
            raise GuardTripped("maximum step count reached")
        self.check_budget(usage)

    def check_budget(self, usage: Usage) -> None:
        """检查累计费用和单次输入 token 上限。"""
        if usage.cost > self.max_cost:
            raise GuardTripped("cost budget exceeded")
        if usage.input_tokens > self.max_input_tokens:
            raise GuardTripped("input token budget exceeded")

    def check_deadline(self, deadline: datetime) -> None:
        """带时区的截止时间已过期时中断执行；朴素时间保持原语义。"""
        if deadline.tzinfo is not None and deadline <= datetime.now(UTC):
            raise GuardTripped("deadline exceeded")
