"""按名称注册 Agent 工厂的通用注册表，支持默认工厂回退。"""

from __future__ import annotations

from collections.abc import Callable
from typing import Generic, TypeVar

T = TypeVar("T")


class AgentRegistry(Generic[T]):
    """保存名称到工厂的映射，每次 get 都创建新实例。"""

    def __init__(self, default_agent: Callable[[], T] | None = None) -> None:
        """初始化空注册表，并保存名称未命中时使用的默认工厂。"""
        self._agents: dict[str, Callable[[], T]] = {}
        self._default = default_agent

    def register(self, name: str, factory: Callable[[], T]) -> Callable[[], None]:
        """注册或覆盖工厂，返回移除当前同名注册的回调。"""
        self._agents[name] = factory

        def undo() -> None:
            """移除当前名称注册；重复调用或名称已被覆盖时安全返回。"""
            self._agents.pop(name, None)

        return undo

    def get(self, name: str) -> T:
        """实例化指定工厂；名称未注册时回退默认工厂。"""
        factory = self._agents.get(name, self._default)
        if factory is None:
            raise KeyError(name)
        return factory()
