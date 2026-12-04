"""进程内追加式会话日志，同时提供事件流与模型历史投影。"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

from core.events import canonical_json
from core.types import HistoryItem, Message, SessionEvent, ToolCall, ToolResult


class SessionLog:
    """Agent 的短期记忆：按顺序保存会话事件，当前仅存在于进程内。"""

    def __init__(self, session_id: str, parent_id: str | None = None) -> None:
        """创建空日志，并记录当前会话及可选父会话标识。"""
        self.session_id = session_id
        self.parent_id = parent_id
        # 原始事件不删除；history() 只投影模型需要回放的对话项。
        self._events: list[SessionEvent] = []
        self._context: dict[str, Any] | None = None

    def append(self, event_type: str, payload: Any) -> SessionEvent:
        """追加事件并返回带序号的记录；结构化载荷会规范化为 JSON。"""
        event = SessionEvent(
            seq=len(self._events) + 1,
            timestamp=datetime.now(UTC),
            session_id=self.session_id,
            type=event_type,
            # 非字符串载荷统一规范 JSON，保证日志可读、可复现。
            payload=payload if isinstance(payload, str) else canonical_json(payload),
        )
        self._events.append(event)
        if event_type == "runtime-context":
            # runtime-context 是替换式快照，只保留最新值。
            self._context = json.loads(event.payload)
        return event

    def events(self) -> tuple[SessionEvent, ...]:
        """返回按追加顺序排列的事件快照，调用方无法修改内部列表。"""
        return tuple(self._events)

    def current_context(self) -> dict[str, Any] | None:
        """返回最近一次 runtime-context 快照，尚未设置时返回 None。"""
        return self._context

    def history(self) -> tuple[HistoryItem, ...]:
        """投影模型可回放的对话历史，不包含 runtime-context 等元事件。"""
        items: list[HistoryItem] = []
        for event in self._events:
            payload = json.loads(event.payload)
            if event.type == "user/message":
                items.append(Message(**payload["message"]))
            elif event.type in {"model/text", "model/response"}:
                items.append(Message(**payload["message"]))
            elif event.type == "tool/call":
                items.append(ToolCall(**payload["call"]))
            elif event.type == "tool/result":
                items.append(ToolResult(**payload["result"]))
        return tuple(items)
