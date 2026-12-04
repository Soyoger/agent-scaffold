"""从技能库目录读取 SKILL.md，并解析受限的 YAML frontmatter。"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Skill:
    """已加载技能的元数据、Markdown 正文与源文件路径。"""

    name: str
    description: str
    content: str
    path: Path


def _parse(text: str, path: Path) -> tuple[dict[str, str], str]:
    """解析受限 frontmatter，只保留名称和描述，并返回正文。"""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text
    end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
    if end is None:
        raise ValueError(f"unterminated frontmatter: {path}")
    metadata: dict[str, str] = {}
    for line in lines[1:end]:
        if not line.strip() or line.startswith((" ", "\t", "-")):
            continue
        if ":" not in line:
            raise ValueError(f"unsupported frontmatter in {path}")
        key, value = line.split(":", 1)
        if key in {"name", "description"}:
            metadata[key] = value.strip().strip("\"'")
    return metadata, "\n".join(lines[end + 1 :]).strip()


DEFAULT_LIBRARY = Path(__file__).parent / "library"


def load_skill(name: str, library: str | Path = DEFAULT_LIBRARY) -> Skill:
    """读取指定技能，拒绝越出技能库目录的路径。"""
    root = Path(library).resolve()
    path = (root / name / "SKILL.md").resolve()
    if not path.is_relative_to(root):
        raise ValueError("skill path escapes library")
    if not path.exists():
        raise FileNotFoundError(f"skill not found: {name}")
    metadata, content = _parse(path.read_text(encoding="utf-8"), path)
    return Skill(metadata.get("name", name), metadata.get("description", ""), content, path)
