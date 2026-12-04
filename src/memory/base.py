"""长期记忆数据模型、作用域和存储无关的 CRUD 协议。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal, Protocol, TypeAlias, runtime_checkable

# 作用域用于隔离不同用户、会话和全局事实。
MemoryScope: TypeAlias = Literal["user", "session", "global"]


@dataclass(frozen=True)
class MemoryRecord:
    """一条长期记忆；scope 与 scope_id 共同决定可见范围。"""

    id: str
    scope: MemoryScope
    scope_id: str
    key: str
    content: str
    created_at: datetime
    updated_at: datetime


@runtime_checkable
class Memory(Protocol):
    """长期记忆扩展点；调用方负责把检索结果注入 Agent 上下文。"""

    def remember(
        self, scope: MemoryScope, scope_id: str, key: str, content: str
    ) -> MemoryRecord:
        """创建一条新记忆，不自动与同 key 记录合并。"""
        ...

    def search(self, scope: MemoryScope, scope_id: str, query: str) -> tuple[MemoryRecord, ...]:
        """在指定作用域内检索记忆，返回结果顺序由后端定义。"""
        ...

    def get(self, record_id: str) -> MemoryRecord | None:
        """按全局唯一 ID 读取记忆，不存在时返回 None。"""
        ...

    def update(self, record_id: str, content: str) -> MemoryRecord | None:
        """更新正文并刷新更新时间，不存在时返回 None。"""
        ...

    def delete(self, record_id: str) -> None:
        """删除指定记忆；重复删除应保持幂等。"""
        ...


def new_record(scope: MemoryScope, scope_id: str, key: str, content: str) -> MemoryRecord:
    """生成带 UUID 和 UTC 时间戳的新记忆记录。"""
    import uuid

    now = datetime.now(UTC)
    return MemoryRecord(str(uuid.uuid4()), scope, scope_id, key, content, now, now)
