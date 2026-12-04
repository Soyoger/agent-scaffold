"""子 Agent handoff 示例：在后台线程执行子任务并等待最终输出。"""

from __future__ import annotations

import argparse
from threading import Thread

from agent.agent import Agent
from agent.subagent import SubAgent
from core.types import Message, Response, Usage
from protocols.fake import FakeLLM
from subagents.handoff import HandoffRegistry, LaunchRequest, Run
from tools.registry import ToolRegistry


def main() -> int:
    """启动受限子 Agent 的后台交接任务，并等待读取最终输出。"""
    parser = argparse.ArgumentParser()
    parser.add_argument("--fake", action="store_true")
    parser.parse_args()
    handoffs = HandoffRegistry()

    def provider(request: LaunchRequest) -> Run:
        """创建受限子 Agent，并在独立线程中执行交接任务。"""
        child = SubAgent(
            "child",
            FakeLLM([Response(Message("assistant", "child completed"))]),
            request.parent,
        )
        run = Run("run-1")

        def work() -> None:
            """执行子任务并将最终消息写入运行句柄。"""
            run.finish(child.send(request.task).message.content)

        Thread(target=work, daemon=True).start()
        return run

    handoffs.register("child", provider)
    parent = Agent(
        "parent", FakeLLM([Response(Message("assistant", "parent completed"))]), ToolRegistry()
    )
    run = handoffs.launch(
        LaunchRequest(
            "child",
            "research",
            ("parent",),
            1,
            Usage(),
            remaining_steps=parent.remaining_steps,
            parent=parent,
        )
    )
    run.done.wait(2)
    print(run.read_output())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
