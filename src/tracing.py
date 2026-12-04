"""基于 OpenTelemetry 的追踪封装，默认不记录模型与工具内容。"""

from __future__ import annotations

import json
import os
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from opentelemetry import trace as otel_trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import (
    BatchSpanProcessor,
    ConsoleSpanExporter,
    SimpleSpanProcessor,
    SpanExporter,
    SpanExportResult,
)


class JsonlSpanExporter(SpanExporter):
    """将已完成 span 逐行追加到本地 JSONL 文件。"""

    def __init__(self, path: str | Path) -> None:
        """创建导出器并确保输出目录存在。"""
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        """追加导出 span；文件写入失败时返回失败而不阻断业务。"""
        try:
            with self.path.open("a", encoding="utf-8") as handle:
                for span in spans:
                    payload = {
                        "name": span.name,
                        "start": span.start_time,
                        "end": span.end_time,
                        "attributes": dict(span.attributes or {}),
                    }
                    handle.write(json.dumps(payload, ensure_ascii=False, default=str) + "\n")
            return SpanExportResult.SUCCESS
        except Exception:
            return SpanExportResult.FAILURE

    def shutdown(self) -> None:
        """无需关闭持久句柄，因为每次导出都使用 with 管理文件。"""
        return None


class Tracing:
    """配置追踪 Provider、导出器与内容脱敏策略。"""

    def __init__(
        self,
        service_name: str,
        capture_content: bool | None = None,
        jsonl_path: str | Path | None = None,
        console: bool = False,
        exporter: SpanExporter | None = None,
        redactor: Callable[[str], str] | None = None,
    ) -> None:
        """初始化内容采集开关、脱敏器与可选的追踪导出处理器。"""
        self.capture_content = (
            os.getenv("OTEL_CAPTURE_CONTENT", "false").lower() == "true"
            if capture_content is None
            else capture_content
        )
        self.redactor = redactor or (lambda value: value)
        self.provider = TracerProvider(resource=Resource.create({"service.name": service_name}))
        if exporter is not None:
            self.provider.add_span_processor(SimpleSpanProcessor(exporter))
        if jsonl_path is not None:
            self.provider.add_span_processor(BatchSpanProcessor(JsonlSpanExporter(jsonl_path)))
        if console:
            self.provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))
        self.tracer = self.provider.get_tracer(service_name)

    @contextmanager
    def span(
        self,
        name: str,
        attributes: dict[str, Any] | None = None,
        content: str | None = None,
    ) -> Iterator[otel_trace.Span]:
        """创建当前 span；仅在显式开启采集时为内容属性脱敏。"""
        safe_attributes = dict(attributes or {})
        if content is not None and self.capture_content:
            safe_attributes["content"] = self.redactor(content)
        with self.tracer.start_as_current_span(name, attributes=safe_attributes) as span:
            yield span

    def force_flush(self) -> bool:
        """立即刷新已注册的批处理导出器。"""
        return self.provider.force_flush()

    def shutdown(self) -> None:
        """关闭 Provider 并刷新尚未导出的 span。"""
        self.provider.shutdown()
