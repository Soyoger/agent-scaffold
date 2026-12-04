"""提示与技能提供者示例：注册系统提示、动态变量和技能内容。"""

from __future__ import annotations

import argparse

from plugins.skill_tool import make_skill_tool
from prompts.registry import PromptRegistry
from skills.loader import load_skill
from skills.providers import SkillProviderRegistry


def main() -> int:
    """加载咖啡技能，并展示技能摘要提示与按需加载工具。"""
    parser = argparse.ArgumentParser()
    parser.add_argument("--fake", action="store_true")
    parser.parse_args()
    skill = load_skill("my-coffee")
    skills = SkillProviderRegistry()
    skills.register(skill.name, "1", skill.content, skill.description)
    prompts = PromptRegistry()
    prompts.register_system("skills", "1", "Available skills:\n{{skills}}")
    snapshot = prompts.snapshot({"skills": skills.summaries()[0]["description"]})
    print(snapshot)
    print(make_skill_tool().description)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
