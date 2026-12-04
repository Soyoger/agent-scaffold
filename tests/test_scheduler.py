"""工具批次调度测试，覆盖并行、串行 barrier、取消和失败 drain。"""

from __future__ import annotations

import time
from threading import Event, Thread

from core.session import SessionLog
from core.types import ToolCall
from tools.base import Tool
from tools.pipeline import ToolPipeline
from tools.registry import ToolRegistry
from tools.scheduler import ToolScheduler


def _registry() -> ToolRegistry:
    """创建供调度测试注册工具的空注册表。"""
    registry = ToolRegistry()
    return registry


def _call(name: str, call_id: str) -> ToolCall:
    """创建参数为空对象、标识由调用方指定的工具调用。"""
    return ToolCall(name, "{}", call_id)


def test_scheduler_parallel_safe_tools_write_in_call_order() -> None:
    registry = _registry()
    registry.register(
        Tool(
            "slow",
            "slow",
            {"type": "object"},
            lambda ctx: (time.sleep(0.08), "slow")[1],
            is_concurrency_safe=True,
        )
    )
    registry.register(
        Tool("fast", "fast", {"type": "object"}, lambda ctx: "fast", is_concurrency_safe=True)
    )
    scheduler = ToolScheduler(ToolPipeline(registry))
    started = time.monotonic()
    records = scheduler.execute(
        [_call("slow", "c1"), _call("fast", "c2")], registry.snapshot(), SessionLog("s"), None
    )
    assert [r.result.call_id for r in records] == ["c1", "c2"]
    assert [r.result.content for r in records] == ["slow", "fast"]
    assert time.monotonic() - started < 0.15


def test_unsafe_tool_forces_batch_barrier() -> None:
    registry = _registry()
    events = []

    def unsafe(ctx):
        """记录开始与结束事件，用延迟模拟不可并发执行的非安全工具。"""
        events.append("unsafe-start")
        time.sleep(0.03)
        events.append("unsafe-end")
        return "u"

    registry.register(Tool("unsafe", "", {"type": "object"}, unsafe))
    registry.register(
        Tool(
            "safe",
            "",
            {"type": "object"},
            lambda ctx: events.append("safe") or "s",
            is_concurrency_safe=True,
        )
    )
    scheduler = ToolScheduler(ToolPipeline(registry))
    scheduler.execute(
        [_call("safe", "c1"), _call("unsafe", "c2")], registry.snapshot(), SessionLog("s"), None
    )
    assert events == ["safe", "unsafe-start", "unsafe-end"]


def test_cancel_deterministic_result_and_drain() -> None:
    registry = _registry()
    entered = Event()

    def waiting(ctx):
        """标记已进入工具，并等待取消信号以产生较晚完成的返回。"""
        entered.set()
        ctx.cancel_event.wait(2)
        return "late"

    registry.register(
        Tool(
            "wait",
            "",
            {"type": "object"},
            waiting,
            is_concurrency_safe=True,
            supports_cancellation=True,
        )
    )
    scheduler = ToolScheduler(ToolPipeline(registry))
    cancel = Event()
    output = []
    worker = Thread(
        target=lambda: output.extend(
            scheduler.execute([_call("wait", "c1")], registry.snapshot(), SessionLog("s"), cancel)
        )
    )
    worker.start()
    assert entered.wait(1)
    cancel.set()
    worker.join(2)
    assert not worker.is_alive()
    assert output[0].result.is_error
    assert output[0].result.content == "cancelled"


def test_non_cancellable_tool_is_drained_before_return() -> None:
    registry = _registry()
    entered, release = Event(), Event()
    finished = Event()

    def stuck(ctx):
        """等待测试方释放事件，用于验证不可取消工具会在返回前被 drain。"""
        entered.set()
        release.wait(2)
        finished.set()
        return "done"

    registry.register(Tool("stuck", "", {"type": "object"}, stuck))
    scheduler = ToolScheduler(ToolPipeline(registry))
    cancel = Event()
    worker = Thread(
        target=lambda: scheduler.execute(
            [_call("stuck", "c1")], registry.snapshot(), SessionLog("s"), cancel
        )
    )
    worker.start()
    assert entered.wait(1)
    cancel.set()
    time.sleep(0.03)
    assert worker.is_alive()
    release.set()
    worker.join(2)
    assert finished.is_set()
    assert not worker.is_alive()
