"""工具批次调度器，仅对整批并发安全调用启用线程池。"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import UTC, datetime
from threading import Event

from core.session import SessionLog
from core.types import ToolCall, ToolResult
from tools.base import Tool, ToolExecutionRecord
from tools.pipeline import ToolPipeline


class ToolScheduler:
    """安全工具并行；存在非并发安全工具时整个批次串行并形成 barrier。"""

    def __init__(self, pipeline: ToolPipeline, max_workers: int = 8) -> None:
        """绑定工具管线，并校验并行工作线程数上限。"""
        if max_workers < 1:
            raise ValueError("max_workers must be positive")
        self.pipeline = pipeline
        self.max_workers = max_workers

    @staticmethod
    def _cancelled(call: ToolCall) -> ToolExecutionRecord:
        """为未执行的调用生成时间相同、内容为 cancelled 的错误记录。"""
        now = datetime.now(UTC)
        return ToolExecutionRecord(ToolResult(call.call_id, call.name, True, "cancelled"), now, now)

    def execute(
        self,
        calls: Sequence[ToolCall],
        tools: Mapping[str, Tool],
        session: SessionLog,
        cancel_event: Event | None = None,
    ) -> tuple[ToolExecutionRecord, ...]:
        """按原调用顺序返回结果；非安全批次串行执行并等待全部结束。"""
        if not calls:
            return ()
        if cancel_event is not None and cancel_event.is_set():
            return tuple(self._cancelled(call) for call in calls)
        parallel = all(
            call.name in tools
            and tools[call.name].is_concurrency_safe
            and tools[call.name].execution_mode == "in_process"
            for call in calls
        )
        if not parallel:
            return self._serial(calls, tools, session, cancel_event)
        records: list[ToolExecutionRecord | None] = [None] * len(calls)
        with ThreadPoolExecutor(max_workers=min(self.max_workers, len(calls))) as pool:
            futures: dict[Future, int] = {
                pool.submit(self.pipeline.execute, call, session, None, cancel_event, tools): index
                for index, call in enumerate(calls)
            }
            # 退出 with 会等待所有 future，即 turn 返回前完成 drain。
            for future, index in futures.items():
                records[index] = future.result()
        output: list[ToolExecutionRecord] = []
        for call, record in zip(calls, records, strict=True):
            if (
                cancel_event is not None
                and cancel_event.is_set()
                and call.name in tools
                and tools[call.name].supports_cancellation
            ):
                output.append(self._cancelled(call))
            else:
                assert record is not None
                output.append(record)
        return tuple(output)

    def _serial(
        self,
        calls: Sequence[ToolCall],
        tools: Mapping[str, Tool],
        session: SessionLog,
        cancel_event: Event | None,
    ) -> tuple[ToolExecutionRecord, ...]:
        """使用同一工具快照串行执行批次，并在取消后跳过剩余调用。"""
        records = []
        for call in calls:
            if cancel_event is not None and cancel_event.is_set():
                records.append(self._cancelled(call))
                continue
            record = self.pipeline.execute(call, session, None, cancel_event, tools)
            if (
                cancel_event is not None
                and cancel_event.is_set()
                and call.name in tools
                and tools[call.name].supports_cancellation
            ):
                record = self._cancelled(call)
            records.append(record)
        return tuple(records)
