"""串行工具执行管线：校验参数、策略审批、护栏检查与结果记录。"""

from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from typing import Literal

from jsonschema import ValidationError, validate

from core.errors import GuardTripped
from core.session import SessionLog
from core.types import ToolCall, ToolResult
from safety.guards import Guards
from tools.base import ToolContext, ToolExecutionRecord
from tools.registry import ToolRegistry


class ToolPipeline:
    """按固定顺序执行单个工具，所有失败均转换为可回放的错误结果。"""

    def __init__(
        self,
        registry: ToolRegistry,
        guards: Guards | None = None,
        policy: object | None = None,
        sandbox: object | None = None,
    ) -> None:
        """绑定工具注册表，并注入可选的护栏、策略和沙箱依赖。"""
        self.registry = registry
        self.guards = guards or Guards()
        self.policy = policy
        self.sandbox = sandbox

    def execute(
        self,
        call: ToolCall,
        session: SessionLog,
        agent_id: str | None = None,
        cancel_event: object | None = None,
        tool_snapshot: Mapping[str, object] | None = None,
    ) -> ToolExecutionRecord:
        """校验并执行调用；可传入本轮工具快照防止注册变化影响执行。"""
        started = datetime.now(UTC)
        events: list[str] = []
        visible = tool_snapshot if tool_snapshot is not None else self.registry.snapshot(agent_id)
        tool = visible.get(call.name)
        events.append("pre")
        if tool is None:
            return self._record(call, started, events, True, f"unknown tool: {call.name}")

        try:
            args = json.loads(call.args)
        except json.JSONDecodeError as exc:
            return self._record(call, started, events, True, f"invalid JSON args: {exc.msg}")
        try:
            validate(args, tool.parameters)
        except ValidationError as exc:
            return self._record(call, started, events, True, f"invalid args: {exc.message}")

        events.append("ask")
        decision: Literal["allow", "ask", "deny"] = "allow"
        if self.policy is not None:
            decision = self.policy.decide(tool, call)  # type: ignore[attr-defined]
        if decision == "deny":
            return self._record(call, started, events, True, "denied by policy")
        if decision == "ask":
            approver = getattr(self.policy, "approver", None)
            if approver is None:
                return self._record(call, started, events, True, "approval required")
            consume = getattr(self.policy, "consume", None)
            approve = getattr(self.policy, "approve", None)
            if consume is not None and approve is not None:
                approved = approve(tool, call) and consume(tool, call)
            else:
                approved = approver(tool, call)
            if not approved:
                return self._record(call, started, events, True, "approval required")

        events.append("guard")
        deadline = datetime.now(UTC) + timedelta(seconds=self.guards.tool_timeout)
        try:
            self.guards.check_deadline(deadline)
        except GuardTripped as exc:
            return self._record(call, started, events, True, str(exc))

        events.append("execute")
        context = ToolContext(
            call.call_id,
            session,
            cancel_event,
            deadline,
            args,  # type: ignore[arg-type]
        )
        try:
            if tool.execution_mode == "subprocess":
                if self.sandbox is None or tool.subprocess_command is None:
                    raise RuntimeError("subprocess tool requires sandbox and command")
                content = self.sandbox.run(tool.subprocess_command(context))  # type: ignore[attr-defined]
            else:
                content = tool.fn(context)
        except Exception as exc:
            return self._record(call, started, events, True, f"{type(exc).__name__}: {exc}")

        events.append("post")
        return self._record(call, started, events, False, str(content))

    @staticmethod
    def _record(
        call: ToolCall,
        started: datetime,
        events: list[str],
        is_error: bool,
        content: str,
    ) -> ToolExecutionRecord:
        """汇总工具结果、起止时间与已经过的管线阶段。"""
        return ToolExecutionRecord(
            result=ToolResult(call.call_id, call.name, is_error, content),
            started_at=started,
            finished_at=datetime.now(UTC),
            pipeline_events=tuple(events),
        )
