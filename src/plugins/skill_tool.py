"""按需加载 SKILL.md 全文的插件工具，避免全部技能挤占上下文。"""

from __future__ import annotations

import re
from pathlib import Path

from skills.loader import DEFAULT_LIBRARY
from skills.tool import SkillLoader
from tools.base import Tool, ToolContext


def _tool_name(name: str) -> str:
    """将技能名称清洗为模型可用的工具标识，并为非法名称提供回退。"""
    safe_name = re.sub(r"[^A-Za-z0-9_-]+", "_", name).strip("_") or "skill"
    return f"skill_{safe_name}"


def make_skill_tool(
    library: str | Path = DEFAULT_LIBRARY, name: str = "my-coffee"
) -> Tool:
    """创建只读技能加载工具，并将技能名称转换为合法工具标识。"""
    loader = SkillLoader(library)

    def load(ctx: ToolContext) -> str:
        """返回技能 Markdown 全文；工具参数为空。"""
        return loader.load(name)

    return Tool(_tool_name(name), f"Load the full {name} skill", {"type": "object"}, load)
