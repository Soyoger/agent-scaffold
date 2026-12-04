"""token 估算与历史预算裁剪的边界测试。"""

from __future__ import annotations

from context.window import estimate_tokens, fit_history
from core.types import Message


def test_conservative_token_estimate() -> None:
    assert estimate_tokens("hello world") == 3
    assert estimate_tokens("中文") >= 2


def test_fit_history_preserves_recent_items() -> None:
    history = tuple(Message("user", str(i)) for i in range(10))
    assert fit_history(history, 11) == history[-1:]
