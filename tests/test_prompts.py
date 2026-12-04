"""提示注册与严格占位符渲染测试。"""

from __future__ import annotations

import pytest

from prompts.registry import PromptRegistry
from prompts.render import render_template


def test_render_template_replaces_variables() -> None:
    assert render_template("Hello {{name}}", {"name": "Ada"}) == "Hello Ada"


def test_render_template_rejects_leftover_placeholders() -> None:
    with pytest.raises(ValueError, match="placeholder"):
        render_template("Hello {{name}}", {})


def test_prompt_registry_records_name_and_version() -> None:
    registry = PromptRegistry()
    registry.register_system("react", "1.0.0", "Be concise.")
    snapshot = registry.snapshot({})
    assert "react@1.0.0" in snapshot
    assert "Be concise." in snapshot
