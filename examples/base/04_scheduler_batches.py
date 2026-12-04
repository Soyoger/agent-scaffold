"""工具批次调度示例：对比并发安全工具与含非安全工具的串行批次。"""

from __future__ import annotations

import argparse
import time

from core.session import SessionLog
from core.types import ToolCall
from tools.base import Tool
from tools.pipeline import ToolPipeline
from tools.registry import ToolRegistry
from tools.scheduler import ToolScheduler


def main() -> int:
    """注册可并发工具并通过调度器执行一个工具批次。"""
    parser = argparse.ArgumentParser()
    parser.add_argument("--fake", action="store_true")
    parser.parse_args()
    registry = ToolRegistry()
    registry.register(
        Tool(
            "slow",
            "",
            {"type": "object"},
            lambda ctx: (time.sleep(0.05), "slow")[1],
            is_concurrency_safe=True,
        )
    )
    registry.register(
        Tool("fast", "", {"type": "object"}, lambda ctx: "fast", is_concurrency_safe=True)
    )
    scheduler = ToolScheduler(ToolPipeline(registry))
    records = scheduler.execute(
        [ToolCall("slow", "{}", "c1"), ToolCall("fast", "{}", "c2")],
        registry.snapshot(),
        SessionLog("demo"),
        None,
    )
    print([record.result.content for record in records])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
