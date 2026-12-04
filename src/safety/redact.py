"""日志与追踪内容的密钥、令牌及常见凭证字段脱敏工具。"""

from __future__ import annotations

import re
from collections.abc import Iterable


def redact(text: str, secrets: Iterable[str] = ()) -> str:
    """先替换已知秘密，再遮盖 api_key、token、secret 等赋值内容。"""
    result = text
    for secret in secrets:
        if secret:
            result = result.replace(secret, "[REDACTED]")
    result = re.sub(r"(?i)(api[_-]?key|token|secret)\s*[:=]\s*[^\s,]+", r"\1=[REDACTED]", result)
    return result
