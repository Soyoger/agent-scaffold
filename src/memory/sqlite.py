"""SQLite 长期记忆后端，使用参数化查询与 FTS5 索引检索。"""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from threading import RLock
from uuid import uuid4

from memory.base import MemoryRecord, MemoryScope


class SQLiteMemory:
    """SQLite 长期记忆；FTS5 trigram 用于中文长词检索。"""

    def __init__(self, path: str | Path) -> None:
        """创建数据库目录、记录表和 FTS5 索引及其同步触发器。"""
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = RLock()
        with self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS records (
                    id TEXT PRIMARY KEY, scope TEXT NOT NULL, scope_id TEXT NOT NULL,
                    key TEXT NOT NULL, content TEXT NOT NULL,
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS records_scope ON records(scope, scope_id);
                -- 触发器同步 FTS5 索引，增删改时无需应用层维护。
                CREATE VIRTUAL TABLE IF NOT EXISTS records_fts USING fts5(
                    key, content, content='records', content_rowid='rowid', tokenize='trigram'
                );
                CREATE TRIGGER IF NOT EXISTS records_ai AFTER INSERT ON records BEGIN
                    INSERT INTO records_fts(rowid, key, content)
                    VALUES (new.rowid, new.key, new.content);
                END;
                CREATE TRIGGER IF NOT EXISTS records_ad AFTER DELETE ON records BEGIN
                    INSERT INTO records_fts(records_fts, rowid, key, content)
                    VALUES ('delete', old.rowid, old.key, old.content);
                END;
                CREATE TRIGGER IF NOT EXISTS records_au AFTER UPDATE ON records BEGIN
                    INSERT INTO records_fts(records_fts, rowid, key, content)
                    VALUES ('delete', old.rowid, old.key, old.content);
                    INSERT INTO records_fts(rowid, key, content)
                    VALUES (new.rowid, new.key, new.content);
                END;
                """
            )

    def _connect(self) -> sqlite3.Connection:
        """打开带忙等待超时的数据库连接，并使用列名访问查询结果。"""
        connection = sqlite3.connect(self.path, timeout=10)
        connection.row_factory = sqlite3.Row
        return connection

    @staticmethod
    def _record(row: sqlite3.Row) -> MemoryRecord:
        """将数据库行转换为带 datetime 时间字段的不可变记忆记录。"""
        return MemoryRecord(
            id=row["id"],
            scope=row["scope"],
            scope_id=row["scope_id"],
            key=row["key"],
            content=row["content"],
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
        )

    def remember(self, scope: MemoryScope, scope_id: str, key: str, content: str) -> MemoryRecord:
        """插入新记录，FTS5 索引由数据库触发器自动同步。"""
        now = datetime.now(UTC)
        record = MemoryRecord(str(uuid4()), scope, scope_id, key, content, now, now)
        with self._lock, self._connect() as connection:
            connection.execute(
                "INSERT INTO records VALUES (?, ?, ?, ?, ?, ?, ?)",
                (record.id, scope, scope_id, key, content, now.isoformat(), now.isoformat()),
            )
        return record

    def strategy(self, query: str) -> str:
        """中文长词使用 trigram，短词退回 LIKE，避免 FTS5 无法匹配短串。"""
        if len(query) >= 3 and any("\u3400" <= char <= "\u9fff" for char in query):
            return "sqlite FTS5 trigram"
        return "SQL LIKE fallback"

    def search(self, scope: MemoryScope, scope_id: str, query: str) -> tuple[MemoryRecord, ...]:
        """按查询长度选择 FTS5 或 LIKE，SQL 值全部通过参数绑定。"""
        pattern = f"%{query}%"
        with self._lock, self._connect() as connection:
            if self.strategy(query).endswith("trigram"):
                rows = connection.execute(
                    "SELECT r.* FROM records r JOIN records_fts f ON r.rowid=f.rowid "
                    "WHERE r.scope=? AND r.scope_id=? AND records_fts MATCH ? "
                    "ORDER BY r.updated_at DESC",
                    (scope, scope_id, f'"{query}"'),
                ).fetchall()
            else:
                rows = connection.execute(
                    "SELECT * FROM records WHERE scope=? AND scope_id=? "
                    "AND (key LIKE ? OR content LIKE ?) ORDER BY updated_at DESC",
                    (scope, scope_id, pattern, pattern),
                ).fetchall()
        return tuple(self._record(row) for row in rows)

    def get(self, record_id: str) -> MemoryRecord | None:
        """按主键读取记录并转换 ISO 时间字段。"""
        with self._lock, self._connect() as connection:
            row = connection.execute("SELECT * FROM records WHERE id=?", (record_id,)).fetchone()
        return self._record(row) if row else None

    def update(self, record_id: str, content: str) -> MemoryRecord | None:
        """更新正文与时间；不存在时返回 None。"""
        now = datetime.now(UTC).isoformat()
        with self._lock, self._connect() as connection:
            cursor = connection.execute(
                "UPDATE records SET content=?, updated_at=? WHERE id=?", (content, now, record_id)
            )
        return self.get(record_id) if cursor.rowcount else None

    def delete(self, record_id: str) -> None:
        """按主键删除记录，触发器同步移除全文索引。"""
        with self._lock, self._connect() as connection:
            connection.execute("DELETE FROM records WHERE id=?", (record_id,))
