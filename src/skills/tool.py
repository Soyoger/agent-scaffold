"""技能库发现与全文加载接口，不依赖任何模型或工具执行器。"""

from __future__ import annotations

from pathlib import Path

from skills.loader import DEFAULT_LIBRARY, load_skill


class MissingSkillError(LookupError):
    """请求的技能文件不存在，供工具层转换为可读错误结果。"""

    pass


class SkillLoader:
    """绑定一个技能库目录，提供技能发现与正文加载。"""

    def __init__(self, library: str | Path = DEFAULT_LIBRARY) -> None:
        """保存技能库目录，后续发现与加载操作均限定在该目录。"""
        self.library = Path(library)

    def names(self) -> tuple[str, ...]:
        """列出包含 SKILL.md 的直接子目录名称，目录不存在时返回空元组。"""
        if not self.library.exists():
            return ()
        return tuple(sorted(path.parent.name for path in self.library.glob("*/SKILL.md")))

    def load(self, name: str) -> str:
        """返回技能 Markdown 正文，并将文件不存在转换为 MissingSkillError。"""
        try:
            return load_skill(name, self.library).content
        except FileNotFoundError as exc:
            raise MissingSkillError(name) from exc
