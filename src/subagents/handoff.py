"""子 Agent 任务交接注册、运行状态与深度/循环/预算约束。"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from threading import Event, Lock
from typing import Any

from core.errors import RunNotReadyError
from core.types import Usage


@dataclass(frozen=True)
class LaunchRequest:
    """一次子任务交接请求，携带目标、父链、深度和剩余预算。"""

    target: str
    task: str
    parent_chain: tuple[str, ...]
    depth: int
    used_budget: Usage
    remaining_steps: int = 4
    parent: Any = None


class Run:
    """子 Agent 运行句柄，通过事件协调完成、取消与输出读取。"""

    def __init__(self, run_id: str) -> None:
        """初始化完成、取消事件以及受锁保护的输出状态。"""
        self.run_id = run_id
        self.done = Event()
        self._cancel = Event()
        self._output = ""
        self._error: str | None = None
        self._lock = Lock()

    @property
    def cancelled(self) -> bool:
        """是否已请求取消；取消不等于运行已完成。"""
        return self._cancel.is_set()

    def cancel(self) -> None:
        """请求取消运行，实际退出由子任务执行者协作完成。"""
        self._cancel.set()

    def finish(self, output: str, error: str | None = None) -> None:
        """首次设置输出或错误并唤醒等待者，重复调用不会覆盖结果。"""
        with self._lock:
            if self.done.is_set():
                return
            self._output = output
            self._error = error or ("cancelled" if self.cancelled else None)
            self.done.set()

    def read_output(self) -> str:
        """读取最终输出；尚未完成或运行失败时抛出对应异常。"""
        if not self.done.is_set():
            raise RunNotReadyError(self.run_id)
        if self._error:
            raise RuntimeError(self._error)
        return self._output


class HandoffRegistry:
    """注册目标提供者，并在启动前校验深度、循环与预算约束。"""

    def __init__(self, max_depth: int = 4) -> None:
        """设置子 Agent 最大嵌套深度，并初始化目标提供者表。"""
        self.max_depth = max_depth
        self._providers: dict[str, Callable[[LaunchRequest], Run]] = {}

    def register(self, name: str, provider: Callable[[LaunchRequest], Run]) -> Callable[[], None]:
        """注册目标名称对应的运行提供者，并返回撤销回调。"""
        self._providers[name] = provider

        def undo() -> None:
            """移除当前目标名称对应的提供者。"""
            self._providers.pop(name, None)

        return undo

    def launch(self, request: LaunchRequest) -> Run:
        """验证交接安全条件后调用目标提供者，返回运行句柄。"""
        if request.depth >= self.max_depth:
            raise ValueError("maximum handoff depth reached")
        if request.target in request.parent_chain:
            raise ValueError("handoff parent chain cycle")
        if request.remaining_steps < 1:
            raise ValueError("no remaining step budget")
        provider = self._providers.get(request.target)
        if provider is None:
            raise KeyError(request.target)
        return provider(request)
