"""系统提示、动态变量与工具 schema 提示的版本化注册和快照。"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from prompts.render import render_template


@dataclass(frozen=True)
class _Provider:
    """描述一个提示提供者的类型、名称、版本和渲染回调。"""

    kind: str
    name: str
    version: str
    callback: Callable[..., str]


class PromptRegistry:
    """按类型和名称管理提示提供者，同名后注册覆盖先注册。"""

    def __init__(self) -> None:
        """初始化按注册顺序保存的提供者列表。"""
        self._providers: list[_Provider] = []

    def _register(
        self, kind: str, name: str, version: str, callback: Callable[..., str]
    ) -> Callable[[], None]:
        """追加提供者记录，并返回只移除该条记录的撤销回调。"""
        provider = _Provider(kind, name, version, callback)
        self._providers.append(provider)

        def undo() -> None:
            """从注册列表移除对应的那个提供者记录。"""
            if provider in self._providers:
                self._providers.remove(provider)

        return undo

    def register_system(self, name: str, version: str, content: str) -> Callable[[], None]:
        """注册带变量渲染能力的静态系统提示。"""
        return self._register(
            "system", name, version, lambda variables: render_template(content, variables)
        )

    def register_dynamic(
        self, name: str, version: str, provider: Callable[[dict[str, Any]], str]
    ) -> Callable[[], None]:
        """注册接收当前变量的动态提示提供者。"""
        return self._register("dynamic", name, version, provider)

    def register_variables(
        self, name: str, version: str, provider: Callable[[dict[str, Any]], str]
    ) -> Callable[[], None]:
        """注册格式化后的变量文本提供者。"""
        return self._register("variables", name, version, provider)

    def register_tool_schemas(
        self, name: str, version: str, provider: Callable[[Sequence[dict]], str]
    ) -> Callable[[], None]:
        """注册接收工具 schema 列表的提示提供者。"""
        return self._register("tools", name, version, provider)

    def _visible(self) -> tuple[_Provider, ...]:
        """按类型和名称保留最后注册的提供者，并维持其首次出现顺序。"""
        visible: dict[tuple[str, str], _Provider] = {}
        for provider in self._providers:
            visible[(provider.kind, provider.name)] = provider
        return tuple(visible.values())

    def system_blocks(self, variables: dict[str, object]) -> tuple[str, ...]:
        """渲染可见系统提示，按首次出现顺序去除重复块。"""
        blocks = [
            provider.callback(variables)
            for provider in self._visible()
            if provider.kind == "system"
        ]
        return tuple(dict.fromkeys(blocks))

    def snapshot(
        self, variables: dict[str, object] | None = None, tools: Sequence[dict] = ()
    ) -> str:
        """生成包含名称与版本的可复现运行快照，供追踪或诊断使用。"""
        variables = variables or {}
        lines: list[str] = []
        for provider in self._visible():
            if provider.kind in {"system", "dynamic", "variables"}:
                value = provider.callback(variables)
            elif provider.kind == "tools":
                value = provider.callback(tools)
            else:
                continue
            lines.append(f"{provider.name}@{provider.version}: {value}")
        return "\n".join(dict.fromkeys(lines))
