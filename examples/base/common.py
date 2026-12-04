"""基础示例共享的离线装配：脚本化模型、会话日志和 ReAct 策略。"""

from __future__ import annotations

from dataclasses import dataclass

from core.session import SessionLog
from loops.react import ReActPolicy
from protocols.fake import FakeLLM


@dataclass
class Wiring:
    """一个基础示例所需的可替换依赖集合。"""

    llm: FakeLLM
    log: SessionLog
    policy: ReActPolicy


def build_text_wiring() -> Wiring:
    """构造返回固定问候语的离线依赖，不访问外部模型。"""
    from core.types import Message, Response, Usage

    return Wiring(
        llm=FakeLLM([Response(Message("assistant", "hello from fake"), usage=Usage(1, 2))]),
        log=SessionLog("demo"),
        policy=ReActPolicy(),
    )
