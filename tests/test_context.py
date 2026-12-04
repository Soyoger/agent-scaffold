"""上下文组装测试，确保系统提示、快照、历史和工具描述相互独立。"""

from __future__ import annotations

from context.assemble import assemble
from core.types import Message


def test_assemble_keeps_stable_system_snapshot_and_history_separate() -> None:
    prepared = assemble(
        system_blocks=("system",),
        snapshot="snapshot",
        history=(Message("user", "hi"),),
        tools=({"name": "weather"},),
    )
    assert prepared.system == "system"
    assert prepared.snapshot == "snapshot"
    assert prepared.history == (Message("user", "hi"),)
    assert prepared.tools == ({"name": "weather"},)
