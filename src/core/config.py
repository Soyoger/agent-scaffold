"""单次 Agent 运行所共享的预算、超时与内容采集配置。"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RuntimeConfig:
    """Agent 运行限制；默认内容采集关闭，避免日志泄露敏感信息。"""

    max_steps: int = 8
    request_timeout: float = 30.0
    tool_timeout: float = 10.0
    max_input_tokens: int = 32_000
    max_cost: float = 1.0
    capture_content: bool = False
