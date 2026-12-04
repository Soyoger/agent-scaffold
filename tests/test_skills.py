"""技能 frontmatter 解析、目录发现、加载与提供者覆盖测试。"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from skills.loader import load_skill
from skills.providers import SkillProviderRegistry


def test_skill_registry_override_snapshot_and_undo() -> None:
    registry = SkillProviderRegistry()
    registry.register("coffee", "one", "first")
    undo = registry.register("coffee", "two", "second")
    assert registry.summaries()[0]["content"] == "second"
    assert len(registry.summaries()) == 1
    undo()
    assert registry.summaries()[0]["content"] == "first"


def test_loader_reads_builtin_skill() -> None:
    skill = load_skill("my-coffee")
    assert skill.name == "my-coffee"
    assert skill.description
    assert skill.content
    with pytest.raises(FileNotFoundError):
        load_skill("does-not-exist")


def test_loader_ignores_external_frontmatter_fields(tmp_path: Path) -> None:
    skill_dir = tmp_path / "external"
    skill_dir.mkdir()
    (skill_dir / "SKILL.md").write_text(
        "---\n"
        "name: external\n"
        "description: External skill\n"
        "keywords:\n"
        "  - coffee\n"
        "metadata:\n"
        "  version: 1\n"
        "---\n"
        "# External instructions\n",
        encoding="utf-8",
    )

    skill = load_skill("external", tmp_path)

    assert skill.name == "external"
    assert skill.description == "External skill"
    assert skill.content == "# External instructions"


def test_skill_tool_loads_full_content() -> None:
    from plugins.skill_tool import make_skill_tool

    tool = make_skill_tool()
    result = tool.fn(type("Ctx", (), {"session": None})())
    assert "瑞幸咖啡下单助手" in result


def test_skill_tool_name_is_openai_compatible() -> None:
    from plugins.skill_tool import make_skill_tool

    tool = make_skill_tool()
    assert re.fullmatch(r"[A-Za-z0-9_-]+", tool.name)
    assert tool.name == "skill_my-coffee"
    assert make_skill_tool(name="make coffee").name == "skill_make_coffee"
