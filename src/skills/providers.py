"""技能内容提供者注册表，支持覆盖、摘要读取与撤销。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class SkillEntry:
    """单个技能版本的内容快照。"""

    name: str
    version: str
    content: str
    description: str = ""
    active: bool = True


class SkillProviderRegistry:
    """按注册顺序保存技能版本，读取时优先使用最新版本。"""

    def __init__(self) -> None:
        """初始化空的技能条目列表。"""
        self._entries: list[SkillEntry] = []

    def register(self, name: str, version: str, content: str, description: str = "") -> Any:
        """注册技能内容并返回移除该条目的撤销回调。"""
        entry = SkillEntry(name, version, content, description)
        self._entries.append(entry)

        def undo() -> None:
            """移除本次添加的技能条目，不影响其他版本。"""
            if entry in self._entries:
                self._entries.remove(entry)

        return undo

    def summaries(self) -> tuple[dict[str, str], ...]:
        """返回各技能最新版本的元数据与正文，用于构造技能索引。"""
        visible: dict[str, SkillEntry] = {}
        for entry in self._entries:
            visible[entry.name] = entry
        return tuple(
            {
                "name": e.name,
                "version": e.version,
                "description": e.description,
                "content": e.content,
            }
            for e in visible.values()
        )

    def resolve(self, name: str) -> str:
        """返回指定名称最新注册的正文，不存在时抛出 KeyError。"""
        for entry in reversed(self._entries):
            if entry.name == name:
                return entry.content
        raise KeyError(name)
