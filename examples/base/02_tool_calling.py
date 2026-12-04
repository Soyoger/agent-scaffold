"""工具调用示例：模型请求天气工具，Agent 回放结果后生成最终回复。"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from core.session import SessionLog
from core.types import ToolCall
from safety.policy import Policy
from safety.sandbox import SandboxTimeout, SubprocessSandbox
from tools.base import Tool
from tools.builtin.weather import weather_tool
from tools.pipeline import ToolPipeline
from tools.registry import ToolRegistry


def main() -> int:
    """演示 Agent 级工具覆盖、快照稳定性、危险操作审批和沙箱超时。"""
    parser = argparse.ArgumentParser()
    parser.add_argument("--fake", action="store_true")
    parser.parse_args()
    registry = ToolRegistry()
    global_weather = weather_tool
    registry.register(global_weather)
    registry.register(
        Tool(
            "weather",
            "scope override",
            global_weather.parameters,
            lambda ctx: "scope weather",
            dangerous=True,
        ),
        agent_id="demo",
    )
    registry.snapshot("demo")
    registry.register(
        Tool(
            "weather",
            "later global",
            global_weather.parameters,
            lambda ctx: "changed",
            dangerous=True,
        )
    )
    policy = Policy(approver=lambda tool, call: call.call_id == "c1")
    pipeline = ToolPipeline(registry, policy=policy)
    session = SessionLog("demo")
    call = ToolCall("weather", '{"query":"杭州天气怎么样？"}', "c1")
    record = pipeline.execute(call, session, agent_id="demo")
    assert record.result.content == "scope weather", record.result
    assert pipeline.execute(call, session, agent_id="demo").result.is_error is not True
    print(json.dumps({"result": record.result.content, "snapshot_stable": True}))
    sandbox = SubprocessSandbox([Path.cwd()], timeout=0.1)
    try:
        sandbox.run((sys.executable, "-c", "import time; time.sleep(2)"))
    except SandboxTimeout:
        print("sandbox timeout: killed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
