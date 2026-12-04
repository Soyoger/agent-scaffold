"""提示提供者的覆盖、撤销和版本化快照去重测试。"""

from __future__ import annotations

from prompts.registry import PromptRegistry


def test_prompt_provider_override_undo_and_snapshot_dedupe() -> None:
    registry = PromptRegistry()
    registry.register_system("base", "1", "base")
    undo = registry.register_system("base", "2", "override")
    registry.register_dynamic("dynamic", "1", lambda variables: f"city={variables['city']}")
    registry.register_variables("variables", "1", lambda variables: variables["city"])
    registry.register_tool_schemas("tools", "1", lambda tools: ",".join(t["name"] for t in tools))
    snapshot = registry.snapshot({"city": "杭州"}, [{"name": "weather"}])
    assert "override" in snapshot and "base@1" not in snapshot
    assert "city=杭州" in snapshot and "weather" in snapshot
    undo()
    undo()
    assert "base@1" in registry.snapshot({"city": "杭州"}, [])


def test_prompt_blocks_are_deduplicated() -> None:
    registry = PromptRegistry()
    registry.register_system("one", "1", "same")
    registry.register_system("two", "1", "same")
    assert registry.system_blocks({}) == ("same",)
