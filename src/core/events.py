"""会话事件与工具日志使用的规范化 JSON 序列化工具。"""

from __future__ import annotations

import json
from dataclasses import asdict, is_dataclass
from typing import Any


def _default(value: Any) -> Any:
    """将数据类实例转为字典，其他不支持的类型抛出序列化错误。"""
    if is_dataclass(value) and not isinstance(value, type):
        return asdict(value)
    raise TypeError(f"not JSON serializable: {type(value).__name__}")


def canonical_json(value: Any) -> str:
    """输出键排序、无多余空白且禁止 NaN 的稳定 JSON 字符串。"""
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
        default=_default,
    )
