"""线程安全的进程内长期记忆实现，并提供持久化后端的共享逻辑。"""

from __future__ import annotations

from dataclasses import replace
from threading import RLock

from memory.base import MemoryRecord, MemoryScope, new_record


class InMemoryStore:
    """进程内长期记忆实现，进程退出后数据丢失。"""

    def __init__(self) -> None:
        """初始化空记录表和可重入锁，保护并发读写。"""
        self._records: dict[str, MemoryRecord] = {}
        self._lock = RLock()

    def remember(self, scope: MemoryScope, scope_id: str, key: str, content: str) -> MemoryRecord:
        """创建并保存新记忆，相同 key 不会覆盖已有记录。"""
        record = new_record(scope, scope_id, key, content)
        with self._lock:
            self._records[record.id] = record
        return record

    def search(self, scope: MemoryScope, scope_id: str, query: str) -> tuple[MemoryRecord, ...]:
        """在作用域内对 key 和 content 做忽略大小写的子串匹配。"""
        with self._lock:
            # 同时匹配 scope 和 scope_id，避免跨用户或跨会话命中。
            records = tuple(
                r
                for r in self._records.values()
                if r.scope == scope
                and r.scope_id == scope_id
                and query.casefold() in f"{r.key} {r.content}".casefold()
            )
        return tuple(sorted(records, key=lambda r: r.updated_at, reverse=True))

    def get(self, record_id: str) -> MemoryRecord | None:
        """按 ID 读取不可变记录，不存在时返回 None。"""
        with self._lock:
            return self._records.get(record_id)

    def update(self, record_id: str, content: str) -> MemoryRecord | None:
        """替换记录正文并更新时间，保留原始创建时间和作用域。"""
        with self._lock:
            record = self._records.get(record_id)
            if record is None:
                return None
            updated = replace(
                record, content=content, updated_at=new_record("global", "", "", "").updated_at
            )
            self._records[record_id] = updated
            return updated

    def delete(self, record_id: str) -> None:
        """删除记录，不存在的 ID 不产生错误。"""
        with self._lock:
            self._records.pop(record_id, None)
