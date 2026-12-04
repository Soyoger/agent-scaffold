"""带单次结果反思的 Agent 步骤策略实现。"""

from core.session import SessionLog
from core.types import StepOutcome


class PlanExecutePolicy:
    """规划执行策略，提示模型先规划再使用工具完成任务。"""

    def prepare(self, session: SessionLog, wiring: object) -> tuple[str, ...]:
        """返回固定规划执行提示。"""
        return ("Plan concise steps, execute available tools, then answer.",)

    def observe(self, session: SessionLog, step: StepOutcome, wiring: object) -> str | None:
        """不注入反思指令。"""
        return None


class ReflectionPolicy:
    """在首次正常完成后追加一次结果校验，限制反思总次数。"""

    def __init__(self, max_reflections: int = 1) -> None:
        """设置最大反思次数；计数在同一 Agent 实例内累计。"""
        self.max_reflections = max_reflections
        self._reflections = 0

    def prepare(self, session: SessionLog, wiring: object) -> tuple[str, ...]:
        """提示模型在作答前验证结果。"""
        return ("Solve the task, then verify the result before answering.",)

    def observe(self, session: SessionLog, step: StepOutcome, wiring: object) -> str | None:
        """仅对首次正常完成追加一次反思提示，错误或取消不触发。"""
        if step.end.reason == "completed" and self._reflections < self.max_reflections:
            self._reflections += 1
            return "Reflect once: check correctness and missing evidence."
        return None
