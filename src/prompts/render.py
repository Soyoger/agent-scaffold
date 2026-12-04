"""严格的 {{variable}} 占位符渲染，缺失或未解析变量会显式报错。"""

from __future__ import annotations

import re

_PLACEHOLDER = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")


def render_template(template: str, variables: dict[str, object]) -> str:
    """替换全部占位符；任何缺失变量或递归未解析结果都会报错。"""
    def replace(match: re.Match[str]) -> str:
        """查找单个占位符对应的变量并转为字符串。"""
        key = match.group(1)
        if key not in variables:
            raise ValueError(f"missing placeholder: {key}")
        return str(variables[key])

    rendered = _PLACEHOLDER.sub(replace, template)
    if _PLACEHOLDER.search(rendered):
        raise ValueError("unresolved placeholder")
    return rendered
