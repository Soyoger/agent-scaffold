"""pytest 全局 fixture：提供仅供脱敏测试使用的假秘密。"""

from __future__ import annotations

import pytest


@pytest.fixture
def fake_secret() -> str:
    """返回固定测试字符串，绝不使用真实凭证。"""
    return "test-secret"
