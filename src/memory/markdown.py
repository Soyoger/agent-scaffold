"""以 memory.jsonl 原子持久化长期记忆的后端。"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, replace
from datetime import datetime
from pathlib import Path
from threading import RLock

from memory.base import MemoryRecord, MemoryScope
from memory.session import InMemoryStore


class MarkdownMemory(InMemoryStore):
    """JSONL 持久化，文件名兼容 Markdown 记忆目录。"""

    def __init__(self, root: str | Path) -> None:
        """创建记忆目录和文件锁，并在启动时加载已有 JSONL 记录。"""
        super().__init__()
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.path = self.root / "memory.jsonl"
        self._io_lock = RLock()
        self._load()

    def _load(self) -> None:
        """逐行读取已有记忆；文件不存在时从空存储开始。"""
        if not self.path.exists():
            return
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                record = MemoryRecord(**json.loads(line))
                record = replace(
                    record,
                    created_at=datetime.fromisoformat(record.created_at),
                    updated_at=datetime.fromisoformat(record.updated_at),
                )
                self._records[record.id] = record

    def _flush(self) -> None:
        """在文件锁内写出当前全部记录，并通过原子替换完成持久化。"""
        with self._io_lock:
            # 先写临时文件再原子替换，避免中断时留下半份 JSONL。
            lines = [
                json.dumps(asdict(r), ensure_ascii=False, default=str)
                for r in self._records.values()
            ]
            temporary = self.path.with_suffix(".tmp")
            temporary.write_text("\n".join(lines) + "\n", encoding="utf-8")
            os.replace(temporary, self.path)

    def remember(self, scope: MemoryScope, scope_id: str, key: str, content: str) -> MemoryRecord:
        """保存新记录后立即刷新磁盘文件。"""
        record = super().remember(scope, scope_id, key, content)
        self._flush()
        return record

    def update(self, record_id: str, content: str) -> MemoryRecord | None:
        """更新记录并持久化；记录不存在时仍重写当前数据文件。"""
        record = super().update(record_id, content)
        self._flush()
        return record

    def delete(self, record_id: str) -> None:
        """删除记录后立即持久化，重复删除仍安全。"""
        super().delete(record_id)
        self._flush()
