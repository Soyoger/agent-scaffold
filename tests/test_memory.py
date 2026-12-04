"""内存、JSONL 与 SQLite 长期记忆后端的隔离检索和 CRUD 测试。"""

from __future__ import annotations

import pytest

from memory.markdown import MarkdownMemory
from memory.session import InMemoryStore
from memory.sqlite import SQLiteMemory


@pytest.mark.parametrize("backend", [InMemoryStore, MarkdownMemory, SQLiteMemory])
def test_memory_crud_scope_and_chinese_short_words(backend, tmp_path) -> None:
    if backend is InMemoryStore:
        store = backend()
    elif backend is SQLiteMemory:
        store = backend(tmp_path / "memory.db")
    else:
        store = backend(tmp_path)
    record = store.remember("user", "u1", "city", "杭州")
    assert store.search("user", "u1", "州")[0].id == record.id
    assert not store.search("global", "u1", "杭州")
    updated = store.update(record.id, "杭州西湖")
    assert updated.content == "杭州西湖"
    assert store.get(record.id).content == "杭州西湖"
    store.remember("user", "u1", "food", "米饭")
    store.delete(record.id)
    store.delete(record.id)
    assert store.get(record.id) is None
    assert len(store.search("user", "u1", "米")) == 1


def test_markdown_and_sqlite_are_persistent(tmp_path) -> None:
    path = tmp_path / "memory"
    markdown = MarkdownMemory(path)
    markdown.remember("session", "s1", "key", "value")
    assert len(MarkdownMemory(path).search("session", "s1", "value")) == 1
    sqlite = SQLiteMemory(tmp_path / "memory.db")
    sqlite.remember("session", "s1", "key", "value")
    assert len(SQLiteMemory(tmp_path / "memory.db").search("session", "s1", "value")) == 1


def test_sqlite_uses_trigram_for_long_chinese(tmp_path) -> None:
    path = tmp_path / "memory.db"
    store = SQLiteMemory(path)
    store.remember("session", "s1", "key", "我喜欢喝咖啡")
    assert len(store.search("session", "s1", "喝咖啡")) == 1
    assert "trigram" in store.strategy("喝咖啡")
