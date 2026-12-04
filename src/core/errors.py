"""Agent、协议、安全和子任务运行时的共享异常层次。"""

from __future__ import annotations


class AgentError(Exception):
    """Base error for agent-scaffold."""


class GuardTripped(AgentError):
    """A safety or budget guard stopped the turn."""


class ProtocolError(AgentError):
    """A model protocol adapter received invalid data."""


class ToolError(AgentError):
    """A tool or its execution boundary failed."""


class AgentBusyError(AgentError):
    """The agent already has an active turn."""


class RunNotReadyError(AgentError):
    """A delegated run has not completed yet."""
