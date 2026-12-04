"""串行 ReAct 主循环，负责模型调用、工具执行、取消和运行预算。"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from threading import Event, Lock

from context.window import fit_history
from core.errors import AgentBusyError, GuardTripped, ProtocolError
from core.session import SessionLog
from core.types import (
    EndReason,
    HistoryItem,
    Message,
    Response,
    StepEnd,
    StepOutcome,
    ToolCall,
    ToolResult,
    TurnResult,
    Usage,
)
from loops.react import ReActPolicy, StepPolicy
from protocols.base import LLM, StreamEnd
from protocols.profiles import ModelProfile
from safety.guards import Guards
from tools.base import Tool, ToolExecutionRecord
from tools.pipeline import ToolPipeline
from tools.registry import ToolRegistry

Executor = Callable[
    [Sequence[ToolCall], Mapping[str, Tool], SessionLog, Event | None],
    Sequence[ToolExecutionRecord],
]


def _add_usage(total: Usage, delta: Usage) -> Usage:
    """累加单次模型调用的输入、输出 token 与费用。"""
    return Usage(
        total.input_tokens + delta.input_tokens,
        total.output_tokens + delta.output_tokens,
        total.cost + delta.cost,
    )


class Agent:
    """拥有独立会话日志和取消状态的 Agent，同一实例每次仅执行一个 turn。"""

    def __init__(
        self,
        agent_id: str,
        llm: LLM,
        registry: ToolRegistry,
        guards: Guards | None = None,
        loop: StepPolicy | None = None,
        profile: ModelProfile | None = None,
        pipeline: ToolPipeline | None = None,
        executor: Executor | None = None,
        session_id: str | None = None,
        parent: Agent | None = None,
        depth: int = 0,
    ) -> None:
        """注入 Agent 运行依赖，并初始化独立会话、预算和取消状态。"""
        self.agent_id = agent_id
        self.llm = llm
        self.registry = registry
        self.guards = guards or Guards()
        self.loop = loop or ReActPolicy()
        self.profile = profile
        self.pipeline = pipeline or ToolPipeline(registry, guards=self.guards)
        self.executor = executor
        # SessionLog 是 Agent 的短期记忆；长期 Memory 后端不会自动接入这里。
        self.log = SessionLog(session_id or agent_id, parent.agent_id if parent else None)
        self.parent = parent
        self.depth = depth
        self._remaining_steps = self.guards.max_steps
        self.cancel_event = Event()
        self._turn_lock = Lock()

    @property
    def busy(self) -> bool:
        """当前是否已有 turn 持有非阻塞执行锁。"""
        return self._turn_lock.locked()

    @property
    def remaining_steps(self) -> int:
        """最近一个 turn 结束后剩余的模型步骤预算。"""
        return self._remaining_steps

    def cancel(self) -> None:
        """请求取消当前或后续 turn，工具可观察同一取消信号。"""
        self.cancel_event.set()

    def reset_cancellation(self) -> None:
        """清除取消信号，允许开始新的 turn。"""
        self.cancel_event.clear()

    def _chat(
        self, history: Sequence[HistoryItem], tools: Sequence[dict], stream: bool
    ) -> Response:
        """调用非流式接口，或将流事件合并为完整的内部响应。"""
        if not stream:
            return self.llm.chat(history, tools)
        content = ""
        final: Response | None = None
        for event in self.llm.chat_stream(history, tools):
            if hasattr(event, "text"):
                content += event.text
            elif isinstance(event, StreamEnd):
                final = event.response
        if final is None:
            raise ProtocolError("stream ended without StreamEnd")
        if not final.message.content:
            final = Response(
                Message("assistant", content, final.message.reasoning_content),
                final.tool_calls,
                final.usage,
            )
        return final

    def _serial(
        self,
        calls: Sequence[ToolCall],
        tools: Mapping[str, Tool],
        session: SessionLog,
        cancel: Event | None,
    ) -> Sequence[ToolExecutionRecord]:
        """使用本轮工具快照串行执行调用，并在取消后补齐错误结果。"""
        records = []
        for call in calls:
            if cancel is not None and cancel.is_set():
                now = datetime.now(UTC)
                records.append(
                    ToolExecutionRecord(
                        ToolResult(call.call_id, call.name, True, "cancelled"), now, now
                    )
                )
            else:
                records.append(self.pipeline.execute(call, session, self.agent_id, cancel, tools))
        return records

    def send(self, content: str, *, stream: bool = False) -> TurnResult:
        """执行一次用户 turn；实例忙时立即抛出 AgentBusyError。"""
        if not self._turn_lock.acquire(blocking=False):
            raise AgentBusyError(f"agent {self.agent_id} already has an active turn")
        try:
            return self._send(content, stream=stream)
        finally:
            self._turn_lock.release()

    def _send(self, content: str, *, stream: bool = False) -> TurnResult:
        """持有执行锁期间运行模型与工具步骤，记录预算、取消及结束原因。"""
        self.log.append("user/message", {"message": Message("user", content)})
        tools = self.registry.snapshot(self.agent_id)
        schemas = tuple(tool.schema() for tool in tools.values())
        total = Usage()
        steps = 0
        reason: EndReason = "completed"
        message = Message("assistant", "")
        while steps < self.guards.max_steps:
            if self.cancel_event.is_set():
                reason = "cancelled"
                break
            try:
                self.guards.check_step(steps, total)
                budget = self.guards.max_input_tokens
                if self.profile:
                    budget = min(budget, self.profile.context_window - self.profile.output_reserve)
                # 每轮都从完整日志重新投影历史，再按当前输入预算裁剪。
                history = fit_history(self.log.history(), budget)
                response = self._chat(history, schemas, stream)
            except GuardTripped as exc:
                reason = "guard_tripped"
                message = Message("assistant", str(exc))
                break
            except Exception as exc:
                reason = "error"
                message = Message("assistant", f"{type(exc).__name__}: {exc}")
                break
            steps += 1
            total = _add_usage(total, response.usage)
            try:
                self.guards.check_budget(total)
            except GuardTripped as exc:
                reason = "guard_tripped"
                message = Message("assistant", str(exc))
                break
            self.log.append(
                "model/response", {"message": response.message, "usage": response.usage}
            )
            message = response.message
            if not response.tool_calls:
                break
            for call in response.tool_calls:
                self.log.append("tool/call", {"call": call})
            cancel = self.cancel_event
            if self.executor:
                records = self.executor(response.tool_calls, tools, self.log, cancel)
            else:
                records = self._serial(response.tool_calls, tools, self.log, cancel)
            for record in records:
                self.log.append("tool/result", {"result": record.result})
            outcome = StepOutcome(response.message, StepEnd("completed"), response.usage)
            note = self.loop.observe(self.log, outcome, self)
            if note:
                self.log.append("runtime-context", {"note": note})
            if self.cancel_event.is_set():
                reason = "cancelled"
                message = Message("assistant", "cancelled")
                break
        else:
            reason = "guard_tripped"
            message = Message("assistant", "maximum step count reached")
        self._remaining_steps = max(0, self.guards.max_steps - steps)
        self.log.append("turn/end", {"reason": reason, "steps": steps, "usage": total})
        return TurnResult(self.log.session_id, message, reason, total, steps)
