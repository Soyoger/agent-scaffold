"""工具白名单与危险操作的一次性内容绑定审批。"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from typing import Literal, Protocol

from core.types import ToolCall

Decision = Literal["allow", "ask", "deny"]


class ToolPolicyTarget(Protocol):
    """策略判断所需的工具元数据。"""

    name: str
    dangerous: bool


Approver = Callable[[ToolPolicyTarget, ToolCall], bool]


class Policy:
    """白名单策略；危险操作的一次性审批绑定到调用内容。"""

    def __init__(
        self,
        allowed_tools: set[str] | None = None,
        dangerous_requires_approval: bool = True,
        approver: Approver | None = None,
    ) -> None:
        """配置工具白名单、危险操作审批开关与审批回调。"""
        self.allowed_tools = allowed_tools
        self.dangerous_requires_approval = dangerous_requires_approval
        self.approver = approver
        self._approved: set[tuple[str, str, str]] = set()

    def decide(self, tool: ToolPolicyTarget, call: ToolCall) -> Decision:
        """先应用工具白名单，再判断危险操作是否需要人工审批。"""
        if self.allowed_tools is not None and tool.name not in self.allowed_tools:
            return "deny"
        if tool.dangerous and self.dangerous_requires_approval:
            return "ask"
        return "allow"

    @staticmethod
    def binding(tool: ToolPolicyTarget, call: ToolCall) -> tuple[str, str, str]:
        """生成工具名、调用 ID 与规范参数摘要组成的一次性审批标识。"""
        try:
            args = json.loads(call.args)
        except json.JSONDecodeError:
            args = call.args
        canonical = json.dumps(args, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        digest = hashlib.sha256(canonical.encode()).hexdigest()
        return tool.name, call.call_id, digest

    def approve(self, tool: ToolPolicyTarget, call: ToolCall) -> bool:
        """请求审批并记录批准内容，批准本身不会执行工具。"""
        if self.approver is None or not self.approver(tool, call):
            return False
        self._approved.add(self.binding(tool, call))
        return True

    def consume(self, tool: ToolPolicyTarget, call: ToolCall) -> bool:
        """原子消费对应批准记录，防止同一次审批被重复使用。"""
        binding = self.binding(tool, call)
        if binding not in self._approved:
            return False
        self._approved.remove(binding)
        return True
