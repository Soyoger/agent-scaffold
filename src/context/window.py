"""轻量 token 估算与按输入预算保留最近消息的历史裁剪策略。"""

from __future__ import annotations

import re
from collections.abc import Sequence

from core.types import HistoryItem


def estimate_tokens(text: str) -> int:
    """轻量估算：中文按 1 字约 1 token，其他字符按 4 字符约 1 token。"""
    cjk = len(re.findall(r"[\u3400-\u9fff]", text))
    other = len(text) - cjk
    return cjk + (other + 3) // 4


def fit_history(history: Sequence[HistoryItem], budget: int) -> tuple[HistoryItem, ...]:
    """从最新消息向前裁剪，尽量保留最近上下文，并至少保留一条历史。"""
    selected: list[HistoryItem] = []
    used = 0
    for item in reversed(history):
        cost = estimate_tokens(repr(item))
        if used + cost > budget and selected:
            # 第一条放不下的旧消息之后的更早消息也一并舍弃。
            break
        selected.append(item)
        used += cost
    return tuple(reversed(selected))
