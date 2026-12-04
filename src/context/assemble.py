"""将系统提示、运行快照、历史和工具描述组装为模型输入快照。"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from core.types import HistoryItem


@dataclass(frozen=True)
class PreparedContext:
    """一次模型调用所需的完整输入快照，序列均为只读元组。"""

    system: str
    snapshot: str
    history: tuple[HistoryItem, ...]
    tools: tuple[dict, ...]


def assemble(
    system_blocks: Sequence[str],
    snapshot: str,
    history: Sequence[HistoryItem],
    tools: Sequence[dict],
) -> PreparedContext:
    """组装上下文快照；输入序列被复制为元组以避免后续变更影响本轮。"""
    return PreparedContext(
        system="\n".join(system_blocks),
        snapshot=snapshot,
        history=tuple(history),
        tools=tuple(tools),
    )
