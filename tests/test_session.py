"""会话事件追加、规范 JSON 和历史投影测试。"""

from __future__ import annotations

import json

import pytest

from core.events import canonical_json
from core.session import SessionLog
from core.types import Message, ToolCall, ToolResult


def test_canonical_json_sorts_keys_and_keeps_chinese() -> None:
    assert canonical_json({"b": 1, "a": "中"}) == '{"a":"中","b":1}'
    with pytest.raises(ValueError):
        canonical_json({"bad": float("nan")})


def test_event_envelope_and_sequence() -> None:
    log = SessionLog("s1")
    first = log.append("turn/start", {"turn": 1})
    second = log.append("user/message", {"message": {"role": "user", "content": "hi"}})

    assert first.seq == 1
    assert second.seq == 2
    assert first.session_id == "s1"
    assert first.schema_version == 1
    assert first.timestamp.tzinfo is not None
    assert json.loads(second.payload)["message"]["content"] == "hi"


def test_history_preserves_tool_order_and_ids() -> None:
    log = SessionLog("s1")
    log.append("user/message", {"message": {"role": "user", "content": "weather?"}})
    log.append(
        "tool/call",
        {"call": {"name": "weather", "args": '{"city":"杭州"}', "call_id": "c1"}},
    )
    log.append(
        "tool/result",
        {"result": {"call_id": "c1", "name": "weather", "is_error": False, "content": "晴"}},
    )
    log.append("model/response", {"message": {"role": "assistant", "content": "今天晴"}})

    history = log.history()
    assert history == (
        Message(role="user", content="weather?"),
        ToolCall(name="weather", args='{"city":"杭州"}', call_id="c1"),
        ToolResult(call_id="c1", name="weather", is_error=False, content="晴"),
        Message(role="assistant", content="今天晴"),
    )


def test_old_runtime_context_is_not_in_history() -> None:
    log = SessionLog("s1")
    log.append("runtime-context", {"revision": 1, "text": "old"})
    log.append("runtime-context", {"revision": 2, "text": "new"})

    assert log.history() == ()
    assert log.current_context() == {"revision": 2, "text": "new"}


def test_parent_session_id_is_recorded() -> None:
    log = SessionLog("child", parent_id="root")
    assert log.parent_id == "root"
    assert log.session_id == "child"
